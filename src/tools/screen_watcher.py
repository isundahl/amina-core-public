import asyncio
import logging
import threading
import time
import numpy as np
from PIL import Image
import mss
import torch
from transformers import AutoProcessor, AutoModelForCausalLM
from qwen_vl_utils import process_vision_info

try:
    import pygetwindow as gw
except Exception:
    gw = None

logger = logging.getLogger("Amina.Vision")

class ScreenWatcher:
    def __init__(self, memory_manager):
        self.memory = memory_manager
        self.running = False
        self.model = None
        self.processor = None
        self.last_summary = None
        self.last_window_title = ""
        self.last_screenshot_array = None
        self.lock = asyncio.Lock()

    def _load_model(self):
        """Loads Qwen3-VL-4B-Instruct (FP8)."""
        logger.info("👁️ Loading Qwen3-VL-4B (FP8)...")
        try:
            model_path = "Qwen/Qwen3-VL-4B-Instruct-FP8"
            self.model = AutoModelForCausalLM.from_pretrained(
                model_path,
                torch_dtype="auto",      
                device_map="cuda",       
                trust_remote_code=True,
                attn_implementation="flash_attention_2"
            )
            self.processor = AutoProcessor.from_pretrained(model_path, trust_remote_code=True, min_pixels=512*512, max_pixels=1920*1080)
            logger.info("✅ Vision System Online.")
        except Exception as e:
            logger.error(f"❌ Vision Load Failed: {e}")

    def capture_screen(self):
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            sct_img = sct.grab(monitor)
            return Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

    def _has_screen_changed(self, current_img):
        """Checks if screen changed significantly (CPU check). Saves GPU."""
        curr_arr = np.array(current_img)
        # Downscale for speed comparison (checking every 10th pixel)
        small_curr = curr_arr[::10, ::10]
        
        if self.last_screenshot_array is None:
            self.last_screenshot_array = small_curr
            return True
            
        # Calculate difference
        diff = np.mean(np.abs(small_curr - self.last_screenshot_array))
        self.last_screenshot_array = small_curr
        
        # Threshold: If pixels changed by average of 2.5 values (out of 255)
        # This filters out blinking cursors or tiny ads but catches window switches.
        return diff > 2.5

    def get_active_window(self):
        if not gw: return "Unknown"
        try:
            win = gw.getActiveWindow()
            return win.title.replace('\n', ' ').strip() if win else "Desktop"
        except Exception: return "Unknown"

    def analyze_image(self, image):
        if not self.model: return "Vision offline."
        
        prompt = """
        Analyze the user's screen.
        [APP]: Name of active application.
        [ACTION]: What is the user doing? (Coding, Reading, Browsing).
        [DETAILS]: Extract visible code, error messages, or search queries.
        """

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": prompt}
                ]
            }
        ]
        
        text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = self.processor(
            text=[text], images=image_inputs, videos=video_inputs, padding=True, return_tensors="pt"
        ).to("cuda")

        with torch.no_grad():
            generated_ids = self.model.generate(**inputs, max_new_tokens=300)
            
        generated_ids_trimmed = [out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs.input_ids, generated_ids)]
        return self.processor.batch_decode(generated_ids_trimmed, skip_special_tokens=True)[0]

    async def start(self):
        if not self.model: await asyncio.to_thread(self._load_model)
        self.running = True
        logger.info("👁️ Watcher Active (5s Interval).")
        
        while self.running:
            try:
                # 1. Update Window Title (Instant)
                current_title = self.get_active_window()
                
                # 2. Capture Screen
                screenshot = await asyncio.to_thread(self.capture_screen)
                
                # 3. Check for Visual Changes (CPU - Cheap)
                if self._has_screen_changed(screenshot) or current_title != self.last_window_title:
                    
                    # 4. Analyze (GPU - Expensive)
                    # We only run this if the screen actually moved.
                    description = await asyncio.to_thread(self.analyze_image, screenshot)
                    self.last_summary = description
                    self.last_window_title = current_title
                    
                    # Update Shared Memory
                    full_context = f"Active Window: {current_title}\n{description}"
                    logger.info(f"👁️ Context Updated: {current_title}")
                    await self.memory.update_visual_context(full_context)
                
                # 5s Heartbeat
                await asyncio.sleep(5)

            except Exception as e:
                logger.error(f"Watcher Error: {e}")
                await asyncio.sleep(10)

    def stop(self):
        self.running = False
        # Clear context on stop so she doesn't hallucinate old screens
        asyncio.create_task(self.memory.update_visual_context(None))