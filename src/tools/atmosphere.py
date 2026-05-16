import os
import json
import re
import requests
import colorsys
import threading
import logging
import subprocess 
import time 
from pathlib import Path
from dotenv import load_dotenv
from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

# --- SETUP ---
logger = logging.getLogger("Amina.Atmosphere")
current_dir = Path(__file__).resolve().parent
project_root = current_dir.parent.parent
load_dotenv(project_root / ".env")

HUE_BRIDGE_IP = os.getenv("HUE_BRIDGE_IP", "192.168.0.1")
HUE_USER_ID = os.getenv("HUE_USERNAME")
HUE_BASE_URL = f"http://{HUE_BRIDGE_IP}/api/{HUE_USER_ID}"

ATMOSPHERE_OWNERSHIP_TIMEOUT = 60.0  # seconds before another user can override

# --- HARDWARE DEFINITIONS ---
LIGHT_INVENTORY = {
    "hallway": ["2", "3"],
    "living_room": ["4", "5", "6"],
    "kitchen": ["7", "8", "9", "10"], 
}
ALL_LIGHT_IDS = [id for ids in LIGHT_INVENTORY.values() for id in ids]
DIMMABLE_IDS = set(LIGHT_INVENTORY["kitchen"])

# --- PC EMOTION MAP (Fast Pass) ---
PC_EMOTION_MAP = {
    "neutral":      (255, 255, 255), # Pure White (Standard operating state)
    "happy":        (255, 220, 0),   # Gold / Bright Yellow (Joy)
    "sad":          (0, 0, 255),     # Pure Blue (Melancholy)
    "angry":        (255, 0, 0),     # Pure Red (Warning/Danger)
    "annoyed":      (255, 80, 0),    # Deep Orange (Irritation)
    "curious":      (0, 255, 255),   # Cyan / Aqua (Processing/Interest)
    "smug":         (128, 0, 128),   # Purple (Superiority/Teasing)
    "thinking":     (0, 100, 255),   # Dodger Blue (Active Calculation)
    "affectionate": (255, 20, 147),  # Deep Pink (Love/Warmth)
    "excited":      (0, 255, 0)      # Lime Green (High Energy)
}

# --- UPDATED PROMPT ---
LIGHTING_SYSTEM_PROMPT = """
You are the Master Lighting Conductor. You control the user's environment down to the individual bulb. 
You can set each bulb to one color, or use gradients and contrast to create scenes based on the users prompt.

### YOUR ORCHESTRA
- **Living Room (RGB):** Individual Lights "4", "5", "6". (Use for gradients).
- **Hallway (RGB):** Individual Lights "2", "3".
- **Kitchen (White Only):** SINGLE ZONE "kitchen". (Controls lights 7-10 together).

### MODES
- "static": Constant color.
- "breath": Slow fade in/out.
- "pulse": Fast blinking.
- "off": Turns the light off.

### INSTRUCTIONS
- To control the kitchen, output the key "kitchen" with a brightness value (0-254).
- To control the living room or hallway, add objects to the "lights" array.
- "mode" applies to the whole scene.

### OUTPUT FORMAT
{
  "lights": [ 
    {"id": "2", "rgb": [255, 0, 100]}, 
    {"id": "3", "rgb": [255, 0, 100]}, 
    {"id": "4", "rgb": [255, 0, 100]}, 
    {"id": "5", "rgb": [200, 0, 50]},
    {"id": "6", "rgb": [200, 0, 50]}
  ],
  "kitchen": 200,
  "mode": "static"
}
"""

OPENRGB_PATH = os.environ.get("OPENRGB_PATH", r"C:\Program Files\OpenRGB\OpenRGB.exe")

class AtmosphereManager:
    def __init__(self):
        self._current_thread = None
        self._stop_event = threading.Event()
        self._light_states = {}
        self._last_pc_mood = ""
        self._client = None
        self.owner: str | None = None
        self.owner_last_active: float = 0.0

    def _ensure_openrgb_running(self):
        """Checks for OpenRGB process and launches if missing."""
        try:
            # Check for active process
            output = subprocess.check_output('tasklist', shell=True).decode()
            if "OpenRGB.exe" in output:
                return True
            
            if os.path.exists(OPENRGB_PATH):
                logger.info("OpenRGB not found. Launching server...")
                subprocess.Popen([OPENRGB_PATH, "--server"],
                                 creationflags=subprocess.DETACHED_PROCESS)
                time.sleep(5) # Increased wait for the 5090's drivers to initialize
                return True
            else:
                logger.error(f"Executable missing: {OPENRGB_PATH}")
                return False
        except Exception as e:
            logger.error(f"Process management error: {e}")
            return False

    def _send_pc(self, rgb):
        """Applies color to PC hardware via OpenRGB."""
        if not self._ensure_openrgb_running():
            return

        try:
            # Initialize or recover the client
            if not self._client:
                self._client = OpenRGBClient() # Removed 'timeout=3'
            
            color = RGBColor(rgb[0], rgb[1], rgb[2])
            
            # Refresh devices if none are found (common after fresh launch)
            if not self._client.devices:
                self._client.load_profile("default") 

            for device in self._client.devices:
                try:
                    device.set_color(color)
                except Exception as dev_err: 
                    logger.error(f"Device {device.name} failure: {dev_err}")
                    
        except Exception as e:
            logger.warning(f"OpenRGB SDK Timeout/Failure: {e}")
            self._client = None # Reset client for next attempt

    # --- HELPERS ---
    def _repair_and_load_json(self, raw_text):
        """Robustly extracts and repairs JSON."""
        try:
            return json.loads(raw_text)
        except Exception: pass

        try:
            # Regex to find the main object
            match = re.search(r'\{.*\}', raw_text, re.DOTALL)
            if match:
                json_str = match.group(0)
                # Repair trailing commas (common LLM error)
                json_str = re.sub(r',\s*}', '}', json_str)
                json_str = re.sub(r',\s*]', ']', json_str)
                return json.loads(json_str)
        except Exception: pass
        return None

    def _send_hue_command(self, light_id, rgb, bri, transition_time, on=True):
        if not on:
            requests.put(f"{HUE_BASE_URL}/lights/{light_id}/state", json={"on": False}, timeout=0.1)
            return

        payload = {}
        if light_id in DIMMABLE_IDS:
            payload = {"on": True, "bri": int(bri), "transitiontime": int(transition_time)}
        else:
            r, g, b = rgb
            h, s, v = colorsys.rgb_to_hsv(r/255.0, g/255.0, b/255.0)
            payload = {
                "on": True, 
                "hue": int(h*65535), "sat": int(s*254), "bri": int(bri), 
                "transitiontime": int(transition_time)
            }
        
        try:
            requests.put(f"{HUE_BASE_URL}/lights/{light_id}/state", json=payload, timeout=0.1)
        except Exception:
            pass  # Hue commands are fire-and-forget with short timeout

    # --- ANIMATION LOOP ---
    def _run_dynamic_scene(self):
        cycle_state = 0 
        while not self._stop_event.is_set():
            active_lights = {lid: data for lid, data in self._light_states.items() 
                             if data['mode'] in ['breath', 'pulse']}
            
            if active_lights:
                is_pulse = any(d['mode'] == 'pulse' for d in active_lights.values())
                wait_time = 0.5 if is_pulse else 4.0
                trans_time = 2 if is_pulse else 35
                
                # Global brightness cycle
                target_bri = 250 if cycle_state == 0 else 50
                
                for lid, data in active_lights.items():
                    # Use stored color, but animate brightness
                    self._send_hue_command(lid, data['rgb'], target_bri, trans_time, on=True)

            else:
                wait_time = 1.0

            if self._stop_event.wait(wait_time): break
            cycle_state = 1 - cycle_state

    # --- PUBLIC API ---

    def stop_animation(self):
        if self._current_thread and self._current_thread.is_alive():
            self._stop_event.set()
            self._current_thread.join(timeout=1.0)
        self._stop_event.clear()

    def update_pc_emotion(self, mood_str):
        """PC Fast Pass (Independent of Room)."""
        mood_str = mood_str.lower()
        if mood_str == self._last_pc_mood: return
        self._last_pc_mood = mood_str
        rgb = PC_EMOTION_MAP.get(mood_str, PC_EMOTION_MAP["neutral"])
        self._send_pc(rgb)

    async def generate_room_scene(self, user_prompt, brain_client, user: str | None = None):
        if user and self.owner and self.owner != user:
            if time.monotonic() - self.owner_last_active < ATMOSPHERE_OWNERSHIP_TIMEOUT:
                logger.info(f"Atmosphere owned by {self.owner} (active) — skipping request from {user}")
                return False
        messages = [
            {"role": "system", "content": LIGHTING_SYSTEM_PROMPT},
            {"role": "user", "content": f"Request: {user_prompt}"}
        ]
        try:
            raw_response = await brain_client.chat_text(messages)
            data = self._repair_and_load_json(raw_response)
            if data:
                if user:
                    self.owner = user
                    self.owner_last_active = time.monotonic()
                self.apply_scene_data(data)
                return True
            else:
                logger.error(f"Atmosphere JSON Failed: {raw_response[:100]}...")
                return False
        except Exception as e:
            logger.error(f"Atmosphere Error: {e}")
            return False

    def apply_scene_data(self, data):
        """Parses the new JSON schema and applies it."""
        self.stop_animation()
        self._light_states = {} 
        has_animation = False

        # 1. EXTRACT GLOBAL SETTINGS
        global_mode = data.get("mode", "static")
        kitchen_bri = data.get("kitchen") # Integer or None
        lights_list = data.get("lights", [])

        # 2. HANDLE KITCHEN (Unified Zone)
        if kitchen_bri is not None:
            kitchen_bri = int(kitchen_bri)
            for lid in LIGHT_INVENTORY["kitchen"]:
                # Kitchen uses Warm White (no RGB needed) and global mode
                self._light_states[lid] = {"rgb": [255,200,150], "mode": global_mode}
                
                # Apply immediately
                self._send_hue_command(lid, [0,0,0], kitchen_bri, 20, on=True)

        # 3. HANDLE INDIVIDUAL RGB LIGHTS
        for item in lights_list:
            lid = str(item.get('id'))
            if lid not in ALL_LIGHT_IDS: continue
            
            rgb = item.get('rgb', [255,255,255])
            
            # Save state
            self._light_states[lid] = {"rgb": rgb, "mode": global_mode}
            
            # Apply immediately (brightness defaults to 200 for RGB lights)
            self._send_hue_command(lid, rgb, 200, 20, on=True)

        # 4. START ANIMATION IF NEEDED
        if global_mode in ['breath', 'pulse']:
            self._current_thread = threading.Thread(target=self._run_dynamic_scene, daemon=True)
            self._current_thread.start()

manager = AtmosphereManager()