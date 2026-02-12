import cv2
import threading
import time
import base64
import io
import logging
import asyncio
import os
from PIL import Image

# ✅ Import Llama-CPP-Python components
from llama_cpp import Llama
from llama_cpp.llama_chat_format import Llava15ChatHandler

logger = logging.getLogger("Amina.Vision")

VISION_MODEL_PATH = r"C:\Users\Ian\Desktop\amina-core\models\qwen3-uncensored-vision-8b.gguf"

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
            logger.info("👁️ Vision System Camera Online.")
        else:
            logger.error("❌ Camera failed to open.")

        # 2. LOAD THE VISION MODEL (Qwen3-VL)
        logger.info(f"👁️ Loading Vision Brain: {VISION_MODEL_PATH}...")
        try:
            # Try to grab the specific Qwen2 handler if available (newer versions)
            try:
                from llama_cpp.llama_chat_format import Qwen2VLChatHandler
                chat_handler = Qwen2VLChatHandler(clip_model_path=VISION_MODEL_PATH)
                logger.info("✅ Using Native Qwen2-VL Handler.")
            except ImportError:
                # Fallback to Llava1.5 (Often works for generic GGUF vision wrappers)
                chat_handler = Llava15ChatHandler(clip_model_path=VISION_MODEL_PATH)
                logger.info("⚠️ Qwen2 Handler not found. Falling back to Llava1.5 Handler.")

            self.vision_model = Llama(
                model_path=VISION_MODEL_PATH,
                chat_handler=chat_handler,
                n_ctx=8192,         # Vision needs high context
                n_gpu_layers=-1,    # Put it all on the 5090
                verbose=False
            )
            logger.info("✅ Vision Model Loaded Successfully.")
        except Exception as e:
            logger.critical(f"❌ FAILED TO LOAD VISION MODEL: {e}")
            self.vision_model = None

    def _update_loop(self):
        """Keeps buffer fresh."""
        while self.running and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                with self.lock:
                    self.latest_frame = frame
            time.sleep(0.03)

    async def analyze(self, prompt="Describe this image in detail."):
        """Direct GGUF Inference (No API)."""
        if not self.vision_model:
            return "Error: Vision model is not loaded."

        frame_bgr = None
        with self.lock:
            if self.latest_frame is not None:
                frame_bgr = self.latest_frame.copy()
        
        if frame_bgr is None: return "Error: Camera is blind (No Frame)."

        # 1. Encode Image to Base64
        img_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(img_rgb)
        buffered = io.BytesIO()
        pil_img.save(buffered, format="JPEG", quality=90)
        img_b64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
        data_uri = f"data:image/jpeg;base64,{img_b64}"

        # 2. Run Inference via Llama-CPP
        # Qwen/Llava expects the image in the user message
        try:
            logger.info(f"👁️ Analyzing Frame with Qwen3-VL... Prompt: {prompt}")
            
            # Offload blocking inference to thread
            response = await asyncio.to_thread(
                self.vision_model.create_chat_completion,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": data_uri}}
                        ]
                    }
                ],
                max_tokens=512,
                temperature=0.6
            )
            
            result_text = response['choices'][0]['message']['content']
            return result_text

        except Exception as e:
            logger.error(f"Vision Inference Failed: {e}")
            return f"Error analyzing image: {e}"

    async def process_request(self, brain, user_query):
        """
        Full Pipeline: 
        1. Technical Analysis (Qwen3-VL Local)
        2. Persona Synthesis (Amina)
        """
        # Step 1: Get Raw Forensic Data
        technical_prompt = (
            "Describe the scene in detail. "
            "Identify objects, text, and people."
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