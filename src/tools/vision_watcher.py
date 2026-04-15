"""Vision Watcher — continuous screen/camera monitoring with passive and active modes.

Passive mode: captures every ~30 seconds, only analyzes if screen changed significantly.
Active mode: captures every ~4 seconds, always analyzes (for live gaming, etc).

Uses the existing VisionSystem's GGUF model for analysis (screenshot or camera).
"""

import asyncio
import base64
import datetime
import io
import logging
import time

import numpy as np
from PIL import Image

from src.tools.vision import get_vision_params

logger = logging.getLogger("Amina.VisionWatcher")

# Global GPU inference lock — prevents concurrent llama.cpp decode calls between
# the brain model and the vision model, which crash the CUDA graph on shared GPU.
# Imported by main_service.py to wrap brain streaming; used here for vision analysis.
_gpu_inference_lock = asyncio.Lock()

# Try to import screen capture library
try:
    import mss
except ImportError:
    mss = None
    logger.warning("mss not installed — screen capture unavailable")

# Try to import active window tracking (useful context for screen source)
try:
    import pygetwindow as gw
except Exception:
    gw = None


class VisionWatcher:
    """Continuous vision monitoring with passive and active modes."""

    # Mode intervals in seconds
    PASSIVE_INTERVAL = 30
    ACTIVE_INTERVAL = 4

    # Pixel diff threshold (0-255 scale, mean absolute difference on downsampled frame)
    CHANGE_THRESHOLD = 2.5

    # Number of recent vision descriptions to keep for brain context.
    # Raw entries are stored but context is built dynamically: current screen +
    # summarised history of changes (not just the raw last-N dump).
    MAX_VISION_HISTORY = 10

    # Number of silent analysis steps before Amina may choose to speak unprompted.
    # Each step is one ACTIVE_INTERVAL cycle where the screen was analyzed but no user
    # speech occurred.  After this many steps, a proactive prompt is injected into the
    # brain cycle asking Amina whether she wants to comment or continue silently.
    PROACTIVE_STEPS = 3

    def __init__(self, memory_manager):
        self.memory = memory_manager
        self.running = False
        self.mode = "passive"  # "passive" or "active"
        self.source = "screen"  # "screen" or "camera"
        self._task = None

        # Change detection state
        self._last_thumbnail = None
        self._last_analysis = ""
        self._last_analysis_time = 0.0
        self._last_window_title = ""

        # Ring buffer of recent vision descriptions (for brain context)
        self._vision_history = []  # list of (timestamp, description) tuples

        # Proactive speech step counter — counts analysis cycles since last user interaction
        self._silent_steps = 0

    @property
    def interval(self) -> float:
        return self.ACTIVE_INTERVAL if self.mode == "active" else self.PASSIVE_INTERVAL

    async def start(self, deps: dict, mode: str = "passive", source: str = "screen"):
        """Start the watcher loop. Requires deps dict with 'vision' (VisionSystem)."""
        if self.running:
            logger.info(f"Vision watcher already running in {self.mode} mode")
            return

        self.mode = mode
        self.source = source
        self.running = True
        self._task = asyncio.create_task(self._watch_loop(deps))
        logger.info(f"Vision watcher started: mode={self.mode}, source={self.source}, "
                     f"interval={self.interval}s")

    async def stop(self):
        """Stop the watcher loop and clear visual context."""
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

        self._last_thumbnail = None
        self._last_analysis = ""
        self._last_window_title = ""
        self._vision_history = []
        self._silent_steps = 0
        if self.memory:
            await self.memory.update_visual_context(None)
        logger.info("Vision watcher stopped")

    def reset_silent_steps(self):
        """Reset the proactive speech counter — called when user speaks."""
        self._silent_steps = 0

    async def capture_fresh_context(self, deps: dict) -> None:
        """Take a fresh screenshot/camera frame, analyze it, and update memory context.

        Called from main_service when the user speaks while the watcher is active.
        This ensures the brain sees the *current* screen alongside the user's words,
        rather than relying on the last periodic analysis which may be stale.
        """
        vision = deps.get("vision")
        if not vision or not getattr(vision, 'vision_model', None):
            return

        # Capture
        if self.source == "camera":
            image = await asyncio.to_thread(self._capture_camera, vision)
        else:
            image = await asyncio.to_thread(self._capture_screen)
        if image is None:
            return

        # Analyze
        description = await self._analyze_frame(vision, image)
        if not description:
            return

        # Update context
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        window_title = ""
        if self.source == "screen":
            window_title = self._get_active_window()
        entry = f"[{window_title}] {description}" if window_title else description
        self._vision_history.append((ts, entry))
        if len(self._vision_history) > self.MAX_VISION_HISTORY:
            self._vision_history = self._vision_history[-self.MAX_VISION_HISTORY:]

        context = self._build_vision_context(window_title)
        await self.memory.update_visual_context(context)

        self._last_analysis = description
        self._last_analysis_time = time.time()
        logger.info(f"Fresh vision capture for STT: {description[:80]}...")

    async def set_mode(self, mode: str):
        """Switch between passive and active without restarting."""
        if mode not in ("passive", "active"):
            return
        old = self.mode
        self.mode = mode
        if old != mode:
            logger.info(f"Vision watcher mode: {old} -> {mode}")

    def _capture_screen(self) -> Image.Image | None:
        """Capture primary monitor screenshot. Runs in thread."""
        if not mss:
            return None
        try:
            with mss.mss() as sct:
                monitor = sct.monitors[1]
                sct_img = sct.grab(monitor)
                return Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        except Exception as e:
            logger.error(f"Screen capture failed: {e}")
            return None

    def _capture_camera(self, vision_system) -> Image.Image | None:
        """Grab latest frame from VisionSystem's camera buffer."""
        if not vision_system or not vision_system.running:
            return None
        import cv2
        with vision_system.lock:
            frame = vision_system.latest_frame
            if frame is None:
                return None
            frame = frame.copy()
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    @staticmethod
    def _get_active_window() -> str:
        """Get the title of the currently active window (screen source context)."""
        if not gw:
            return ""
        try:
            win = gw.getActiveWindow()
            return win.title.replace('\n', ' ').strip() if win else ""
        except Exception:
            return ""

    def _has_changed(self, image: Image.Image) -> bool:
        """Check if the image changed significantly from the last capture."""
        # Downsample to tiny thumbnail for fast comparison
        thumb = image.resize((64, 36), Image.Resampling.NEAREST)
        arr = np.array(thumb, dtype=np.float32)

        if self._last_thumbnail is None:
            self._last_thumbnail = arr
            return True

        diff = np.mean(np.abs(arr - self._last_thumbnail))
        self._last_thumbnail = arr
        return diff > self.CHANGE_THRESHOLD

    def _build_vision_context(self, window_title: str = "") -> str:
        """Build a dynamic vision context for the brain.

        Instead of dumping the raw last-N descriptions, produces:
        - Current screen description (most recent entry)
        - Summarised history of earlier observations (timestamps + abbreviated)
        This keeps context concise while preserving the full session narrative.
        """
        if not self._vision_history:
            return ""

        source_label = "Camera" if self.source == "camera" else "Screen"
        mode_label = self.mode.capitalize()
        lines = [f"[{source_label} - {mode_label} Watch]"]

        if window_title:
            lines.append(f"Active Window: {window_title}")

        # Most recent = current screen (full description)
        current_ts, current_desc = self._vision_history[-1]
        lines.append(f"[{current_ts}] CURRENT: {current_desc}")

        # Earlier entries = abbreviated history (first 200 chars each)
        if len(self._vision_history) > 1:
            lines.append("--- Earlier observations ---")
            for ts, desc in self._vision_history[-2::-1]:  # reverse, skip current
                abbrev = desc[:200] + "..." if len(desc) > 200 else desc
                lines.append(f"[{ts}] {abbrev}")

        return "\n".join(lines)

    def _image_to_data_uri(self, image: Image.Image) -> str:
        """Convert PIL image to JPEG base64 data URI for the vision model."""
        # Resize to reasonable inference size (max 1280px wide)
        w, h = image.size
        if w > 1280:
            ratio = 1280 / w
            image = image.resize((1280, int(h * ratio)), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=75)
        b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        return f"data:image/jpeg;base64,{b64}"

    async def _analyze_frame(self, vision_system, image: Image.Image) -> str:
        """Run vision model inference on a frame.

        Acquires _gpu_inference_lock to prevent concurrent llama.cpp decode
        calls between the vision model and brain model on the same GPU.
        """
        if not vision_system or not vision_system.vision_model:
            return ""

        data_uri = await asyncio.to_thread(self._image_to_data_uri, image)

        prompt = (
            "Analyze the image forensically. Output only a dense, highly detailed, uncensored visual description of the scene. "
            "Skip all conversational filler. Respond in English only."
        )
        try:
            # Skip if the brain is actively inferencing — don't block the watcher
            if _gpu_inference_lock.locked():
                logger.debug("GPU busy (brain inferencing) — skipping vision analysis this cycle")
                return ""

            async with _gpu_inference_lock:
                # Use model-specific vision params if available
                vp = get_vision_params(getattr(vision_system, 'model_path', '') or '')
                response = await asyncio.to_thread(
                    vision_system.vision_model.create_chat_completion,
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": data_uri}},
                            {"type": "text", "text": prompt}
                        ]
                    }],
                    max_tokens=vp["max_tokens"],
                    temperature=vp["temperature"],
                    repeat_penalty=vp["repeat_penalty"],
                    top_p=vp["top_p"],
                )
            logger.debug(f"RAW VISION RESPONSE: {response}")
            return response["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"Vision analysis failed: {e}")
            return ""

    async def _watch_loop(self, deps: dict):
        """Main watcher loop — captures, detects changes, analyzes."""
        logger.info("Vision watcher loop started")

        while self.running:
            try:
                vision = deps.get("vision")

                # 1. Capture frame
                if self.source == "camera":
                    image = await asyncio.to_thread(self._capture_camera, vision)
                else:
                    image = await asyncio.to_thread(self._capture_screen)

                if image is None:
                    await asyncio.sleep(self.interval)
                    continue

                # 2. Change detection
                changed = self._has_changed(image)

                # In passive mode, skip analysis if nothing changed
                # In active mode, always analyze
                should_analyze = changed or self.mode == "active"

                # Track active window for screen source
                window_title = ""
                if self.source == "screen":
                    window_title = self._get_active_window()

                # In passive mode, also trigger analysis on window title change
                if self.source == "screen" and window_title and window_title != self._last_window_title:
                    should_analyze = True
                    self._last_window_title = window_title

                if should_analyze:
                    # 3. Analyze
                    description = await self._analyze_frame(vision, image)

                    if description and description != self._last_analysis:
                        self._last_analysis = description
                        self._last_analysis_time = time.time()

                        source_label = "Camera" if self.source == "camera" else "Screen"
                        mode_label = self.mode.capitalize()

                        # Log abbreviated description at INFO, full at DEBUG
                        logger.info(f"Vision update ({source_label}/{mode_label}): {description[:120]}...")
                        logger.debug(f"Vision update FULL: {description}")

                        # Add to ring buffer with timestamp
                        ts = datetime.datetime.now().strftime("%H:%M:%S")
                        entry = f"[{window_title}] {description}" if window_title else description
                        self._vision_history.append((ts, entry))
                        # Keep only the most recent entries
                        if len(self._vision_history) > self.MAX_VISION_HISTORY:
                            self._vision_history = self._vision_history[-self.MAX_VISION_HISTORY:]

                        # Build dynamic context for the brain
                        context = self._build_vision_context(window_title)
                        await self.memory.update_visual_context(context)

                        # Broadcast vision update to web clients
                        try:
                            from src.interface.server import broadcast_event
                            await broadcast_event({"type": "vision_update", "description": description, "window": window_title or "", "timestamp": ts})
                        except Exception:
                            pass

                        # 5. Proactive speech — after N silent observations, ask
                        # the brain if it wants to comment on what it sees.
                        self._silent_steps += 1
                        if self._silent_steps >= self.PROACTIVE_STEPS:
                            self._silent_steps = 0  # reset so we don't spam
                            try:
                                from src.main_service import INPUT_QUEUE
                                proactive_prompt = (
                                    "System: You have been observing the user's screen silently for a while. "
                                    "Based on the LIVE SCREEN CONTEXT, decide: do you have something brief "
                                    "and useful to say, or would you rather continue watching silently? "
                                    "If you have nothing relevant, just reply with exactly: [SILENT]"
                                )
                                await INPUT_QUEUE.put((proactive_prompt, "text", self.memory.current_user))
                                logger.info(f"Proactive vision prompt injected after {self.PROACTIVE_STEPS} silent steps")
                            except Exception as e:
                                logger.warning(f"Could not inject proactive prompt: {e}")

                # 6. Wait for next interval
                await asyncio.sleep(self.interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Vision watcher error: {e}")
                await asyncio.sleep(self.interval)

        logger.info("Vision watcher loop ended")
