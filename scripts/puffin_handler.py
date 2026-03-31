"""
Vision test script — uses the Qwen3.5-27B brain model with its mmproj.

Qwen3.5 is natively multimodal (early-fusion ViT + LLM). When converted to GGUF,
the vision encoder is separated into a mmproj file. Loading the main model with
the mmproj via Qwen3VLChatHandler enables image understanding.

Usage:
    python scripts/puffin_handler.py [image_path]
    Default image: scripts/puffin.jpg
"""
import os
import sys
import base64
import re
from llama_cpp import Llama
from llama_cpp.llama_chat_format import Qwen3VLChatHandler

# Paths — Qwen3.5-27B brain model + its vision projector
MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
MODEL_PATH = os.path.join(MODEL_DIR, "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf")
MMPROJ_PATH = os.path.join(MODEL_DIR, "mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf")
DEFAULT_IMAGE = os.path.join(os.path.dirname(__file__), "puffin.jpg")


def describe_image(image_path: str):
    """Load the brain model with vision projector and describe the given image."""
    if not os.path.exists(MODEL_PATH):
        print(f"ERROR: Brain model not found: {MODEL_PATH}")
        sys.exit(1)
    if not os.path.exists(MMPROJ_PATH):
        print(f"ERROR: Vision mmproj not found: {MMPROJ_PATH}")
        sys.exit(1)
    if not os.path.exists(image_path):
        print(f"ERROR: Image not found: {image_path}")
        sys.exit(1)

    print(f"Model:  {os.path.basename(MODEL_PATH)}")
    print(f"Mmproj: {os.path.basename(MMPROJ_PATH)}")
    print(f"Image:  {image_path}")
    print()

    # Qwen3.5 uses the same vision token format as Qwen3-VL
    chat_handler = Qwen3VLChatHandler(clip_model_path=MMPROJ_PATH, verbose=False)

    print("Loading brain model with vision...")
    llm = Llama(
        model_path=MODEL_PATH,
        chat_handler=chat_handler,
        n_gpu_layers=-1,
        n_ctx=8192,
        n_batch=2048,
        flash_attn=True,
        verbose=False,
    )
    print("Model loaded.\n")

    # Encode image as base64 data URI
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")

    data_uri = f"data:image/jpeg;base64,{img_b64}"

    print("Analyzing image...")
    print("-" * 40)

    response = llm.create_chat_completion(
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": "What animal is in this image? Describe what you see."},
                ],
            }
        ],
        max_tokens=512,
        temperature=0.7,
        repeat_penalty=1.1,
        top_p=0.8,
    )

    result = response["choices"][0]["message"]["content"]

    # Strip any think blocks
    result = re.sub(r"<think>.*?</think>", "", result, flags=re.DOTALL).strip()

    print(result)
    print("-" * 40)
    print("Inference complete.")


if __name__ == "__main__":
    image = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_IMAGE
    describe_image(image)
