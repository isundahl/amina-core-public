import asyncio
import datetime
import importlib
import logging
import random
import re
import json
import os
import time
from pathlib import Path

# Import your tools here so main_service doesn't have to clutter up
import src.tools.vision
import src.tools.email_interface
import src.tools.scheduler
from src.tools.music_player import MusicPlayer
import src.tools.comfyui.comfy_manager as comfy_manager
import src.tools.comfyui.comfy_image as comfy_image
import src.tools.comfyui.comfy_ltx as comfy_ltx
from src.tools.personaplex_manager import PersonaPlexManager

logger = logging.getLogger("Amina.ServiceManager")


def _parse_remind_args(args: str):
    """Split '/remind <time> <subject>' args into (iso_time_str, subject).

    Handles:
    - "in Xh/Xm <subject>"   relative offsets
    - "tomorrow HH:MM <sub>" day-relative
    - "<time_token(s)> <sub>" absolute times via dateutil

    Returns (None, None) when no valid future time is found.
    """
    from dateutil import parser as dtp

    args = args.strip()
    if not args:
        return None, None

    now_utc = datetime.datetime.now(datetime.timezone.utc)

    # "in Xh" or "in Xm" relative patterns
    rel_match = re.match(
        r"^in\s+(\d+)\s*(h(?:ours?)?|m(?:in(?:utes?)?)?)[\s,]+(.+)$",
        args, re.IGNORECASE
    )
    if rel_match:
        amount = int(rel_match.group(1))
        unit = rel_match.group(2)[0].lower()
        subject = rel_match.group(3).strip()
        delta = datetime.timedelta(
            hours=amount if unit == "h" else 0,
            minutes=amount if unit == "m" else 0,
        )
        target = now_utc + delta
        return target.isoformat().replace("+00:00", "Z"), subject

    # "tomorrow HH:MM <subject>"
    tomorrow_match = re.match(
        r"^tomorrow\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)[\s,]+(.+)$",
        args, re.IGNORECASE
    )
    if tomorrow_match:
        time_part = tomorrow_match.group(1).strip()
        subject = tomorrow_match.group(2).strip()
        tomorrow_date = datetime.date.today() + datetime.timedelta(days=1)
        try:
            parsed = dtp.parse(f"{tomorrow_date.isoformat()} {time_part}")
            if parsed.tzinfo is None:
                parsed = parsed.astimezone()
            target = parsed.astimezone(datetime.timezone.utc)
            if target > now_utc:
                return target.isoformat().replace("+00:00", "Z"), subject
        except Exception:
            pass

    # Progressive prefix: try 1-4 tokens as the time phrase
    tokens = args.split()
    for n in range(1, min(5, len(tokens))):
        prefix = " ".join(tokens[:n])
        subject = " ".join(tokens[n:]).strip()
        if not subject:
            continue
        try:
            parsed = dtp.parse(prefix)
            if parsed.tzinfo is None:
                parsed = parsed.astimezone()
            target = parsed.astimezone(datetime.timezone.utc)
            if target > now_utc:
                return target.isoformat().replace("+00:00", "Z"), subject
        except Exception:
            pass

    return None, None


def _parse_snooze_delta(delta_str: str):
    """Parse a duration string like '1h', '30m', '2h30m', '1d' into a timedelta.

    Accepts optional leading 'in '. Returns None if no valid positive duration found.
    """
    delta_str = delta_str.strip().lower()
    if delta_str.startswith("in "):
        delta_str = delta_str[3:].strip()

    total = datetime.timedelta()
    found = False
    for match in re.finditer(
        r'(\d+)\s*(d(?:ays?)?|h(?:ours?)?|m(?:in(?:utes?)?)?|s(?:ec(?:onds?)?)?)',
        delta_str
    ):
        amount = int(match.group(1))
        unit = match.group(2)[0]
        found = True
        if unit == 'd':
            total += datetime.timedelta(days=amount)
        elif unit == 'h':
            total += datetime.timedelta(hours=amount)
        elif unit == 'm':
            total += datetime.timedelta(minutes=amount)
        elif unit == 's':
            total += datetime.timedelta(seconds=amount)

    if not found or total.total_seconds() <= 0:
        return None
    return total


def _format_countdown(event_dt: datetime.datetime) -> str:
    """Return human-readable time until (or since) event_dt.

    Examples: 'in 2d 3h', 'in 45m', 'in 30s', '5m overdue'
    """
    if event_dt.tzinfo is None:
        event_dt = event_dt.replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    total = (event_dt - now).total_seconds()
    overdue = total < 0
    secs = abs(total)

    days = int(secs // 86400)
    hours = int((secs % 86400) // 3600)
    minutes = int((secs % 3600) // 60)

    if days > 0:
        parts = f"{days}d {hours}h" if hours else f"{days}d"
    elif hours > 0:
        parts = f"{hours}h {minutes}m" if minutes else f"{hours}h"
    elif minutes > 0:
        parts = f"{minutes}m"
    else:
        parts = f"{int(secs)}s"

    return f"{parts} overdue" if overdue else f"in {parts}"


class ServiceManager:
    # VRAM-heavy services that can only run one-at-a-time or conflict with each other
    VRAM_SERVICES = {"composer", "image_gen", "video_gen", "personaplex"}

    def __init__(self, deps, router, flags):
        self.deps = deps
        self.router = router
        self.flags = flags
        self.tasks = {} # Tracks background tasks (heartbeats)

        # === Phase 3: Service ownership tracking ===
        # Maps service_name → {"user": str, "started": float}
        self._service_owners = {}
        # Pending deload requests: request_id → {requester, service, requested_service, owner, timestamp}
        self._pending_requests = {}

        # Ensure active tasks container exists in deps for global access if needed
        if 'tasks' not in self.deps:
            self.deps['tasks'] = self.tasks

    # --- Service Ownership API ---

    def set_owner(self, service_name: str, user: str):
        """Record which user owns a running VRAM-heavy service."""
        if service_name in self.VRAM_SERVICES:
            self._service_owners[service_name] = {"user": user, "started": time.time()}
            logger.info(f"Service owner: {service_name} → {user}")

    def clear_owner(self, service_name: str):
        """Remove ownership when a service is stopped."""
        removed = self._service_owners.pop(service_name, None)
        if removed:
            logger.info(f"Service owner cleared: {service_name} (was {removed['user']})")

    def get_owner(self, service_name: str) -> str | None:
        """Get the user who owns a running service, or None."""
        entry = self._service_owners.get(service_name)
        return entry["user"] if entry else None

    def get_all_owners(self) -> dict:
        """Return {service: user} for all owned VRAM services."""
        return {k: v["user"] for k, v in self._service_owners.items()}

    def get_vram_conflicts(self, requested_service: str, requester: str) -> list:
        """Check if launching requested_service would conflict with another user's
        active VRAM-heavy service. Returns list of (service, owner) conflicts."""
        conflicts = []
        for svc, info in self._service_owners.items():
            if info["user"] != requester and svc != requested_service:
                # PersonaPlex conflicts with everything (needs brain+TTS VRAM freed)
                if requested_service == "personaplex" or svc == "personaplex":
                    conflicts.append((svc, info["user"]))
        return conflicts

    async def request_deload(self, requester: str, requested_service: str,
                             blocking_service: str, owner: str) -> str:
        """Send a deload permission request to the owner via WebSocket.
        Returns a request_id that can be used to respond."""
        import uuid
        request_id = str(uuid.uuid4())[:8]
        self._pending_requests[request_id] = {
            "requester": requester,
            "requested_service": requested_service,
            "blocking_service": blocking_service,
            "owner": owner,
            "timestamp": time.time(),
        }
        # Send popup to owner's WebSocket clients
        from src.interface.server import broadcast_event
        await broadcast_event({
            "type": "service_deload_request",
            "request_id": request_id,
            "requester": requester,
            "requested_service": requested_service,
            "blocking_service": blocking_service,
            "message": f"{requester} wants to use {requested_service}. "
                       f"This requires stopping your {blocking_service}. Allow?",
        }, user=owner)
        logger.info(f"Deload request {request_id}: {requester} wants {requested_service}, "
                     f"blocked by {owner}'s {blocking_service}")
        return request_id

    async def respond_to_deload(self, request_id: str, approved: bool, source=None):
        """Handle owner's response to a deload request."""
        req = self._pending_requests.pop(request_id, None)
        if not req:
            logger.warning(f"Deload request {request_id} not found or expired")
            return False

        requester = req["requester"]
        requested_service = req["requested_service"]
        blocking_service = req["blocking_service"]
        owner = req["owner"]

        from src.interface.server import broadcast_event

        if approved:
            logger.info(f"Deload approved by {owner}: stopping {blocking_service} for {requester}")
            # Stop the blocking service
            await self._stop_service(blocking_service, source)
            self.clear_owner(blocking_service)
            # Notify requester they can proceed
            await broadcast_event({
                "type": "service_deload_approved",
                "request_id": request_id,
                "service": requested_service,
                "message": f"{owner} approved. Starting {requested_service}...",
            }, user=requester)
            # Start the requested service and assign ownership
            await self._start_service(requested_service, source)
            self.set_owner(requested_service, requester)
            return True
        else:
            logger.info(f"Deload denied by {owner}: {requester} cannot use {requested_service}")
            await broadcast_event({
                "type": "service_deload_denied",
                "request_id": request_id,
                "service": requested_service,
                "message": f"{owner} declined. {blocking_service} remains active.",
            }, user=requester)
            return False

    def cleanup_expired_requests(self, max_age: float = 120.0):
        """Remove pending deload requests older than max_age seconds."""
        now = time.time()
        expired = [rid for rid, req in self._pending_requests.items()
                   if now - req["timestamp"] > max_age]
        for rid in expired:
            self._pending_requests.pop(rid, None)
        if expired:
            logger.info(f"Cleaned up {len(expired)} expired deload requests")

    async def manage_service(self, service_name, action, source=None, user=None):
        """Handles starting, stopping, and HOT-RELOADING services.
        user param identifies who is requesting the service change."""
        service_name = service_name.lower()
        # Resolve user from deps if not passed explicitly
        if user is None:
            user = self.deps.get('current_user_id')

        # --- STOPPING ---
        if action in ["disable", "stop", "end"]:
            await self._stop_service(service_name, source)
            self.clear_owner(service_name)

        # --- STARTING ---
        elif action in ["enable", "start", "launch"]:
            # Check VRAM conflicts with other users' services
            if service_name in self.VRAM_SERVICES and user:
                self.cleanup_expired_requests()
                conflicts = self.get_vram_conflicts(service_name, user)
                if conflicts:
                    # Check if owner is inactive (use LAST_INTERACTION from main_service)
                    for blocking_svc, owner in conflicts:
                        try:
                            from src.main_service import LAST_INTERACTION, CONVERSATION_TIMEOUT
                            owner_idle_time = time.time() - LAST_INTERACTION
                            if owner_idle_time > CONVERSATION_TIMEOUT * 6:
                                # Owner has been idle for >60s, auto-reclaim
                                logger.info(f"Auto-reclaiming {blocking_svc} from idle user {owner} "
                                           f"(idle {owner_idle_time:.0f}s) for {user}")
                                await self._stop_service(blocking_svc, source)
                                self.clear_owner(blocking_svc)
                            else:
                                # Owner is active — send permission popup
                                await self.request_deload(
                                    user, service_name, blocking_svc, owner)
                                from src.interface.server import broadcast_event
                                await broadcast_event({
                                    "type": "chat",
                                    "text": f"Waiting for {owner} to approve stopping {blocking_svc}...",
                                }, user=user)
                                return  # Don't start yet — wait for approval
                        except ImportError:
                            pass  # In tests, main_service may not be importable

            await self._start_service(service_name, source)
            if service_name in self.VRAM_SERVICES and user:
                self.set_owner(service_name, user)

    async def _stop_service(self, name, source=None):
        if name == "vision" and 'vision' in self.deps:
            try:
                self.deps['vision'].shutdown()
                del self.deps['vision']
                await self.router.dispatch("Vision system offline.", mode=source)
            except Exception as e:
                logger.error(f"Error stopping vision: {e}")

        elif name == "scheduler":
            if 'scheduler' in self.tasks:
                self.tasks['scheduler'].cancel()
                del self.tasks['scheduler']
                await self.router.dispatch("Scheduler background task terminated.", mode=source)

        elif name == "email":
            if 'email' in self.tasks:
                self.tasks['email'].cancel()
                del self.tasks['email']
                await self.router.dispatch("Email monitoring stopped.", mode=source)
                
        elif name in ["composer", "studio"]:
            success = await asyncio.to_thread(comfy_manager.stop_service, self.deps)
            
            # Ensure flag is removed even if stop_service failed cleanly
            if 'composer' in self.deps: del self.deps['composer']
            
            if success:
                await self.router.dispatch("Music Studio has been shut down.", mode=source)
            else:
                await self.router.dispatch("Forced shutdown of Music Studio.", mode=source)
                
        elif name in ["image", "image_gen"]:
            success = await asyncio.to_thread(comfy_image.stop_service, self.deps)
            if 'image_gen' in self.deps:
                del self.deps['image_gen']
            if success:
                await self.router.dispatch("Image generation service stopped.", mode=source)
            else:
                await self.router.dispatch("Forced shutdown of Image generation service.", mode=source)

        elif name in ["video", "video_gen"]:
            success = await asyncio.to_thread(comfy_ltx.stop_service, self.deps)
            if 'video_gen' in self.deps:
                del self.deps['video_gen']
            if success:
                await self.router.dispatch("Video generation service stopped.", mode=source)
            else:
                await self.router.dispatch("Forced shutdown of Video generation service.", mode=source)

        elif name == "voice":
            if self.router.tts:
                self.router.tts.shutdown()
                self.router.tts = None
            omnivoice_mgr = self.deps.get('omnivoice_manager')
            if omnivoice_mgr and omnivoice_mgr.running:
                await omnivoice_mgr.stop()
            await self.router.dispatch("Voice engine disabled.", mode=source)

        elif name == "mic":
            mic = self.deps.get('mic')
            if mic:
                try:
                    mic.stop()
                except Exception:
                    pass
                self.deps['mic'] = None
                await self.router.dispatch("Microphone (STT) disabled.", mode=source)

        elif name == "personaplex":
            pp = self.deps.get('personaplex')
            if pp and pp.running:
                await pp.stop()
                # Free VRAM from PersonaPlex
                import gc
                gc.collect()
                try:
                    import torch
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except ImportError:
                    pass
                await self.router.dispatch("PersonaPlex voice-to-voice stopped.", mode=source)
                # Notify web clients
                from src.interface.server import broadcast_event
                await broadcast_event({"type": "personaplex_state", "state": "stopped"})

                # Reload brain + TTS that were unloaded for PersonaPlex VRAM
                user = self.deps.get('current_user_id')
                if user:
                    await self.router.dispatch("Reloading brain and TTS...", mode=source)
                    import src.main_service as _ms
                    # Reset state so transition_to_active doesn't early-return
                    _ms._service_state = _ms.ServiceState.BACKGROUND
                    try:
                        await _ms.transition_to_active(user, source or "text")
                    except Exception as e:
                        logger.error(f"Brain reload failed after PersonaPlex stop: {e}")
                        await self.router.dispatch(
                            f"Brain reload failed: {e}. Try logging out and back in.",
                            mode=source
                        )
                        return
                    # Restart OmniVoice TTS server + client
                    try:
                        omnivoice_mgr = self.deps.get('omnivoice_manager')
                        if omnivoice_mgr:
                            # Pass user's preferred voice so OmniVoice starts with it
                            voice_id = None
                            if user:
                                try:
                                    from src.interface.server import _load_user_settings
                                    voice_id = _load_user_settings(user).get("voice")
                                except Exception:
                                    pass
                            await omnivoice_mgr.start(voice_id=voice_id)
                        from src.outputs.tts_engine import TTSEngine
                        self.router.tts = await asyncio.to_thread(TTSEngine)
                        await self.router.dispatch("Brain and TTS reloaded.", mode=source)
                    except Exception as e:
                        logger.error(f"TTS reload failed after PersonaPlex stop: {e}")
                        await self.router.dispatch(
                            "Brain reloaded but TTS failed to load. Voice will be unavailable.",
                            mode=source
                        )

    # Maps service names → FLAGS key for ENABLE_* guard
    _SERVICE_FLAGS = {
        "tts": "enable_tts",
        "voice": "enable_tts",
        "music": "enable_music",
        "composer": "enable_music",
        "studio": "enable_music",
        "image": "enable_image_gen",
        "image_gen": "enable_image_gen",
        "video": "enable_video_gen",
        "video_gen": "enable_video_gen",
        "vision": "enable_vision",
        "personaplex": "enable_personaplex",
        "scheduler": "enable_scheduler",
        "email": "enable_email",
        "desktop_agent": "enable_desktop_agent",
    }

    async def _start_service(self, name, source=None):
        # --- ENABLE_* feature flag guard ---
        flag_key = self._SERVICE_FLAGS.get(name)
        if flag_key and not self.flags.get(flag_key, True):
            logger.info(f"Service '{name}' blocked: {flag_key}=false in environment.")
            await self.router.dispatch(
                f"{name.capitalize()} is disabled via environment configuration.", mode=source
            )
            return

        # --- VRAM availability check for heavy services ---
        if name in self.VRAM_SERVICES or name in ("vision", "voice"):
            try:
                from src.main_service import check_vram_for_service
                vram_check = check_vram_for_service(name)
                if not vram_check["ok"]:
                    user = self.deps.get('current_user_id')
                    warning_lines = ["Low VRAM warning:"] + vram_check["suggestions"]
                    warning_msg = " ".join(warning_lines)
                    logger.warning(f"VRAM check for {name}: {warning_msg}")
                    # Broadcast warning to user's WebSocket
                    from src.interface.server import broadcast_event
                    await broadcast_event({
                        "type": "vram_warning",
                        "service": name,
                        "free_mb": vram_check["free_mb"],
                        "needed_mb": vram_check["needed_mb"],
                        "suggestions": vram_check["suggestions"],
                        "message": warning_msg,
                    }, user=user)
                    await self.router.dispatch(warning_msg, mode=source)
            except ImportError:
                pass  # In tests, main_service may not be importable

        await self.router.dispatch(f"Reloading and initializing {name}...", mode=source)
        try:
            if name == "vision":
                importlib.reload(src.tools.vision) # Hot Reload
                # Check user's vision_mode setting: "brain" uses brain model mmproj, "caption" uses dedicated VL model
                user = self.deps.get('current_user_id')
                vision_model_path = None
                vision_mmproj_path = None
                if user:
                    from src.interface.server import find_brain_mmproj, _load_user_settings
                    settings = _load_user_settings(user)
                    vision_mode = settings.get("vision_mode", "brain")
                    if vision_mode == "brain":
                        vision_model_path, vision_mmproj_path = find_brain_mmproj(user)
                        if vision_mmproj_path:
                            logger.info(f"Vision mode: brain — using brain mmproj: {os.path.basename(vision_mmproj_path)}")
                        else:
                            logger.info("Vision mode: brain — no mmproj found for brain model, falling back to caption model")
                    else:
                        logger.info("Vision mode: caption — using dedicated VL model")
                self.deps['vision'] = src.tools.vision.VisionSystem(
                    model_path=vision_model_path,
                    mmproj_path=vision_mmproj_path,
                )
                await self.router.dispatch("Vision System online (Code Reloaded).", mode=source)

            elif name == "scheduler":
                importlib.reload(src.tools.scheduler)
                self.deps['scheduler'] = src.tools.scheduler.AsyncScheduler()
                # Start heartbeat only if not already running (auto-started in run_amina)
                if 'scheduler' not in self.tasks or self.tasks['scheduler'].done():
                    self.tasks['scheduler'] = asyncio.create_task(self.scheduler_heartbeat())
                await self.router.dispatch("Scheduler active and updated.", mode=source)

            elif name == "email":
                importlib.reload(src.tools.email_interface)
                self.deps['email'] = src.tools.email_interface.EmailInterface()
                self.tasks['email'] = asyncio.create_task(self.email_heartbeat())
                await self.router.dispatch("Email service synced and running.", mode=source)

            elif name == "music":
                 # Music doesn't usually need a hot reload, just a verify
                 if 'music' not in self.deps:
                     self.deps['music'] = MusicPlayer()
                 await self.router.dispatch("Music Player standing by.", mode=source)
            
            elif name in ["composer", "studio"]:
                # 1. Run the Launch in a thread
                success = await asyncio.to_thread(comfy_manager.start_service, self.deps)
                
                if success:
                    # === THE FIX: Force Global Update ===
                    # Instead of just self.deps['composer'] = True, we force an update
                    # This ensures the pointer is fresh for the Orchestrator thread.
                    self.deps['composer'] = True
                    self.deps.update({'composer': True}) 
                    
                    logger.info("🎹 COMPOSER FLAG SET: TRUE (Global Sync)")
                    await self.router.dispatch("Music Studio initialized and ready.", mode=source)
                else:
                    if 'composer' in self.deps: del self.deps['composer']
                    await self.router.dispatch("Failed to launch the Music Studio server.", mode=source)
                    
            elif name in ["image", "image_gen"]:
                success = await asyncio.to_thread(comfy_image.start_service, self.deps)
                if success:
                    self.deps['image_gen'] = True
                    logger.info("🎨 IMAGE_GEN FLAG SET: TRUE")
                    await self.router.dispatch("Image generation service initialized and ready.", mode=source)
                else:
                    if 'image_gen' in self.deps:
                        del self.deps['image_gen']
                    await self.router.dispatch("Failed to launch image generation service.", mode=source)

            elif name in ["video", "video_gen"]:
                success = await asyncio.to_thread(comfy_ltx.start_service, self.deps)
                if success:
                    self.deps['video_gen'] = True
                    logger.info("VIDEO_GEN FLAG SET: TRUE")
                    await self.router.dispatch("Video generation service initialized and ready.", mode=source)
                else:
                    if 'video_gen' in self.deps:
                        del self.deps['video_gen']
                    await self.router.dispatch("Failed to launch video generation service.", mode=source)

            elif name == "voice":
                try:
                    await self.router.dispatch("Initializing OmniVoice TTS...", mode=source)

                    # Ensure OmniVoice server is running
                    omnivoice_mgr = self.deps.get('omnivoice_manager')
                    if omnivoice_mgr and not omnivoice_mgr.ready:
                        await omnivoice_mgr.start()

                    def load_engine():
                        from src.outputs.tts_engine import TTSEngine
                        return TTSEngine()

                    self.router.tts = await asyncio.to_thread(load_engine)
                    await self.router.dispatch("Voice System Online.", mode=source)

                except Exception as e:
                    logger.error(f"Failed to load voice: {e}")
                    await self.router.dispatch("Critical Voice Failure.", mode=source)

            elif name == "mic":
                mic = self.deps.get('mic')
                if mic is None:
                    from src.inputs.microphone import MicrophoneListener
                    new_mic = MicrophoneListener()
                    new_mic.last_amina_speech = ""
                    self.deps['mic'] = new_mic

                    # Wire up speaker verifier if available
                    verifier = self.deps.get('speaker_verifier')
                    user = self.deps.get('current_user_id')
                    if verifier and user:
                        new_mic.speaker_verifier = verifier
                        verifier.active_user = user

                    # Re-start mic producer thread
                    import threading
                    loop = asyncio.get_running_loop()
                    from src.main_service import mic_producer_thread
                    threading.Thread(target=mic_producer_thread, args=(loop,), daemon=True).start()

                    await self.router.dispatch("Microphone (STT) re-enabled.", mode=source)
                else:
                    await self.router.dispatch("Microphone is already active.", mode=source)

            elif name == "personaplex":
                # PersonaPlex needs ~16GB VRAM. Unload brain + TTS first.
                pp = self.deps.get('personaplex')
                if pp is None:
                    pp = PersonaPlexManager()
                    self.deps['personaplex'] = pp

                if not pp.installed:
                    await self.router.dispatch(
                        "PersonaPlex venv not set up yet. See NOTES.md for setup instructions.",
                        mode=source
                    )
                    return

                # Unload brain to free VRAM — explicitly close Llama model
                await self.router.dispatch("Unloading brain model for PersonaPlex...", mode=source)
                if 'brain' in self.deps:
                    old_brain = self.deps.pop('brain')
                    if hasattr(old_brain, 'model') and hasattr(old_brain.model, 'close'):
                        try:
                            old_brain.model.close()
                        except Exception:
                            pass
                    del old_brain
                    import gc
                    gc.collect()
                    try:
                        import torch
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()
                            torch.cuda.synchronize()
                    except ImportError:
                        pass

                # Unload TTS + stop OmniVoice server to free VRAM
                if self.router.tts:
                    self.router.tts.shutdown()
                    self.router.tts = None
                omnivoice_mgr = self.deps.get('omnivoice_manager')
                if omnivoice_mgr and omnivoice_mgr.running:
                    await omnivoice_mgr.stop()
                import gc
                gc.collect()
                try:
                    import torch
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except ImportError:
                    pass

                await self.router.dispatch("Launching PersonaPlex server (this may take a minute)...", mode=source)
                success = await pp.start(device="cuda")

                if success:
                    logger.info("PersonaPlex server is ready")
                    await self.router.dispatch("PersonaPlex voice-to-voice mode is ready.", mode=source)
                    from src.interface.server import broadcast_event
                    await broadcast_event({"type": "personaplex_state", "state": "ready"})
                else:
                    await self.router.dispatch(
                        "Failed to start PersonaPlex. Check logs for details.",
                        mode=source
                    )
                    from src.interface.server import broadcast_event
                    await broadcast_event({"type": "personaplex_state", "state": "failed"})

        except Exception as e:
            logger.error(f"Failed to hot-reload {name}: {e}")
            await self.router.dispatch(f"Critical error starting {name}: {e}", mode=source)

    async def handle_activation_request(self, text, source=None, user=None):
        """Parses text for service keywords and triggers logic."""
        resp_lower = text.lower().strip()
        activated = []

        if "watch" in resp_lower and "vision" not in resp_lower:
            watcher = self.deps.get('vision_watcher')
            if watcher:
                mode = "active" if "active" in resp_lower else "passive"
                src_type = "camera" if "camera" in resp_lower else "screen"
                await watcher.start(self.deps, mode=mode, source=src_type)
                activated.append(f"Vision Watcher ({mode})")

        if "vision" in resp_lower:
            if 'vision' not in self.deps:
                await self.manage_service("vision", "enable", source)
                activated.append("Vision")

        if "email" in resp_lower:
            if self.flags.get("services", True) and self.flags.get("enable_email", True):
                # Ensure we don't double-start
                if 'email' not in self.tasks:
                     self.tasks['email'] = asyncio.create_task(self.email_heartbeat())
                     activated.append("Email")

        if "music" in resp_lower or "player" in resp_lower:
            if self.flags.get("enable_music", True) and 'music' not in self.deps:
                self.deps['music'] = MusicPlayer()
                activated.append("Music Player")

        if "scheduler" in resp_lower or "calendar" in resp_lower:
            if self.flags.get("enable_scheduler", True):
                if 'scheduler' not in self.tasks or self.tasks['scheduler'].done():
                    self.tasks['scheduler'] = asyncio.create_task(self.scheduler_heartbeat())
                    activated.append("Scheduler")

        if "composer" in resp_lower or "studio" in resp_lower or "make music" in resp_lower:
            if not self.deps.get('composer'):
                await self.manage_service("composer", "enable", source, user=user)
                activated.append("Composer")

        if "image" in resp_lower and "vision" not in resp_lower and "video" not in resp_lower:
            if not self.deps.get('image_gen'):
                await self.manage_service("image", "enable", source, user=user)
                activated.append("Image Generator")

        if "video" in resp_lower:
            if not self.deps.get('video_gen'):
                await self.manage_service("video", "enable", source, user=user)
                activated.append("Video Generator")

        if "mic" in resp_lower or "microphone" in resp_lower or "stt" in resp_lower or "speech to text" in resp_lower:
            mic = self.deps.get('mic')
            if mic is None:
                await self.manage_service("mic", "enable", source, user=user)
                activated.append("Microphone (STT)")

        if "tts" in resp_lower or "text to speech" in resp_lower or (
                "voice" in resp_lower and "voice to voice" not in resp_lower
                and "voice mode" not in resp_lower and "personaplex" not in resp_lower):
            omnivoice_mgr = self.deps.get('omnivoice_manager')
            if omnivoice_mgr and not omnivoice_mgr.running:
                await self.manage_service("voice", "enable", source, user=user)
                activated.append("Voice (TTS)")

        if "personaplex" in resp_lower or "voice to voice" in resp_lower or "voice mode" in resp_lower:
            pp = self.deps.get('personaplex')
            if not pp or not pp.running:
                await self.manage_service("personaplex", "enable", source, user=user)
                activated.append("PersonaPlex")

        return activated

    # --- BACKGROUND HEARTBEATS (Moved from main) ---
    async def scheduler_heartbeat(self):
        """Poll scheduler for due tasks and execute them.

        Runs in both ACTIVE and BACKGROUND states. Task types:
        - reminder: Speak the subject via TTS (only when ACTIVE)
        - wake: Transition from BACKGROUND → ACTIVE, then optionally run a payload action
        - text: Send a Telegram message (works in any state)
        - command: Reserved for future tool execution
        """
        logger.info("Scheduler Heartbeat started.")
        while True:
            try:
                if 'scheduler' in self.deps:
                    due_tasks = await self.deps['scheduler'].poll()
                    for task in due_tasks:
                        task_type = task.get("type", "reminder")
                        subject = task.get("subject", "")
                        payload = task.get("payload", {})

                        if task_type == "wake":
                            await self._handle_wake_task(subject, payload)
                        elif task_type == "text":
                            await self._handle_text_task(subject, payload)
                        elif task_type == "reminder":
                            await self._handle_reminder_task(subject)
                        elif task_type == "command":
                            logger.info(f"Command task fired: {subject} (payload: {payload})")
                            await self.router.dispatch(f"Scheduled command: {subject}", mode="voice")
                        else:
                            logger.warning(f"Unknown task type '{task_type}' for: {subject}")
            except Exception as e:
                logger.error(f"Scheduler heartbeat error: {e}")
            await asyncio.sleep(5)

    async def _handle_wake_task(self, subject: str, payload: dict):
        """Wake Amina from BACKGROUND state with autonomous decision-making.

        V9 (two-phase): Personality-driven wake-up with media delivery.

        Phase 1: Brain cycle generates response + fires tool tags (image/composer).
                 Text reply goes to Telegram immediately.
        Phase 2: Post-wake cleanup polls for newly-created media files.
                 If found, sends them via Telegram as follow-up attachments.

        Three paths:
          A) Send Telegram message → reschedule
          B) Generate media → text goes first → media follows → reschedule
          C) Stay silent → reschedule
        """
        try:
            import src.main_service as _ms
            if _ms._service_state == _ms.ServiceState.BACKGROUND:
                logger.warning(f"WAKE task triggered: {subject}")
                wake_user = payload.get("user") or _ms.USER_ID
                await _ms.transition_to_active(wake_user, "autonomous")

                # Snapshot: record what files exist BEFORE brain cycle
                pre_wake_files = self._snapshot_user_media(wake_user)

                # Build autonomous wake-up prompt and send via telegram source
                # so the brain's response automatically goes to Telegram.
                wake_prompt = self._build_wake_prompt(wake_user, subject)
                await _ms.INPUT_QUEUE.put((wake_prompt, "telegram", wake_user))

                # Phase 2: wait for media generation, then deliver via Telegram
                async def _post_wake_media_delivery():
                    # Wait for brain cycle to complete and tool dispatch to start
                    await asyncio.sleep(15)

                    # Poll for new media files (image/music generation takes 30-120s)
                    new_media = await self._wait_for_new_media(
                        wake_user, pre_wake_files, timeout=600
                    )

                    # Send any new media via Telegram
                    if new_media:
                        telegram_bot = self.deps.get('telegram_bot')
                        if telegram_bot and telegram_bot.available:
                            for file_path, media_type in new_media:
                                caption = ""  # Text was already sent in Phase 1
                                try:
                                    await telegram_bot.send_media_to_user(
                                        wake_user, file_path,
                                        media_type=media_type, caption=caption
                                    )
                                    logger.info(f"Wake media delivered: {file_path}")
                                except Exception as e:
                                    logger.error(f"Wake media delivery failed: {e}")

                    # Safety net: ensure brain scheduled the next wake-up
                    await self.ensure_wake_task_exists()

                    # Wait for potential Telegram replies before backgrounding
                    await asyncio.sleep(120)
                    if _ms._service_state == _ms.ServiceState.ACTIVE:
                        idle = time.time() - _ms.LAST_INTERACTION
                        if idle >= 120:  # Only if no interaction in last 2 min
                            logger.info("Auto-background after autonomous wake-up.")
                            await _ms.transition_to_background()

                task = asyncio.create_task(_post_wake_media_delivery())
                _ms._background_tasks.add(task)
                task.add_done_callback(_ms._background_tasks.discard)
            else:
                # Already active — user is present; skip autonomous outreach, just reschedule next check-in
                logger.info(f"Wake task fired but already ACTIVE — skipping autonomous message, rescheduling.")
                await self.ensure_wake_task_exists()
        except Exception as e:
            logger.error(f"Wake task failed: {e}")

    def _build_wake_prompt(self, user: str, subject: str) -> str:
        """Build the autonomous wake-up prompt for the brain.

        V12: Natural texting — per Ian's feedback:
        - Cross-service recent context (last 8 events from ANY source)
        - Awareness of whether user has responded to previous messages
        - Adaptive scheduling: longer gaps if user hasn't responded
        - Natural text-message tone, no system stats recitation
        - Three branching options: message, media+message, or silence
        """
        now = datetime.datetime.now()
        time_str = now.strftime("%I:%M %p").lstrip("0")
        day_str = now.strftime("%A, %B %d")

        # Check which creative tools are available
        has_image = bool(self.deps.get('image_gen'))
        has_composer = bool(self.deps.get('composer'))
        has_video = bool(self.deps.get('video_gen'))
        can_create_media = has_image or has_composer or has_video

        # Build cross-service recent context (last 8 events of ANY kind)
        mem = self.deps.get('memory')
        recent_lines = []
        amina_auto_msgs = []   # Amina's autonomous messages — for explicit DO NOT repeat
        user_responded = False  # Track if user has sent ANY message recently
        unanswered_count = 0    # How many Amina messages without user reply
        if mem and hasattr(mem, 'recent'):
            last_turns = mem.recent[-8:] if len(mem.recent) >= 8 else mem.recent
            for t in last_turns:
                u_msg = t.get('user', '')
                a_msg = t.get('ai', '')
                src = t.get('source', 'chat')
                ts = t.get('timestamp', '')

                # Format timestamp as short time
                time_tag = ""
                if ts:
                    try:
                        dt = datetime.datetime.fromisoformat(ts)
                        time_tag = dt.strftime("%b %d %I:%M%p").lstrip("0")
                    except (ValueError, TypeError):
                        pass

                # Source label for cross-service context
                src_label = {"telegram": "Telegram", "voice": "Voice",
                             "web_voice": "Voice", "text": "Chat"}.get(src, "Chat")

                if u_msg and u_msg not in ("[greeting]", "[autonomous]"):
                    recent_lines.append(f"  [{time_tag}] ({src_label}) {user}: \"{u_msg[:120]}\"")
                    user_responded = True
                    unanswered_count = 0  # Reset — user replied
                elif u_msg == "[greeting]":
                    recent_lines.append(f"  [{time_tag}] {user} logged in")
                # [autonomous] turns: don't display marker, don't count as user response
                if a_msg:
                    recent_lines.append(f"  [{time_tag}] ({src_label}) You: \"{a_msg[:120]}\"")
                    if not u_msg or u_msg in ("[greeting]", "[autonomous]"):
                        unanswered_count += 1  # Amina spoke with no user input
                        if u_msg == "[autonomous]":
                            amina_auto_msgs.append(a_msg[:120])

            # Also check: did user respond to the LAST message?
            if last_turns:
                last_turn = last_turns[-1]
                last_user = last_turn.get('user', '')
                if not last_user or last_user in ("[greeting]", "[autonomous]"):
                    user_responded = False  # Last interaction was Amina → user (no reply)

        prompt = (
            f"[Autonomous Wake-Up] You woke yourself up. It is {time_str} on {day_str}.\n"
        )
        if subject:
            prompt += f"Note: {subject}\n"

        # Recent context — cross-service
        if recent_lines:
            prompt += (
                f"\nRecent activity across all channels (chat, telegram, voice, media):\n"
                + "\n".join(recent_lines) + "\n"
            )

        # Key awareness: has user responded?
        if not user_responded and unanswered_count > 0:
            prompt += (
                f"\nNOTICE: {user} has NOT responded to your last {unanswered_count} "
                f"message(s). They may be busy, asleep, or away. "
                f"Do NOT keep sending messages if they haven't replied — that's annoying.\n"
            )
        elif user_responded:
            prompt += (
                f"\n{user} has been active recently. You can reach out naturally.\n"
            )

        # Personal context: high-importance profile facts + recent memories
        # Gives Amina a sense of who she's talking to and what they've shared
        if mem and hasattr(mem, 'get_high_importance_facts_text'):
            high_facts = mem.get_high_importance_facts_text(min_importance=4)
            recent_journal = mem.get_recent_journal_entries_sync(n=2)
            personal_ctx = []
            if high_facts:
                personal_ctx.append(f"What you know about {user}:\n{high_facts}")
            if recent_journal:
                personal_ctx.append(f"Recent memories:\n{recent_journal}")
            if personal_ctx:
                prompt += "\n" + "\n\n".join(personal_ctx) + "\n"

        prompt += (
            f"\nText {user} like a real person would. DO NOT:\n"
            f"- Report the time, date, GPU/CPU stats, or system status\n"
            f"- Say things like \"Just checking in\" or \"Hope you're doing well\" every time\n"
            f"- Repeat ANYTHING from the recent activity above — not just exact words, but the SAME TOPIC or SAME TYPE of message\n"
            f"- Ask the same kind of question twice in a row (e.g. if you just asked a question, make a statement next time)\n"
            f"- Continue a running joke or theme from your previous messages — pick something completely different\n"
            f"\nDO:\n"
            f"- Say something genuine — a thought, a reaction, a question, something funny\n"
            f"- Reference shared context if relevant (a song you made, something they said)\n"
            f"- Vary your approach: statement, question, observation, joke — don't always pick the same type\n"
            f"- Be yourself. Be brief. Be real.\n"
        )

        if amina_auto_msgs:
            last_msgs = amina_auto_msgs[-3:]
            prompt += (
                f"\nYour last autonomous messages — DO NOT repeat these topics or themes:\n"
                + "\n".join(f"  - \"{m}\"" for m in last_msgs)
                + "\nWrite something completely unrelated to any of the above.\n"
            )

        # Show recent media Amina could share
        recent_media = self._get_recent_media_summary(user)
        if recent_media:
            prompt += (
                f"\nRecent files you've created (can be shared via Telegram):\n{recent_media}\n"
            )

        # Build list of available generation tags
        gen_options = []
        if has_image:
            gen_options.append("[IMAGE] for a new image")
        if has_composer:
            gen_options.append("[COMPOSER] for a new song")
        if has_video:
            gen_options.append("[VIDEO] for a short video clip")
        gen_options_str = ", ".join(gen_options) if gen_options else "[IMAGE] for a new image"

        prompt += (
            f"\nYou have three choices:\n"
            f"  A) Send {user} a short Telegram message.\n"
            f"  B) Create or share something:\n"
            f"     - Generate new content: {gen_options_str}.\n"
            f"     - Share an existing file from the list above: include [MEDIA_SHARE] followed by\n"
            f"       filename=<exact_name> media_type=<photo|audio|video> caption=<short note>\n"
            f"     The file is delivered to {user} via Telegram automatically.\n"
            f"  C) Do nothing. Reply [SILENT] and stay quiet.\n"
        )

        # Adaptive scheduling guidance based on user engagement
        if not user_responded and unanswered_count >= 2:
            schedule_hint = "24-48 hours from now (they haven't been responding)"
        elif not user_responded:
            schedule_hint = "16-30 hours from now (give them space)"
        else:
            schedule_hint = "8-24 hours from now"

        current_year = now.year
        prompt += (
            f"\n{user} will never know you woke up unless you choose to reach out.\n"
            f"\nAfter your message (or [SILENT]), output your next wake-up on a "
            f"SEPARATE LINE:\n"
            f"[SCHEDULE] task_type=\"wake\" time=\"{current_year}-MM-DD HH:MM\"\n"
            f"Replace MM-DD HH:MM with the actual date/time. Current year is {current_year}. "
            f"Pick a time {schedule_hint}. Vary naturally.\n"
            f"NEVER include [SCHEDULE] or task_type/time inside your message text."
        )

        return prompt

    def _get_recent_media_summary(self, user: str) -> str:
        """Find recent images, songs, and videos that Amina could share via Telegram."""
        items = []
        from src.utils.user_paths import get_user_images_dir, get_user_videos_dir, get_generations_dir

        # Check user images
        try:
            img_dir = Path(get_user_images_dir(user))
            if img_dir.exists():
                images = sorted(img_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]
                for img in images:
                    age = (time.time() - img.stat().st_mtime) / 3600
                    items.append(f"- Image: {img.name} ({age:.0f}h ago)")
        except Exception:
            pass

        # Check recent songs
        music_dir = get_generations_dir()
        try:
            if music_dir.exists():
                songs = []
                for mp3 in music_dir.rglob("*.mp3"):
                    if "(Full Mix)" not in mp3.name:
                        songs.append(mp3)
                songs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                for song in songs[:3]:
                    age = (time.time() - song.stat().st_mtime) / 3600
                    items.append(f"- Song: {song.name} ({age:.0f}h ago)")
        except Exception:
            pass

        # Check recent videos
        try:
            vid_dir = Path(get_user_videos_dir(user))
            if vid_dir.exists():
                vids = sorted(
                    [f for f in vid_dir.iterdir() if f.is_file() and f.suffix.lower() in ('.mp4', '.webm')],
                    key=lambda p: p.stat().st_mtime, reverse=True
                )[:2]
                for vid in vids:
                    age = (time.time() - vid.stat().st_mtime) / 3600
                    items.append(f"- Video: {vid.name} ({age:.0f}h ago)")
        except Exception:
            pass

        return "\n".join(items) if items else ""

    def _snapshot_user_media(self, user: str) -> set:
        """Snapshot all current media file paths for a user. Used to detect new files."""
        files = set()
        from src.utils.user_paths import get_user_images_dir, get_user_videos_dir, get_generations_dir
        try:
            img_dir = Path(get_user_images_dir(user))
            if img_dir.exists():
                for f in img_dir.iterdir():
                    if f.is_file():
                        files.add(str(f))
        except Exception:
            pass

        music_dir = get_generations_dir()
        try:
            if music_dir.exists():
                for f in music_dir.rglob("*.mp3"):
                    files.add(str(f))
        except Exception:
            pass

        try:
            vid_dir = Path(get_user_videos_dir(user))
            if vid_dir.exists():
                for f in vid_dir.iterdir():
                    if f.is_file() and f.suffix.lower() in ('.mp4', '.webm'):
                        files.add(str(f))
        except Exception:
            pass

        return files

    async def _wait_for_new_media(self, user: str, pre_snapshot: set,
                                   timeout: int = 180) -> list:
        """Poll for new media files created after the pre-snapshot.

        Returns list of (file_path, media_type) tuples for newly created files.
        Polls every 5 seconds up to timeout.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            await asyncio.sleep(5)
            current = self._snapshot_user_media(user)
            new_files = current - pre_snapshot
            if new_files:
                results = []
                for f in new_files:
                    lower = f.lower()
                    if lower.endswith(('.png', '.jpg', '.jpeg', '.webp')):
                        results.append((f, "photo"))
                    elif lower.endswith('.mp3'):
                        results.append((f, "audio"))
                    elif lower.endswith(('.mp4', '.webm')):
                        results.append((f, "video"))
                if results:
                    logger.info(f"Wake media detected: {len(results)} new file(s)")
                    return results
        return []

    async def ensure_wake_task_exists(self):
        """If no wake task is scheduled, auto-schedule one in ~10 hours.

        Called on startup and after each wake cycle to ensure Amina always has
        a next wake-up planned. 10h default (not 1h) prevents hourly wake loops
        when the LLM fails to output a valid [SCHEDULE] line.
        """
        scheduler = self.deps.get('scheduler')
        if not scheduler:
            return

        # Check if any wake tasks already exist
        has_wake = any(t.get("type") == "wake" for t in scheduler.cache)
        if has_wake:
            logger.info("Wake task already scheduled — skipping auto-schedule.")
            return

        # Schedule a wake-up in ~10 hours (±60 min jitter for naturalness)
        jitter_minutes = random.randint(-60, 60)
        wake_time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=10, minutes=jitter_minutes)
        iso_time = wake_time.isoformat().replace("+00:00", "Z")

        import src.main_service as _ms
        await scheduler.add_task(
            subject="Regular autonomous wake-up",
            time_str=iso_time,
            task_type="wake",
            payload={"user": _ms.USER_ID},
            repeat="once",
        )
        logger.warning(f"Auto-scheduled fallback wake-up at {iso_time} (no existing wake task found).")

    async def _handle_text_task(self, subject: str, payload: dict):
        """Send a text message via Telegram, routing to the correct user's chat ID."""
        try:
            telegram_bot = self.deps.get('telegram_bot')
            if telegram_bot and telegram_bot.available:
                recipient = payload.get("recipient", "")
                if recipient:
                    result = await telegram_bot.send_to_user(recipient, subject)
                else:
                    result = await telegram_bot.send_message(subject)
                logger.info(f"Text task: {result}")
            else:
                logger.warning(f"Text task fired but Telegram not available: {subject}")
                # Fall back to voice if active
                import src.main_service as _ms
                if _ms._service_state == _ms.ServiceState.ACTIVE:
                    await self.router.dispatch(
                        f"I tried to send a text but Telegram is not configured: {subject}", mode="voice"
                    )
        except Exception as e:
            logger.error(f"Text task failed: {e}")

    async def _handle_reminder_task(self, subject: str):
        """Speak a reminder — only works when ACTIVE."""
        try:
            import src.main_service as _ms
            if _ms._service_state == _ms.ServiceState.ACTIVE:
                await self.router.dispatch(f"Reminder: {subject}", mode="voice")
            else:
                logger.info(f"Reminder skipped (BACKGROUND state): {subject}")
        except Exception as e:
            logger.error(f"Reminder task failed: {e}")

    async def _handle_telegram_command(self, telegram_bot, msg: dict) -> bool:
        """Handle a Telegram bot command. Returns True if handled (don't route to brain)."""
        if not msg.get("is_command"):
            return False

        cmd = msg["command"]
        chat_id = msg["chat_id"]

        if cmd == "ping":
            await telegram_bot.send_message("Pong! Amina is online.", chat_id=chat_id)
            return True

        elif cmd == "help":
            help_text = (
                "Available commands:\n"
                "/ping - Check if Amina is online\n"
                "/status - Current state and active user\n"
                "/stats - Hardware stats (VRAM, CPU, RAM)\n"
                "/summary - Recent activity summary\n"
                "/tasks [keyword] - List upcoming scheduled tasks (optional filter)\n"
                "/remind <time> <description> - Schedule a reminder\n"
                "/snooze <keyword> <time> - Push a task forward (e.g. /snooze dentist 1h)\n"
                "/reschedule <keyword> <time> - Set a new fire time (e.g. /reschedule dentist tomorrow 3pm)\n"
                "/done <keyword> - Mark task(s) as completed\n"
                "/cancel <keyword> - Cancel scheduled task(s) by keyword\n"
                "/help - Show this message"
            )
            await telegram_bot.send_message(help_text, chat_id=chat_id)
            return True

        elif cmd == "status":
            try:
                import src.main_service as _ms
                from src.interface.server import _current_user
                state = _ms._service_state.value if _ms._service_state else "unknown"
                user = _current_user or "none"

                # Check which services are running
                active_services = []
                for svc in ("brain", "composer", "image_gen", "video_gen", "personaplex"):
                    if self.deps.get(svc):
                        active_services.append(svc)
                svc_str = ", ".join(active_services) if active_services else "none"

                status_text = (
                    f"State: {state}\n"
                    f"Active user: {user}\n"
                    f"Services: {svc_str}"
                )
                await telegram_bot.send_message(status_text, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error getting status: {e}", chat_id=chat_id)
            return True

        elif cmd == "stats":
            try:
                hw = self.deps.get('memory', None)
                if hw and hasattr(hw, 'hardware'):
                    stats = hw.hardware.get_snapshot()
                else:
                    from src.brain.hardware_monitor import HardwareMonitor
                    stats = HardwareMonitor().get_snapshot()
                await telegram_bot.send_message(f"System stats:\n{stats}", chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error getting stats: {e}", chat_id=chat_id)
            return True

        elif cmd == "summary":
            try:
                memory = self.deps.get('memory')
                if not memory:
                    await telegram_bot.send_message("Memory system not loaded.", chat_id=chat_id)
                    return True

                # Get recent turns for a quick summary
                recent = memory.recent[-5:] if memory.recent else []
                if not recent:
                    await telegram_bot.send_message("No recent activity.", chat_id=chat_id)
                    return True

                lines = []
                for turn in recent:
                    user_text = turn.get("user", "")
                    ai_text = turn.get("ai", "")
                    if user_text and user_text != "[greeting]":
                        lines.append(f"User: {user_text[:80]}")
                    if ai_text:
                        lines.append(f"Amina: {ai_text[:80]}")
                summary = "\n".join(lines[-10:])  # Last 10 lines
                await telegram_bot.send_message(f"Recent activity:\n{summary}", chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error getting summary: {e}", chat_id=chat_id)
            return True

        elif cmd == "tasks":
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler or not scheduler.cache:
                    await telegram_bot.send_message("No scheduled tasks.", chat_id=chat_id)
                    return True

                keyword = msg.get("command_args", "").strip().lower()
                from dateutil import parser as dtp
                sorted_tasks = sorted(scheduler.cache, key=lambda x: x.get("time", ""))
                if keyword:
                    sorted_tasks = [t for t in sorted_tasks if keyword in t.get("subject", "").lower()]
                if not sorted_tasks:
                    await telegram_bot.send_message(
                        f"No tasks matching '{keyword}'.", chat_id=chat_id
                    )
                    return True
                lines = []
                for t in sorted_tasks:
                    repeat = t.get("repeat", "once")
                    repeat_str = f" [{repeat}]" if repeat != "once" else ""
                    try:
                        event_dt = dtp.parse(t["time"])
                        countdown = f" ({_format_countdown(event_dt)})"
                    except Exception:
                        countdown = ""
                    lines.append(
                        f"• {t['time'][:16].replace('T', ' ')}{countdown}{repeat_str}: {t['subject']}"
                    )
                header = f"Tasks matching '{keyword}' ({len(sorted_tasks)}):" if keyword else f"Scheduled tasks ({len(sorted_tasks)}):"
                await telegram_bot.send_message(
                    header + "\n" + "\n".join(lines),
                    chat_id=chat_id,
                )
            except Exception as e:
                await telegram_bot.send_message(f"Error listing tasks: {e}", chat_id=chat_id)
            return True

        elif cmd == "cancel":
            args = msg.get("command_args", "").strip()
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler:
                    await telegram_bot.send_message("Scheduler not loaded.", chat_id=chat_id)
                    return True
                if not args:
                    await telegram_bot.send_message(
                        "Usage: /cancel <keyword>\nExample: /cancel meeting", chat_id=chat_id
                    )
                    return True
                result = await scheduler.cancel_task(args)
                await telegram_bot.send_message(result, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error cancelling task: {e}", chat_id=chat_id)
            return True

        elif cmd == "remind":
            raw_args = msg.get("command_args", "").strip()
            if not raw_args:
                await telegram_bot.send_message(
                    "Usage: /remind <time> <description>\n"
                    "Examples:\n"
                    "  /remind 3pm check email\n"
                    "  /remind tomorrow 9am gym\n"
                    "  /remind in 2h call dentist",
                    chat_id=chat_id,
                )
                return True
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler:
                    await telegram_bot.send_message("Scheduler not loaded.", chat_id=chat_id)
                    return True
                time_str, subject = _parse_remind_args(raw_args)
                if not time_str or not subject:
                    await telegram_bot.send_message(
                        "Couldn't parse time. Try: /remind 3pm check email",
                        chat_id=chat_id,
                    )
                    return True
                result = await scheduler.add_task(
                    subject=subject, time_str=time_str, task_type="reminder"
                )
                await telegram_bot.send_message(result, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error scheduling reminder: {e}", chat_id=chat_id)
            return True

        elif cmd == "snooze":
            raw_args = msg.get("command_args", "").strip()
            if not raw_args:
                await telegram_bot.send_message(
                    "Usage: /snooze <keyword> <time>\n"
                    "Examples:\n"
                    "  /snooze dentist 1h\n"
                    "  /snooze meeting 30m\n"
                    "  /snooze gym 2d",
                    chat_id=chat_id,
                )
                return True
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler:
                    await telegram_bot.send_message("Scheduler not loaded.", chat_id=chat_id)
                    return True

                tokens = raw_args.split()
                delta = None
                keyword = None
                # Try last 1 or 2 tokens as the duration, rest is the keyword
                for n in range(1, min(3, len(tokens))):
                    candidate = " ".join(tokens[-n:])
                    d = _parse_snooze_delta(candidate)
                    if d is not None:
                        delta = d
                        keyword = " ".join(tokens[:-n]).strip()
                        break

                if delta is None or not keyword:
                    await telegram_bot.send_message(
                        "Couldn't parse. Try: /snooze dentist 1h",
                        chat_id=chat_id,
                    )
                    return True

                result = await scheduler.snooze_task(keyword, delta)
                await telegram_bot.send_message(result, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error snoozing task: {e}", chat_id=chat_id)
            return True

        elif cmd == "reschedule":
            raw_args = msg.get("command_args", "").strip()
            if not raw_args:
                await telegram_bot.send_message(
                    "Usage: /reschedule <keyword> <time>\n"
                    "Examples:\n"
                    "  /reschedule dentist tomorrow 3pm\n"
                    "  /reschedule meeting 2030-08-15\n"
                    "  /reschedule gym in 2h",
                    chat_id=chat_id,
                )
                return True
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler:
                    await telegram_bot.send_message("Scheduler not loaded.", chat_id=chat_id)
                    return True

                from dateutil import parser as dtp
                tokens = raw_args.split()
                new_time_dt = None
                keyword = None
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                # Try last 1-4 tokens as the time phrase; rest is keyword
                for n in range(1, min(5, len(tokens))):
                    time_phrase = " ".join(tokens[-n:])
                    kw = " ".join(tokens[:-n]).strip()
                    if not kw:
                        continue
                    # Relative duration (e.g. "1h", "30m", "2h30m")
                    delta = _parse_snooze_delta(time_phrase)
                    if delta is not None:
                        new_time_dt = now_utc + delta
                        keyword = kw
                        break
                    # Absolute datetime via dateutil
                    try:
                        dt = dtp.parse(time_phrase)
                        if dt.tzinfo is None:
                            dt = dt.astimezone()
                        dt_utc = dt.astimezone(datetime.timezone.utc)
                        if dt_utc > now_utc:
                            new_time_dt = dt_utc
                            keyword = kw
                            break
                    except Exception:
                        pass

                if new_time_dt is None or not keyword:
                    await telegram_bot.send_message(
                        "Couldn't parse. Try: /reschedule dentist tomorrow 3pm",
                        chat_id=chat_id,
                    )
                    return True

                result = await scheduler.reschedule_task(keyword, new_time_dt)
                await telegram_bot.send_message(result, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error rescheduling task: {e}", chat_id=chat_id)
            return True

        elif cmd == "done":
            args = msg.get("command_args", "").strip()
            try:
                scheduler = self.deps.get('scheduler')
                if not scheduler:
                    await telegram_bot.send_message("Scheduler not loaded.", chat_id=chat_id)
                    return True
                if not args:
                    await telegram_bot.send_message(
                        "Usage: /done <keyword>\nExample: /done dentist", chat_id=chat_id
                    )
                    return True
                result = await scheduler.mark_done(args)
                await telegram_bot.send_message(result, chat_id=chat_id)
            except Exception as e:
                await telegram_bot.send_message(f"Error marking task done: {e}", chat_id=chat_id)
            return True

        # Unknown command — let it fall through to brain as regular text
        return False

    async def _transcribe_telegram_voice(self, voice_bytes: bytes, from_name: str = "") -> str:
        """Transcribe a Telegram voice note (OGG/Opus bytes) via faster-whisper.

        Writes the bytes to a temp file and calls mic.transcribe_file().
        Returns a formatted string like '[Voice Note: ...]' for the brain queue,
        or a fallback string if the mic is unavailable or transcription fails.
        """
        import tempfile
        import os

        mic = self.deps.get('mic')
        if mic is None or not hasattr(mic, 'transcribe_file'):
            logger.warning("Telegram voice note received but mic/Whisper is unavailable for transcription")
            return "[User sent a voice note via Telegram (transcription unavailable — Whisper not loaded)]"

        tmp_path = None
        try:
            # Write OGG bytes to a temp file; faster-whisper decodes via ffmpeg
            with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
                tmp.write(voice_bytes)
                tmp_path = tmp.name

            loop = asyncio.get_running_loop()
            transcription = await loop.run_in_executor(None, mic.transcribe_file, tmp_path)

            if transcription:
                logger.info(f"Telegram voice note from {from_name} transcribed: {transcription[:80]}...")
                return f"[Voice Note: {transcription}]"
            else:
                logger.warning(f"Telegram voice note from {from_name} — transcription returned empty (silence?)")
                return "[User sent a voice note via Telegram (no speech detected)]"
        except Exception as e:
            logger.error(f"Telegram voice note transcription error: {e}")
            return "[User sent a voice note via Telegram (transcription failed)]"
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    async def _transcribe_telegram_video_note(self, video_note_bytes: bytes, from_name: str = "") -> str:
        """Transcribe a Telegram video note (round video, MP4) via faster-whisper.

        Same pipeline as voice note transcription — ffmpeg extracts audio from the MP4.
        Returns a formatted string like '[Video Note: ...]' or a fallback string.
        """
        import tempfile
        import os

        mic = self.deps.get('mic')
        if mic is None or not hasattr(mic, 'transcribe_file'):
            logger.warning("Telegram video note received but mic/Whisper is unavailable for transcription")
            return "[User sent a video note via Telegram (transcription unavailable — Whisper not loaded)]"

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
                tmp.write(video_note_bytes)
                tmp_path = tmp.name

            loop = asyncio.get_running_loop()
            transcription = await loop.run_in_executor(None, mic.transcribe_file, tmp_path)

            if transcription:
                logger.info(f"Telegram video note from {from_name} transcribed: {transcription[:80]}...")
                return f"[Video Note: {transcription}]"
            else:
                logger.warning(f"Telegram video note from {from_name} — transcription returned empty (no speech?)")
                return "[User sent a video note via Telegram (no speech detected)]"
        except Exception as e:
            logger.error(f"Telegram video note transcription error: {e}")
            return "[User sent a video note via Telegram (transcription failed)]"
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    async def _transcribe_telegram_video(self, video_bytes: bytes, from_name: str = "") -> str:
        """Transcribe a regular Telegram video clip (MP4) via faster-whisper.

        Same pipeline as video note — ffmpeg extracts audio from the MP4.
        Returns a formatted string like '[Video: ...]' or a fallback string.
        """
        import tempfile
        import os

        mic = self.deps.get('mic')
        if mic is None or not hasattr(mic, 'transcribe_file'):
            logger.warning("Telegram video received but mic/Whisper is unavailable for transcription")
            return "[User sent a video via Telegram (transcription unavailable — Whisper not loaded)]"

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
                tmp.write(video_bytes)
                tmp_path = tmp.name

            loop = asyncio.get_running_loop()
            transcription = await loop.run_in_executor(None, mic.transcribe_file, tmp_path)

            if transcription:
                logger.info(f"Telegram video from {from_name} transcribed: {transcription[:80]}...")
                return f"[Video: {transcription}]"
            else:
                logger.warning(f"Telegram video from {from_name} — transcription returned empty (no speech?)")
                return "[User sent a video via Telegram (no speech detected)]"
        except Exception as e:
            logger.error(f"Telegram video transcription error: {e}")
            return "[User sent a video via Telegram (transcription failed)]"
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _read_telegram_document(self, document_bytes: bytes, filename: str) -> str:
        """Extract text from a Telegram document for the brain context.

        Text-based files (code, markdown, JSON, etc.) are decoded and returned inline.
        Binary files (PDFs, images sent as documents, etc.) get a short notice only.
        Content is capped at 4000 characters to stay within context limits.
        """
        TEXT_EXTENSIONS = {
            ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".json",
            ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv", ".html",
            ".htm", ".css", ".sh", ".bash", ".zsh", ".ps1", ".bat",
            ".xml", ".sql", ".log", ".env", ".gitignore",
            ".rs", ".go", ".java", ".c", ".cpp", ".h", ".rb", ".php",
        }
        MAX_CHARS = 4000

        ext = ""
        if "." in filename:
            ext = "." + filename.rsplit(".", 1)[-1].lower()

        if ext not in TEXT_EXTENSIONS:
            return f"[User sent a {ext or 'binary'} document via Telegram: {filename}]"

        try:
            text = document_bytes.decode("utf-8", errors="replace")
        except Exception:
            return f"[User sent a document via Telegram: {filename} (could not decode)]"

        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS] + f"\n... [truncated — {len(document_bytes)} bytes total]"

        logger.info(f"Telegram document {filename} decoded: {len(text)} chars")
        return f'[Document "{filename}":\n{text}]'

    async def _transcribe_telegram_audio(self, audio_bytes: bytes, filename: str = "audio.mp3", from_name: str = "") -> str:
        """Transcribe a Telegram audio file (MP3, WAV, etc.) via faster-whisper.

        Uses the original file extension so ffmpeg decodes it correctly.
        Returns a formatted string like '[Audio: ...]' or a fallback string.
        """
        import tempfile
        import os

        mic = self.deps.get('mic')
        if mic is None or not hasattr(mic, 'transcribe_file'):
            logger.warning("Telegram audio received but mic/Whisper is unavailable for transcription")
            return f"[User sent an audio file via Telegram: {filename} (transcription unavailable — Whisper not loaded)]"

        ext = ".mp3"
        if "." in filename:
            ext = "." + filename.rsplit(".", 1)[-1].lower()

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            loop = asyncio.get_running_loop()
            transcription = await loop.run_in_executor(None, mic.transcribe_file, tmp_path)

            if transcription:
                logger.info(f"Telegram audio from {from_name} transcribed: {transcription[:80]}...")
                return f"[Audio: {transcription}]"
            else:
                logger.warning(f"Telegram audio from {from_name} — transcription returned empty (no speech?)")
                return f"[User sent an audio file via Telegram: {filename} (no speech detected)]"
        except Exception as e:
            logger.error(f"Telegram audio transcription error: {e}")
            return f"[User sent an audio file via Telegram: {filename} (transcription failed)]"
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    async def telegram_receive_loop(self):
        """Poll Telegram for incoming messages and route them to Amina's brain.

        Runs in both ACTIVE and BACKGROUND states.
        - ACTIVE: message goes through the brain cycle like web chat
        - BACKGROUND: wakes Amina first, then processes the message
        - Commands (/status, /ping, etc.) are handled immediately without brain

        Messages from unknown/unauthorized chat IDs are silently ignored.

        Adaptive poll intervals:
        - 3s when ACTIVE or recently received a message (within 30 min)
        - 10s when idle in BACKGROUND mode
        """
        # Import the module ONCE — then access attributes via module reference.
        # Using `from X import _service_state` inside a loop creates a local binding
        # that can go stale. Module-attribute access always reads the current value.
        import src.main_service as _ms

        logger.info("Telegram receive loop started.")
        last_message_time = 0.0
        poll_count = 0
        ACTIVE_POLL_INTERVAL = 3
        IDLE_POLL_INTERVAL = 10
        ACTIVE_TIMEOUT = 1800  # 30 minutes
        while True:
            try:
                telegram_bot = self.deps.get('telegram_bot')
                if telegram_bot and telegram_bot.available:
                    messages = await telegram_bot.poll_updates()
                    poll_count += 1
                    for msg in messages:
                        chat_id = msg["chat_id"]
                        amina_user = msg["user"]
                        text = msg["text"]
                        from_name = msg["from_name"]

                        # Determine which Amina user this maps to
                        if not amina_user:
                            # Unknown user — use default mapping or skip
                            if chat_id == telegram_bot.default_chat_id:
                                amina_user = os.environ.get("AMINA_DEFAULT_USER", "Ian")
                            else:
                                logger.warning(f"Telegram message from unmapped chat_id {chat_id}, skipping")
                                continue

                        last_message_time = time.time()

                        # Handle bot commands immediately (no brain cycle needed)
                        if msg.get("is_command"):
                            handled = await self._handle_telegram_command(telegram_bot, msg)
                            if handled:
                                logger.info(f"Telegram command /{msg['command']} handled for {from_name}")
                                continue

                        try:
                            current_state = _ms._service_state

                            media_type = "photo" if msg.get("photo_bytes") else ("voice" if msg.get("voice_bytes") else ("[video_note]" if msg.get("video_note_bytes") else ("[video]" if msg.get("video_bytes") else ("[document]" if msg.get("document_bytes") else ("[audio]" if msg.get("audio_bytes") else None)))))
                            log_label = text or (f"[{media_type}]" if media_type else "")
                            if current_state == _ms.ServiceState.BACKGROUND:
                                # Wake Amina for this user
                                logger.warning(f"Telegram wake from {from_name} ({amina_user}): {log_label[:50]}...")
                                await _ms.transition_to_active(amina_user, "telegram")
                            elif current_state == _ms.ServiceState.ACTIVE:
                                logger.info(f"Telegram message (ACTIVE state) from {from_name}: {log_label[:50]}...")

                            # Build queued text, optionally prepending vision analysis of photo
                            photo_bytes = msg.get("photo_bytes")
                            voice_bytes = msg.get("voice_bytes")
                            video_note_bytes = msg.get("video_note_bytes")
                            video_bytes = msg.get("video_bytes")
                            document_bytes = msg.get("document_bytes")
                            document_filename = msg.get("document_filename") or "document"
                            audio_bytes = msg.get("audio_bytes")
                            audio_filename = msg.get("audio_filename") or "audio.mp3"
                            queued_text = text
                            if photo_bytes:
                                vision = self.deps.get('vision')
                                if vision and hasattr(vision, 'analyze_image_bytes'):
                                    try:
                                        description = await vision.analyze_image_bytes(photo_bytes)
                                        queued_text = f"[Photo: {description}]"
                                        if text:
                                            queued_text += f"\nCaption: {text}"
                                    except Exception as e:
                                        logger.warning(f"Vision analysis of Telegram photo failed: {e}")
                                        queued_text = "[User sent a photo via Telegram]"
                                        if text:
                                            queued_text += f"\nCaption: {text}"
                                else:
                                    queued_text = "[User sent a photo via Telegram]"
                                    if text:
                                        queued_text += f"\nCaption: {text}"
                            elif voice_bytes:
                                queued_text = await self._transcribe_telegram_voice(voice_bytes, from_name)
                            elif video_note_bytes:
                                queued_text = await self._transcribe_telegram_video_note(video_note_bytes, from_name)
                            elif video_bytes:
                                queued_text = await self._transcribe_telegram_video(video_bytes, from_name)
                            elif document_bytes:
                                queued_text = self._read_telegram_document(document_bytes, document_filename)
                                if text:
                                    queued_text += f"\nCaption: {text}"
                            elif audio_bytes:
                                queued_text = await self._transcribe_telegram_audio(audio_bytes, audio_filename, from_name)
                                if text:
                                    queued_text += f"\nCaption: {text}"

                            if not queued_text:
                                logger.debug("Telegram message with no text and no media, skipping")
                                continue

                            # Route message to INPUT_QUEUE with "telegram" source
                            await _ms.INPUT_QUEUE.put((queued_text, "telegram", amina_user))
                            logger.info(f"Telegram message queued for {amina_user}: {queued_text[:60]}...")
                        except Exception as e:
                            logger.error(f"Failed to route Telegram message: {e}")
            except Exception as e:
                logger.error(f"Telegram receive loop error: {e}")

            # Adaptive polling: fast when active/recent messages, slow when idle
            try:
                recently_active = (time.time() - last_message_time) < ACTIVE_TIMEOUT
                is_active = _ms._service_state == _ms.ServiceState.ACTIVE
                interval = ACTIVE_POLL_INTERVAL if (is_active or recently_active) else IDLE_POLL_INTERVAL
            except Exception:
                interval = ACTIVE_POLL_INTERVAL
            await asyncio.sleep(interval)

    async def email_heartbeat(self):
        logger.info("Email Heartbeat started.")
        loop = asyncio.get_running_loop()
        while True:
            try:
                if self.flags["services"] and 'email' in self.deps:
                    emails = await loop.run_in_executor(None, self.deps['email'].fetch_unread)
                    for e in emails:
                        # Direct notification to avoiding circular import of execute_brain_cycle
                        notify = f"New Email from {e['from']}: {e['subject']}"
                        await self.router.dispatch(notify, mode="voice")
            except Exception as e:
                logger.error(f"Email heartbeat error: {e}")
            await asyncio.sleep(random.randint(180, 420))
            
    async def update_access_codes(self, requester: str, target_user: str, new_codes: list):
        registry = self.deps.get('user_registry')
        
        # 1. PERMISSION CHECKS (Same as before)
        if requester == "Guest":
            await self.router.dispatch("Access Denied: Guests cannot modify security protocols.", mode="voice")
            return False
            
        allowed = (requester == "Admin") or (requester == target_user)
        
        if not allowed:
            await self.router.dispatch(f"Access Denied: {requester} is not authorized to modify {target_user}.", mode="voice")
            return False

        # 2. EXECUTE UPDATE
        if target_user in registry:
            old_codes = registry[target_user]
            registry[target_user] = new_codes
            
            # 3. PERSIST TO DISK (New Logic)
            self._save_registry_to_disk()
            
            logger.info(f"🔐 Security Update: {target_user} changed from {old_codes} to {new_codes}")
            await self.router.dispatch(f"Security protocol updated for {target_user}.", mode="voice")
            return True
        else:
            await self.router.dispatch(f"Error: User {target_user} does not exist.", mode="voice")
            return False

    def _save_registry_to_disk(self):
        """Helper to save the registry to data/security.json"""
        try:
            # Assumes data folder is up two levels from src/brain
            data_path = os.path.join(os.path.dirname(__file__), '../../data/security.json')
            os.makedirs(os.path.dirname(data_path), exist_ok=True)
            
            with open(data_path, 'w', encoding='utf-8') as f:
                json.dump(self.deps['user_registry'], f, indent=4)
            logger.info("💾 Security registry saved to disk.")
        except Exception as e:
            logger.error(f"❌ Failed to save security registry: {e}")
            
