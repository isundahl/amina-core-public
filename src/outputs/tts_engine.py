import io
import os
import torch
import sounddevice as sd
import soundfile as sf
from TTS.api import TTS

class TTSEngine:
    def __init__(self):
        print("🔊 Initializing Neural Voice (Coqui TTS)...")
        # Check for CUDA
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        
        # Load model once
        self.tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(self.device)
        
        # Path to reference audio
        self.ref_path = os.path.join(os.path.dirname(__file__), '../../data/amina_reference_merged.wav')
        
        if not os.path.exists(self.ref_path):
            print(f"⚠️ Warning: Voice reference file not found at {self.ref_path}. using default.")
            self.ref_path = None # Logic to handle no reference if needed

    def speak(self, text):
        """Synthesizes speech and plays it immediately."""
        if not text:
            return

        # Don't speak technical output (simple heuristic)
        if text.strip().startswith("{") or "Error:" in text:
            return

        try:
            buffer = io.BytesIO()
            self.tts.tts_to_file(
                text=text,
                file_path=buffer,
                speaker_wav=self.ref_path if self.ref_path else None,
                language="en",
                temperature=0.5,
                speed=0.95, # Slightly faster for conversational flow
                enable_text_splitting=True
            )
            buffer.seek(0)
            data, fs = sf.read(buffer)
            sd.play(data, fs)
            sd.wait() # Blocking for now, can be made async later
        except Exception as e:
            print(f"❌ TTS Error: {e}")