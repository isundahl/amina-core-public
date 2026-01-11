import queue
import numpy as np
import sounddevice as sd
import webrtcvad
import logging
from faster_whisper import WhisperModel

# Filter out common Whisper hallucinations on silence
HALLUCINATIONS = {
    "you", "thanks for watching", "thank you", "bye", "subtitles by", "copyright", "music"
}

class MicrophoneListener:
    def __init__(self, sample_rate=16000, frame_ms=30, vad_mode=3, device=None, model_name="deepdml/faster-whisper-large-v3-turbo-ct2"):
        """
        vad_mode: 3 (Most Aggressive) ensures we don't send breathing noises to the heavy model.
        model_name: "large-v3-turbo" gives best-in-class accuracy/speed ratio for RTX cards.
        """
        self.logger = logging.getLogger("Amina.Ears")
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_len = int(sample_rate * frame_ms / 1000)
        self.vad = webrtcvad.Vad(vad_mode)
        self.q = queue.Queue()
        self.device = device
        
        self.logger.info(f"👂 Loading SOTA Model ({model_name}) on CUDA...")
        # float16 is native for RTX 5090; int8_float16 is faster but unnecessary for you
        self.model = WhisperModel(model_name, device="cuda", compute_type="float16")

    def _callback(self, indata, frames, time_info, status):
        if status:
            print(f"Audio Status: {status}")
        pcm = (indata[:, 0] * 32768).astype(np.int16).tobytes()
        self.q.put(pcm)

    def listen_utterances(self, min_speech_ms=250, end_silence_ms=600):
        """
        Yields transcribed text from microphone input.
        """
        speech = bytearray()
        speech_frames = 0
        silence_frames = 0
        
        min_speech_frames = max(1, int(min_speech_ms / self.frame_ms))
        end_silence_frames = max(1, int(end_silence_ms / self.frame_ms))

        self.logger.info("🎤 Mic Active. Listening...")
        
        with sd.InputStream(channels=1, samplerate=self.sample_rate, callback=self._callback, blocksize=self.frame_len, device=self.device):
            while True:
                frame = self.q.get()
                
                try:
                    is_speech = self.vad.is_speech(frame, self.sample_rate)
                except Exception:
                    is_speech = False

                if is_speech:
                    speech += frame
                    speech_frames += 1
                    silence_frames = 0 
                else:
                    if speech_frames > 0:
                        silence_frames += 1
                        # Keep a tiny tail for natural cutoffs
                        if silence_frames <= 10:
                            speech += frame

                    if speech_frames >= min_speech_frames and silence_frames >= end_silence_frames:
                        self.logger.debug("Processing audio...")
                        text = self._transcribe_pcm16(bytes(speech))
                        
                        clean_text = text.strip().lower().replace(".", "")
                        if clean_text and clean_text not in HALLUCINATIONS:
                            self.logger.info(f"🗣️ Heard: '{text}'")
                            yield text
                        
                        speech.clear()
                        speech_frames = 0
                        silence_frames = 0
                    
                    if silence_frames > end_silence_frames * 2 and len(speech) > 0:
                         speech.clear()
                         speech_frames = 0

    def _transcribe_pcm16(self, pcm16_bytes: bytes) -> str:
        audio = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        
        # Optimized parameters for Large-V3
        segments, _info = self.model.transcribe(
            audio, 
            language="en", 
            beam_size=5, 
            vad_filter=True, # Use Whisper's internal VAD to double-check
            vad_parameters=dict(min_silence_duration_ms=500),
            condition_on_previous_text=False # Prevents looping hallucinations
        )
        
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text