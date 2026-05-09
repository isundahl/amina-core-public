import io
import json
import os
import torch
import numpy as np
import soundfile as sf
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from typing import Optional
from pydantic import BaseModel
from omnivoice import OmniVoice

app = FastAPI(title="Amina TTS Engine")

CONFIG_DIR = Path(__file__).parent
VOICES_CONFIG = CONFIG_DIR / "voices_config.json"
EARS_DIR = CONFIG_DIR / "ears_dataset"

MODEL = None
ACTIVE_VOICE = "amina"
VOICE_CACHE = {}
SPEECH_RATE = 1.0  # loaded from voices_config.json at startup


def _load_voices_config() -> dict:
    if VOICES_CONFIG.is_file():
        with open(VOICES_CONFIG, encoding="utf-8") as f:
            return json.load(f)
    return {"default_voice": "amina", "ears_transcript": "", "custom_voices": {}}


def _list_all_voices(config: dict) -> dict:
    """Return {voice_id: {wav, transcript}} for all available voices."""
    voices = {}

    # Custom voices take precedence
    for vid, vdata in config.get("custom_voices", {}).items():
        wav = CONFIG_DIR / vdata["wav"]
        if wav.is_file():
            voices[vid] = {"wav": str(wav), "transcript": vdata.get("transcript", "")}

    # Auto-scan ears_dataset (p001-p109)
    ears_transcript = config.get("ears_transcript", "")
    if EARS_DIR.is_dir():
        for speaker in sorted(EARS_DIR.iterdir()):
            if speaker.is_dir() and speaker.name.startswith("p") and speaker.name not in voices:
                wav = speaker / "emo_neutral_sentences.wav"
                if wav.is_file():
                    voices[speaker.name] = {"wav": str(wav), "transcript": ears_transcript}

    return voices


@app.on_event("startup")
async def load_engine():
    global MODEL, ACTIVE_VOICE, VOICE_CACHE, SPEECH_RATE
    print("Initializing OmniVoice to RTX 5090 VRAM...")
    MODEL = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cuda:0", dtype=torch.float16)

    config = _load_voices_config()
    SPEECH_RATE = float(config.get("speech_rate", 1.0))
    print(f"Speech rate: {SPEECH_RATE}x")
    all_voices = _list_all_voices(config)
    default_voice = config.get("default_voice", "amina")

    voice_data = all_voices.get(default_voice) or (next(iter(all_voices.values())) if all_voices else None)
    if voice_data:
        VOICE_CACHE["current"] = MODEL.create_voice_clone_prompt(
            ref_audio=voice_data["wav"],
            ref_text=voice_data["transcript"],
        )
        ACTIVE_VOICE = default_voice
    else:
        print("WARNING: No reference voice found — voice cloning disabled.")

    # Warm-up pass to compile CUDA graphs
    _ = MODEL.generate("System online.", voice_clone_prompt=VOICE_CACHE.get("current"), num_step=16, speed=SPEECH_RATE)
    print("Amina TTS Engine Online and Warmed Up.")


class TTSRequest(BaseModel):
    text: str
    speed: Optional[float] = None  # overrides voices_config speech_rate if set


class VoiceSetRequest(BaseModel):
    voice_id: str


@app.get("/health")
async def health():
    return {"status": "ok", "voice": ACTIVE_VOICE, "model_loaded": MODEL is not None, "speech_rate": SPEECH_RATE}


@app.get("/voices")
async def list_voices():
    config = _load_voices_config()
    all_voices = _list_all_voices(config)
    custom_voices = config.get("custom_voices", {})
    speakers = config.get("speakers", {})
    voice_list = []
    for vid, v in all_voices.items():
        if vid in custom_voices:
            description = custom_voices[vid].get("description")
        elif vid in speakers:
            description = speakers[vid].get("description")
        else:
            description = None
        voice_list.append({"id": vid, "wav": v["wav"], "description": description})
    return {"voices": voice_list, "active": ACTIVE_VOICE}


@app.post("/set_voice")
async def set_voice(request: VoiceSetRequest):
    global ACTIVE_VOICE, VOICE_CACHE
    if MODEL is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    config = _load_voices_config()
    all_voices = _list_all_voices(config)

    if request.voice_id not in all_voices:
        raise HTTPException(status_code=404, detail=f"Voice '{request.voice_id}' not found")

    voice_data = all_voices[request.voice_id]
    VOICE_CACHE["current"] = MODEL.create_voice_clone_prompt(
        ref_audio=voice_data["wav"],
        ref_text=voice_data["transcript"],
    )
    ACTIVE_VOICE = request.voice_id
    return {"ok": True, "voice": ACTIVE_VOICE}


@app.post("/generate")
async def generate_speech(request: TTSRequest):
    if MODEL is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    effective_speed = request.speed if request.speed is not None else SPEECH_RATE
    with torch.inference_mode():
        audio = MODEL.generate(
            text=request.text,
            voice_clone_prompt=VOICE_CACHE.get("current"),
            num_step=16,
            speed=effective_speed,
        )

    # Convert to 16-bit PCM for broad client compatibility
    audio_int16 = (np.clip(audio[0], -1.0, 1.0) * 32767).astype(np.int16)
    buffer = io.BytesIO()
    sf.write(buffer, audio_int16, 24000, format="WAV", subtype="PCM_16")
    return Response(content=buffer.getvalue(), media_type="audio/wav")
