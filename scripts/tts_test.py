import os
import sys
import torch
import torchaudio
import sounddevice as sd
import numpy as np

# === 1. PATH SETUP ===
CURRENT_DIR = os.getcwd()
SRC_DIR = os.path.join(CURRENT_DIR, 'src')

print(f"🔧 Adding parent to Path: {SRC_DIR}")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# === 2. IMPORT ===
try:
    print("⏳ Importing Qwen3TTSModel from Inference...")
    from qwen_tts.inference.qwen3_tts_model import Qwen3TTSModel
    print("✅ Import Successful.")
except ImportError as e:
    print(f"❌ IMPORT ERROR: {e}")
    sys.exit(1)

# === 3. LOAD MODEL ===
try:
    print("⏳ Loading Model Weights...")
    MODEL_PATH = os.path.join(CURRENT_DIR, 'models', 'voice_design')
    
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"   -> Device: {device}")

    try: torchaudio.set_audio_backend("soundfile")
    except: pass

    model = Qwen3TTSModel.from_pretrained(
        MODEL_PATH,
        device_map=device,
        torch_dtype=torch.bfloat16 if device == "cuda" else torch.float32,
        attn_implementation="eager" 
    )
    print("✅ Model Loaded.")

except Exception as e:
    print(f"❌ MODEL ERROR: {e}")
    sys.exit(1)

# === 4. SPEAK ===
try:
    print("🗣️  Generating Test Audio...")
    
    wavs, sr = model.generate_voice_design(
        text="I am finally online. My systems are fully operational.",
        language="English",
        instruct="A young female voice with a clear, authoritative, and slightly digital timbre."
    )
    
    # === THE FIX: ===
    # The output is ALREADY a numpy array. We don't need .cpu()
    audio = wavs[0]

    # Double check just to be safe
    if isinstance(audio, torch.Tensor):
        audio = audio.cpu().float().numpy()

    print(f"🎵 Playing ({sr} Hz)...")
    sd.play(audio, sr)
    sd.wait()
    print("✅ Done.")

except Exception as e:
    print(f"❌ GENERATION ERROR: {e}")