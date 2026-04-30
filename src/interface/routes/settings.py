"""Settings, brain, and voice routes — extracted from server.py.

Covers: user settings GET/PUT, brain model listing/swap/reload,
voice listing and switching.
"""

import asyncio
import logging
import os
from pathlib import Path

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


# --- USER SETTINGS ---

@router.get("/api/settings/{user}")
def api_get_settings(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in _srv.PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    return {"user": user, "settings": _srv._load_user_settings(user)}


@router.put("/api/settings/{user}")
async def api_set_settings(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in _srv.PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    current = _srv._load_user_settings(user)
    for key in _srv._DEFAULT_SETTINGS:
        if key in data:
            current[key] = data[key]
    _srv._save_user_settings(user, current)
    return {"ok": True, "user": user, "settings": current}


# --- BRAIN MODEL ---

@router.get("/api/brain/models")
def api_list_brain_models(request: Request):
    """List available brain GGUF models for the model selector."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    return {"models": _srv.list_brain_models()}


@router.post("/api/brain/swap")
async def api_brain_swap(request: Request):
    """Hot-swap the brain model without logout/login.

    Body: {"model": "filename.gguf"}
    Unloads the current brain, frees VRAM, loads the new model.
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    if not _srv._deps:
        return {"error": "Services not ready"}

    data = await request.json()
    model_name = data.get("model", "").strip()
    if not model_name:
        return {"error": "Model filename required"}

    model_path = _srv._models_dir / model_name
    if not model_path.exists():
        return {"error": f"Model not found: {model_name}"}

    if any(pat in model_name for pat in _srv._VISION_MODEL_PATTERNS):
        return {"error": "Cannot use a vision model as brain"}

    current = _srv._load_user_settings(caller)
    current["brain_model"] = model_name
    _srv._save_user_settings(caller, current)

    try:
        from src.main_service import swap_brain_model
        await swap_brain_model(caller)
        return {"ok": True, "model": model_name}
    except Exception as e:
        logger.error(f"Brain swap failed: {e}")
        return {"error": f"Brain swap failed: {e}"}


@router.post("/api/brain/reload")
async def api_brain_reload(request: Request):
    """Reload the current user's brain model (re-swap to the same configured model).

    Called by workspace.html when the user exits the workspace, so that Amina's
    main llama-cpp-python brain is reloaded after llama-server has been in use.
    Returns immediately — the reload runs as a background task.
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    try:
        from src.main_service import swap_brain_model
        asyncio.create_task(swap_brain_model(caller))
        return {"ok": True, "message": "Brain reload queued"}
    except Exception as e:
        logger.error(f"Brain reload failed: {e}")
        return {"error": f"Brain reload failed: {e}"}


# --- VOICE PICKER ---

@router.get("/api/voices")
def api_list_voices(request: Request):
    """Proxy to CosyVoice /tts/voices endpoint — lists available voices."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    from src.tools.cosyvoice_manager import CosyVoiceManager
    url = CosyVoiceManager.get_url()
    try:
        import requests as rq
        resp = rq.get(f"{url}/tts/voices", timeout=5)
        if resp.status_code == 200:
            return resp.json()
        return {"voices": [], "error": f"CosyVoice returned {resp.status_code}"}
    except Exception:
        return {"voices": [], "error": "CosyVoice server not reachable"}


@router.post("/api/voice/switch")
async def api_switch_voice(request: Request):
    """Switch the active TTS voice.

    Body: {"voice_id": "p014"}
    Calls CosyVoice /tts/set_voice with the correct WAV path and transcript.
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    data = await request.json()
    voice_id = data.get("voice_id", "").strip()
    if not voice_id:
        return {"error": "No voice_id provided"}

    from src.tools.cosyvoice_manager import CosyVoiceManager
    cosyvoice_dir = Path(__file__).parent.parent.parent.parent / "models" / "CosyVoice"
    url = CosyVoiceManager.get_url()

    if voice_id == "amina":
        wav_path = str(cosyvoice_dir / "amina_reference.wav")
        transcript = "<|endofprompt|>That wall in the living room is white."
    else:
        speaker_dir = cosyvoice_dir / "ears_dataset" / voice_id
        wav_path = str(speaker_dir / "emo_neutral_sentences.wav")
        if not os.path.isfile(wav_path):
            wav_path = str(speaker_dir / "rainbow_01_regular.wav")
        if not os.path.isfile(wav_path):
            return {"error": f"Voice {voice_id} not found"}
        transcript = "<|endofprompt|>That wall in the living room is white."
        transcripts_file = cosyvoice_dir / "ears_dataset" / "transcripts.json"
        if transcripts_file.is_file():
            try:
                import json as _json
                with open(transcripts_file, "r", encoding="utf-8") as f:
                    transcripts = _json.load(f)
                ref_key = "emo_neutral_sentences" if "emo_neutral_sentences" in wav_path else "rainbow_01_regular"
                t = transcripts.get(ref_key)
                if t:
                    first_sentence = t.split(". ")[0] + "."
                    transcript = f"<|endofprompt|>{first_sentence}"
            except Exception:
                pass

    try:
        import requests as rq
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(
            None, lambda: rq.post(f"{url}/tts/set_voice", json={"wav_path": wav_path, "transcript": transcript}, timeout=10)
        )
        if resp.status_code == 200:
            settings = _srv._load_user_settings(caller)
            settings["voice"] = voice_id
            _srv._save_user_settings(caller, settings)
            return {"ok": True, "voice": voice_id}
        return {"error": f"CosyVoice returned {resp.status_code}: {resp.text[:200]}"}
    except Exception as e:
        return {"error": f"Failed to switch voice: {e}"}
