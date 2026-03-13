"""CosyVoice TTS Engine — HTTP client to the CosyVoice microservice.

The CosyVoice model runs in a separate conda env as a FastAPI server
(scripts/cosyvoice_server.py). This module wraps HTTP calls behind
the same interface the rest of Amina expects (speak_stream, generate_audio_bytes).

Replaces the previous Qwen3-TTS in-process engine.
"""

import io
import logging
import queue
import struct
import threading

import numpy as np
import requests
import sounddevice as sd

logger = logging.getLogger(__name__)

COSYVOICE_URL = "http://localhost:8999"
REQUEST_TIMEOUT = 30  # seconds


class TTSEngine:
    """CosyVoice TTS engine — delegates synthesis to the CosyVoice microservice."""

    def __init__(self):
        logger.info("Initializing CosyVoice TTS client...")

        self.sample_rate = 22050  # CosyVoice outputs at 22050 Hz
        self._server_url = COSYVOICE_URL

        # Audio & threading (same pattern as before)
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.stop_signal = False
        self._is_generating = False

        # Start workers
        threading.Thread(target=self._playback_worker, daemon=True).start()
        threading.Thread(target=self._generation_worker, daemon=True).start()

        # Check server health (non-blocking, just log)
        try:
            resp = requests.get(f"{self._server_url}/tts/health", timeout=3)
            if resp.status_code == 200:
                data = resp.json()
                logger.info(f"CosyVoice server: {data.get('status')}, ref_voice={data.get('has_reference')}")
            else:
                logger.warning(f"CosyVoice health check returned {resp.status_code}")
        except Exception as e:
            logger.warning(f"CosyVoice server not reachable: {e} (will retry on first synthesis)")

        logger.info("CosyVoice TTS client ready.")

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

    def _synthesize_to_float32(self, text: str):
        """Call CosyVoice server and return float32 numpy array."""
        try:
            resp = requests.post(
                f"{self._server_url}/tts/synthesize",
                json={"text": text},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                logger.error(f"CosyVoice synthesis failed: {resp.status_code} {resp.text[:200]}")
                return None

            wav_bytes = resp.content
            if len(wav_bytes) < 44:
                return None

            # Parse WAV header to get PCM data
            # Skip RIFF header (44 bytes for standard WAV)
            data_offset = 44
            # Read the int16 PCM data
            pcm = np.frombuffer(wav_bytes[data_offset:], dtype=np.int16)
            # Convert to float32 [-1, 1]
            audio = pcm.astype(np.float32) / 32767.0
            return audio

        except requests.ConnectionError:
            logger.error("CosyVoice server not reachable")
            return None
        except Exception as e:
            logger.error(f"CosyVoice synthesis error: {e}")
            return None

    def _generate(self, text):
        if not text:
            return
        self._is_generating = True
        try:
            audio = self._synthesize_to_float32(text)
            if audio is not None and len(audio) > 0:
                self.audio_queue.put(audio)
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

        try:
            resp = requests.post(
                f"{self._server_url}/tts/synthesize",
                json={"text": text},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 200 and len(resp.content) > 44:
                return resp.content
            logger.error(f"CosyVoice synthesis failed: {resp.status_code}")
            return b""
        except Exception as e:
            logger.error(f"generate_audio_bytes error: {e}")
            return b""

    def shutdown(self):
        self.stop_signal = True
        self.text_queue.put(None)
        self.audio_queue.put(None)
