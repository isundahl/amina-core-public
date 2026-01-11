import queue
import numpy as np
import sounddevice as sd
import webrtcvad
from faster_whisper import WhisperModel

class MicrophoneListener:
    def __init__(self, sample_rate=16000, frame_ms=30, vad_mode=2, device=None, model_name="small.en"):
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_len = int(sample_rate * frame_ms / 1000)
        self.vad = webrtcvad.Vad(vad_mode)
        self.q = queue.Queue()
        self.device = device
        
        print(f"👂 Loading Whisper Model ({model_name})...")
        # Ensure we use CUDA if available
        self.model = WhisperModel(model_name, device="cuda", compute_type="float16")

    def _callback(self, indata, frames, time_info, status):
        # Convert to PCM16
        pcm = (indata[:, 0] * 32768).astype(np.int16).tobytes()
        self.q.put(pcm)

    def listen_utterances(self, min_speech_ms=300, end_silence_ms=500):
        """Yields transcribed text from microphone input."""
        speech = bytearray()
        speech_frames = 0
        silence_frames = 0
        min_speech_frames = max(1, int(min_speech_ms / self.frame_ms))
        end_silence_frames = max(1, int(end_silence_ms / self.frame_ms))

        print("🎤 Mic Active. Listening...")
        
        with sd.InputStream(channels=1, samplerate=self.sample_rate, callback=self._callback, blocksize=self.frame_len, device=self.device):
            while True:
                frame = self.q.get()
                is_speech = self.vad.is_speech(frame, self.sample_rate)

                if is_speech:
                    speech += frame
                    speech_frames += 1
                    silence_frames = 0
                else:
                    if speech_frames > 0:
                        silence_frames += 1
                        # Keep a tiny tail of silence for natural cutoffs
                        if silence_frames <= 5:
                            speech += frame

                    if speech_frames >= min_speech_frames and silence_frames >= end_silence_frames:
                        # Voice detected, transcribe immediately
                        text = self._transcribe_pcm16(bytes(speech))
                        if text:
                            yield text
                        
                        # Reset
                        speech.clear()
                        speech_frames = 0
                        silence_frames = 0

    def _transcribe_pcm16(self, pcm16_bytes: bytes) -> str:
        audio = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        segments, _info = self.model.transcribe(audio, language="en", vad_filter=False)
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text