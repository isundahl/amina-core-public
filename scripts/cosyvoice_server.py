"""CosyVoice 3.0 TTS Microservice.

Runs as a standalone FastAPI server in the amina_voice conda env.
Exposes HTTP endpoints for text-to-speech synthesis.

Usage (from amina_voice conda env):
    python scripts/cosyvoice_server.py [--port 8999] [--host localhost]

The server loads CosyVoice 3.0 (Fun-CosyVoice3-0.5B-2512) and supports:
  - Zero-shot voice cloning from a reference WAV
  - Pre-loaded reference voice for fast inference
"""

import argparse
import io
import logging
import os
import struct
import sys
import time

# Add CosyVoice source to path
COSYVOICE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "CosyVoice")
sys.path.insert(0, COSYVOICE_DIR)

# Offline mode — don't hit modelscope on startup
os.environ["MODELSCOPE_OFFLINE"] = "True"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

# Monkey-patch modelscope.snapshot_download to use local cache only (wetext calls it
# on every startup even with MODELSCOPE_OFFLINE=True, triggering HEAD requests).
# Must patch BEFORE wetext is imported (happens inside CosyVoice frontend init).
_WETEXT_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "modelscope", "hub", "pengzhendong", "wetext")
import modelscope
_orig_snapshot_download = modelscope.snapshot_download
def _offline_snapshot_download(model_id, *args, **kwargs):
    if "wetext" in model_id and os.path.isdir(_WETEXT_CACHE):
        return _WETEXT_CACHE
    return _orig_snapshot_download(model_id, *args, **kwargs)
modelscope.snapshot_download = _offline_snapshot_download

import numpy as np
import soundfile as sf
import torch
import torchaudio.transforms as T

# Monkey-patch load_wav before importing CosyVoice (same fix as Ian's test script)
import cosyvoice.utils.file_utils

def safe_load_wav(wav_path, target_sr):
    if isinstance(wav_path, torch.Tensor):
        return wav_path
    speech, orig_sr = sf.read(wav_path)
    if len(speech.shape) > 1:
        speech = speech[:, 0]
    speech = torch.tensor(speech, dtype=torch.float32).unsqueeze(0)
    if orig_sr != target_sr:
        resampler = T.Resample(orig_freq=orig_sr, new_freq=target_sr)
        speech = resampler(speech)
    return speech

cosyvoice.utils.file_utils.load_wav = safe_load_wav

from cosyvoice.cli.cosyvoice import AutoModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s [CosyVoice] %(message)s")
logger = logging.getLogger("cosyvoice_server")

# Globals
model = None
reference_speech = None
reference_transcript = None
SAMPLE_RATE = 22050  # CosyVoice output sample rate


def load_model():
    global model
    model_dir = os.path.join(
        os.path.expanduser("~"),
        ".cache", "modelscope", "hub", "FunAudioLLM", "Fun-CosyVoice3-0.5B-2512"
    )
    if not os.path.isdir(model_dir):
        logger.error(f"Model not found at {model_dir}")
        sys.exit(1)
    logger.info(f"Loading CosyVoice model from {model_dir}...")
    start = time.time()
    model = AutoModel(model_dir=model_dir)
    logger.info(f"Model loaded in {time.time() - start:.1f}s")


def load_reference_voice(wav_path: str, transcript: str, max_duration: float = 5.0):
    """Pre-load a reference voice for zero-shot cloning.

    Truncates the reference WAV to max_duration seconds to prevent audio bleed
    (CosyVoice's zero-shot encoder bleeds tail-end reference audio into short outputs).
    """
    global reference_speech, reference_transcript
    if not os.path.isfile(wav_path):
        logger.warning(f"Reference voice not found: {wav_path}")
        return False
    reference_speech = safe_load_wav(wav_path, 16000)
    # Truncate to max_duration seconds (16000 samples/sec at 16kHz)
    max_samples = int(max_duration * 16000)
    if reference_speech.shape[-1] > max_samples:
        logger.info(f"Truncating reference WAV from {reference_speech.shape[-1] / 16000:.1f}s to {max_duration}s")
        reference_speech = reference_speech[..., :max_samples]
    reference_transcript = transcript
    logger.info(f"Reference voice loaded: {wav_path} ({reference_speech.shape[-1] / 16000:.1f}s)")
    return True


def synthesize(text: str, ref_speech=None, ref_transcript=None) -> bytes:
    """Synthesize text to 16-bit PCM WAV bytes.

    Uses zero-shot voice cloning if reference audio is provided,
    otherwise falls back to the pre-loaded reference voice.
    """
    if not model:
        raise RuntimeError("Model not loaded")

    speech = ref_speech if ref_speech is not None else reference_speech
    transcript = ref_transcript or reference_transcript

    if speech is None:
        raise RuntimeError("No reference voice loaded. Set a reference voice first.")

    chunks = []
    for chunk in model.inference_zero_shot(text, transcript, speech):
        chunks.append(chunk["tts_speech"])

    if not chunks:
        return b""

    full_audio = torch.cat(chunks, dim=1)
    audio_np = full_audio.squeeze().cpu().numpy().astype(np.float32)

    # Convert float32 [-1, 1] to int16 PCM
    pcm = (audio_np * 32767).clip(-32768, 32767).astype(np.int16)

    # Build WAV in memory
    buf = io.BytesIO()
    num_samples = len(pcm)
    data_size = num_samples * 2
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<IHHIIHH", 16, 1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(pcm.tobytes())
    return buf.getvalue()


def synthesize_instruct(text: str, instruct: str, ref_speech=None) -> bytes:
    """Synthesize text with emotional/style instructions via inference_instruct2.

    The instruct parameter controls voice tone, emotion, speed etc.
    Examples: "Speak with excitement and energy", "A calm, soothing narrator voice"
    """
    if not model:
        raise RuntimeError("Model not loaded")

    speech = ref_speech if ref_speech is not None else reference_speech
    if speech is None:
        raise RuntimeError("No reference voice loaded")

    # Ensure instruct ends with the required token
    if "<|endofprompt|>" not in instruct:
        instruct = instruct + "<|endofprompt|>"

    if not hasattr(model, 'inference_instruct2'):
        logger.warning("Model does not support inference_instruct2, falling back to zero_shot")
        return synthesize(text)

    chunks = []
    for chunk in model.inference_instruct2(text, instruct, speech):
        chunks.append(chunk["tts_speech"])

    if not chunks:
        return b""

    full_audio = torch.cat(chunks, dim=1)
    audio_np = full_audio.squeeze().cpu().numpy().astype(np.float32)

    pcm = (audio_np * 32767).clip(-32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    num_samples = len(pcm)
    data_size = num_samples * 2
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<IHHIIHH", 16, 1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(pcm.tobytes())
    return buf.getvalue()


def create_app():
    from fastapi import FastAPI, Request
    from fastapi.responses import Response, JSONResponse

    app = FastAPI(title="CosyVoice TTS Server")

    @app.get("/tts/health")
    async def health():
        return {
            "status": "ok" if model else "loading",
            "has_reference": reference_speech is not None,
            "sample_rate": SAMPLE_RATE,
        }

    @app.post("/tts/synthesize")
    async def tts_synthesize(request: Request):
        data = await request.json()
        text = data.get("text", "").strip()
        if not text:
            return JSONResponse({"error": "No text provided"}, status_code=400)

        try:
            start = time.time()
            wav_bytes = synthesize(text)
            elapsed = time.time() - start
            logger.info(f"Synthesized {len(text)} chars in {elapsed:.2f}s ({len(wav_bytes)} bytes)")
            return Response(content=wav_bytes, media_type="audio/wav")
        except Exception as e:
            logger.error(f"Synthesis error: {e}")
            return JSONResponse({"error": str(e)}, status_code=500)

    @app.post("/tts/synthesize-instruct")
    async def tts_synthesize_instruct(request: Request):
        """Synthesize with emotional/style instructions.

        Body: {"text": "...", "instruct": "Speak with warm excitement"}
        The instruct text controls voice emotion, speed, style etc.
        """
        data = await request.json()
        text = data.get("text", "").strip()
        instruct = data.get("instruct", "").strip()
        if not text:
            return JSONResponse({"error": "No text provided"}, status_code=400)
        if not instruct:
            # Fall back to normal synthesis if no instruct
            return await tts_synthesize(request)

        try:
            start = time.time()
            wav_bytes = synthesize_instruct(text, instruct)
            elapsed = time.time() - start
            logger.info(f"Instruct synth {len(text)} chars ({instruct[:50]}) in {elapsed:.2f}s ({len(wav_bytes)} bytes)")
            return Response(content=wav_bytes, media_type="audio/wav")
        except Exception as e:
            logger.error(f"Instruct synthesis error: {e}, falling back to zero_shot")
            try:
                wav_bytes = synthesize(text)
                return Response(content=wav_bytes, media_type="audio/wav")
            except Exception as e2:
                return JSONResponse({"error": str(e2)}, status_code=500)

    @app.post("/tts/set_voice")
    async def set_voice(request: Request):
        """Set the reference voice from a WAV file path + transcript."""
        data = await request.json()
        wav_path = data.get("wav_path", "")
        transcript = data.get("transcript", "")
        if not wav_path:
            return JSONResponse({"error": "No wav_path provided"}, status_code=400)
        # Ensure <|endofprompt|> token is present
        if transcript and "<|endofprompt|>" not in transcript:
            transcript = "<|endofprompt|>" + transcript
        ok = load_reference_voice(wav_path, transcript)
        if ok:
            return {"status": "ok", "wav_path": wav_path}
        return JSONResponse({"error": f"Failed to load {wav_path}"}, status_code=404)

    @app.get("/tts/voices")
    async def list_voices():
        """List available voices from the ears_dataset."""
        ears_dir = os.path.join(COSYVOICE_DIR, "ears_dataset")
        voices = []
        if os.path.isdir(ears_dir):
            stats_path = os.path.join(ears_dir, "speaker_statistics.json")
            stats = {}
            if os.path.isfile(stats_path):
                import json
                with open(stats_path, "r") as f:
                    stats = json.load(f)
            for speaker in sorted(os.listdir(ears_dir)):
                speaker_dir = os.path.join(ears_dir, speaker)
                if not os.path.isdir(speaker_dir):
                    continue
                wavs = [f for f in os.listdir(speaker_dir) if f.endswith(".wav")]
                info = stats.get(speaker, {})
                voices.append({
                    "id": speaker,
                    "gender": info.get("gender", "unknown"),
                    "age": info.get("age", "unknown"),
                    "language": info.get("native language", "unknown"),
                    "samples": len(wavs),
                })
        # Also include amina_reference if it exists
        amina_ref = os.path.join(COSYVOICE_DIR, "amina_reference.wav")
        if os.path.isfile(amina_ref):
            voices.append({
                "id": "amina",
                "gender": "female",
                "age": "30",
                "language": "custom",
                "samples": 1,
            })
        return {"voices": voices}

    return app


def main():
    parser = argparse.ArgumentParser(description="CosyVoice TTS Server")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=8999)
    parser.add_argument("--ref-wav", default=None, help="Path to reference voice WAV")
    parser.add_argument("--ref-transcript", default=None, help="Transcript of reference WAV")
    args = parser.parse_args()

    load_model()

    # Load default reference voice if provided
    if args.ref_wav:
        transcript = args.ref_transcript or ""
        # CosyVoice 3.0 requires <|endofprompt|> token in the prompt_text
        if "<|endofprompt|>" not in transcript:
            transcript = "<|endofprompt|>" + transcript
        load_reference_voice(args.ref_wav, transcript)
    else:
        # Try default voice from ears_dataset, fall back to amina_reference.wav
        # Prefer p014 (female American English) over alphabetical p001 (male German)
        PREFERRED_DEFAULT = "p014"
        ears_dir = os.path.join(COSYVOICE_DIR, "ears_dataset")
        default_voice_loaded = False
        if os.path.isdir(ears_dir):
            # Load transcript from transcripts.json if available
            transcript_text = None
            transcripts_file = os.path.join(ears_dir, "transcripts.json")
            if os.path.isfile(transcripts_file):
                try:
                    with open(transcripts_file, "r") as f:
                        ts = json.load(f)
                    transcript_text = ts.get("emo_neutral_sentences")
                except Exception:
                    pass

            # Use only the first sentence to prevent prompt text leaking
            short_transcript = transcript_text.split(". ")[0] + "." if transcript_text else "That wall in the living room is white."
            transcript = f"<|endofprompt|>{short_transcript}"

            # Try preferred speaker first (p014), then fall back to first available
            preferred_wav = os.path.join(ears_dir, PREFERRED_DEFAULT, "emo_neutral_sentences.wav")
            if os.path.isfile(preferred_wav):
                default_voice_loaded = load_reference_voice(preferred_wav, transcript)
                if default_voice_loaded:
                    logger.info(f"Default voice loaded from ears_dataset/{PREFERRED_DEFAULT}")
            else:
                for speaker in sorted(os.listdir(ears_dir)):
                    speaker_dir = os.path.join(ears_dir, speaker)
                    ref_wav = os.path.join(speaker_dir, "emo_neutral_sentences.wav")
                    if os.path.isfile(ref_wav):
                        default_voice_loaded = load_reference_voice(ref_wav, transcript)
                        if default_voice_loaded:
                            logger.info(f"Default voice loaded from ears_dataset/{speaker}")
                        break

        if not default_voice_loaded:
            default_ref = os.path.join(COSYVOICE_DIR, "amina_reference.wav")
            if os.path.isfile(default_ref):
                load_reference_voice(
                    default_ref,
                    "<|endofprompt|>That wall in the living room is white."
                )

    app = create_app()

    import uvicorn
    logger.info(f"Starting CosyVoice server on {args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
