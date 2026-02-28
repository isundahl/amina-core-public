import cv2
import threading
import time
import base64
import io
import logging
import asyncio
import os
import subprocess
from PIL import Image

# ✅ Import Llama-CPP-Python components
from llama_cpp import Llama

logger = logging.getLogger("Amina.Vision")

VISION_MODEL_PATH = r"C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf"
VISION_MMPROJ_PATH = r"C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-Unredacted-MAX.mmproj-f16.gguf"


def _find_mmproj(model_path: str) -> str | None:
    """Search for mmproj file alongside the model GGUF."""
    model_dir = os.path.dirname(model_path)
    model_stem = os.path.splitext(os.path.basename(model_path))[0]
    # Check common mmproj naming patterns
    candidates = [
        VISION_MMPROJ_PATH,
        os.path.join(model_dir, f"{model_stem}-mmproj.gguf"),
        os.path.join(model_dir, f"{model_stem}.mmproj-f16.gguf"),
        os.path.join(model_dir, f"{model_stem}.mmproj-Q8_0.gguf"),
        os.path.join(model_dir, f"mmproj-{model_stem}.gguf"),
    ]
    # Also search for any file with 'mmproj' in the name
    try:
        for f in os.listdir(model_dir):
            if "mmproj" in f.lower() and f.endswith(".gguf"):
                candidates.append(os.path.join(model_dir, f))
    except OSError:
        pass
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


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

        # Find the mmproj (multimodal projector) file — required for vision models
        mmproj_path = _find_mmproj(VISION_MODEL_PATH)
        if not mmproj_path:
            logger.critical(
                "❌ VISION MODEL MMPROJ NOT FOUND. Qwen VL models require a separate "
                "mmproj GGUF file for vision. Download the mmproj file and place it in "
                f"the models/ directory. Expected: {VISION_MMPROJ_PATH}"
            )
            self.vision_model = None
            return

        try:
            # Try Qwen3VL handler first (requires JamePeng's fork of llama-cpp-python >= 0.3.25)
            # Falls back to Qwen25VL handler (works with stock llama-cpp-python 0.3.16)
            try:
                from llama_cpp.llama_chat_format import Qwen3VLChatHandler
                logger.info(f"👁️ Using Qwen3-VL Handler with mmproj: {mmproj_path}")
                chat_handler = Qwen3VLChatHandler(clip_model_path=mmproj_path, verbose=False)
            except ImportError:
                from llama_cpp.llama_chat_format import Qwen25VLChatHandler
                logger.warning(
                    "⚠️ Qwen3VLChatHandler not available — using Qwen25VL fallback. "
                    "If the model fails to load, upgrade llama-cpp-python to JamePeng's fork "
                    "(https://github.com/JamePeng/llama-cpp-python/releases) for Qwen3-VL support."
                )
                chat_handler = Qwen25VLChatHandler(clip_model_path=mmproj_path, verbose=False)

            # Check available VRAM — 4B vision model needs ~5GB, fall back to CPU if insufficient
            gpu_layers = -1  # default: all layers on GPU
            free_gb = None
            # Method 1: nvidia-smi (most reliable — driver-level, not PyTorch-level)
            try:
                result = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    free_mb = float(result.stdout.strip().split("\n")[0])
                    free_gb = free_mb / 1024
            except Exception:
                pass
            # Method 2: PyTorch CUDA (fallback)
            if free_gb is None:
                try:
                    import torch
                    if torch.cuda.is_available():
                        free_vram, _ = torch.cuda.mem_get_info(0)
                        free_gb = free_vram / (1024**3)
                except Exception:
                    pass
            if free_gb is not None:
                logger.info(f"VRAM check: {free_gb:.1f}GB free")
                if free_gb < 5:
                    gpu_layers = 0
                    logger.warning(
                        f"Only {free_gb:.1f}GB VRAM free (need ~5GB for 4B model). "
                        "Loading vision model on CPU (slower but functional)."
                    )
            else:
                logger.info("VRAM check unavailable — attempting GPU load")

            self.vision_model = Llama(
                model_path=VISION_MODEL_PATH,
                chat_handler=chat_handler,
                n_ctx=8192,
                n_gpu_layers=gpu_layers,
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