"""Service management routes — extracted from server.py.

Covers: app state (enabled/mic_source/talkative), service state, VRAM,
composer, image_gen, desktop_agent, PersonaPlex, TTS, STT, voice preference,
schedule, vision, and service ownership.
"""

import asyncio
import logging
import os
import re
import sys
from pathlib import Path

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


# --- APP STATE (enabled / mic_source / talkative) ---

def _get_state_module():
    """Import state module — it lives in the same directory as server.py."""
    import importlib
    import src.interface.server as _s
    srv_dir = str(Path(_s.__file__).parent)
    if srv_dir not in sys.path:
        sys.path.insert(0, srv_dir)
    return importlib.import_module("state")


@router.get("/api/state")
def api_get_state():
    state_mod = _get_state_module()
    s = state_mod.get_state()
    return {"enabled": s.enabled, "mic_source": s.mic_source, "talkative": s.talkative}


@router.post("/api/state")
def api_update_state(payload: dict):
    state_mod = _get_state_module()
    if "talkative" in payload:
        try:
            t = float(payload["talkative"])
            payload["talkative"] = max(0.0, min(1.0, t))
        except Exception:
            payload.pop("talkative", None)
    if "mic_source" in payload:
        if payload["mic_source"] not in ("pc", "phone"):
            payload.pop("mic_source", None)
    if "enabled" in payload:
        payload["enabled"] = bool(payload["enabled"])
    state_mod.update_state(**payload)
    s = state_mod.get_state()
    return {"ok": True, "enabled": s.enabled, "mic_source": s.mic_source, "talkative": s.talkative}


# --- SERVICE STATE & VRAM ---

@router.get("/api/service/state")
def api_service_state():
    return {"state": _srv._service_state, "user": _srv._current_user}

@router.get("/api/service/vram")
def api_vram_check(service: str = ""):
    """Check VRAM availability, optionally for a specific service.

    Query params:
        service: optional service name (composer, image_gen, video_gen, personaplex, vision)
        needed_mb: optional custom VRAM requirement in MB

    Returns: {ok, free_mb, needed_mb, suggestions}
    """
    from src.main_service import check_vram_for_service
    from src.utils.vram_monitor import get_vram_free_mb
    if service:
        return check_vram_for_service(service)
    # No service specified — just report free VRAM
    free = get_vram_free_mb()
    return {"ok": True, "free_mb": free, "needed_mb": 0, "suggestions": []}


# --- COMPOSER ---

@router.get("/api/service/composer")
def api_composer_status():
    """Check if the composer (music generation) service is running."""
    if not _srv._deps:
        return {"active": False}
    sm = _srv._deps.get('service_manager')
    owner = sm.get_owner("composer") if sm else None
    return {"active": bool(_srv._deps.get('composer')), "owner": owner}

@router.post("/api/service/composer")
async def api_composer_toggle(request: Request):
    """Launch or stop the composer service.

    Body: {"action": "launch"} or {"action": "stop"}
    """
    if not _srv._input_queue:
        return {"error": "Queue not linked"}
    data = await request.json()
    action = data.get("action", "launch").lower()
    user = _srv._get_request_user(request)
    if action in ("launch", "start", "enable"):
        await _srv._input_queue.put(("System Override: Launch Composer", "text", user))
        return {"status": "launching"}
    elif action in ("stop", "disable", "shutdown"):
        await _srv._input_queue.put(("System Override: Stop Composer", "text", user))
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'launch' or 'stop'."}


# --- IMAGE GENERATION ---

@router.get("/api/service/image_gen")
def api_image_gen_status():
    """Check if the image generation service is running."""
    if not _srv._deps:
        return {"active": False}
    sm = _srv._deps.get('service_manager')
    owner = sm.get_owner("image_gen") if sm else None
    return {"active": bool(_srv._deps.get('image_gen')), "owner": owner}

@router.post("/api/service/image_gen")
async def api_image_gen_toggle(request: Request):
    """Launch or stop the image generation service.

    Body: {"action": "launch"} or {"action": "stop"}
    """
    if not _srv._input_queue:
        return {"error": "Queue not linked"}
    data = await request.json()
    action = data.get("action", "launch").lower()
    user = _srv._get_request_user(request)
    if action in ("launch", "start", "enable"):
        await _srv._input_queue.put(("System Override: Launch Image", "text", user))
        return {"status": "launching"}
    elif action in ("stop", "disable", "shutdown"):
        await _srv._input_queue.put(("System Override: Stop Image", "text", user))
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'launch' or 'stop'."}


# --- DESKTOP AGENT ---

@router.get("/api/service/desktop_agent")
def api_desktop_agent_status():
    """Check if the desktop agent is running."""
    from src.tools.desktop_agent import is_agent_active
    return {"active": is_agent_active()}

@router.post("/api/service/desktop_agent")
async def api_desktop_agent_toggle(request: Request):
    """Start or stop the desktop agent.

    Body: {"action": "start", "goal": "..."} or {"action": "stop"}
    Protected users only, requires desktop_agent_enabled setting.
    """
    user = _srv._get_request_user(request)
    if not user or user not in _srv.PROTECTED_USERS:
        return {"error": "Desktop agent is restricted to protected users."}

    settings = _srv._load_user_settings(user)
    if not settings.get("desktop_agent_enabled", False):
        return {"error": "Desktop agent is not enabled. Enable it in Settings."}

    data = await request.json()
    action = data.get("action", "start").lower()

    if action in ("start", "launch"):
        goal = data.get("goal", "")
        if not goal:
            return {"error": "A goal is required to start the desktop agent."}
        max_steps = int(data.get("max_steps", 25))
        from src.tools.desktop_agent import start_desktop_agent, is_agent_active
        if is_agent_active():
            return {"error": "Desktop agent is already running."}
        if not _srv._deps or not _srv._deps.get("vision"):
            return {"error": "Vision model must be loaded first."}
        _srv._fire_and_forget(start_desktop_agent(goal, _srv._deps, user, max_steps))
        return {"status": "starting", "goal": goal}
    elif action in ("stop", "abort"):
        from src.tools.desktop_agent import stop_desktop_agent
        _srv._fire_and_forget(stop_desktop_agent())
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'start' or 'stop'."}


# --- PERSONAPLEX ---

@router.get("/api/service/personaplex")
def api_personaplex_status():
    """Check PersonaPlex service status."""
    if not _srv._deps:
        return {"active": False, "installed": False}
    pp = _srv._deps.get('personaplex')
    if pp is None:
        from src.tools.personaplex_manager import PersonaPlexManager
        return {"active": False, "installed": PersonaPlexManager().installed, "ready": False}
    sm = _srv._deps.get('service_manager')
    owner = sm.get_owner("personaplex") if sm else None
    return {
        "active": pp.running,
        "ready": pp.ready,
        "installed": pp.installed,
        "voices": pp.get_voices(),
        "owner": owner,
    }

@router.post("/api/service/personaplex")
async def api_personaplex_toggle(request: Request):
    """Launch or stop PersonaPlex voice-to-voice mode.

    Body: {"action": "launch"} or {"action": "stop"}
    Launching will unload brain + TTS to free VRAM for the 7B model.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "launch").lower()

    sm = _srv._deps.get('service_manager')
    if not sm:
        return {"error": "Service manager not available"}

    if action in ("launch", "start"):
        await sm.manage_service("personaplex", "enable", "text", user=user)
        pp = _srv._deps.get('personaplex')
        if pp and pp.ready:
            return {"status": "running", "ready": True}
        elif pp and pp.running:
            return {"status": "starting", "ready": False}
        else:
            # Could be waiting for deload approval
            if sm._pending_requests:
                return {"status": "waiting_approval", "ready": False}
            return {"status": "failed", "ready": False}
    elif action in ("stop", "disable"):
        await sm.manage_service("personaplex", "stop", "text", user=user)
        return {"status": "stopped"}

    return {"error": "Invalid action. Use 'launch' or 'stop'."}


# --- SERVICE OWNERSHIP (Multi-user Phase 3) ---

@router.get("/api/service/owners")
def api_service_owners():
    """Get which user owns each active service (VRAM-heavy + music + atmosphere)."""
    if not _srv._deps:
        return {"owners": {}}
    sm = _srv._deps.get('service_manager')
    owners = sm.get_all_owners() if sm else {}
    music = _srv._deps.get('music')
    if music and music.owner:
        owners["music"] = music.owner
    try:
        from src.tools.atmosphere import manager as _atm
        if _atm.owner:
            owners["atmosphere"] = _atm.owner
    except Exception:
        pass
    return {"owners": owners}


@router.post("/api/service/deload-response")
async def api_deload_response(request: Request):
    """Owner responds to a deload request (approve/deny).

    Body: {"request_id": "abc123", "approved": true}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    sm = _srv._deps.get('service_manager')
    if not sm:
        return {"error": "Service manager not available"}

    data = await request.json()
    request_id = data.get("request_id")
    approved = data.get("approved", False)

    if not request_id:
        return {"error": "request_id is required"}

    # Verify the responding user is the owner of the blocking service
    pending = sm._pending_requests.get(request_id)
    if not pending:
        return {"error": "Request not found or expired"}
    if pending["owner"] != user:
        return {"error": "Only the service owner can respond"}

    result = await sm.respond_to_deload(request_id, approved, source="text")
    return {"approved": approved, "executed": result}


# --- TTS / STT ---

async def _apply_voice_preference(user: str, cosyvoice_mgr):
    """Apply a user's saved voice preference to the running CosyVoice server.

    Called after CosyVoice starts to ensure the user hears their selected voice,
    not the default p014. Safe to call if no voice preference is saved.
    """
    try:
        settings = _srv._load_user_settings(user)
        voice_id = settings.get("voice")
        if not voice_id:
            return
        from src.tools.cosyvoice_manager import CosyVoiceManager
        cosyvoice_dir = Path(__file__).parent.parent.parent.parent / "models" / "CosyVoice"
        url = CosyVoiceManager.get_url()

        if voice_id == "amina":
            wav_path = str(cosyvoice_dir / "amina_reference.wav")
        else:
            wav_path = str(cosyvoice_dir / "ears_dataset" / voice_id / "emo_neutral_sentences.wav")
            if not os.path.isfile(wav_path):
                wav_path = str(cosyvoice_dir / "ears_dataset" / voice_id / "rainbow_01_regular.wav")
        if not os.path.isfile(wav_path):
            logger.warning(f"Voice preference WAV not found for {voice_id}")
            return

        # Resolve transcript
        ref_key = "emo_neutral_sentences" if "emo_neutral_sentences" in wav_path else "rainbow_01_regular"
        transcript = "<|endofprompt|>That wall in the living room is white."
        transcripts_file = cosyvoice_dir / "ears_dataset" / "transcripts.json"
        if transcripts_file.is_file():
            try:
                import json as _json
                with open(transcripts_file, "r", encoding="utf-8") as f:
                    transcripts = _json.load(f)
                t = transcripts.get(ref_key)
                if t:
                    first_sentence = t.split(". ")[0] + "."
                    transcript = f"<|endofprompt|>{first_sentence}"
            except Exception:
                pass

        import requests as rq
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(
            None, lambda: rq.post(f"{url}/tts/set_voice", json={"wav_path": wav_path, "transcript": transcript}, timeout=10)
        )
        if resp.status_code == 200:
            logger.info(f"Voice preference applied: {voice_id}")
        else:
            logger.warning(f"Failed to apply voice preference: {resp.status_code}")
    except Exception as e:
        logger.warning(f"Error applying voice preference: {e}")


@router.get("/api/service/tts")
def api_tts_status():
    """Check if TTS (CosyVoice) is running."""
    if not _srv._deps:
        return {"active": False}
    mgr = _srv._deps.get('cosyvoice_manager')
    return {"active": bool(mgr and mgr.running)}

@router.post("/api/service/tts")
async def api_tts_toggle(request: Request):
    """Start or stop the TTS service.

    Body: {"action": "start"} or {"action": "stop"}
    Also saves tts_enabled setting for the user.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "start").lower()
    persist = data.get("persist", True)  # Save setting to disk (False = temporary toggle)

    if action in ("start", "launch", "enable"):
        mgr = _srv._deps.get('cosyvoice_manager')
        if mgr and not mgr.running:
            settings = _srv._load_user_settings(user)
            # Pass user's preferred voice so CosyVoice starts with it directly
            preferred_voice = settings.get("voice")
            await mgr.start(voice_id=preferred_voice)
            # Also apply via HTTP in case start() used a fallback voice
            if mgr.running:
                await _apply_voice_preference(user, mgr)
        if persist:
            settings = _srv._load_user_settings(user)
            settings["tts_enabled"] = True
            _srv._save_user_settings(user, settings)
        return {"active": bool(mgr and mgr.running)}
    elif action in ("stop", "disable"):
        mgr = _srv._deps.get('cosyvoice_manager')
        if mgr and mgr.running:
            await mgr.stop()
        if persist:
            settings = _srv._load_user_settings(user)
            settings["tts_enabled"] = False
            _srv._save_user_settings(user, settings)
        return {"active": False}
    return {"error": "Invalid action. Use 'start' or 'stop'."}

@router.get("/api/service/stt")
def api_stt_status():
    """Check if STT (microphone/whisper) is active."""
    if not _srv._deps:
        return {"active": False}
    mic = _srv._deps.get('mic')
    return {"active": mic is not None and getattr(mic, '_running', True)}

@router.post("/api/service/stt")
async def api_stt_toggle(request: Request):
    """Start or stop the STT service.

    Body: {"action": "start"} or {"action": "stop"}
    Also saves stt_enabled setting for the user.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "start").lower()
    persist = data.get("persist", True)  # Save setting to disk (False = temporary toggle)

    if action in ("start", "launch", "enable"):
        if not _srv._deps.get('mic'):
            from src.inputs.microphone import MicrophoneListener
            from src.main_service import mic_producer_thread, _ensure_speaker_verifier
            _srv._deps['mic'] = MicrophoneListener()
            _srv._deps['mic'].last_amina_speech = ""
            # Lazy-load SpeakerVerifier (TitaNet) now that STT is needed
            verifier = _ensure_speaker_verifier()
            if verifier and verifier.enrolled:
                verifier.set_active_user(user)
                _srv._deps['mic'].speaker_verifier = verifier
            # Start mic producer thread to feed INPUT_QUEUE
            import threading
            loop = asyncio.get_running_loop()
            threading.Thread(target=mic_producer_thread, args=(loop,), daemon=True).start()
        if persist:
            settings = _srv._load_user_settings(user)
            settings["stt_enabled"] = True
            _srv._save_user_settings(user, settings)
        return {"active": True}
    elif action in ("stop", "disable"):
        mic = _srv._deps.get('mic')
        if mic:
            mic.stop()
            _srv._deps['mic'] = None
        if persist:
            settings = _srv._load_user_settings(user)
            settings["stt_enabled"] = False
            _srv._save_user_settings(user, settings)
        return {"active": False}
    return {"error": "Invalid action. Use 'start' or 'stop'."}


# --- PERSONAPLEX PROMPT GENERATION ---

@router.post("/api/service/personaplex/generate-prompts")
async def api_personaplex_generate_prompts(request: Request):
    """Generate persona prompts for PersonaPlex voice-to-voice mode.

    Body: {"style": "..."} or {"style": "random"}
    Returns: {"prompts": ["prompt1", "prompt2", "prompt3"]}

    Call this BEFORE launching PersonaPlex — uses the brain LLM to generate
    creative persona prompts. User picks/edits one, then launches PP with it.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not loaded (cannot generate prompts after PP launch)"}

    data = await request.json()
    style = data.get("style", "").strip()

    if not style or style.lower() == "random":
        gen_prompt = (
            "Generate 3 diverse, creative persona prompts for a voice AI assistant. "
            "Each should define a distinct personality, speaking style, or character. "
            "Make them varied: one professional, one casual/fun, one unique/creative. "
            "Output ONLY 3 prompts, each on its own line, numbered 1-3. "
            "Each prompt should be 1-2 sentences describing how the AI should behave and speak."
        )
    else:
        gen_prompt = (
            f"Generate 3 persona prompts for a voice AI assistant with this style: '{style}'. "
            "Each should be a variation on the theme with slightly different personalities or approaches. "
            "Output ONLY 3 prompts, each on its own line, numbered 1-3. "
            "Each prompt should be 1-2 sentences describing how the AI should behave and speak."
        )

    try:
        raw = await brain.chat_text(
            [{"role": "system", "content": gen_prompt}],
            inject_persona=False
        )
        # Parse numbered lines
        lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
        prompts = []
        for line in lines:
            # Strip leading number + dot/paren
            cleaned = re.sub(r"^\d+[\.\)\-:\s]+", "", line).strip()
            if cleaned and len(cleaned) > 10:
                prompts.append(cleaned)
        if not prompts:
            prompts = [raw.strip()]
        return {"prompts": prompts[:4]}
    except Exception as e:
        logger.error(f"Failed to generate persona prompts: {e}")
        return {"error": str(e)}


# --- SCHEDULE API ---

@router.get("/api/schedule")
async def api_schedule_list(request: Request):
    """Get upcoming scheduled events."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _srv._deps.get('scheduler')
    if not scheduler:
        return {"events": [], "summary": "Scheduler not available."}
    sorted_events = sorted(scheduler.cache, key=lambda x: x.get("time", ""))
    return {"events": sorted_events, "summary": scheduler.get_upcoming_summary(limit=10)}


@router.post("/api/schedule")
async def api_schedule_add(request: Request):
    """Add a scheduled event. Body: {subject, time, task_type?, repeat?, payload?}"""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _srv._deps.get('scheduler')
    if not scheduler:
        return {"error": "Scheduler not available"}
    body = await request.json()
    result = await scheduler.add_task(
        subject=body.get("subject", ""),
        time_str=body.get("time", ""),
        task_type=body.get("task_type", "reminder"),
        payload=body.get("payload", {}),
        repeat=body.get("repeat", "once"),
    )
    return {"result": result, "events": sorted(scheduler.cache, key=lambda x: x.get("time", ""))}


@router.delete("/api/schedule/{event_id}")
async def api_schedule_delete(event_id: str, request: Request):
    """Cancel a specific scheduled event by ID."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _srv._deps.get('scheduler')
    if not scheduler:
        return {"error": "Scheduler not available"}
    result = await scheduler.cancel_task(subject_or_id=event_id)
    return {"result": result, "events": sorted(scheduler.cache, key=lambda x: x.get("time", ""))}


# --- VISION ---

@router.post("/api/vision/frame")
async def api_vision_frame(request: Request):
    """Accept a JPEG frame from the browser camera and feed it to the vision watcher.

    Body: raw JPEG bytes (Content-Type: image/jpeg)
    Returns: {"ok": true} or {"description": "..."} if analysis produced a result.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    watcher = _srv._deps.get("vision_watcher")
    vision = _srv._deps.get("vision")
    if not watcher or not vision:
        return {"error": "Vision system not available"}

    try:
        body = await request.body()
        if not body or len(body) < 100:
            return {"error": "No image data"}

        from PIL import Image
        import io
        image = Image.open(io.BytesIO(body)).convert("RGB")

        # Feed into change detection
        changed = watcher._has_changed(image)
        should_analyze = changed or watcher.mode == "active"

        if should_analyze and vision.vision_model:
            description = await watcher._analyze_frame(vision, image)
            if description and description != watcher._last_analysis:
                watcher._last_analysis = description
                import datetime, time as _time
                watcher._last_analysis_time = _time.time()
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                entry = description
                watcher._vision_history.append((ts, entry))
                if len(watcher._vision_history) > watcher.MAX_VISION_HISTORY:
                    watcher._vision_history = watcher._vision_history[-watcher.MAX_VISION_HISTORY:]

                context_lines = ["[Camera - Browser]"]
                for entry_ts, entry_desc in watcher._vision_history:
                    context_lines.append(f"[{entry_ts}] {entry_desc}")
                await watcher.memory.update_visual_context("\n".join(context_lines))

                await _srv.broadcast_event({"type": "vision_update", "description": description, "window": "Browser Camera", "timestamp": ts})
                return {"ok": True, "description": description}
        return {"ok": True}
    except Exception as e:
        logger.error(f"Vision frame error: {e}")
        return {"error": str(e)}


@router.post("/api/vision/screenshot")
async def api_vision_screenshot(request: Request):
    """Start or stop server-side screenshot capture for the vision page.

    Body: {"action": "start", "mode": "passive"|"active"} or {"action": "stop"}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _srv._deps:
        return {"error": "Service not initialized"}

    watcher = _srv._deps.get("vision_watcher")
    if not watcher:
        return {"error": "Vision watcher not available"}

    try:
        body = await request.json()
    except Exception:
        return {"error": "Invalid JSON body"}

    action = body.get("action", "start")
    if action == "start":
        mode = body.get("mode", "passive")
        # Auto-load VisionSystem if not yet loaded (needed for frame analysis)
        if not _srv._deps.get("vision"):
            try:
                import src.tools.vision
                vision_model_path = None
                vision_mmproj_path = None
                settings = _srv._load_user_settings(user)
                vision_mode = settings.get("vision_mode", "brain")
                if vision_mode == "brain":
                    vision_model_path, vision_mmproj_path = _srv.find_brain_mmproj(user)
                    if vision_mmproj_path:
                        logger.info(f"Vision auto-load: brain mode — using mmproj: {os.path.basename(vision_mmproj_path)}")
                    else:
                        logger.info("Vision auto-load: brain mode — no mmproj, using caption model")
                else:
                    logger.info("Vision auto-load: caption mode — using dedicated VL model")
                _srv._deps['vision'] = src.tools.vision.VisionSystem(
                    model_path=vision_model_path,
                    mmproj_path=vision_mmproj_path,
                )
                logger.info("VisionSystem auto-loaded for screenshot mode")
            except Exception as e:
                logger.error(f"Failed to auto-load VisionSystem: {e}")
                return {"ok": True, "mode": mode, "source": "screen", "warning": "Vision model failed to load — screenshots captured but not analyzed"}
        await watcher.start(_srv._deps, mode=mode, source="screen")
        return {"ok": True, "mode": mode, "source": "screen"}
    elif action == "stop":
        await watcher.stop()
        return {"ok": True, "stopped": True}
    else:
        return {"error": f"Unknown action: {action}"}
