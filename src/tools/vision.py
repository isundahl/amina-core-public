import cv2
import threading
import time
import base64
import io
import logging
import asyncio
import json
from PIL import Image
import aiohttp

logger = logging.getLogger("Amina.Vision")

class VisionSystem:
    def __init__(self, camera_index=0):
        self.camera_index = camera_index
        self.running = False
        self.latest_frame = None
        self.lock = threading.Lock()
        
        # 1. HOG CAMERA (Secure Lock)
        self.cap = cv2.VideoCapture(self.camera_index)
        if self.cap.isOpened():
            self.running = True
            threading.Thread(target=self._update_loop, daemon=True).start()
            logger.info("👁️ Vision System Online (Qwen3-Thinking).")
        else:
            logger.error("❌ Camera failed to open.")

    def _update_loop(self):
        """Keeps buffer fresh."""
        while self.running and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                with self.lock:
                    self.latest_frame = frame
            time.sleep(0.03)

    def get_snapshot(self):
        with self.lock:
            if self.latest_frame is None: return None
            return cv2.cvtColor(self.latest_frame, cv2.COLOR_BGR2RGB)

    async def analyze(self, prompt="Describe this image in detail."):
        """Raw VLM call to Qwen3-VL."""
        frame_bgr = None
        with self.lock:
            if self.latest_frame is not None:
                frame_bgr = self.latest_frame.copy()
        
        if frame_bgr is None: return "Error: Camera is blind (No Frame)."

        # Encode
        img_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(img_rgb)
        buffered = io.BytesIO()
        pil_img.save(buffered, format="JPEG")
        img_b64 = base64.b64encode(buffered.getvalue()).decode('utf-8')

        payload = {
            "model": "qwen3-vl",
            "prompt": prompt,
            "images": [img_b64],
            "stream": False,
            "options": {"temperature": 0.6, "num_ctx": 8192, "num_predict": 1024}
        }

        try:
            logger.info(f"👁️ Sending to Qwen3... Prompt: {prompt}")
            async with aiohttp.ClientSession() as session:
                async with session.post("http://localhost:11434/api/generate", json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data['response']
                    return f"Error: Qwen3 returned {resp.status}"
        except Exception as e:
            return f"Error: {e}"

    async def process_request(self, brain, user_query):
        """
        Full Pipeline: 
        1. Technical Analysis (Qwen3-VL)
        2. Persona Synthesis (Amina)
        """
        # Step 1: Get Raw Forensic Data
        technical_prompt = (
            "Perform a forensic visual analysis. "
            "Describe the environment, objects, and text in detail."
        )
        raw_visuals = await self.analyze(prompt=technical_prompt)
        
        # Step 2: Synthesize Natural Response
        synthesis_prompt = f"""
        [SYSTEM EVENT]
        You have just looked at the camera.
        Raw Visual Data: "{raw_visuals}"
        
        INSTRUCTIONS:
        1. Answer the user's request: "{user_query}" based on the visual data.
        2. Be natural and conversational.
        3. If the user asks 'What do you see?', summarize the visual data naturally.
        4. DO NOT output JSON. Output plain text only.
        """
        
        # We start a fresh, focused chat for this specific cognitive task
        messages = [{"role": "system", "content": synthesis_prompt}]
        final_answer = await brain.chat_text(messages)

        # Sanitize (just in case)
        if "{" in final_answer: 
             final_answer = final_answer.replace("```json", "").replace("```", "").strip()
             
        return final_answer

    def shutdown(self):
        self.running = False
        if self.cap.isOpened(): self.cap.release()