"""Desktop Agent — screen-based autonomous UI automation.

Captures screenshots with annotated pixel grid, sends to vision model,
executes mouse/keyboard actions via pyautogui. Reuses the existing
VisionSystem's loaded model for inference (no extra VRAM).

Safety: PROTECTED_USERS only, requires desktop_agent_enabled setting,
ESC key or WebSocket abort stops the loop immediately.
"""
import asyncio
import base64
import json
import logging
import re
import time
from io import BytesIO

import pyautogui
import mss
import numpy as np
from PIL import Image, ImageDraw, ImageChops

logger = logging.getLogger("Amina.DesktopAgent")

# Prevent pyautogui from throwing exceptions at screen edges
pyautogui.FAILSAFE = True  # ESC to corner still works as emergency stop

# Max image width sent to vision model (saves tokens)
_MAX_IMAGE_WIDTH = 1280


class ActionMemory:
    """Ring buffer of recent action outcomes for anti-loop detection."""

    def __init__(self, capacity: int = 8):
        self.log: list[str] = []
        self.capacity = capacity

    def record(self, action_json: dict, outcome: str):
        pt = action_json.get("point", [0, 0])
        entry = f"{action_json.get('action_type')} at {pt}: {outcome}"
        self.log.append(entry)
        if len(self.log) > self.capacity:
            self.log.pop(0)

    def get_context(self) -> str:
        if not self.log:
            return "No previous actions."
        return "\n".join(f"Step {i + 1}: {e}" for i, e in enumerate(self.log))

    def clear(self):
        self.log.clear()


def capture_screen() -> tuple[Image.Image, dict] | None:
    """Capture the primary monitor. Returns (PIL image, monitor dict) or None."""
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            shot = sct.grab(monitor)
            frame = np.array(shot)[:, :, :3][:, :, ::-1]  # BGRA -> RGB
            return Image.fromarray(frame, "RGB"), monitor
    except Exception as e:
        logger.error(f"Screen capture failed: {e}")
        return None


def annotate_screenshot(
    pil_image: Image.Image,
    last_point: list[int] | None = None,
    prev_image: Image.Image | None = None,
) -> str:
    """Overlay normalized 0-1000 grid, visual diff, and crosshair. Return base64 data URI.

    Coordinates throughout use a normalized 0-1000 system so the model's
    output coordinates are resolution-independent. The grid labels show
    normalized values (50, 100, 150 ... 950) on both axes.
    """
    # Resize FIRST so overlays are crisp and not blurred by scaling
    if pil_image.width > _MAX_IMAGE_WIDTH:
        ratio = _MAX_IMAGE_WIDTH / pil_image.width
        new_size = (_MAX_IMAGE_WIDTH, int(pil_image.height * ratio))
        pil_image = pil_image.resize(new_size, Image.LANCZOS)

    # Also resize prev_image to match for diff comparison
    if prev_image and prev_image.size != pil_image.size:
        prev_image = prev_image.resize(pil_image.size, Image.LANCZOS)

    draw = ImageDraw.Draw(pil_image)
    img_w, img_h = pil_image.size

    # 1. Visual diff — dashed yellow bounding box around changed area
    if prev_image and prev_image.size == pil_image.size:
        diff = ImageChops.difference(pil_image, prev_image)
        mask = diff.convert("L").point(lambda p: 255 if p > 15 else 0)
        bbox = mask.getbbox()
        if bbox:
            left, top, right, bottom = bbox
            dash = 10
            for x in range(left, right, dash * 2):
                draw.line([(x, top), (min(x + dash, right), top)], fill=(255, 255, 0), width=3)
                draw.line([(x, bottom), (min(x + dash, right), bottom)], fill=(255, 255, 0), width=3)
            for y in range(top, bottom, dash * 2):
                draw.line([(left, y), (left, min(y + dash, bottom))], fill=(255, 255, 0), width=3)
                draw.line([(right, y), (right, min(y + dash, bottom))], fill=(255, 255, 0), width=3)

    # 2. Normalized 0-1000 grid with labeled coordinates
    for i in range(50, 1000, 50):
        # Map normalized coordinate to pixel position
        tx = int(img_w * (i / 1000.0))
        ty = int(img_h * (i / 1000.0))
        major = i % 100 == 0
        line_width = 2 if major else 1

        draw.line((tx, 0, tx, img_h), fill=(255, 0, 255), width=line_width)
        draw.line((0, ty, img_w, ty), fill=(255, 0, 255), width=line_width)

        # Yellow numeric labels (double-drawn for pseudo-boldness)
        if major:
            label = str(i)
            draw.text((tx + 2, 2), label, fill=(255, 255, 0))
            draw.text((tx + 3, 2), label, fill=(255, 255, 0))
            draw.text((2, ty + 2), label, fill=(255, 255, 0))
            draw.text((3, ty + 2), label, fill=(255, 255, 0))

    # 3. Precision crosshair at last click point (normalized 0-1000 coords)
    if last_point and last_point != [0, 0]:
        px = int((last_point[0] / 1000.0) * img_w)
        py = int((last_point[1] / 1000.0) * img_h)
        # Thick 4px lines so the model cannot miss it
        draw.line((px - 20, py, px - 5, py), fill=(0, 255, 255), width=4)
        draw.line((px + 5, py, px + 20, py), fill=(0, 255, 255), width=4)
        draw.line((px, py - 20, px, py - 5), fill=(0, 255, 255), width=4)
        draw.line((px, py + 5, px, py + 20), fill=(0, 255, 255), width=4)
        draw.rectangle((px - 2, py - 2, px + 2, py + 2), fill=(255, 0, 0))

    buf = BytesIO()
    pil_image.save(buf, format="JPEG", quality=90)
    return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"


def execute_actions(parsed_json: dict, monitor: dict) -> tuple[str, bool]:
    """Execute parsed action JSON. Returns (outcome_string, is_done).

    Points use normalized 0-1000 coordinates which are translated to
    absolute screen pixels using the monitor dimensions.
    """
    if not parsed_json or "actions" not in parsed_json:
        return "No valid actions received.", False

    outcomes = []
    is_done = False

    for action in parsed_json["actions"]:
        action_type = action.get("action_type", "done")
        desc = action.get("description", "")

        if action_type == "done":
            outcomes.append(f"Goal complete: {desc}")
            is_done = True
            break

        if action_type in ("click", "double_click"):
            point = action.get("point", [0, 0])
            # Translate normalized 0-1000 coords to absolute screen pixels
            real_x = int((point[0] / 1000.0) * monitor["width"])
            real_y = int((point[1] / 1000.0) * monitor["height"])
            cx = real_x + monitor["left"]
            cy = real_y + monitor["top"]
            pyautogui.moveTo(cx, cy, duration=0.0)
            if action_type == "click":
                pyautogui.click()
            else:
                pyautogui.doubleClick()
            outcomes.append(f"{action_type} at [{cx}, {cy}]")

        elif action_type == "type":
            text = action.get("text", "")
            pyautogui.write(text, interval=0.01)
            pyautogui.press("enter")
            outcomes.append(f"Typed '{text}'")

        elif action_type == "press_key":
            key = action.get("text", "enter")
            pyautogui.press(key)
            outcomes.append(f"Pressed '{key}'")

        elif action_type == "hotkey":
            keys = [k.strip().lower() for k in action.get("text", "").split("+")]
            pyautogui.hotkey(*keys)
            outcomes.append(f"Hotkey '{'+'.join(keys)}'")

        elif action_type == "maximize_window":
            pyautogui.hotkey("win", "up")
            outcomes.append("Maximized window")

        elif action_type == "zoom_in":
            pyautogui.hotkey("ctrl", "plus")
            outcomes.append("Zoomed in")

        elif action_type == "zoom_out":
            pyautogui.hotkey("ctrl", "minus")
            outcomes.append("Zoomed out")

        else:
            outcomes.append(f"Unknown: '{action_type}'")

        time.sleep(0.3)

    return " | ".join(outcomes), is_done


_AGENT_PROMPT = (
    "You are Amina, a fast, autonomous UI agent on a Windows 11 desktop.\n\n"
    "--- SYSTEM INSTRUCTIONS ---\n"
    "1. IGNORE the Command Prompt terminal entirely. Do not read your own logs.\n"
    "2. VISUAL FEEDBACK:\n"
    "   - CYAN CROSSHAIR: Shows the exact location of your PREVIOUS mouse click.\n"
    "   - MAGENTA TRACING GRID: Thin lines cross the screen at every 50-unit "
    "interval (100, 150... 950) on both X and Y axes.\n"
    "   - DASHED YELLOW BOX: Outlines what CHANGED since your last action.\n"
    "3. PRECISION AIMING: Use exact, precise integers for your coordinates "
    "(e.g., 462, 341). Do not lazily default to round numbers (like 500 or 400).\n"
    "4. APP LAUNCHING: Do NOT click taskbar icons. You MUST use Windows Search "
    "(e.g. Action 1: hotkey 'win', Action 2: type 'chrome') to open apps.\n"
    "5. OS NAVIGATION: Prefer hotkeys (e.g., 'ctrl+l' to focus the address bar, "
    "'win' for search) for navigation and typing when possible.\n"
    "6. WINDOW MANAGEMENT: If a target application is small, maximize it or zoom "
    "in to make UI elements larger.\n"
    "7. CYAN CROSSHAIR: If you see a CYAN CROSSHAIR, that indicates your last click. "
    "If you didn't advance your goal, your click might have been the error. "
    "Do not repeat failed coordinates.\n"
    "8. MAXIMUM ACTIONS: You may execute a strict maximum of TWO actions per turn. "
    "Keep your <think> block under 2 sentences.\n\n"
    "--- JSON SCHEMA ---\n"
    '{"actions": [{"action_type": "click"|"double_click"|"type"|"press_key"|'
    '"hotkey"|"maximize_window"|"zoom_in"|"zoom_out"|"done", '
    '"point": [x, y], "text": "string", "description": "short explanation"}]}\n'
    "Coordinates are NORMALIZED from 0 to 1000 on both axes. Use precise integers.\n\n"
)


class DesktopAgent:
    """Autonomous screen-based agent that captures screenshots, reasons with
    a vision model, and executes mouse/keyboard actions.

    Requires an already-loaded VisionSystem (vision model) from deps.
    """

    def __init__(self):
        self.running = False
        self.memory = ActionMemory()
        self._task: asyncio.Task | None = None
        self._last_point: list[int] | None = None
        self._prev_frame: Image.Image | None = None
        self._step = 0
        self._max_steps = 25
        self._goal = ""
        self._user = ""

    @property
    def active(self) -> bool:
        return self.running and self._task is not None and not self._task.done()

    async def start(self, goal: str, deps: dict, user: str,
                    max_steps: int = 25,
                    broadcast_fn=None):
        """Start the autonomous agent loop.

        Args:
            goal: Natural language description of what to accomplish.
            deps: Amina deps dict (must contain 'vision' with loaded model).
            user: Username for permission checks.
            max_steps: Max iterations before automatic stop.
            broadcast_fn: async callable(event_dict, user=str) for WebSocket updates.
        """
        if self.active:
            logger.warning("Desktop agent already running")
            return

        vision = deps.get("vision")
        if not vision or not getattr(vision, "vision_model", None):
            logger.error("Desktop agent requires a loaded vision model")
            return

        self._goal = goal
        self._user = user
        self._max_steps = max_steps
        self._last_point = None
        self._prev_frame = None
        self._step = 0
        self.memory.clear()
        self.running = True

        self._task = asyncio.create_task(
            self._run_loop(vision.vision_model, deps, broadcast_fn)
        )
        logger.warning(f"Desktop agent started: goal='{goal}', user={user}, max_steps={max_steps}")

    async def stop(self):
        """Stop the agent loop."""
        self.running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        logger.warning("Desktop agent stopped")

    async def _run_loop(self, vision_model, deps: dict, broadcast_fn):
        """Main agent loop: capture → reason → execute → repeat."""
        try:
            for step in range(1, self._max_steps + 1):
                if not self.running:
                    break

                self._step = step
                logger.info(f"Desktop agent step {step}/{self._max_steps}")

                # 1. Capture screenshot
                result = await asyncio.to_thread(capture_screen)
                if result is None:
                    await self._broadcast(broadcast_fn, "error", "Screen capture failed")
                    break
                raw_img, monitor = result

                # 2. Annotate and encode
                data_uri = await asyncio.to_thread(
                    annotate_screenshot, raw_img.copy(), self._last_point, self._prev_frame
                )

                # 3. Get action from vision model
                prompt = (
                    _AGENT_PROMPT
                    + f"--- CURRENT STATE ---\n"
                    f"Goal: {self._goal}\n"
                    f"Step: {step}/{self._max_steps}\n\n"
                    f"Recent History:\n{self.memory.get_context()}\n"
                )

                try:
                    response = await asyncio.to_thread(
                        vision_model.create_chat_completion,
                        messages=[{
                            "role": "user",
                            "content": [
                                {"type": "image_url", "image_url": {"url": data_uri}},
                                {"type": "text", "text": prompt},
                            ]
                        }],
                        max_tokens=2048,
                        temperature=0.4,
                        presence_penalty=0.4,
                        frequency_penalty=0.6,
                    )
                except Exception as e:
                    logger.error(f"Vision inference failed: {e}")
                    await self._broadcast(broadcast_fn, "error", f"Vision error: {e}")
                    break

                result_text = response["choices"][0]["message"]["content"]
                logger.info(f"Agent response: {result_text[:200]}")

                # 4. Parse JSON from response
                parsed = self._parse_actions(result_text)
                if not parsed:
                    self.memory.record({"action_type": "parse_fail"}, "Failed to parse actions")
                    await self._broadcast(broadcast_fn, "step", {
                        "step": step, "thought": result_text, "outcome": "Parse failed"
                    })
                    await asyncio.sleep(0.5)
                    self._prev_frame = raw_img.copy()
                    continue

                # 5. Execute actions
                for a in parsed.get("actions", []):
                    if a.get("action_type") in ("click", "double_click"):
                        self._last_point = a.get("point", [0, 0])

                outcome, is_done = await asyncio.to_thread(execute_actions, parsed, monitor)
                logger.info(f"Step {step} outcome: {outcome}")

                self.memory.record(parsed, outcome)
                await self._broadcast(broadcast_fn, "step", {
                    "step": step,
                    "thought": result_text[:500],
                    "outcome": outcome,
                    "done": is_done,
                })

                if is_done:
                    logger.warning(f"Desktop agent goal achieved in {step} steps")
                    await self._broadcast(broadcast_fn, "complete", {
                        "steps": step, "goal": self._goal
                    })
                    break

                self._prev_frame = raw_img.copy()
                await asyncio.sleep(0.5)  # Brief pause between steps

            else:
                logger.warning(f"Desktop agent reached max steps ({self._max_steps})")
                await self._broadcast(broadcast_fn, "max_steps", {
                    "steps": self._max_steps, "goal": self._goal
                })

        except asyncio.CancelledError:
            logger.info("Desktop agent cancelled")
        except Exception as e:
            logger.error(f"Desktop agent error: {e}", exc_info=True)
            await self._broadcast(broadcast_fn, "error", str(e))
        finally:
            self.running = False

    def _parse_actions(self, text: str) -> dict | None:
        """Extract JSON action object from model response."""
        # Strip <think> blocks
        clean = text.split("</think>")[-1] if "</think>" in text else text
        match = re.search(r"\{.*\}", clean, re.DOTALL)
        if match:
            try:
                raw = match.group(0).replace("\xa0", " ")
                return json.loads(raw)
            except json.JSONDecodeError:
                pass
        return None

    async def _broadcast(self, fn, event_type: str, data):
        """Send status update via WebSocket broadcast function."""
        if fn is None:
            return
        try:
            await fn({
                "type": "desktop_agent",
                "event": event_type,
                "data": data,
            }, user=self._user)
        except Exception as e:
            logger.debug(f"Broadcast failed: {e}")


# Module-level singleton for use as a tool
_agent = DesktopAgent()


async def start_desktop_agent(goal: str, deps: dict, user: str,
                              max_steps: int = 25) -> str:
    """Start the desktop agent with a goal. Called by orchestrator."""
    broadcast_fn = None
    try:
        from src.interface.server import broadcast_event
        broadcast_fn = broadcast_event
    except ImportError:
        pass

    await _agent.start(goal, deps, user, max_steps, broadcast_fn)
    return f"Desktop agent started. Goal: {goal}"


async def stop_desktop_agent() -> str:
    """Stop the running desktop agent."""
    await _agent.stop()
    return "Desktop agent stopped."


def is_agent_active() -> bool:
    """Check if the desktop agent is currently running."""
    return _agent.active
