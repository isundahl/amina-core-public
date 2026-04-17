import queue
import re
import numpy as np
import sounddevice as sd
import torch # Replaces webrtcvad
import threading
import asyncio
import logging
from difflib import SequenceMatcher
from faster_whisper import WhisperModel

# --- GLOBAL FLAG ---
USER_IS_SPEAKING = asyncio.Event()
logger = logging.getLogger(__name__)

# Known Whisper hallucination patterns — these appear when the model is
# given near-silence or background noise. They are not real speech.
# IMPORTANT: Do NOT add phrases a user could reasonably say (e.g. "thank you",
# "hello", "okay"). Only include patterns that are clearly NOT real speech.
_HALLUCINATION_PATTERNS = {
    # Subtitle/translation artifacts
    "foreign",
    # Non-word filler sounds (not real utterances)
    "hmm", "mm-hm", "mm", "hm", "um", "uh", "ah",
    # Repetitive noise artifacts
    "you you you", "the the the",
}

# Regex for repetitive dot/punctuation patterns like ". . . . . . . . . ."
_DOTS_RE = re.compile(r'^[\s.*·•,\-_]+$')


def _has_repetitive_sentences(text: str) -> bool:
    """Detect text with the same sentence repeated 3+ times (Whisper loop artifact)."""
    # Split on sentence boundaries
    sentences = [s.strip().lower() for s in re.split(r'[.!?]+', text) if s.strip()]
    if len(sentences) < 3:
        return False
    # Check if the most common sentence appears in 60%+ of total
    from collections import Counter
    counts = Counter(sentences)
    most_common_count = counts.most_common(1)[0][1]
    return most_common_count >= 3 and most_common_count / len(sentences) >= 0.6


def is_hallucinated_text(text: str) -> bool:
    """Detect Whisper hallucination patterns that are not real speech."""
    if not text:
        return True
    clean = text.strip().lower().rstrip('.!?,')
    # Exact match against known hallucinations
    if clean in _HALLUCINATION_PATTERNS:
        return True
    # Dots / punctuation only
    if _DOTS_RE.match(text.strip()):
        return True
    # Repeated sentences (e.g. "I'm going to go. I'm going to go. I'm going to go.")
    if _has_repetitive_sentences(text):
        return True
    # Single character after stripping is never real speech
    if len(clean) <= 1:
        return True
    return False

class MicrophoneListener:
    def __init__(self, sample_rate=16000, frame_ms=32, vad_threshold=0.5, model_name="deepdml/faster-whisper-large-v3-turbo-ct2"):
        self.sample_rate = sample_rate
        # Silero works best with 512 samples at 16k (32ms)
        self.frame_ms = frame_ms 
        self.frame_len = int(sample_rate * frame_ms / 1000)
        
        # --- NEW: Silero VAD (Neural Net) ---
        logger.info("Loading Silero VAD...")
        # Load from Torch Hub (caches locally automatically)
        self.vad_model, _ = torch.hub.load(
            repo_or_dir='snakers4/silero-vad',
            model='silero_vad',
            trust_repo=True,
            onnx=False # Use PyTorch native for simplicity
        )
        self.vad_model.eval() # Optimization
        self.vad_threshold = vad_threshold
        
        self.audio_queue = queue.Queue()
        self.running = True
        self.is_paused = False
        self.last_amina_speech = ""
        self.speaker_verifier = None  # Set externally to enable voice gating

        # --- THREAD SAFETY LOCK ---
        self.model_lock = threading.Lock()

        # --- WHISPER WORKER ---
        self.transcription_queue = queue.Queue()
        self.final_text_queue = queue.Queue()
        
        logger.info("Loading Whisper model on GPU...")
        self.model = WhisperModel(model_name, device="cuda", compute_type="float16")

        self.worker = threading.Thread(target=self._transcription_worker, daemon=True)
        self.worker.start()

    def _transcription_worker(self):
        while self.running:
            audio_bytes = self.transcription_queue.get()
            if audio_bytes is None: break

            try:
                # Speaker verification gate (if enabled)
                if self.speaker_verifier:
                    is_match, user, score = self.speaker_verifier.verify(audio_bytes)
                    if not is_match:
                        logger.info(f"[Speaker Gate] Rejected utterance (score={score:.3f})")
                        continue

                text = self._transcribe_pcm16(audio_bytes)
                if text and not is_hallucinated_text(text):
                    logger.info(f"[Local Mic] {text}")
                    self.final_text_queue.put(text)
                elif text:
                    logger.debug(f"[Local Mic] Rejected hallucination: {text!r}")
            except Exception as e:
                logger.error(f"Transcription error: {e}")

    def transcribe_file(self, file_path: str) -> str:
        with self.model_lock:
            try:
                segments, _ = self.model.transcribe(file_path, beam_size=5, language="en")
                text = " ".join(s.text.strip() for s in segments).strip()
                if text and is_hallucinated_text(text):
                    logger.debug(f"[Web STT] Rejected hallucination: {text!r}")
                    return ""
                return text
            except Exception as e:
                logger.error(f"Web audio error: {e}")
                return ""

    def _transcribe_pcm16(self, pcm16_bytes: bytes) -> str:
        with self.model_lock:
            # Convert Int16 bytes -> Float32 for Whisper
            audio = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            segments, _ = self.model.transcribe(audio, language="en", beam_size=5, vad_filter=True)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            
            if text and self.last_amina_speech:
                if SequenceMatcher(None, text.lower(), self.last_amina_speech.lower()).ratio() > 0.75:
                    return ""
            return text

    def _callback(self, indata, frames, time_info, status):
        if self.running and not self.is_paused:
            # Buffer incoming audio as PCM16 bytes
            pcm = (indata[:, 0] * 32768).astype(np.int16).tobytes()
            self.audio_queue.put(pcm)

    def listen_utterances(self, min_speech_ms=400, end_silence_ms=500):
        # Increased silence buffer slightly for neural VAD
        speech = bytearray()
        speech_frames = 0
        silence_frames = 0
        min_speech_frames = max(1, int(min_speech_ms / self.frame_ms))
        end_silence_frames = max(1, int(end_silence_ms / self.frame_ms))

        logger.info("Mic active. Listening with Silero VAD...")
        
        with sd.InputStream(channels=1, samplerate=self.sample_rate, callback=self._callback, blocksize=self.frame_len):
            while self.running:
                while not self.final_text_queue.empty():
                    yield self.final_text_queue.get()

                try:
                    frame = self.audio_queue.get(timeout=0.01)
                except queue.Empty:
                    continue

                # --- NEW: Neural VAD Check ---
                # 1. Convert bytes to Float32 Tensor
                audio_int16 = np.frombuffer(frame, dtype=np.int16)
                audio_float32 = audio_int16.astype(np.float32) / 32768.0
                tensor = torch.from_numpy(audio_float32)
                
                # 2. Get Probability
                # We suppress gradients because we aren't training
                with torch.no_grad():
                    speech_prob = self.vad_model(tensor, self.sample_rate).item()
                
                is_speech = speech_prob > self.vad_threshold
                # -----------------------------

                if is_speech:
                    if silence_frames > 0: 
                        USER_IS_SPEAKING.set()
                    speech += frame
                    speech_frames += 1
                    silence_frames = 0
                else:
                    if speech_frames > 0:
                        silence_frames += 1
                        speech += frame

                    if speech_frames >= min_speech_frames and silence_frames >= end_silence_frames:
                        raw_audio = np.frombuffer(bytes(speech), dtype=np.int16)
                        # Noise gate: reject low-energy audio (ambient hum, keyboard clicks).
                        # Threshold: 500→1500 (V3)→2000 (V4) to reduce phantom transcriptions.
                        if np.abs(raw_audio).mean() > 2000:
                            self.transcription_queue.put(bytes(speech))

                        USER_IS_SPEAKING.clear()
                        speech.clear()
                        speech_frames = 0
                        silence_frames = 0

    def stop(self):
        self.running = False
        self.transcription_queue.put(None)