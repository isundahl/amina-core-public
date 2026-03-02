"""Quick diagnostic script to test vision model loading and inference.

Usage:
    python scripts/test_vision_model.py

Tests the Gemma 3 4B VL model by loading it and analyzing an image
from data/generated_images/. Tries multiple configurations to find
one that works.
"""

import os
import sys
import time
import glob
import base64

# Add project root to path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

# Model paths
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "Gemma-3-4B-VL-it-Gemini-Pro-Heretic-Uncensored-Thinking_Q6_k.gguf")
MMPROJ_PATH = os.path.join(PROJECT_ROOT, "models", "Gemma-3-4B-VL-it-Gemini-Pro-Heretic-Uncensored-Thinking_mmproj_f16.gguf")
IMAGE_DIR = os.path.join(PROJECT_ROOT, "data", "generated_images")


def find_test_image():
    """Find any image in data/generated_images/."""
    patterns = [os.path.join(IMAGE_DIR, "*.png"), os.path.join(IMAGE_DIR, "*.jpg")]
    for pattern in patterns:
        files = glob.glob(pattern)
        if files:
            return files[0]
    return None


def image_to_data_uri(image_path: str) -> str:
    """Convert an image file to a base64 data URI."""
    from PIL import Image
    import io

    img = Image.open(image_path)
    # Resize if large
    w, h = img.size
    if w > 800:
        ratio = 800 / w
        img = img.resize((800, int(h * ratio)), Image.Resampling.LANCZOS)
        print(f"  Resized image to {img.size}")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


def test_config(n_ctx, n_batch, n_gpu_layers, flash_attn, image_path):
    """Try a specific configuration. Returns description text or error string."""
    from llama_cpp import Llama
    from llama_cpp.llama_chat_format import Gemma3ChatHandler

    config_label = f"n_ctx={n_ctx}, n_batch={n_batch}, n_gpu_layers={n_gpu_layers}, flash_attn={flash_attn}"
    print(f"\n{'='*60}")
    print(f"Testing: {config_label}")
    print(f"{'='*60}")

    try:
        # Create handler
        print("  Creating Gemma3ChatHandler...")
        handler = Gemma3ChatHandler(clip_model_path=MMPROJ_PATH, verbose=True)

        # Load model
        print("  Loading model...")
        t0 = time.time()
        model = Llama(
            model_path=MODEL_PATH,
            chat_handler=handler,
            n_ctx=n_ctx,
            n_batch=n_batch,
            n_gpu_layers=n_gpu_layers,
            flash_attn=flash_attn,
            verbose=True,
        )
        print(f"  Model loaded in {time.time() - t0:.1f}s")

        # Prepare image
        print("  Encoding image...")
        data_uri = image_to_data_uri(image_path)
        print(f"  Data URI length: {len(data_uri)} chars")

        # Run inference
        print("  Running inference...")
        t0 = time.time()
        response = model.create_chat_completion(
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": "Describe this image in detail."}
                ]
            }],
            max_tokens=256,
            temperature=0.3,
            repeat_penalty=1.15,
        )
        elapsed = time.time() - t0

        result = response["choices"][0]["message"]["content"]
        print(f"\n  RESULT ({elapsed:.1f}s):")
        print(f"  {result}")
        print(f"\n  SUCCESS with {config_label}")

        # Cleanup
        del model
        handler.close()

        return result

    except Exception as e:
        print(f"\n  FAILED: {e}")
        # Try to cleanup
        try:
            if 'model' in dir():
                del model
            if 'handler' in dir():
                handler.close()
        except Exception:
            pass
        return None
    finally:
        # Force VRAM cleanup
        try:
            import gc
            gc.collect()
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def main():
    print("Vision Model Diagnostic Script")
    print("=" * 60)

    # Check files exist
    if not os.path.exists(MODEL_PATH):
        print(f"ERROR: Model not found: {MODEL_PATH}")
        return 1
    if not os.path.exists(MMPROJ_PATH):
        print(f"ERROR: MMProj not found: {MMPROJ_PATH}")
        return 1

    image_path = find_test_image()
    if not image_path:
        print(f"ERROR: No images found in {IMAGE_DIR}")
        return 1

    print(f"Model:  {os.path.basename(MODEL_PATH)}")
    print(f"MMProj: {os.path.basename(MMPROJ_PATH)}")
    print(f"Image:  {os.path.basename(image_path)}")

    # Configurations to try, ordered from most likely to work to least
    configs = [
        # Config 1: GPU with large context and flash_attn (best case)
        {"n_ctx": 8192, "n_batch": 2048, "n_gpu_layers": -1, "flash_attn": True},
        # Config 2: GPU, large context, no flash_attn
        {"n_ctx": 8192, "n_batch": 2048, "n_gpu_layers": -1, "flash_attn": False},
        # Config 3: GPU with smaller batch
        {"n_ctx": 8192, "n_batch": 512, "n_gpu_layers": -1, "flash_attn": True},
        # Config 4: GPU with original settings (what vision.py uses)
        {"n_ctx": 4096, "n_batch": 1024, "n_gpu_layers": -1, "flash_attn": False},
        # Config 5: CPU only (slowest but most compatible)
        {"n_ctx": 8192, "n_batch": 2048, "n_gpu_layers": 0, "flash_attn": False},
    ]

    for i, cfg in enumerate(configs, 1):
        print(f"\n\n>>> Configuration {i}/{len(configs)}")
        result = test_config(image_path=image_path, **cfg)
        if result and len(result.strip()) > 20:
            print(f"\n\n{'='*60}")
            print(f"WORKING CONFIGURATION FOUND (Config {i}):")
            print(f"  n_ctx={cfg['n_ctx']}, n_batch={cfg['n_batch']}, "
                  f"n_gpu_layers={cfg['n_gpu_layers']}, flash_attn={cfg['flash_attn']}")
            print(f"\nDescription:\n  {result}")
            print(f"{'='*60}")
            return 0

    print(f"\n\n{'='*60}")
    print("ALL CONFIGURATIONS FAILED")
    print("The Gemma 3 4B VL model cannot produce output with any tested config.")
    print("Consider:")
    print("  1. Upgrading llama-cpp-python (JamePeng fork) to latest")
    print("  2. Trying a different vision model")
    print("  3. Checking GPU driver version")
    print(f"{'='*60}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
