import io
import logging
import os
import sounddevice as sd
import torch
import numpy as np
import queue
import struct
import threading

# Force HuggingFace Hub to use local cache only (no internet requests on startup)
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from qwen_tts import Qwen3TTSModel

logger = logging.getLogger(__name__)


class TTSEngine:
    """Qwen3-TTS engine with custom voice and streaming playback.

    Uses Qwen3-TTS-12Hz-0.6B-CustomVoice with SDPA attention and bfloat16.
    """

    def __init__(self):
        logger.info("Loading Qwen3-TTS (Local Native)...")

        self.model_id = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
        self.speaker = "Vivian"

        # 1. Load Model with SDPA and bfloat16
        # Try GPU first (device_map="auto"), fall back to CPU if VRAM insufficient
        self.sample_rate = None  # Set on first generation
        try:
            self.model = Qwen3TTSModel.from_pretrained(
                self.model_id,
                device_map="auto",
                dtype=torch.bfloat16,
                attn_implementation="sdpa",
            )
            logger.info(f"Model Loaded on GPU (SDPA + bf16). Speakers: {self.model.get_supported_speakers()}")
        except Exception as gpu_err:
            logger.warning(f"GPU load failed ({gpu_err}), falling back to CPU...")
            try:
                self.model = Qwen3TTSModel.from_pretrained(
                    self.model_id,
                    device_map="cpu",
                    dtype=torch.float32,
                    attn_implementation="sdpa",
                )
                logger.info(f"Model Loaded on CPU (float32). Speakers: {self.model.get_supported_speakers()}")
            except Exception as cpu_err:
                logger.critical(f"Model Load Failed (GPU: {gpu_err}, CPU: {cpu_err})")
                raise cpu_err

        # 2. Audio & Threading
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.stop_signal = False
        self._is_generating = False

        # 3. Start Workers
        threading.Thread(target=self._playback_worker, daemon=True).start()
        threading.Thread(target=self._generation_worker, daemon=True).start()

        # 4. Warmup
        self.speak_stream("System online.")

    @property
    def is_playing(self):
        return self._is_generating or not self.audio_queue.empty()

    def speak_stream(self, text):
        if text and text.strip():
            self.text_queue.put(text)

    def flush(self):
        """Clear all pending text and audio."""
        while not self.text_queue.empty():
            try:
                self.text_queue.get_nowait()
            except queue.Empty:
                break
        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break

    def _generate(self, text):
        if not text:
            return
        self._is_generating = True
        try:
            wavs, sample_rate = self.model.generate_custom_voice(
                text=text,
                speaker=self.speaker,
                non_streaming_mode=False,
                do_sample=True,
                top_p=0.8,
                temperature=0.7,
            )

            if self.sample_rate is None:
                self.sample_rate = sample_rate

            for wav in wavs:
                audio_numpy = wav.squeeze().astype(np.float32)
                self.audio_queue.put(audio_numpy)

        except Exception as e:
            logger.error(f"Generation Error: {e}")
        finally:
            self._is_generating = False

    def _generation_worker(self):
        while not self.stop_signal:
            text = self.text_queue.get()
            if text is None:
                break
            self._generate(text)

    def _playback_worker(self):
        # Wait for first audio to know the sample rate
        while self.sample_rate is None and not self.stop_signal:
            try:
                data = self.audio_queue.get(timeout=0.5)
                if data is None:
                    return
                stream = sd.OutputStream(
                    samplerate=self.sample_rate, channels=1, dtype="float32"
                )
                stream.start()
                stream.write(data)
                break
            except queue.Empty:
                continue
        else:
            if self.stop_signal:
                return
            stream = sd.OutputStream(
                samplerate=self.sample_rate, channels=1, dtype="float32"
            )
            stream.start()

        # Main playback loop
        while not self.stop_signal:
            try:
                data = self.audio_queue.get(timeout=0.5)
                if data is None:
                    break
                stream.write(data)
            except queue.Empty:
                continue
            except Exception as e:
                logger.warning(f"Playback error: {e}")
        stream.stop()
        stream.close()

    def generate_audio_bytes(self, text: str) -> bytes:
        """Generate WAV audio bytes from text (for web streaming).

        Returns raw 16-bit PCM WAV data suitable for sending over WebSocket.
        """
        if not text or not text.strip():
            return b""
        chunks = []
        try:
            wavs, sample_rate = self.model.generate_custom_voice(
                text=text,
                speaker=self.speaker,
                non_streaming_mode=False,
                do_sample=True,
                top_p=0.8,
                temperature=0.7,
            )
            for wav in wavs:
                chunks.append(wav.squeeze().astype(np.float32))
        except Exception as e:
            logger.error(f"generate_audio_bytes error: {e}")
            return b""
        if not chunks:
            return b""
        audio = np.concatenate(chunks)
        sr = sample_rate if sample_rate else 24000
        # Convert float32 [-1, 1] to int16 PCM
        pcm = (audio * 32767).clip(-32768, 32767).astype(np.int16)
        # Build WAV in memory
        buf = io.BytesIO()
        num_samples = len(pcm)
        data_size = num_samples * 2  # 16-bit = 2 bytes per sample
        buf.write(b"RIFF")
        buf.write(struct.pack("<I", 36 + data_size))
        buf.write(b"WAVE")
        buf.write(b"fmt ")
        buf.write(struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16))
        buf.write(b"data")
        buf.write(struct.pack("<I", data_size))
        buf.write(pcm.tobytes())
        return buf.getvalue()

    def shutdown(self):
        self.stop_signal = True
        self.text_queue.put(None)
        self.audio_queue.put(None)
