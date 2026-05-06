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
    """Proxy to OmniVoice /voices endpoint — lists available voices."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    from src.tools.omnivoice_manager import OmniVoiceManager
    url = OmniVoiceManager.get_url()
    try:
        import requests as rq
        resp = rq.get(f"{url}/voices", timeout=5)
        if resp.status_code == 200:
            return resp.json()
        return {"voices": [], "error": f"OmniVoice returned {resp.status_code}"}
    except Exception:
        return {"voices": [], "error": "OmniVoice server not reachable"}


@router.post("/api/voice/switch")
async def api_switch_voice(request: Request):
    """Switch the active TTS voice.

    Body: {"voice_id": "p014"}
    Calls OmniVoice /set_voice with the voice_id.
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    data = await request.json()
    voice_id = data.get("voice_id", "").strip()
    if not voice_id:
        return {"error": "No voice_id provided"}

    from src.tools.omnivoice_manager import OmniVoiceManager
    url = OmniVoiceManager.get_url()

    try:
        import requests as rq
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(
            None, lambda: rq.post(f"{url}/set_voice", json={"voice_id": voice_id}, timeout=30)
        )
        if resp.status_code == 200:
            settings = _srv._load_user_settings(caller)
            settings["voice"] = voice_id
            _srv._save_user_settings(caller, settings)
            return {"ok": True, "voice": voice_id}
        return {"error": f"OmniVoice returned {resp.status_code}: {resp.text[:200]}"}
    except Exception as e:
        return {"error": f"Failed to switch voice: {e}"}
