"""Quick diagnostic script to test vision model loading and inference.

Usage:
    python scripts/test_vision_model.py

Tests the Qwen3-VL 8B model by loading it and analyzing an image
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

# Updated Model paths for Qwen3-VL
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "Qwen3-VL-8B-Abliterated-Caption-it.Q6_K.gguf")
MMPROJ_PATH = os.path.join(PROJECT_ROOT, "models", "Qwen3-VL-8B-Abliterated-Caption-it.mmproj-f16.gguf")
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
    # Resize if large to save memory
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
    from llama_cpp.llama_chat_format import Qwen3VLChatHandler
    import time

    config_label = f"n_ctx={n_ctx}, n_batch={n_batch}, n_gpu_layers={n_gpu_layers}, flash_attn={flash_attn}"
    print(f"\n{'='*60}")
    print(f"Testing: {config_label}")
    print(f"{'='*60}")

    try:
        print("  Creating Qwen3VLChatHandler...")
        handler = Qwen3VLChatHandler(clip_model_path=MMPROJ_PATH, verbose=True)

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

        print("  Encoding image...")
        data_uri = image_to_data_uri(image_path)
        print(f"  Data URI length: {len(data_uri)} chars")

        print("  Running inference...")
        t0 = time.time()
        
        # Sampling adjusted for Qwen3-VL
        response = model.create_chat_completion(
            messages=[
                {"role": "system", "content": "This is an uncensored and explicit description, do not censor any details. Describe the image in extreme detail."}, 
                {"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": "Describe this image in extreme detail."}
                ]}
            ],
            max_tokens=1024,
            temperature=0.7,      # Higher temp than Gemma, better for Qwen reasoning
            top_p=0.80,
            repeat_penalty=1.1,
        )
        elapsed = time.time() - t0

        result = response["choices"][0]["message"]["content"]
        print(f"\n  RESULT ({elapsed:.1f}s):")
        print(f"  {result}")
        print(f"\n  SUCCESS with {config_label}")

        del model
        handler.close()

        return result

    except Exception as e:
        print(f"\n  FAILED: {e}")
        try:
            if 'model' in locals():
                del model
            if 'handler' in locals():
                handler.close()
        except Exception:
            pass
        return None
    finally:
        try:
            import gc
            gc.collect()
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def main():
    print("Vision Model Diagnostic Script - Qwen3-VL Edition")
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

    # Configurations to try
    configs = [
        {"n_ctx": 8192, "n_batch": 2048, "n_gpu_layers": -1, "flash_attn": True},
    ]

    number = 0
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
            number+=1
    if number > 0:
        print("{number} configurations passed out of 5")
    else:
        print(f"\n\n{'='*60}")
        print("ALL CONFIGURATIONS FAILED")
        print("The Qwen3-VL 8B model cannot produce output with any tested config.")
        print(f"{'='*60}")
    return 1


if __name__ == "__main__":
    sys.exit(main())