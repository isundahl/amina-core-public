import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.tools.atmosphere import get_hue_lights, HUE_BASE_URL
import requests
import time

lights = get_hue_lights()
print(f"Found lights: {lights}")

for light_id in lights:
    print(f"Flashing Light ID {light_id} (Red)...")
    # Flash Red
    requests.put(f"{HUE_BASE_URL}/lights/{light_id}/state", json={"on": True, "bri": 254, "hue": 0, "alert": "select"})
    time.sleep(2)