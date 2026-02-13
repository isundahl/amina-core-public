import io
import logging
import os
import sounddevice as sd
import numpy as np
import queue
import struct
import threading

logger = logging.getLogger(__name__)

# Set espeak library path for Windows before importing neutts
_ESPEAK_LIB = os.environ.get("PHONEMIZER_ESPEAK_LIBRARY")
if not _ESPEAK_LIB:
    _candidate = r"C:\Program Files\eSpeak NG\libespeak-ng.dll"
    if os.path.exists(_candidate):
        os.environ["PHONEMIZER_ESPEAK_LIBRARY"] = _candidate

from neutts import NeuTTS


class TTSEngine:
    """NeuTTS-based TTS engine using a local GGUF model on CPU.

    Drop-in replacement for the previous Qwen3-TTS engine.
    Uses voice cloning from a reference audio sample.
    """

    def __init__(self):
        print("Loading NeuTTS Air (CPU, GGUF)...")

        # Paths
        base_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.join(base_dir, "..", "..")
        model_dir = os.path.join(project_root, "models", "neuphonic-air-q8")
        voice_dir = os.path.join(project_root, "models", "neutts-voice")

        self.model_path = os.path.join(model_dir, "neutts-air-Q8_0.gguf")
        self.ref_audio_path = os.path.join(voice_dir, "reference.wav")
        self.ref_text_path = os.path.join(voice_dir, "reference.txt")

        # Load reference text
        with open(self.ref_text_path, "r", encoding="utf-8") as f:
            self.ref_text = f.read().strip()

        # Load model (CPU to free VRAM for the brain)
        self.model = NeuTTS(
            backbone_repo=self.model_path,
            backbone_device="cpu",
            codec_repo="neuphonic/neucodec",
            codec_device="cpu",
            language="en-us",
        )
        self.sample_rate = self.model.sample_rate  # 24000

        # Encode reference audio once at startup
        print("Encoding reference voice...")
        self.ref_codes = self.model.encode_reference(self.ref_audio_path)
        print(f"NeuTTS ready (sample_rate={self.sample_rate})")

        # Audio & Threading
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.stop_signal = False
        self._is_generating = False

        # Start Workers
        threading.Thread(target=self._playback_worker, daemon=True).start()
        threading.Thread(target=self._generation_worker, daemon=True).start()

        # Warmup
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
            # Use streaming inference for lower latency
            for chunk in self.model.infer_stream(text, self.ref_codes, self.ref_text):
                audio_numpy = chunk.astype(np.float32)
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
        stream = sd.OutputStream(
            samplerate=self.sample_rate, channels=1, dtype="float32"
        )
        stream.start()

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
            for chunk in self.model.infer_stream(text, self.ref_codes, self.ref_text):
                chunks.append(chunk.astype(np.float32))
        except Exception as e:
            logger.error(f"generate_audio_bytes error: {e}")
            return b""
        if not chunks:
            return b""
        audio = np.concatenate(chunks)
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
        buf.write(struct.pack("<IHHIIHH", 16, 1, 1, self.sample_rate, self.sample_rate * 2, 2, 16))
        buf.write(b"data")
        buf.write(struct.pack("<I", data_size))
        buf.write(pcm.tobytes())
        return buf.getvalue()

    def shutdown(self):
        self.stop_signal = True
        self.text_queue.put(None)
        self.audio_queue.put(None)
