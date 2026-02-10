import logging
import sounddevice as sd
import torch
import numpy as np
import queue
import threading

# === CRITICAL: This registers the 'qwen3_tts' architecture ===
import qwen_tts 
# ============================================================

from transformers import AutoModelForCausalLM, AutoTokenizer

logger = logging.getLogger(__name__)

class TTSEngine:
    def __init__(self):
        print("🔊 Initializing Qwen3-TTS (Local Native)...")
        
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model_id = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
        self.sample_rate = 24000 
        
        # 1. Load Model & Tokenizer
        try:
            # We trust remote code AND import the library
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_id,
                trust_remote_code=True
            )
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_id, 
                device_map="auto", 
                torch_dtype=torch.float16,
                trust_remote_code=True
            ).eval()
            
            print(f"✅ Model Loaded on {self.device.upper()}")
        except Exception as e:
            logger.critical(f"❌ Model Load Failed: {e}")
            raise e

        # 2. Configure Voice
        self.speaker_id = 0 
        if hasattr(self.model.config, "speaker_map"):
            self.speaker_id = self.model.config.speaker_map.get("Vivian", 0)

        # 3. Audio & Threading
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.stop_signal = False
        
        # 4. Start Workers
        threading.Thread(target=self._playback_worker, daemon=True).start()
        threading.Thread(target=self._generation_worker, daemon=True).start()
        
        # 5. Warmup
        self.speak_stream("System online.")

    def speak_stream(self, text):
        if text and text.strip():
            self.text_queue.put(text)

    def _generate(self, text):
        if not text: return
        try:
            inputs = self.tokenizer(
                text, 
                return_tensors="pt", 
                speaker_id=self.speaker_id
            ).to(self.device)

            with torch.no_grad():
                output = self.model.generate(
                    **inputs,
                    max_new_tokens=1024,
                    do_sample=True,
                    top_p=0.8,
                    temperature=0.7
                )
            
            # The qwen_tts library patches decode_audio onto the model
            if hasattr(self.model, "decode_audio"):
                audio_values = self.model.decode_audio(output)
                audio_numpy = audio_values.cpu().numpy().squeeze().astype(np.float32)
                self.audio_queue.put(audio_numpy)
            else:
                logger.error("Model missing decode_audio. Did qwen_tts import fail?")

        except Exception as e:
            logger.error(f"Generation Error: {e}")

    def _generation_worker(self):
        while not self.stop_signal:
            text = self.text_queue.get()
            if text is None: break 
            self._generate(text)

    def _playback_worker(self):
        stream = sd.OutputStream(samplerate=self.sample_rate, channels=1, dtype='float32')
        stream.start()
        while not self.stop_signal:
            try:
                data = self.audio_queue.get(timeout=0.5)
                if data is None: break
                stream.write(data)
            except queue.Empty:
                continue
            except Exception: pass
        stream.stop()
        stream.close()

    def shutdown(self):
        self.stop_signal = True
        self.text_queue.put(None)
        self.audio_queue.put(None)