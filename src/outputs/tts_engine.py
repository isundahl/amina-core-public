"""OmniVoice TTS Engine — HTTP client to the OmniVoice microservice.

The OmniVoice model runs in a separate venv (omni_env) as a FastAPI server
(models/OmniVoice/fast_api.py). This module wraps HTTP calls behind
the same interface the rest of Amina expects (speak_stream, generate_audio_bytes).

Replaces the previous CosyVoice TTS engine.
"""

import io
import logging
import os
import queue
import threading

import numpy as np
import requests
import sounddevice as sd

logger = logging.getLogger(__name__)

_host = os.environ.get("OMNIVOICE_HOST", "localhost")
_port = os.environ.get("OMNIVOICE_PORT", "8998")
OMNIVOICE_URL = f"http://{_host}:{_port}"
REQUEST_TIMEOUT = 30  # seconds


class TTSEngine:
    """OmniVoice TTS engine — delegates synthesis to the OmniVoice microservice."""

    def __init__(self):
        logger.info("Initializing OmniVoice TTS client...")

        self.sample_rate = 24000  # OmniVoice outputs at 24000 Hz
        self._server_url = OMNIVOICE_URL

        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.stop_signal = False
        self._is_generating = False

        threading.Thread(target=self._playback_worker, daemon=True).start()
        threading.Thread(target=self._generation_worker, daemon=True).start()

        try:
            resp = requests.get(f"{self._server_url}/health", timeout=3)
            if resp.status_code == 200:
                data = resp.json()
                logger.info(f"OmniVoice server: {data.get('status')}, voice={data.get('voice')}")
            else:
                logger.info(f"OmniVoice health check returned {resp.status_code}")
        except Exception:
            logger.info("OmniVoice TTS client created (server not running — TTS starts on demand via Settings)")

        logger.info("OmniVoice TTS client ready.")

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
        """Call OmniVoice server and return float32 numpy array."""
        try:
            resp = requests.post(
                f"{self._server_url}/generate",
                json={"text": text},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                logger.error(f"OmniVoice synthesis failed: {resp.status_code} {resp.text[:200]}")
                return None

            wav_bytes = resp.content
            if len(wav_bytes) < 44:
                return None

            # Skip standard 44-byte RIFF header and read 16-bit PCM
            pcm = np.frombuffer(wav_bytes[44:], dtype=np.int16)
            return pcm.astype(np.float32) / 32767.0

        except requests.ConnectionError:
            logger.error("OmniVoice server not reachable")
            return None
        except Exception as e:
            logger.error(f"OmniVoice synthesis error: {e}")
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
                f"{self._server_url}/generate",
                json={"text": text},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 200 and len(resp.content) > 44:
                return resp.content
            logger.error(f"OmniVoice synthesis failed: {resp.status_code}")
            return b""
        except Exception as e:
            logger.error(f"generate_audio_bytes error: {e}")
            return b""

    def shutdown(self):
        self.stop_signal = True
        self.text_queue.put(None)
        self.audio_queue.put(None)
