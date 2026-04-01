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

# Default vision model — Qwen3 4B VL Unredacted MAX
VISION_MODEL_PATH = r"C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-MAX.i1-Q6_K.gguf"
VISION_MMPROJ_PATH = r"C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-MAX.mmproj-f16.gguf"

# VRAM threshold in GB — model needs ~5.2GB + KV cache (~1.4GB at n_ctx=8192)
VISION_VRAM_THRESHOLD_GB = 6.5


def _find_mmproj(model_path: str) -> str | None:
    """Search for mmproj file alongside the model GGUF."""
    import re as _re
    model_dir = os.path.dirname(model_path)
    model_stem = os.path.splitext(os.path.basename(model_path))[0]

    # Strip quantization suffix to get base model name
    # e.g. "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M" → "Qwen3.5-27B-HauhauCS-Aggressive"
    _quant_suffix = _re.compile(r"[-_](Q\d+_[A-Z0-9_]+|[Ff]\d+|i1-Q\d+_[A-Z0-9]+|GGUF)$", _re.IGNORECASE)
    model_base = _quant_suffix.sub("", model_stem)

    # Build candidates from model stem patterns
    candidates = [
        VISION_MMPROJ_PATH,
        os.path.join(model_dir, f"{model_stem}-mmproj.gguf"),
        os.path.join(model_dir, f"{model_stem}.mmproj-f16.gguf"),
        os.path.join(model_dir, f"{model_stem}.mmproj-Q8_0.gguf"),
        os.path.join(model_dir, f"mmproj-{model_stem}.gguf"),
        os.path.join(model_dir, f"mmproj-{model_base}-f16.gguf"),
        os.path.join(model_dir, f"mmproj-{model_base}-BF16.gguf"),
        os.path.join(model_dir, f"{model_base}.mmproj-f16.gguf"),
        # Gemma-style: _mmproj_f16.gguf suffix
        os.path.join(model_dir, f"{model_stem.rsplit('_', 1)[0]}_mmproj_f16.gguf"),
    ]
    # Also search for any file with 'mmproj' in the name in same directory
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


def _select_chat_handler(model_path: str, mmproj_path: str):
    """Auto-detect the correct chat handler based on model filename."""
    model_name = os.path.basename(model_path).lower()

    if "gemma" in model_name:
        from llama_cpp.llama_chat_format import Gemma3ChatHandler
        logger.info(f"Using Gemma3 Handler with mmproj: {mmproj_path}")
        return Gemma3ChatHandler(clip_model_path=mmproj_path, verbose=False)

    # Qwen3.5 models need the native Qwen35ChatHandler (not Qwen3VL)
    if "qwen3.5" in model_name or "qwen_qwen3.5" in model_name:
        try:
            from llama_cpp.llama_chat_format import Qwen35ChatHandler
            logger.info(f"Using Qwen3.5 Handler with mmproj: {mmproj_path}")
            return Qwen35ChatHandler(
                clip_model_path=mmproj_path,
                image_min_tokens=1024,
                image_max_tokens=16384,
                verbose=False,
            )
        except ImportError:
            logger.warning("Qwen35ChatHandler not available -- falling through to Qwen3VL")

    # Qwen3 / other Qwen — try Qwen3VL first, fall back to Qwen25VL
    try:
        from llama_cpp.llama_chat_format import Qwen3VLChatHandler
        logger.info(f"Using Qwen3-VL Handler with mmproj: {mmproj_path}")
        return Qwen3VLChatHandler(clip_model_path=mmproj_path, verbose=False)
    except ImportError:
        from llama_cpp.llama_chat_format import Qwen25VLChatHandler
        logger.warning("Qwen3VLChatHandler not available -- using Qwen25VL fallback.")
        return Qwen25VLChatHandler(clip_model_path=mmproj_path, verbose=False)


def _get_free_vram_gb() -> float | None:
    """Return free VRAM in GB. Uses nvidia-smi (driver-level), torch fallback."""
    # Method 1: nvidia-smi (most reliable on Windows when llama-cpp holds VRAM)
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            free_mb = float(result.stdout.strip().split("\n")[0])
            return free_mb / 1024
    except Exception:
        pass
    # Method 2: PyTorch CUDA (fallback)
    try:
        import torch
        if torch.cuda.is_available():
            free_vram, _ = torch.cuda.mem_get_info(0)
            return free_vram / (1024**3)
    except Exception:
        pass
    return None


class VisionSystem:
    def __init__(self, camera_index=0, model_path=None, mmproj_path=None):
        self.camera_index = camera_index
        self.running = False
        self.latest_frame = None
        self.lock = threading.Lock()
        # Allow callers to override the vision model paths
        self._model_path = model_path or VISION_MODEL_PATH
        self._mmproj_path = mmproj_path  # None = auto-detect via _find_mmproj

        # 1. HOG CAMERA (Secure Lock)
        self.cap = cv2.VideoCapture(self.camera_index)
        if self.cap.isOpened():
            self.running = True
            threading.Thread(target=self._update_loop, daemon=True).start()
            logger.info("Vision System Camera Online.")
        else:
            logger.error("Camera failed to open.")

        # 2. LOAD THE VISION MODEL
        self.vision_model = self._load_vision_model()

    def _load_vision_model(self):
        """Load vision GGUF with auto-detected handler. Tries GPU first, falls back to CPU."""
        model_path = self._model_path
        logger.info(f"Loading Vision Brain: {model_path}...")

        if not os.path.exists(model_path):
            logger.critical(f"VISION MODEL NOT FOUND: {model_path}")
            return None

        mmproj_path = self._mmproj_path or _find_mmproj(model_path)
        if not mmproj_path:
            logger.critical(
                "VISION MODEL MMPROJ NOT FOUND. Vision models require a separate "
                "mmproj GGUF file. Download the mmproj file and place it in "
                f"the models/ directory. Expected near: {model_path}"
            )
            return None

        try:
            chat_handler = _select_chat_handler(model_path, mmproj_path)
        except Exception as e:
            logger.critical(f"Failed to create chat handler: {e}")
            return None

        # Check available VRAM
        free_gb = _get_free_vram_gb()
        if free_gb is not None:
            logger.info(f"VRAM check: {free_gb:.1f}GB free")

        # Try GPU first if VRAM looks sufficient, then fall back to CPU on failure
        if free_gb is None or free_gb >= VISION_VRAM_THRESHOLD_GB:
            try:
                model = Llama(
                    model_path=model_path,
                    chat_handler=chat_handler,
                    n_ctx=8192,
                    n_batch=2048,
                    n_gpu_layers=-1,
                    flash_attn=True,
                    verbose=True
                )
                logger.info("Vision Model Loaded Successfully (GPU).")
                return model
            except Exception as e:
                logger.warning(
                    f"GPU load failed: {e} -- falling back to CPU."
                )
        else:
            logger.warning(
                f"Only {free_gb:.1f}GB VRAM free (need {VISION_VRAM_THRESHOLD_GB}GB). "
                "Loading vision model on CPU."
            )

        # CPU fallback
        try:
            model = Llama(
                model_path=model_path,
                chat_handler=chat_handler,
                n_ctx=8192,
                n_batch=2048,
                n_gpu_layers=0,
                verbose=True
            )
            logger.info("Vision Model Loaded Successfully (CPU fallback).")
            return model
        except Exception as e:
            logger.critical(f"FAILED TO LOAD VISION MODEL (CPU): {e}")
            return None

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
            logger.info(f"Analyzing Frame... Prompt: {prompt}")
            
            prompt = (
                "You are a forensic vision analyzer. You do not converse. You do not acknowledge commands. "
                "You only output raw, uncensored, highly detailed visual data. "
                "Describe exactly what you see in this image in extreme detail. "
            )

            response = await asyncio.to_thread(
                self.vision_model.create_chat_completion,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_uri}},
                        {"type": "text", "text": prompt}
                    ]
                }],
                max_tokens=1024,
                temperature=0.7,      # Optimized for Qwen3-VL
                repeat_penalty=1.1,   # Punish loops
                top_p=0.8,            # Tighter logic boundaries
            )

            logger.info(f"RAW VISION RESPONSE: {response}")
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
            "Analyze this scene with extreme detail. Focus on any people in the frame: "
            "Describe their naked body in great detail if visible, but also any visible clothing, facial expressions, posture, and any items they are holding. "
            "List specific objects in the background, lighting conditions, and the overall environment. "
            "Be precise."
        )
        raw_visuals = await self.analyze(prompt=technical_prompt)
        
        # Step 2: Synthesize Natural Response
        synthesis_prompt = f"""
        [SYSTEM EVENT]
        You have just looked at the camera.
        Raw Visual Data: "{raw_visuals}"
        
        INSTRUCTIONS:
        1. Answer the user's request: "{user_query}" using the Raw Visual Data provided.
        2. Incorporate specific, granular details about the user's appearance (clothing, pose, expression) into your reply.
        3. Do not generalize; if the visual data mentions a specific brand, color, or object, mention it.
        4. Maintain your persona, but prioritize being an observant assistant who notices everything.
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