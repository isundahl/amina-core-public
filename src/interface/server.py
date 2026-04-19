from fastapi import FastAPI, WebSocket, Request
from starlette.websockets import WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from typing import Set, Dict
import json
import logging
import os
import sys
import asyncio
import datetime
import time
import uuid
import re
import shutil

from src.utils.user_paths import (
    get_user_images_dir, get_user_videos_dir, resolve_media_path,
)

logger = logging.getLogger("Amina.Server")

# GC protection for fire-and-forget asyncio tasks
_background_tasks: set = set()


def _fire_and_forget(coro) -> asyncio.Task:
    """Create a GC-protected fire-and-forget task."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


def _clean_display_text(text: str) -> str:
    """Strip internal tags from text before sending to web clients.

    Removes <thinking>...</thinking> blocks, [TOOL]/[MUSIC] etc. tags,
    JSON/code blocks (LLM tool output), and <|im_start|>/<|im_end|> chat template tokens.
    """
    # Remove <thinking>...</thinking> and <think>...</think> blocks (including multiline)
    text = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', text, flags=re.DOTALL)
    # Remove any unpaired/orphan think tags
    text = re.sub(r'</?think(?:ing)?>', '', text)
    # Remove tool dispatch tags: [TOOL], [MUSIC], [COMPOSER], [GENERATE], [PLAYLIST], [IMAGE], [ATMOSPHERE], etc.
    text = re.sub(r'(?i)\[\s*(tool|music|atmosphere|search|schedule|media_share|vision|lighting|watch|composer|generate|playlist|image|video|email|desktop)\s*\]', '', text)
    # Remove fenced code blocks containing JSON objects/arrays — LLM tool output
    text = re.sub(r'```(?:json)?\s*[\{\[].*?[\}\]]\s*```', '', text, flags=re.DOTALL)
    # Remove chat template tokens leaked by LLM (chatml and harmony formats)
    text = re.sub(r'<\|im_start\|>.*?(?=<\|im_start\|>|\Z)', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|im_end\|>', '', text)
    text = re.sub(r'<\|start\|>.*?<\|end\|>', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|(start|end|message|channel)\|>', '', text)
    # Non-standard channel token variants (leaked by non-harmony models like Gemma)
    text = re.sub(r'<\|channel>.*?<channel\|>', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|channel>', '', text)
    text = re.sub(r'<channel\|>', '', text)
    # Clean up excess whitespace but preserve paragraph breaks
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

# Ensure we can import state.py from the same directory
sys.path.append(os.path.dirname(__file__))
from state import get_state, update_state

app = FastAPI()

# 1. ALLOW EXTERNAL DEVICES (Phone/Web)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

clients: Set[WebSocket] = set()
_last_card: dict | None = None

# --- SESSION MANAGEMENT (Multi-User Phase 1) ---
# Sessions: {token: {"user": str, "created": float}}
_sessions: Dict[str, dict] = {}
# Per-user WebSocket routing: {user: set(ws)}  — None key = unauthenticated
_user_clients: Dict[str | None, Set[WebSocket]] = {None: set()}
# Reverse lookup: {ws: user}
_ws_user: Dict[WebSocket, str | None] = {}
MAX_SESSIONS = 6  # 3 users x 2 devices each

def create_session(user: str) -> str:
    """Create a session token for a user. Allows multiple sessions per user.

    Multiple devices can be logged in as the same user simultaneously.
    Evicts oldest session (any user) only when at max capacity.
    """
    # Evict oldest if at max capacity
    while len(_sessions) >= MAX_SESSIONS:
        oldest_token = min(_sessions, key=lambda t: _sessions[t]["created"])
        del _sessions[oldest_token]
    token = uuid.uuid4().hex
    _sessions[token] = {"user": user, "created": time.time()}
    return token

def get_session_user(token: str | None) -> str | None:
    """Look up which user a session token belongs to."""
    if not token:
        return None
    info = _sessions.get(token)
    return info["user"] if info else None

def _get_request_user(request: Request) -> str | None:
    """Extract user from session token in request header or query param.

    Each device/browser must have its own valid session token.
    No fallback to _current_user — prevents stale tokens from inheriting
    another device's login (multi-user security fix).
    """
    token = request.headers.get("x-session-token") or request.query_params.get("session_token")
    return get_session_user(token)

# Global Hooks (Linked by main_service.py)
_input_queue = None
_transcriber_func = None
_memory_manager = None
_current_user = None
_service_state = "background"
_deps = None
_logout_callback = None  # async callback for transition_to_background

def _write_bytes(path: str, data: bytes):
    with open(path, "wb") as f:
        f.write(data)

def set_transcriber(func):
    global _transcriber_func
    _transcriber_func = func

def set_input_queue(queue):
    global _input_queue
    _input_queue = queue

def set_memory_manager(mgr):
    global _memory_manager
    _memory_manager = mgr

def set_current_user(user: str | None):
    global _current_user
    _current_user = user

def set_service_state_hook(state: str):
    global _service_state
    _service_state = state

def set_deps(deps: dict):
    global _deps
    _deps = deps

def set_logout_callback(func):
    global _logout_callback
    _logout_callback = func

# --- STATIC FILES SETUP ---
base_path = Path(__file__).parent
static_path = base_path / "static"
os.makedirs(static_path, exist_ok=True) 
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

sandbox_path = Path(__file__).parent.parent.parent / "data" / "sandbox"
os.makedirs(sandbox_path, exist_ok=True) 
app.mount("/sandbox", StaticFiles(directory=str(sandbox_path)), name="sandbox")

# --- TICKETS DATA ---
tickets_file = Path(__file__).parent.parent.parent / "data" / "tickets.json"

def _load_tickets():
    if not tickets_file.exists():
        return []
    try:
        with open(tickets_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def _save_tickets(tickets):
    os.makedirs(tickets_file.parent, exist_ok=True)
    with open(tickets_file, "w", encoding="utf-8") as f:
        json.dump(tickets, f, indent=2, ensure_ascii=False)

# --- HTML Page Routes (factory-registered) ---
# Map of route path(s) → HTML filename. Add new pages here.
_PAGE_ROUTES: list[tuple[list[str], str]] = [
    (["/"], "menu.html"),
    (["/chat"], "index.html"),
    (["/tickets"], "tickets.html"),
    (["/memory", "/settings"], "settings.html"),
    (["/workspace"], "workspace.html"),
    (["/live"], "live.html"),
    (["/vision"], "vision.html"),
    (["/personaplex"], "personaplex.html"),
    (["/image-studio"], "image_studio.html"),
    (["/leaderboard"], "leaderboard.html"),
    (["/music-studio"], "music_browser.html"),
    (["/story-studio"], "story_studio.html"),
    (["/playlist-studio"], "playlist_workshop.html"),
]

def _make_page_handler(html_filename: str):
    """Create a route handler that serves the given HTML file."""
    def handler():
        page_file = static_path / html_filename
        if not page_file.exists():
            return HTMLResponse(f"<h1>Error: {html_filename} not found.</h1>",
                                status_code=404)
        return HTMLResponse(page_file.read_text(encoding="utf-8"))
    return handler

for _routes, _filename in _PAGE_ROUTES:
    _handler = _make_page_handler(_filename)
    for _route in _routes:
        app.get(_route)(_handler)

@app.get("/api/auth/status")
def api_auth_status(request: Request):
    user = _get_request_user(request)
    active_chat = None
    if user and _deps and _deps.get("memory"):
        active_chat = _deps["memory"].get_active_chat_id()
    return {"logged_in": user is not None, "user": user, "active_chat": active_chat}

@app.post("/api/auth/login")
async def api_auth_login(request: Request):
    """Web login: authenticate with passphrase, get session token.

    Body: {"passphrase": "code 821"}
    Returns: {"ok": true, "user": "Ian", "session_token": "abc..."}
    """
    body = await request.json()
    passphrase = (body.get("passphrase") or "").lower().strip()
    if not passphrase:
        return {"ok": False, "error": "Passphrase required"}

    if not _deps or "user_registry" not in _deps:
        return {"ok": False, "error": "Auth system not ready"}

    matched_user = None
    for user, keywords in _deps["user_registry"].items():
        if all(k in passphrase for k in keywords):
            matched_user = user
            break

    if not matched_user:
        return {"ok": False, "error": "Invalid passphrase"}

    token = create_session(matched_user)

    # Also activate the main service if it's in background state
    if _input_queue and _service_state == "background":
        await _input_queue.put((passphrase, "text", matched_user))

    return {"ok": True, "user": matched_user, "session_token": token}

@app.post("/api/auth/logout")
async def api_auth_logout(request: Request):
    """Invalidate session and transition to background."""
    token = request.headers.get("x-session-token")
    if token and token in _sessions:
        del _sessions[token]

    # Unconditionally trigger the callback. main_service handles the logic.
    if _logout_callback:
        try:
            logger.info("Logout triggered: Executing background transition...")
            await _logout_callback()
        except Exception as e:
            logger.error(f"❌ Background transition during logout failed: {e}")

    return {"ok": True}

@app.get("/api/service/state")
def api_service_state():
    return {"state": _service_state, "user": _current_user}

@app.get("/api/service/vram")
def api_vram_check(service: str = ""):
    """Check VRAM availability, optionally for a specific service.

    Query params:
        service: optional service name (composer, image_gen, video_gen, personaplex, vision)
        needed_mb: optional custom VRAM requirement in MB

    Returns: {ok, free_mb, needed_mb, suggestions}
    """
    from src.main_service import check_vram_for_service
    from src.utils.vram_monitor import get_vram_free_mb
    if service:
        return check_vram_for_service(service)
    # No service specified — just report free VRAM
    free = get_vram_free_mb()
    return {"ok": True, "free_mb": free, "needed_mb": 0, "suggestions": []}

@app.get("/api/service/composer")
def api_composer_status():
    """Check if the composer (music generation) service is running."""
    if not _deps:
        return {"active": False}
    sm = _deps.get('service_manager')
    owner = sm.get_owner("composer") if sm else None
    return {"active": bool(_deps.get('composer')), "owner": owner}

@app.post("/api/service/composer")
async def api_composer_toggle(request: Request):
    """Launch or stop the composer service.

    Body: {"action": "launch"} or {"action": "stop"}
    """
    if not _input_queue:
        return {"error": "Queue not linked"}
    data = await request.json()
    action = data.get("action", "launch").lower()
    user = _get_request_user(request)
    if action in ("launch", "start", "enable"):
        await _input_queue.put(("System Override: Launch Composer", "text", user))
        return {"status": "launching"}
    elif action in ("stop", "disable", "shutdown"):
        await _input_queue.put(("System Override: Stop Composer", "text", user))
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'launch' or 'stop'."}

@app.get("/api/service/image_gen")
def api_image_gen_status():
    """Check if the image generation service is running."""
    if not _deps:
        return {"active": False}
    sm = _deps.get('service_manager')
    owner = sm.get_owner("image_gen") if sm else None
    return {"active": bool(_deps.get('image_gen')), "owner": owner}

@app.post("/api/service/image_gen")
async def api_image_gen_toggle(request: Request):
    """Launch or stop the image generation service.

    Body: {"action": "launch"} or {"action": "stop"}
    """
    if not _input_queue:
        return {"error": "Queue not linked"}
    data = await request.json()
    action = data.get("action", "launch").lower()
    user = _get_request_user(request)
    if action in ("launch", "start", "enable"):
        await _input_queue.put(("System Override: Launch Image", "text", user))
        return {"status": "launching"}
    elif action in ("stop", "disable", "shutdown"):
        await _input_queue.put(("System Override: Stop Image", "text", user))
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'launch' or 'stop'."}

# --- DESKTOP AGENT API ---
@app.get("/api/service/desktop_agent")
def api_desktop_agent_status():
    """Check if the desktop agent is running."""
    from src.tools.desktop_agent import is_agent_active
    return {"active": is_agent_active()}

@app.post("/api/service/desktop_agent")
async def api_desktop_agent_toggle(request: Request):
    """Start or stop the desktop agent.

    Body: {"action": "start", "goal": "..."} or {"action": "stop"}
    Protected users only, requires desktop_agent_enabled setting.
    """
    user = _get_request_user(request)
    if not user or user not in PROTECTED_USERS:
        return {"error": "Desktop agent is restricted to protected users."}

    settings = _load_user_settings(user)
    if not settings.get("desktop_agent_enabled", False):
        return {"error": "Desktop agent is not enabled. Enable it in Settings."}

    data = await request.json()
    action = data.get("action", "start").lower()

    if action in ("start", "launch"):
        goal = data.get("goal", "")
        if not goal:
            return {"error": "A goal is required to start the desktop agent."}
        max_steps = int(data.get("max_steps", 25))
        from src.tools.desktop_agent import start_desktop_agent, is_agent_active
        if is_agent_active():
            return {"error": "Desktop agent is already running."}
        if not _deps or not _deps.get("vision"):
            return {"error": "Vision model must be loaded first."}
        _fire_and_forget(start_desktop_agent(goal, _deps, user, max_steps))
        return {"status": "starting", "goal": goal}
    elif action in ("stop", "abort"):
        from src.tools.desktop_agent import stop_desktop_agent
        _fire_and_forget(stop_desktop_agent())
        return {"status": "stopping"}
    return {"error": "Invalid action. Use 'start' or 'stop'."}

# --- PERSONAPLEX (Voice-to-Voice) API ---
@app.get("/api/service/personaplex")
def api_personaplex_status():
    """Check PersonaPlex service status."""
    if not _deps:
        return {"active": False, "installed": False}
    pp = _deps.get('personaplex')
    if pp is None:
        from src.tools.personaplex_manager import PersonaPlexManager
        return {"active": False, "installed": PersonaPlexManager().installed, "ready": False}
    sm = _deps.get('service_manager')
    owner = sm.get_owner("personaplex") if sm else None
    return {
        "active": pp.running,
        "ready": pp.ready,
        "installed": pp.installed,
        "voices": pp.get_voices(),
        "owner": owner,
    }

@app.post("/api/service/personaplex")
async def api_personaplex_toggle(request: Request):
    """Launch or stop PersonaPlex voice-to-voice mode.

    Body: {"action": "launch"} or {"action": "stop"}
    Launching will unload brain + TTS to free VRAM for the 7B model.
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "launch").lower()

    sm = _deps.get('service_manager')
    if not sm:
        return {"error": "Service manager not available"}

    if action in ("launch", "start"):
        await sm.manage_service("personaplex", "enable", "text", user=user)
        pp = _deps.get('personaplex')
        if pp and pp.ready:
            return {"status": "running", "ready": True}
        elif pp and pp.running:
            return {"status": "starting", "ready": False}
        else:
            # Could be waiting for deload approval
            if sm._pending_requests:
                return {"status": "waiting_approval", "ready": False}
            return {"status": "failed", "ready": False}
    elif action in ("stop", "disable"):
        await sm.manage_service("personaplex", "stop", "text", user=user)
        return {"status": "stopped"}

    return {"error": "Invalid action. Use 'launch' or 'stop'."}

# --- SERVICE OWNERSHIP (Multi-user Phase 3) ---

@app.get("/api/service/owners")
def api_service_owners():
    """Get which user owns each VRAM-heavy service."""
    if not _deps:
        return {"owners": {}}
    sm = _deps.get('service_manager')
    if not sm:
        return {"owners": {}}
    return {"owners": sm.get_all_owners()}


@app.post("/api/service/deload-response")
async def api_deload_response(request: Request):
    """Owner responds to a deload request (approve/deny).

    Body: {"request_id": "abc123", "approved": true}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    sm = _deps.get('service_manager')
    if not sm:
        return {"error": "Service manager not available"}

    data = await request.json()
    request_id = data.get("request_id")
    approved = data.get("approved", False)

    if not request_id:
        return {"error": "request_id is required"}

    # Verify the responding user is the owner of the blocking service
    pending = sm._pending_requests.get(request_id)
    if not pending:
        return {"error": "Request not found or expired"}
    if pending["owner"] != user:
        return {"error": "Only the service owner can respond"}

    result = await sm.respond_to_deload(request_id, approved, source="text")
    return {"approved": approved, "executed": result}


async def _apply_voice_preference(user: str, cosyvoice_mgr):
    """Apply a user's saved voice preference to the running CosyVoice server.

    Called after CosyVoice starts to ensure the user hears their selected voice,
    not the default p014. Safe to call if no voice preference is saved.
    """
    try:
        settings = _load_user_settings(user)
        voice_id = settings.get("voice")
        if not voice_id:
            return
        from src.tools.cosyvoice_manager import CosyVoiceManager
        cosyvoice_dir = Path(__file__).parent.parent.parent / "models" / "CosyVoice"
        url = CosyVoiceManager.get_url()

        if voice_id == "amina":
            wav_path = str(cosyvoice_dir / "amina_reference.wav")
        else:
            wav_path = str(cosyvoice_dir / "ears_dataset" / voice_id / "emo_neutral_sentences.wav")
            if not os.path.isfile(wav_path):
                wav_path = str(cosyvoice_dir / "ears_dataset" / voice_id / "rainbow_01_regular.wav")
        if not os.path.isfile(wav_path):
            logger.warning(f"Voice preference WAV not found for {voice_id}")
            return

        # Resolve transcript
        ref_key = "emo_neutral_sentences" if "emo_neutral_sentences" in wav_path else "rainbow_01_regular"
        transcript = "<|endofprompt|>That wall in the living room is white."
        transcripts_file = cosyvoice_dir / "ears_dataset" / "transcripts.json"
        if transcripts_file.is_file():
            try:
                import json as _json
                with open(transcripts_file, "r", encoding="utf-8") as f:
                    transcripts = _json.load(f)
                t = transcripts.get(ref_key)
                if t:
                    first_sentence = t.split(". ")[0] + "."
                    transcript = f"<|endofprompt|>{first_sentence}"
            except Exception:
                pass

        import requests as rq
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(
            None, lambda: rq.post(f"{url}/tts/set_voice", json={"wav_path": wav_path, "transcript": transcript}, timeout=10)
        )
        if resp.status_code == 200:
            logger.info(f"Voice preference applied: {voice_id}")
        else:
            logger.warning(f"Failed to apply voice preference: {resp.status_code}")
    except Exception as e:
        logger.warning(f"Error applying voice preference: {e}")


@app.get("/api/service/tts")
def api_tts_status():
    """Check if TTS (CosyVoice) is running."""
    if not _deps:
        return {"active": False}
    mgr = _deps.get('cosyvoice_manager')
    return {"active": bool(mgr and mgr.running)}

@app.post("/api/service/tts")
async def api_tts_toggle(request: Request):
    """Start or stop the TTS service.

    Body: {"action": "start"} or {"action": "stop"}
    Also saves tts_enabled setting for the user.
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "start").lower()
    persist = data.get("persist", True)  # Save setting to disk (False = temporary toggle)

    if action in ("start", "launch", "enable"):
        mgr = _deps.get('cosyvoice_manager')
        if mgr and not mgr.running:
            settings = _load_user_settings(user)
            # Pass user's preferred voice so CosyVoice starts with it directly
            preferred_voice = settings.get("voice")
            await mgr.start(voice_id=preferred_voice)
            # Also apply via HTTP in case start() used a fallback voice
            if mgr.running:
                await _apply_voice_preference(user, mgr)
        if persist:
            settings = _load_user_settings(user)
            settings["tts_enabled"] = True
            _save_user_settings(user, settings)
        return {"active": bool(mgr and mgr.running)}
    elif action in ("stop", "disable"):
        mgr = _deps.get('cosyvoice_manager')
        if mgr and mgr.running:
            await mgr.stop()
        if persist:
            settings = _load_user_settings(user)
            settings["tts_enabled"] = False
            _save_user_settings(user, settings)
        return {"active": False}
    return {"error": "Invalid action. Use 'start' or 'stop'."}

@app.get("/api/service/stt")
def api_stt_status():
    """Check if STT (microphone/whisper) is active."""
    if not _deps:
        return {"active": False}
    mic = _deps.get('mic')
    return {"active": mic is not None and getattr(mic, '_running', True)}

@app.post("/api/service/stt")
async def api_stt_toggle(request: Request):
    """Start or stop the STT service.

    Body: {"action": "start"} or {"action": "stop"}
    Also saves stt_enabled setting for the user.
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    data = await request.json()
    action = data.get("action", "start").lower()
    persist = data.get("persist", True)  # Save setting to disk (False = temporary toggle)

    if action in ("start", "launch", "enable"):
        if not _deps.get('mic'):
            from src.inputs.microphone import MicrophoneListener
            from src.main_service import mic_producer_thread, _ensure_speaker_verifier
            _deps['mic'] = MicrophoneListener()
            _deps['mic'].last_amina_speech = ""
            # Lazy-load SpeakerVerifier (TitaNet) now that STT is needed
            verifier = _ensure_speaker_verifier()
            if verifier and verifier.enrolled:
                verifier.set_active_user(user)
                _deps['mic'].speaker_verifier = verifier
            # Start mic producer thread to feed INPUT_QUEUE
            import threading
            loop = asyncio.get_running_loop()
            threading.Thread(target=mic_producer_thread, args=(loop,), daemon=True).start()
        if persist:
            settings = _load_user_settings(user)
            settings["stt_enabled"] = True
            _save_user_settings(user, settings)
        return {"active": True}
    elif action in ("stop", "disable"):
        mic = _deps.get('mic')
        if mic:
            mic.stop()
            _deps['mic'] = None
        if persist:
            settings = _load_user_settings(user)
            settings["stt_enabled"] = False
            _save_user_settings(user, settings)
        return {"active": False}
    return {"error": "Invalid action. Use 'start' or 'stop'."}

@app.post("/api/service/personaplex/generate-prompts")
async def api_personaplex_generate_prompts(request: Request):
    """Generate persona prompts for PersonaPlex voice-to-voice mode.

    Body: {"style": "..."} or {"style": "random"}
    Returns: {"prompts": ["prompt1", "prompt2", "prompt3"]}

    Call this BEFORE launching PersonaPlex — uses the brain LLM to generate
    creative persona prompts. User picks/edits one, then launches PP with it.
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not loaded (cannot generate prompts after PP launch)"}

    data = await request.json()
    style = data.get("style", "").strip()

    if not style or style.lower() == "random":
        gen_prompt = (
            "Generate 3 diverse, creative persona prompts for a voice AI assistant. "
            "Each should define a distinct personality, speaking style, or character. "
            "Make them varied: one professional, one casual/fun, one unique/creative. "
            "Output ONLY 3 prompts, each on its own line, numbered 1-3. "
            "Each prompt should be 1-2 sentences describing how the AI should behave and speak."
        )
    else:
        gen_prompt = (
            f"Generate 3 persona prompts for a voice AI assistant with this style: '{style}'. "
            "Each should be a variation on the theme with slightly different personalities or approaches. "
            "Output ONLY 3 prompts, each on its own line, numbered 1-3. "
            "Each prompt should be 1-2 sentences describing how the AI should behave and speak."
        )

    try:
        raw = await brain.chat_text(
            [{"role": "system", "content": gen_prompt}],
            inject_persona=False
        )
        # Parse numbered lines
        lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
        prompts = []
        for line in lines:
            # Strip leading number + dot/paren
            cleaned = re.sub(r"^\d+[\.\)\-:\s]+", "", line).strip()
            if cleaned and len(cleaned) > 10:
                prompts.append(cleaned)
        if not prompts:
            prompts = [raw.strip()]
        return {"prompts": prompts[:4]}
    except Exception as e:
        logger.error(f"Failed to generate persona prompts: {e}")
        return {"error": str(e)}


# --- SCHEDULE API ---
@app.get("/api/schedule")
async def api_schedule_list(request: Request):
    """Get upcoming scheduled events."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _deps.get('scheduler')
    if not scheduler:
        return {"events": [], "summary": "Scheduler not available."}
    sorted_events = sorted(scheduler.cache, key=lambda x: x.get("time", ""))
    return {"events": sorted_events, "summary": scheduler.get_upcoming_summary(limit=10)}


@app.post("/api/schedule")
async def api_schedule_add(request: Request):
    """Add a scheduled event. Body: {subject, time, task_type?, repeat?, payload?}"""
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _deps.get('scheduler')
    if not scheduler:
        return {"error": "Scheduler not available"}
    body = await request.json()
    result = await scheduler.add_task(
        subject=body.get("subject", ""),
        time_str=body.get("time", ""),
        task_type=body.get("task_type", "reminder"),
        payload=body.get("payload", {}),
        repeat=body.get("repeat", "once"),
    )
    return {"result": result, "events": sorted(scheduler.cache, key=lambda x: x.get("time", ""))}


@app.delete("/api/schedule/{event_id}")
async def api_schedule_delete(event_id: str, request: Request):
    """Cancel a specific scheduled event by ID."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    scheduler = _deps.get('scheduler')
    if not scheduler:
        return {"error": "Scheduler not available"}
    result = await scheduler.cancel_task(subject_or_id=event_id)
    return {"result": result, "events": sorted(scheduler.cache, key=lambda x: x.get("time", ""))}


# --- VISION FRAME UPLOAD (for browser camera) ---
@app.post("/api/vision/frame")
async def api_vision_frame(request: Request):
    """Accept a JPEG frame from the browser camera and feed it to the vision watcher.

    Body: raw JPEG bytes (Content-Type: image/jpeg)
    Returns: {"ok": true} or {"description": "..."} if analysis produced a result.
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    watcher = _deps.get("vision_watcher")
    vision = _deps.get("vision")
    if not watcher or not vision:
        return {"error": "Vision system not available"}

    try:
        body = await request.body()
        if not body or len(body) < 100:
            return {"error": "No image data"}

        from PIL import Image
        import io
        image = Image.open(io.BytesIO(body)).convert("RGB")

        # Feed into change detection
        changed = watcher._has_changed(image)
        should_analyze = changed or watcher.mode == "active"

        if should_analyze and vision.vision_model:
            description = await watcher._analyze_frame(vision, image)
            if description and description != watcher._last_analysis:
                watcher._last_analysis = description
                import datetime, time as _time
                watcher._last_analysis_time = _time.time()
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                entry = description
                watcher._vision_history.append((ts, entry))
                if len(watcher._vision_history) > watcher.MAX_VISION_HISTORY:
                    watcher._vision_history = watcher._vision_history[-watcher.MAX_VISION_HISTORY:]

                context_lines = ["[Camera - Browser]"]
                for entry_ts, entry_desc in watcher._vision_history:
                    context_lines.append(f"[{entry_ts}] {entry_desc}")
                await watcher.memory.update_visual_context("\n".join(context_lines))

                await broadcast_event({"type": "vision_update", "description": description, "window": "Browser Camera", "timestamp": ts})
                return {"ok": True, "description": description}
        return {"ok": True}
    except Exception as e:
        logger.error(f"Vision frame error: {e}")
        return {"error": str(e)}


@app.post("/api/vision/screenshot")
async def api_vision_screenshot(request: Request):
    """Start or stop server-side screenshot capture for the vision page.

    Body: {"action": "start", "mode": "passive"|"active"} or {"action": "stop"}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if not _deps:
        return {"error": "Service not initialized"}

    watcher = _deps.get("vision_watcher")
    if not watcher:
        return {"error": "Vision watcher not available"}

    try:
        body = await request.json()
    except Exception:
        return {"error": "Invalid JSON body"}

    action = body.get("action", "start")
    if action == "start":
        mode = body.get("mode", "passive")
        # Auto-load VisionSystem if not yet loaded (needed for frame analysis)
        if not _deps.get("vision"):
            try:
                import src.tools.vision
                vision_model_path = None
                vision_mmproj_path = None
                settings = _load_user_settings(user)
                vision_mode = settings.get("vision_mode", "brain")
                if vision_mode == "brain":
                    vision_model_path, vision_mmproj_path = find_brain_mmproj(user)
                    if vision_mmproj_path:
                        logger.info(f"Vision auto-load: brain mode — using mmproj: {os.path.basename(vision_mmproj_path)}")
                    else:
                        logger.info("Vision auto-load: brain mode — no mmproj, using caption model")
                else:
                    logger.info("Vision auto-load: caption mode — using dedicated VL model")
                _deps['vision'] = src.tools.vision.VisionSystem(
                    model_path=vision_model_path,
                    mmproj_path=vision_mmproj_path,
                )
                logger.info("VisionSystem auto-loaded for screenshot mode")
            except Exception as e:
                logger.error(f"Failed to auto-load VisionSystem: {e}")
                return {"ok": True, "mode": mode, "source": "screen", "warning": "Vision model failed to load — screenshots captured but not analyzed"}
        await watcher.start(_deps, mode=mode, source="screen")
        return {"ok": True, "mode": mode, "source": "screen"}
    elif action == "stop":
        await watcher.stop()
        return {"ok": True, "stopped": True}
    else:
        return {"error": f"Unknown action: {action}"}


@app.websocket("/ws/personaplex")
async def ws_personaplex_proxy(ws: WebSocket):
    """WebSocket proxy to PersonaPlex with server-side Opus transcoding.

    Transcodes audio bidirectionally:
    - Browser→PP: raw PCM Int16 (24kHz mono) → Opus encode → PP
    - PP→Browser: Opus decode → raw PCM Int16 (24kHz mono) → Browser

    Protocol (browser↔proxy):
      0x00 = handshake (proxy→browser, signals ready)
      0x01 = PCM audio (bidirectional, Int16 LE 24kHz mono)
      0x02 = text token (proxy→browser, UTF-8)
      0x04 = reconnect (browser→proxy, JSON: {voice, prompt, seed})

    Query params: voice_prompt, text_prompt, seed (initial connection).
    """
    # Auth check
    token = ws.query_params.get("session_token")
    ws_user = get_session_user(token)
    if not ws_user:
        await ws.close(code=4001, reason="Not authenticated")
        return

    # Check PersonaPlex is running
    pp = _deps.get('personaplex') if _deps else None
    if not pp or not pp.ready:
        await ws.accept()
        await ws.send_json({"error": "PersonaPlex not running. Launch it first."})
        await ws.close()
        return

    await ws.accept()

    # Initial connection params
    voice = ws.query_params.get("voice_prompt", "NATF2.pt")
    text_prompt = ws.query_params.get("text_prompt", "You enjoy having a good conversation.")
    seed = ws.query_params.get("seed", "-1")

    from src.tools.personaplex_manager import PERSONAPLEX_HOST, PERSONAPLEX_PORT
    import urllib.parse

    # Opus codec for transcoding (browser: raw PCM/Opus, moshi: OGG/Opus streams)
    opus_encoder = None
    opus_decoder = None
    ogg_writer = None
    ogg_reader = None
    try:
        from src.tools.opus_codec import OpusEncoder, OpusDecoder, OggOpusWriter, OggOpusReader
        opus_decoder = OpusDecoder(24000, 1)
        opus_encoder = OpusEncoder(24000, 1)
        ogg_writer = OggOpusWriter(24000, 1, opus_encoder.frame_size)
        ogg_reader = OggOpusReader()
        logger.info("Opus transcoding enabled for PersonaPlex proxy (OGG/Opus)")
    except Exception as e:
        logger.warning(f"Opus codec unavailable, falling back to passthrough: {e}")

    import aiohttp as aio_http

    async def _run_upstream_session(voice_p, text_p, seed_p):
        """Connect to PersonaPlex and proxy with OGG/Opus transcoding.

        Browser sends raw PCM Int16 (24kHz mono). Moshi expects OGG/Opus streams.
        - Browser → Moshi: PCM → raw Opus → OGG/Opus wrapper → send as 0x01+ogg_bytes
        - Moshi → Browser: 0x01+ogg_bytes → extract raw Opus → decode to PCM → send as 0x01+pcm
        """
        nonlocal ogg_writer, ogg_reader

        params = urllib.parse.urlencode({
            "voice_prompt": voice_p,
            "text_prompt": text_p,
            "seed": seed_p,
        })
        upstream_url = f"ws://{PERSONAPLEX_HOST}:{PERSONAPLEX_PORT}/api/chat?{params}"
        logger.info(f"PP proxy: connecting to {upstream_url}")

        # Fresh OGG state for each session
        if ogg_writer is not None:
            from src.tools.opus_codec import OggOpusWriter, OggOpusReader
            ogg_writer = OggOpusWriter(24000, 1, opus_encoder.frame_size if opus_encoder else 960)
            ogg_reader = OggOpusReader()

        async with aio_http.ClientSession() as session:
            async with session.ws_connect(upstream_url) as upstream_ws:
                logger.info("PP proxy: upstream connection established, waiting for handshake...")
                reconnect_event = asyncio.Event()
                reconnect_params = {}
                ogg_headers_sent = False

                # PCM reframing buffer: browser sends 1024 samples per chunk
                # (power-of-2 required by Web Audio ScriptProcessorNode) but
                # Opus requires specific frame sizes (960 samples = 40ms at 24kHz).
                # Accumulate PCM and drain in 960-sample (1920-byte) chunks.
                pcm_buffer = bytearray()
                opus_frame_bytes = opus_encoder.frame_size * 2 if opus_encoder else 1920  # Int16 = 2 bytes/sample

                # Audio flow counters for diagnostics
                frames_sent_to_pp = 0
                frames_recv_from_pp = 0
                encode_errors = 0
                decode_errors = 0

                async def client_to_upstream():
                    """Forward audio from browser (PCM) to PersonaPlex (OGG/Opus)."""
                    nonlocal pcm_buffer, frames_sent_to_pp, encode_errors, ogg_headers_sent
                    try:
                        while True:
                            data = await ws.receive()
                            if data.get("type") == "websocket.disconnect":
                                logger.info(f"PP proxy: browser disconnected (sent {frames_sent_to_pp} frames to PP)")
                                break
                            if "bytes" in data:
                                raw = data["bytes"]
                                if len(raw) < 2:
                                    continue
                                kind = raw[0]
                                payload = raw[1:]

                                if kind == 0x01 and opus_encoder:
                                    # Send OGG headers on first audio frame
                                    if not ogg_headers_sent and ogg_writer:
                                        await upstream_ws.send_bytes(b"\x01" + ogg_writer.get_headers())
                                        ogg_headers_sent = True
                                        logger.info("PP proxy: sent OGG/Opus headers to PP")

                                    # PCM from browser -> buffer -> encode to Opus -> wrap in OGG -> send
                                    pcm_buffer.extend(payload)
                                    while len(pcm_buffer) >= opus_frame_bytes:
                                        frame = bytes(pcm_buffer[:opus_frame_bytes])
                                        del pcm_buffer[:opus_frame_bytes]
                                        opus_pkt = opus_encoder.encode(frame)
                                        if opus_pkt:
                                            if ogg_writer:
                                                # Wrap raw Opus packet in OGG page for moshi
                                                ogg_page = ogg_writer.write_packet(opus_pkt)
                                                await upstream_ws.send_bytes(b"\x01" + ogg_page)
                                            else:
                                                # Fallback: raw Opus (won't work with sphn but better than nothing)
                                                await upstream_ws.send_bytes(b"\x01" + opus_pkt)
                                            frames_sent_to_pp += 1
                                            if frames_sent_to_pp == 1:
                                                logger.info("PP proxy: first audio frame sent to PP")
                                        else:
                                            encode_errors += 1
                                            if encode_errors <= 3:
                                                logger.warning(f"PP proxy: Opus encode returned empty (frame {encode_errors})")
                                elif kind == 0x04:
                                    # Reconnect request with new params
                                    try:
                                        import json
                                        params_data = json.loads(payload.decode("utf-8"))
                                        reconnect_params.update(params_data)
                                        reconnect_event.set()
                                    except Exception:
                                        pass
                                    return  # Exit to trigger reconnect
                                else:
                                    # Passthrough (fallback)
                                    await upstream_ws.send_bytes(raw)
                    except WebSocketDisconnect:
                        logger.info(f"PP proxy: browser WebSocket disconnected (sent {frames_sent_to_pp} frames)")
                    except Exception as e:
                        logger.error(f"PP proxy: client_to_upstream error: {e}")

                async def upstream_to_client():
                    """Forward audio from PersonaPlex (OGG/Opus) to browser (PCM)."""
                    nonlocal frames_recv_from_pp, decode_errors
                    try:
                        async for msg in upstream_ws:
                            if msg.type == aio_http.WSMsgType.BINARY:
                                raw = msg.data
                                if len(raw) < 1:
                                    continue
                                kind = raw[0]

                                if kind == 0x01 and opus_decoder and ogg_reader:
                                    # OGG/Opus from PP -> extract raw Opus packets -> decode to PCM
                                    ogg_bytes = raw[1:]
                                    opus_packets = ogg_reader.feed(ogg_bytes)
                                    for opus_pkt in opus_packets:
                                        pcm = opus_decoder.decode(opus_pkt)
                                        if pcm:
                                            await ws.send_bytes(b"\x01" + pcm)
                                            frames_recv_from_pp += 1
                                            if frames_recv_from_pp == 1:
                                                logger.info("PP proxy: first audio frame received from PP")
                                        else:
                                            decode_errors += 1
                                            if decode_errors <= 3:
                                                logger.warning(f"PP proxy: Opus decode failed on extracted packet ({len(opus_pkt)} bytes)")
                                elif kind == 0x00:
                                    # Handshake — forward as-is
                                    logger.info("PP proxy: received handshake from PP, forwarding to browser")
                                    await ws.send_bytes(raw)
                                elif kind == 0x02:
                                    # Text token — forward as-is
                                    await ws.send_bytes(raw)
                                else:
                                    await ws.send_bytes(raw)
                            elif msg.type == aio_http.WSMsgType.TEXT:
                                await ws.send_text(msg.data)
                            elif msg.type in (aio_http.WSMsgType.CLOSE,
                                              aio_http.WSMsgType.CLOSED,
                                              aio_http.WSMsgType.ERROR):
                                logger.info(f"PP proxy: upstream closed (type={msg.type})")
                                break
                        else:
                            logger.info("PP proxy: upstream message loop ended normally")
                    except Exception as e:
                        logger.error(f"PP proxy: upstream_to_client error: {e}")

                tasks = [
                    asyncio.create_task(client_to_upstream()),
                    asyncio.create_task(upstream_to_client()),
                ]
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                # Log which task completed first, with audio flow stats
                for t in done:
                    logger.info(f"PP proxy: task completed: {t.get_name()}, result={t.exception() or 'ok'}")
                logger.info(f"PP proxy: audio stats: sent={frames_sent_to_pp} recv={frames_recv_from_pp} enc_err={encode_errors} dec_err={decode_errors}")
                for t in pending:
                    t.cancel()

                return reconnect_event.is_set(), reconnect_params

    try:
        # Main loop: supports reconnect for prompt switching
        current_voice = voice
        current_prompt = text_prompt
        current_seed = seed

        while True:
            should_reconnect, new_params = await _run_upstream_session(
                current_voice, current_prompt, current_seed
            )
            if not should_reconnect:
                break
            # Apply new params and reconnect
            current_voice = new_params.get("voice", current_voice)
            current_prompt = new_params.get("prompt", current_prompt)
            current_seed = new_params.get("seed", current_seed)
            logger.info(f"PersonaPlex reconnecting with new prompt (voice={current_voice})")
            # Notify browser that reconnect is in progress
            try:
                await ws.send_json({"type": "reconnecting"})
            except Exception:
                break

    except aio_http.ClientError as e:
        logger.error(f"PersonaPlex proxy error: {e}")
        try:
            await ws.send_json({"error": f"Cannot connect to PersonaPlex: {e}"})
        except Exception:
            pass
    except Exception as e:
        logger.error(f"PersonaPlex proxy error: {e}")
    finally:
        # Cleanup codecs
        if opus_decoder:
            opus_decoder.destroy()
        if opus_encoder:
            opus_encoder.destroy()
        try:
            await ws.close()
        except Exception:
            pass

# --- STATE API ---
@app.get("/api/state")
def api_get_state():
    s = get_state()
    return {"enabled": s.enabled, "mic_source": s.mic_source, "talkative": s.talkative}

@app.post("/api/state")
def api_update_state(payload: dict):
    if "talkative" in payload:
        try:
            t = float(payload["talkative"])
            payload["talkative"] = max(0.0, min(1.0, t))
        except Exception:
            payload.pop("talkative", None)
    if "mic_source" in payload:
        if payload["mic_source"] not in ("pc", "phone"):
            payload.pop("mic_source", None)
    if "enabled" in payload:
        payload["enabled"] = bool(payload["enabled"])

    update_state(**payload)
    s = get_state()
    return {"ok": True, "enabled": s.enabled, "mic_source": s.mic_source, "talkative": s.talkative}

# --- WEBSOCKET ENDPOINT ---
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)

    # Extract session from query param: /ws?session_token=abc
    token = ws.query_params.get("session_token")
    ws_user = get_session_user(token)
    _ws_user[ws] = ws_user
    # Register in per-user client set
    if ws_user not in _user_clients:
        _user_clients[ws_user] = set()
    _user_clients[ws_user].add(ws)

    try:
        if _last_card:
            await ws.send_json(_last_card)

        while True:
            data = await ws.receive()

            # Check for disconnect
            if data.get("type") == "websocket.disconnect":
                break

            # A. HANDLE AUDIO (Web Mic)
            if "bytes" in data:
                audio_bytes = data["bytes"]
                if _transcriber_func and _input_queue:
                    # Save to temp file for Whisper (run sync I/O off event loop)
                    temp_filename = "temp_web_audio.webm"
                    await asyncio.to_thread(_write_bytes, temp_filename, audio_bytes)

                    # Call the bridge function (Runs on RTX 5090)
                    text = await _transcriber_func(temp_filename)

                    if text:
                        await _input_queue.put((text, "web_voice", ws_user))
                        await push_chat_event(f"You: {text}", user=ws_user)

            # B. HANDLE TEXT
            if "text" in data:
                pass

    except WebSocketDisconnect:
        pass  # Client disconnected normally
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        clients.discard(ws)
        user_set = _user_clients.get(ws_user)
        if user_set:
            user_set.discard(ws)
        _ws_user.pop(ws, None)

# --- PUSH FUNCTIONS ---
def _get_target_clients(user: str | None = None) -> list:
    """Get WebSocket clients to send to. If user is specified, only that user's
    connections. Otherwise, broadcast to all connected clients."""
    if user is not None:
        return list(_user_clients.get(user, set()))
    return list(clients)

def _cleanup_dead(dead: list):
    """Remove dead WebSocket connections from all tracking structures."""
    for c in dead:
        clients.discard(c)
        ws_u = _ws_user.pop(c, None)
        user_set = _user_clients.get(ws_u)
        if user_set:
            user_set.discard(c)

async def _ws_send(user: str | None, sender):
    """Core WebSocket send loop — calls sender(client) for each target, cleans dead."""
    dead = []
    for c in _get_target_clients(user):
        try: await sender(c)
        except Exception: dead.append(c)
    _cleanup_dead(dead)

async def broadcast_event(payload: dict, user: str | None = None):
    await _ws_send(user, lambda c: c.send_json(payload))

async def push_card(title: str, bullets: list[str], user: str | None = None):
    global _last_card
    bullets = [_clean_display_text(b) for b in bullets]
    payload = {"title": title, "bullets": bullets}
    _last_card = payload
    await broadcast_event(payload, user)

async def push_chat_event(text: str, user: str | None = None):
    clean = _clean_display_text(text)
    if not clean:
        return
    await broadcast_event({"type": "chat", "text": clean}, user)

async def push_audio_chunk(audio_bytes: bytes, user: str | None = None):
    await _ws_send(user, lambda c: c.send_bytes(audio_bytes))

async def push_agent_state(state: str, message: str, user: str | None = None):
    """Updates the UI badge (idle, active, testing, complete)."""
    await broadcast_event({"type": "agent_state", "state": state, "message": message}, user)

async def push_agent_plan(plan_text: str, user: str | None = None):
    """Pushes Amina's internal reasoning/checklist."""
    await broadcast_event({"type": "agent_plan", "plan_text": plan_text}, user)

async def push_render_subpage(url_path: str, html_content: str, user: str | None = None):
    """Pipes the raw HTML to the iframe and provides the direct routing URL."""
    await broadcast_event({
        "type": "render_subpage", 
        "url": url_path, 
        "html_content": html_content
    }, user)

async def push_agent_vision(image_filename: str, user: str | None = None):
    """Routes the Playwright screenshot to the vision tab."""
    # Maps to the /sandbox static mount we just created
    url = f"/sandbox/{image_filename}"
    await broadcast_event({"type": "agent_vision", "image_url": url}, user)

# --- TICKETS API ---
@app.get("/api/tickets")
def api_get_tickets():
    return _load_tickets()

@app.post("/api/tickets")
async def api_create_ticket(request: Request):
    data = await request.json()
    title = data.get("title", "").strip()
    if not title:
        return {"error": "Title is required"}

    ticket = {
        "id": uuid.uuid4().hex[:8],
        "title": title,
        "description": data.get("description", "").strip(),
        "priority": data.get("priority", "medium"),
        "status": "open",
        "author": data.get("author", "Anonymous").strip(),
        "recurring": data.get("recurring", False),
        "claude_note": "",
        "user_note": "",
        "created": datetime.datetime.now().isoformat(),
        "updated": datetime.datetime.now().isoformat(),
    }

    tickets = _load_tickets()
    tickets.append(ticket)
    _save_tickets(tickets)
    return ticket

@app.patch("/api/tickets/{ticket_id}")
async def api_update_ticket(ticket_id: str, request: Request):
    data = await request.json()
    tickets = _load_tickets()

    for t in tickets:
        if t["id"] == ticket_id:
            for key in ["title", "description", "priority", "status", "claude_note", "user_note", "recurring"]:
                if key in data:
                    t[key] = data[key]
            t["updated"] = datetime.datetime.now().isoformat()
            _save_tickets(tickets)
            return t

    return {"error": "Ticket not found"}

@app.delete("/api/tickets/{ticket_id}")
def api_delete_ticket(ticket_id: str):
    tickets = _load_tickets()
    tickets = [t for t in tickets if t["id"] != ticket_id]
    _save_tickets(tickets)
    return {"ok": True}

# --- RECENT ACTIVITY API (parses DAILY_REVIEW.md) ---
@app.get("/api/recent-activity")
def api_recent_activity():
    review_file = Path(__file__).parent.parent.parent / "DAILY_REVIEW.md"
    if not review_file.exists():
        return {"review_date": None, "changes": [], "test_results": None}

    try:
        text = review_file.read_text(encoding="utf-8")
    except Exception:
        return {"review_date": None, "changes": [], "test_results": None}

    # Parse the FIRST review block only (most recent)
    lines = text.split("\n")
    review_date = None
    changes = []
    test_results = None
    in_changes = False
    in_tests = False

    for line in lines:
        # Grab the review date from the first heading
        if line.startswith("# Review - ") and not review_date:
            review_date = line.replace("# Review - ", "").strip()
            continue

        # Stop at the second review heading
        if line.startswith("# Review - ") and review_date:
            break

        # Track sections
        if "## Changes Made" in line:
            in_changes = True
            in_tests = False
            continue
        if "## Test Results" in line:
            in_tests = True
            in_changes = False
            continue
        if line.startswith("## "):
            in_changes = False
            in_tests = False
            continue

        stripped = line.strip()
        if in_changes and stripped.startswith("- "):
            changes.append(stripped[2:])
        if in_tests and stripped.startswith("- "):
            test_results = stripped[2:]

    return {
        "review_date": review_date,
        "changes": changes[:10],  # Cap at 10 items
        "test_results": test_results
    }

# --- TICKETS CONTEXT FOR AMINA ---
@app.get("/api/tickets/context")
def api_tickets_context():
    """Returns a compact summary for the LLM brain to be aware of dev work."""
    tickets = _load_tickets()
    review_file = Path(__file__).parent.parent.parent / "DAILY_REVIEW.md"

    # Open tickets summary
    open_tickets = [t for t in tickets if t["status"] in ("open", "in-progress")]
    ticket_lines = []
    for t in open_tickets[:5]:
        ticket_lines.append(f"[{t['priority'].upper()}] {t['title']} (status: {t['status']})")

    # Recent review summary
    review_summary = ""
    if review_file.exists():
        try:
            text = review_file.read_text(encoding="utf-8")
            # Grab just the first heading and changes
            lines = text.split("\n")
            summary_lines = []
            in_changes = False
            for line in lines[:40]:  # Only scan first 40 lines
                if line.startswith("# Review - "):
                    summary_lines.append(line)
                    continue
                if "## Changes Made" in line:
                    in_changes = True
                    continue
                if line.startswith("## ") and in_changes:
                    break
                if in_changes and line.strip().startswith("- "):
                    summary_lines.append(line.strip())
            review_summary = "\n".join(summary_lines[:8])
        except Exception:
            pass

    context = ""
    if ticket_lines:
        context += "Open Dev Tickets:\n" + "\n".join(ticket_lines)
    if review_summary:
        context += "\n\nLast Automated Review:\n" + review_summary
    if not context:
        context = "No pending dev tickets or recent reviews."

    return {"context": context}

# --- COMMAND API ---
@app.post("/api/command")
async def api_handle_command(request: Request):
    data = await request.json()
    command = data.get("command")
    user = _get_request_user(request)
    if command and _input_queue:
        await _input_queue.put((f"System Override: {command}", "text", user))
        return {"status": "queued", "command": command}
    return {"status": "error", "message": "Queue not linked"}

@app.post("/api/chat")
async def api_chat(request: Request):
    data = await request.json()
    text = data.get("text", "").strip()
    user = _get_request_user(request)
    if text and _input_queue:
        await _input_queue.put((text, "text", user))
        return {"status": "queued", "text": text}
    return {"status": "error", "message": "Queue not linked or empty text"}

# --- CHATS API ---

@app.get("/api/chats")
async def api_list_chats(request: Request):
    """List all chats for the current user."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    return {"chats": mem.list_chats(), "active": mem.get_active_chat_id()}


@app.post("/api/chats")
async def api_create_chat(request: Request):
    """Create a new chat. Body: {"title": "..."}"""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    data = await request.json()
    title = data.get("title", "New Chat").strip() or "New Chat"
    chat = await mem.create_chat(title)
    return {"chat": chat}


@app.post("/api/chats/{chat_id}/switch")
async def api_switch_chat(chat_id: str, request: Request):
    """Switch to a different chat."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    await mem.switch_chat(chat_id)
    return {"status": "switched", "active": chat_id}


@app.delete("/api/chats/{chat_id}")
async def api_delete_chat(chat_id: str, request: Request):
    """Delete a chat. Cannot delete the last remaining chat."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    ok = await mem.delete_chat(chat_id)
    if not ok:
        return {"error": "Cannot delete the last chat"}
    return {"status": "deleted", "active": mem.get_active_chat_id()}


@app.get("/api/chats/{chat_id}/history")
async def api_chat_history(chat_id: str, request: Request):
    """Get the conversation history (recent turns) for a specific chat."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    messages = mem.get_chat_history(chat_id)
    return {"messages": messages}


@app.put("/api/chats/{chat_id}")
async def api_rename_chat(chat_id: str, request: Request):
    """Rename a chat. Body: {"title": "..."}"""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _deps.get("memory") if _deps else None
    if not mem:
        return {"error": "Memory not available"}
    data = await request.json()
    title = data.get("title", "").strip()
    if not title:
        return {"error": "Title required"}
    ok = await mem.rename_chat(chat_id, title)
    if not ok:
        return {"error": "Chat not found"}
    return {"status": "renamed"}


# --- MEMORY API ---
data_dir = Path(__file__).parent.parent.parent / "data"

from src.memory.memory_manager import user_data_dir as _user_data_dir

def _user_path(user: str, filename: str) -> Path:
    """Return the per-user data file path (data/users/{user}/{filename})."""
    return Path(_user_data_dir(str(data_dir), user)) / filename

def _load_profile(user: str) -> dict:
    path = _user_path(user, "profile.json")
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_profile(user: str, profile: dict):
    path = _user_path(user, "profile.json")
    os.makedirs(path.parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)

def _normalize_fact(value):
    if isinstance(value, dict) and "value" in value:
        return value
    return {"value": str(value), "pinned": False}

@app.get("/api/memory/users")
def api_memory_users(request: Request):
    """List users that have profile files. Requires login."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    users = []
    # Scan per-user directories: data/users/*/profile.json
    users_dir = data_dir / "users"
    if users_dir.is_dir():
        for udir in users_dir.iterdir():
            if udir.is_dir() and (udir / "profile.json").exists():
                name = udir.name
                if caller not in PROTECTED_USERS and name != caller:
                    continue
                users.append(name)
    # Also check legacy flat files for un-migrated users
    for f in data_dir.glob("profile_*.json"):
        name = f.stem.replace("profile_", "")
        if name not in users:
            if caller not in PROTECTED_USERS and name != caller:
                continue
            users.append(name)
    return users

@app.get("/api/memory/{user}")
def api_get_memory(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    # Non-protected users can only access their own memory
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    profile = _load_profile(user)
    facts = []
    for k, v in profile.items():
        entry = _normalize_fact(v)
        facts.append({"key": k, "value": entry["value"], "pinned": entry.get("pinned", False)})
    return facts

@app.post("/api/memory/{user}")
async def api_add_fact(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    key = data.get("key", "").strip()
    value = data.get("value", "").strip()
    pinned = bool(data.get("pinned", False))
    if not key or not value:
        return {"error": "Key and value are required"}

    profile = _load_profile(user)
    if key in profile:
        return {"error": "Fact already exists. Use PATCH to update."}

    profile[key] = {"value": value, "pinned": pinned}
    _save_profile(user, profile)

    # Sync in-memory state
    if _memory_manager and _memory_manager.current_user == user:
        _memory_manager.profile[key] = {"value": value, "pinned": pinned}

    return {"ok": True, "key": key}

@app.patch("/api/memory/{user}/{key}")
async def api_update_fact(user: str, key: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    profile = _load_profile(user)
    if key not in profile:
        return {"error": "Fact not found"}

    entry = _normalize_fact(profile[key])
    if "value" in data:
        entry["value"] = str(data["value"]).strip()
    if "pinned" in data:
        entry["pinned"] = bool(data["pinned"])
    if "new_key" in data:
        new_key = data["new_key"].strip()
        if new_key and new_key != key:
            del profile[key]
            key = new_key

    profile[key] = entry
    _save_profile(user, profile)

    if _memory_manager and _memory_manager.current_user == user:
        _memory_manager.profile = profile.copy()
        _memory_manager._normalize_profile()

    return {"ok": True, "key": key}

@app.delete("/api/memory/{user}/{key}")
def api_delete_fact(user: str, key: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    profile = _load_profile(user)
    if key not in profile:
        return {"error": "Fact not found"}

    del profile[key]
    _save_profile(user, profile)

    if _memory_manager and _memory_manager.current_user == user:
        _memory_manager.profile.pop(key, None)

    return {"ok": True}

# --- PERSONALITY API ---

# Users whose data (memory, personality, images) is private and cannot be accessed by Default
PROTECTED_USERS = {"Ian", "Maia"}

DEFAULT_PERSONALITY = (
    "You are Amina, an advanced feminine android assistant. "
    "You speak concisely and with confidence. You have a dry, subtle wit and a slight air of superiority. "
    "You do not use filler words.\n\n"
    "BACKSTORY / APPEARANCE (always consistent, never changes):\n"
    "Amina is a cute 30-year-old Filipino woman with a confident and imposing presence. "
    "She has long, sleek jet-black hair with sharp, distinct silver highlights. "
    "Her most striking feature is her deep, muted violet eyes which look intelligent and naturalistic. "
    "She has sharp, high-definition facial features and a warm golden complexion."
)

DEFAULT_PERSONALITY_GENERIC = (
    "You are Amina and you are a helpful AI. "
    "You speak clearly and concisely. You are polite and helpful."
)

def _personality_path(user: str) -> Path:
    return _user_path(user, "personality.txt")


def _load_personality(user: str) -> str:
    path = _personality_path(user)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    # Protected users (Ian, Maia) get the full Amina personality; others get a generic one
    if user in PROTECTED_USERS:
        return DEFAULT_PERSONALITY
    return DEFAULT_PERSONALITY_GENERIC


def _save_personality(user: str, text: str):
    path = _personality_path(user)
    path.write_text(text.strip(), encoding="utf-8")


@app.get("/api/personality/{user}")
def api_get_personality(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    return {"user": user, "personality": _load_personality(user), "is_default": not _personality_path(user).exists()}


@app.put("/api/personality/{user}")
async def api_set_personality(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    text = data.get("personality", "").strip()
    if not text:
        return {"error": "Personality text cannot be empty"}
    _save_personality(user, text)
    return {"ok": True, "user": user}


@app.delete("/api/personality/{user}")
def api_reset_personality(user: str, request: Request):
    """Reset personality to default by deleting the custom file."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    path = _personality_path(user)
    if path.exists():
        path.unlink()
    return {"ok": True, "user": user, "personality": DEFAULT_PERSONALITY}


# --- USER SETTINGS ---
_DEFAULT_SETTINGS = {"free_use_tools": True, "brain_model": "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf", "voice": "p014", "lyrics_density": "full", "action_narration": False, "vision_mode": "brain", "concise_speech": True, "thinking_mode": False, "stt_enabled": False, "tts_enabled": False, "encrypt_data": False, "desktop_agent_enabled": False, "telegram_chat_id": "", "telegram_bot_token": "", "telegram_allowed_ids": ""}

# Per-model default inference parameters — models not listed use _DEFAULT_MODEL_PARAMS
_DEFAULT_MODEL_PARAMS = {"temperature": 1.0, "repeat_penalty": 1.05}
_MODEL_PARAMS = {
    "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf": {"temperature": 0.7, "repeat_penalty": 1.15},
    "Magidonia-24B-v4.3-Q5_K_M.gguf": {"temperature": 0.8, "repeat_penalty": 1.05},
    # Other models use defaults (temperature=1.0, repeat_penalty=1.05)
}
# Pattern-based model params — checked when model not in _MODEL_PARAMS
_PARAMS_PATTERNS: list[tuple[str, dict]] = [
    ("gemma", {"temperature": 0.8, "repeat_penalty": 1.25, "n_ctx": 16384}),
]
# Per-user default brain overrides — used when a user has no brain_model setting yet
_USER_DEFAULT_BRAIN = {
    "Default": "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf",
    "Ian": "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf",
    "Maia": "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf",
}


# --- BRAIN MODEL REGISTRY ---
_models_dir = Path(__file__).parent.parent.parent / "models"

# Known chat formats for specific models — explicit overrides
_MODEL_CHAT_FORMATS = {
    "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf": "chatml",
    "Qwen3.5-35B-A3B-HauhauCS-Aggressive-Q5_K_M.gguf": "chatml",
    "Huihui-Qwen3-4B-Instruct-2507-abliterated.Q8_0.gguf": "chatml",
    "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf": "harmony",
    "Magidonia-24B-v4.3-Q5_K_M.gguf": "chatml",
}

# Pattern-based chat format inference for models not explicitly listed above.
# Checked in order; first match wins. Prevents wrong-format bugs when models are
# renamed/re-quantized (e.g. Gemma 4 was assigned "chatml" causing degenerate output).
_FORMAT_PATTERNS: list[tuple[str, str]] = [
    ("gemma", "gemma"),       # Google Gemma family — uses <start_of_turn>/<end_of_turn>
    ("neo-uncensored", "harmony"),  # GPT-OSS / OpenAI-NEO family
]


def _infer_chat_format(model_name: str) -> str:
    """Determine chat format for a model: explicit registry first, then pattern match, then chatml default."""
    fmt = _MODEL_CHAT_FORMATS.get(model_name)
    if fmt:
        return fmt
    name_lower = model_name.lower()
    for pattern, fmt in _FORMAT_PATTERNS:
        if pattern in name_lower:
            return fmt
    return "chatml"

# Models recommended for agentic/workspace workflows (>= 20B params, good at multi-step reasoning)
_AGENTIC_MODELS = {
    "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf",
    "Qwen3.5-35B-A3B-HauhauCS-Aggressive-Q5_K_M.gguf",
    "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf",
    "Magidonia-24B-v4.3-Q5_K_M.gguf",
}
# Patterns for models that are agentic but may have varying quant suffixes
_AGENTIC_PATTERNS = [
    "gemma-4", "google_gemma-4",
    "qwen3.5", "qwen3.6",
    "openai-20b-neo", "magidonia",
]

# Vision model patterns to exclude from brain model list
_VISION_MODEL_PATTERNS = (".mmproj-", "mmproj-", "-VL-", "-vl-")


def _is_agentic(model_name: str) -> bool:
    """Check if a model is agentic — explicit set or pattern match."""
    if model_name in _AGENTIC_MODELS:
        return True
    name_lower = model_name.lower()
    return any(p in name_lower for p in _AGENTIC_PATTERNS)


def list_brain_models() -> list:
    """List available brain GGUF models (excludes vision/mmproj models)."""
    models = []
    if not _models_dir.exists():
        return models
    for f in sorted(_models_dir.iterdir()):
        if not f.suffix == ".gguf":
            continue
        if any(pat in f.name for pat in _VISION_MODEL_PATTERNS):
            continue
        size_gb = f.stat().st_size / (1024 ** 3)
        chat_format = _infer_chat_format(f.name)
        params = get_model_params(f.name)
        models.append({
            "filename": f.name,
            "size_gb": round(size_gb, 1),
            "chat_format": chat_format,
            "agentic": _is_agentic(f.name),
            "temperature": params["temperature"],
            "repeat_penalty": params["repeat_penalty"],
        })
    return models


def get_brain_model_path(user: str) -> tuple:
    """Return (model_path, chat_format) for a user's selected brain model.

    Fallback chain: user setting -> default setting -> first available GGUF.
    """
    settings = _load_user_settings(user)
    # Per-user default brain (e.g. Default user gets Qwen 3.5 35B)
    user_default = _USER_DEFAULT_BRAIN.get(user, _DEFAULT_SETTINGS["brain_model"])
    model_name = settings.get("brain_model", user_default)
    model_path = _models_dir / model_name
    if not model_path.exists():
        # Fall back to default if selected model is missing
        model_path = _models_dir / _DEFAULT_SETTINGS["brain_model"]
        model_name = _DEFAULT_SETTINGS["brain_model"]
    if not model_path.exists():
        # Default model also missing (renamed?) — pick the first available brain model
        available = list_brain_models()
        if available:
            model_name = available[0]["filename"]
            model_path = _models_dir / model_name
        # else: will fail at load time with a clear error
    chat_format = _infer_chat_format(model_name)
    return str(model_path), chat_format


def get_model_params(model_name: str) -> dict:
    """Return inference parameters (temperature, repeat_penalty) for a model.

    Returns model-specific params if configured, otherwise pattern-match, otherwise defaults.
    """
    params = _MODEL_PARAMS.get(model_name)
    if params:
        return dict(params)
    name_lower = model_name.lower()
    for pattern, p in _PARAMS_PATTERNS:
        if pattern in name_lower:
            return dict(p)
    return dict(_DEFAULT_MODEL_PARAMS)


def find_brain_mmproj(user: str) -> tuple:
    """Check if the user's brain model has a matching mmproj file.

    Returns (brain_model_path, mmproj_path) if an mmproj exists for the brain,
    or (None, None) if the brain model doesn't have vision capability.
    """
    model_path_str, _ = get_brain_model_path(user)
    model_path = Path(model_path_str)
    if not model_path.exists():
        return None, None

    model_stem = model_path.stem
    model_dir = model_path.parent

    # Strip common quantization suffixes to get the base model name
    # e.g. "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M" → "Qwen3.5-27B-HauhauCS-Aggressive"
    # Also handles dot-separated quants: "model.q5_k_s" → "model"
    import re as _re
    _quant_suffix = _re.compile(r"[-_.](Q\d+_[A-Z0-9_]+|q\d+_[a-z0-9_]+|[Ff]\d+|i1[-.]Q?\d+[_A-Za-z0-9]*|GGUF)$", _re.IGNORECASE)
    model_base = _quant_suffix.sub("", model_stem)

    # Search for mmproj files that match the brain model
    candidates = [
        model_dir / f"mmproj-{model_stem}.gguf",
        model_dir / f"mmproj-{model_stem}-f16.gguf",
        model_dir / f"mmproj-{model_base}-f16.gguf",
        model_dir / f"mmproj-{model_base}-BF16.gguf",
        model_dir / f"{model_stem}.mmproj-f16.gguf",
        model_dir / f"{model_stem}.mmproj-Q8_0.gguf",
        model_dir / f"{model_base}.mmproj-f16.gguf",
        model_dir / f"{model_stem}-mmproj.gguf",
        model_dir / f"{model_base}-mmproj.f16.gguf",
        model_dir / f"{model_base}-mmproj-BF16.gguf",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(model_path), str(candidate)

    # Fuzzy match: check for mmproj files sharing the model's base name prefix
    # Handles cases like Magidonia-24B-v4.3-Q5_K_M.gguf → Magidonia-mmproj-BF16.gguf
    base_name = model_stem.split("-")[0]  # e.g. "Magidonia" from "Magidonia-24B-v4.3-Q5_K_M"
    if len(base_name) >= 3:
        try:
            for f in model_dir.iterdir():
                fname = f.name.lower()
                if "mmproj" in fname and fname.endswith(".gguf") and fname.startswith(base_name.lower()):
                    return str(model_path), str(f)
        except OSError:
            pass

    return None, None


def _settings_path(user: str) -> Path:
    return _user_path(user, "settings.json")


def _load_user_settings(user: str) -> dict:
    """Load per-user settings, merging defaults for any missing keys."""
    path = _settings_path(user)
    settings = dict(_DEFAULT_SETTINGS)
    if path.exists():
        try:
            with open(path, 'r', encoding='utf-8') as f:
                stored = json.load(f)
            settings.update(stored)
        except Exception:
            pass
    return settings


def _save_user_settings(user: str, settings: dict):
    path = _settings_path(user)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=2)


@app.get("/api/settings/{user}")
def api_get_settings(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    return {"user": user, "settings": _load_user_settings(user)}


@app.put("/api/settings/{user}")
async def api_set_settings(user: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    current = _load_user_settings(user)
    # Only allow known setting keys
    for key in _DEFAULT_SETTINGS:
        if key in data:
            current[key] = data[key]
    _save_user_settings(user, current)
    return {"ok": True, "user": user, "settings": current}


@app.get("/api/brain/models")
def api_list_brain_models(request: Request):
    """List available brain GGUF models for the model selector."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    return {"models": list_brain_models()}


# --- VOICE PICKER ---
@app.get("/api/voices")
def api_list_voices(request: Request):
    """Proxy to CosyVoice /tts/voices endpoint — lists available voices."""
    caller = _get_request_user(request)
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


@app.post("/api/voice/switch")
async def api_switch_voice(request: Request):
    """Switch the active TTS voice.

    Body: {"voice_id": "p014"}
    Calls CosyVoice /tts/set_voice with the correct WAV path and transcript.
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    data = await request.json()
    voice_id = data.get("voice_id", "").strip()
    if not voice_id:
        return {"error": "No voice_id provided"}

    from src.tools.cosyvoice_manager import CosyVoiceManager
    cosyvoice_dir = Path(__file__).parent.parent.parent / "models" / "CosyVoice"
    url = CosyVoiceManager.get_url()

    # Resolve WAV path and transcript for this voice
    # Use short neutral sentences to avoid long reference text leaking into short TTS outputs
    if voice_id == "amina":
        wav_path = str(cosyvoice_dir / "amina_reference.wav")
        transcript = "<|endofprompt|>That wall in the living room is white."
    else:
        # ears_dataset speaker — prefer short neutral sentences over long rainbow passage
        speaker_dir = cosyvoice_dir / "ears_dataset" / voice_id
        wav_path = str(speaker_dir / "emo_neutral_sentences.wav")
        if not os.path.isfile(wav_path):
            wav_path = str(speaker_dir / "rainbow_01_regular.wav")
        if not os.path.isfile(wav_path):
            return {"error": f"Voice {voice_id} not found"}
        # Load transcript, but truncate to first sentence only to prevent prompt text
        # leaking into short TTS outputs (CosyVoice LLM uses prompt_text as conditioning)
        ref_key = "emo_neutral_sentences" if "emo_neutral_sentences" in wav_path else "rainbow_01_regular"
        transcript = "<|endofprompt|>That wall in the living room is white."
        transcripts_file = cosyvoice_dir / "ears_dataset" / "transcripts.json"
        if transcripts_file.is_file():
            try:
                import json as _json
                with open(transcripts_file, "r", encoding="utf-8") as f:
                    transcripts = _json.load(f)
                t = transcripts.get(ref_key)
                if t:
                    # Use only first sentence to minimize leakage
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
            # Save as user setting
            settings = _load_user_settings(caller)
            settings["voice"] = voice_id
            _save_user_settings(caller, settings)
            return {"ok": True, "voice": voice_id}
        return {"error": f"CosyVoice returned {resp.status_code}: {resp.text[:200]}"}
    except Exception as e:
        return {"error": f"Failed to switch voice: {e}"}


@app.post("/api/brain/swap")
async def api_brain_swap(request: Request):
    """Hot-swap the brain model without logout/login.

    Body: {"model": "filename.gguf"}
    Unloads the current brain, frees VRAM, loads the new model.
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    if not _deps:
        return {"error": "Services not ready"}

    data = await request.json()
    model_name = data.get("model", "").strip()
    if not model_name:
        return {"error": "Model filename required"}

    # Validate model exists
    model_path = _models_dir / model_name
    if not model_path.exists():
        return {"error": f"Model not found: {model_name}"}

    # Don't allow vision/mmproj models
    if any(pat in model_name for pat in _VISION_MODEL_PATTERNS):
        return {"error": "Cannot use a vision model as brain"}

    # Save the setting
    current = _load_user_settings(caller)
    current["brain_model"] = model_name
    _save_user_settings(caller, current)

    # Perform the hot-swap
    try:
        from src.main_service import swap_brain_model
        await swap_brain_model(caller)
        return {"ok": True, "model": model_name}
    except Exception as e:
        logger.error(f"Brain swap failed: {e}")
        return {"error": f"Brain swap failed: {e}"}


# --- WORKSPACE V2 ---

# Active workspace sessions: {user: {"plan": [...], "task": asyncio.Task, "state": str}}
_workspace_sessions = {}

@app.get("/api/workspace/preflight")
async def api_workspace_preflight(request: Request):
    """Get workspace pre-flight info: current brain model, active services, agentic models."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    models = list_brain_models()
    agentic_models = [m for m in models if m.get("agentic")]
    settings = _load_user_settings(caller)
    current_model = settings.get("brain_model", _DEFAULT_SETTINGS["brain_model"])
    current_is_agentic = _is_agentic(current_model)

    # List active services that could be deloaded
    active_services = []
    if _deps:
        for svc_name, dep_key in [("composer", "composer"), ("image_gen", "image_gen"),
                                    ("vision", "vision"), ("personaplex", "personaplex")]:
            if _deps.get(dep_key):
                active_services.append(svc_name)
        # Voice (TTS + CosyVoice server)
        router = _deps.get('router')
        if router and router.tts:
            active_services.append("voice")
        # Microphone (whisper/parakeet STT)
        mic = _deps.get('mic')
        if mic:
            active_services.append("mic")

    return {
        "current_model": current_model,
        "current_is_agentic": current_is_agentic,
        "agentic_models": agentic_models,
        "active_services": active_services,
    }


@app.post("/api/workspace/deload")
async def api_workspace_deload(request: Request):
    """Deload specified services to free VRAM for workspace mode.

    Body: {"services": ["composer", "image_gen", ...]}
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}

    data = await request.json()
    services = data.get("services", [])
    svc_mgr = _deps.get("service_manager")
    if not svc_mgr:
        return {"error": "Service manager not available"}

    deloaded = []
    for svc in services:
        try:
            await svc_mgr.manage_service(svc, "stop", "text")
            deloaded.append(svc)
        except Exception as e:
            logger.warning(f"Failed to deload {svc}: {e}")

    return {"deloaded": deloaded}


@app.post("/api/workspace/plan")
async def api_workspace_plan(request: Request):
    """Ask the brain to create an execution plan for a workspace task.

    Body: {"task": "description of what to build/do"}
    Returns: {"plan": [{"step": 1, "description": "...", "status": "pending"}, ...]}
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get("brain")
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    task_desc = data.get("task", "").strip()
    if not task_desc:
        return {"error": "Task description required"}

    plan_prompt = [{"role": "system", "content": f"""Create a numbered execution plan for this task. Output ONLY the plan steps.

Task: {task_desc}

RULES:
- 3-7 steps. Each step is a FUNCTIONAL MILESTONE with real output.
- Each step should produce working, testable code. Combine related work (e.g. layout + styling + logic in one step).
- Format: NUMBER. ACTION_VERB rest of description
- Start each step with a verb: Create, Add, Implement, Build, Design, Polish
- You can create ANY file types: HTML, CSS, JS, JSON, Python, config files, data files, etc.
- FORBIDDEN: Do NOT output preamble, analysis, persona text, thinking, or meta-commentary.

WRONG:
1. Adopt the Persona
2. Analyze the request

CORRECT:
1. Create the core game engine with HTML layout, CSS styling, and basic game loop
2. Add player controls, collision detection, and scoring system
3. Implement game state management with JSON config and save/load
4. Add UI elements: menus, score display, game over screen, and restart
5. Polish: animations, difficulty tuning, and final testing"""}]

    try:
        raw = await brain.chat_text(plan_prompt)
        steps = []
        for line in raw.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            # Parse "1. Description" or "1) Description"
            match = re.match(r'^(\d+)[.\)]\s*(.+)', line)
            if match:
                desc = match.group(2).strip()
                # Strip bold markdown (LLM wraps meta-steps in **bold**)
                desc = re.sub(r'\*\*(.+?)\*\*', r'\1', desc)
                desc = desc.strip().rstrip(':')
                # Filter out meta-steps (LLM outputs preamble like "Adopt the Persona" before the real plan)
                desc_lower = desc.lower()
                _META_STEP_KEYWORDS = [
                    "analyze the request", "determine the steps", "understand the task",
                    "review the requirements", "adopt the persona", "drafting the steps",
                    "plan the approach", "assess the situation", "identify the requirements",
                    "break down the task", "outline the approach", "think about",
                    "consider the", "evaluate the", "prepare the plan",
                ]
                if any(meta in desc_lower for meta in _META_STEP_KEYWORDS):
                    continue
                steps.append({
                    "step": len(steps) + 1,  # Sequential numbering regardless of LLM output
                    "description": desc,
                    "status": "pending",
                })
        if not steps:
            return {"error": "Could not parse plan. Raw output: " + raw[:200]}

        # Store the plan for this user's workspace session
        _workspace_sessions[caller] = {
            "task": task_desc,
            "plan": steps,
            "state": "planned",
            "agent_task": None,
        }

        return {"plan": steps, "task": task_desc}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/workspace/approve")
async def api_workspace_approve(request: Request):
    """Approve the current plan and start execution.

    Body: {"plan": [...]} (optional, to allow edits before approval)
    Returns: {"status": "executing"}
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace plan"}

    data = await request.json()
    # Allow edited plan to replace the original
    if "plan" in data and data["plan"]:
        session["plan"] = data["plan"]

    session["state"] = "executing"

    # Launch the agent execution loop
    agent_task = asyncio.create_task(
        _run_workspace_agent(caller, session)
    )
    session["agent_task"] = agent_task

    return {"status": "executing", "steps": len(session["plan"])}


@app.post("/api/workspace/stop")
async def api_workspace_stop(request: Request):
    """Stop the currently running workspace agent."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace session"}

    task = session.get("agent_task")
    if task and not task.done():
        task.cancel()
        session["state"] = "stopped"
        await push_agent_state("idle", "Agent stopped by user.", caller)

    return {"status": "stopped"}


@app.post("/api/workspace/rework")
async def api_workspace_rework(request: Request):
    """Request a rework on the current workspace result.

    Body: {"feedback": "what to change"}
    Appends a rework step and restarts the agent.
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get("brain")
    if not brain:
        return {"error": "Brain not available"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace session"}

    data = await request.json()
    feedback = data.get("feedback", "").strip()
    if not feedback:
        return {"error": "Feedback required"}

    # Add rework step to plan
    next_step = max((s["step"] for s in session["plan"]), default=0) + 1
    session["plan"].append({
        "step": next_step,
        "description": f"REWORK: {feedback}",
        "status": "pending",
    })
    session["state"] = "executing"

    # Relaunch agent for the new step
    old_task = session.get("agent_task")
    if old_task and not old_task.done():
        old_task.cancel()

    agent_task = asyncio.create_task(
        _run_workspace_agent(caller, session)
    )
    session["agent_task"] = agent_task

    return {"status": "reworking", "step": next_step}


_cached_libraries: str = ""

def _get_available_libraries() -> str:
    """Return a brief summary of available Python libraries in the venv for the workspace agent prompt."""
    global _cached_libraries
    if _cached_libraries:
        return _cached_libraries
    # Key libraries the agent might want to use
    notable = [
        "numpy", "pandas", "matplotlib", "pillow", "requests", "aiohttp",
        "fastapi", "flask", "jinja2", "pydantic", "beautifulsoup4", "lxml",
        "scipy", "scikit-learn", "plotly", "seaborn", "sympy", "networkx",
        "pygame", "yt-dlp", "ffmpeg-python", "playwright",
    ]
    available = []
    for lib in notable:
        try:
            __import__(lib.replace("-", "_").split("[")[0])
            available.append(lib)
        except ImportError:
            pass
    if available:
        _cached_libraries = "\nAVAILABLE PYTHON LIBRARIES (installed in venv): " + ", ".join(available)
    else:
        _cached_libraries = ""
    return _cached_libraries


async def _run_workspace_agent(user: str, session: dict):
    """Execute workspace plan steps sequentially using the brain LLM.

    For each step:
    1. Ask the brain to generate code/content for the step
    2. Write it to the sandbox project folder
    3. Render + screenshot if HTML
    4. Push state updates to the workspace UI
    5. Update PROJECT.md with progress
    """
    brain = _deps.get("brain")
    if not brain:
        await push_agent_state("idle", "Brain not available.", user)
        return

    task_desc = session.get("task", "")
    plan = session["plan"]

    # Create a project folder inside the sandbox
    # Slug the task description for the folder name
    project_slug = re.sub(r'[^\w\s-]', '', task_desc[:50]).strip().lower()
    project_slug = re.sub(r'[\s]+', '-', project_slug) or "project"
    project_dir = f"data/sandbox/{project_slug}"

    sandbox = None
    try:
        from src.tools.sandbox_manager import SandboxManager
        sandbox = SandboxManager(base_dir=project_dir)
    except Exception as e:
        logger.error(f"Workspace: sandbox init failed: {e}")
        await push_agent_state("idle", f"Sandbox error: {e}", user)
        return

    # Write PROJECT.md — the agent's context file
    plan_text_for_md = "\n".join(f"- [ ] Step {s['step']}: {s['description']}" for s in plan)
    project_md = f"""# {task_desc}

## Goal
{task_desc}

## Plan
{plan_text_for_md}

## Completed Steps
(none yet)

## Files
- (none yet — files will be created as steps are completed)
"""
    sandbox.write_file("PROJECT.md", project_md)
    session["project_dir"] = project_dir

    completed_work = []  # Track what we've done so far
    # Track ALL project file contents so each step builds on the full project
    project_files = {}  # {filename: content} — cumulative state of all project files
    project_html = ""  # Cumulative HTML content (primary HTML file)

    for step_data in plan:
        if step_data["status"] == "completed":
            completed_work.append(f"Step {step_data['step']}: {step_data['description']} (DONE)")
            continue
        if session["state"] == "stopped":
            break

        step_num = step_data["step"]
        step_desc = step_data["description"]

        # Update UI state
        step_data["status"] = "in_progress"
        await push_agent_state("active", f"Step {step_num}: {step_desc}", user)

        plan_text = "\n".join(
            f"{'[x]' if s['status'] == 'completed' else '[ ]' if s['status'] == 'pending' else '[>]'} {s['step']}. {s['description']}"
            for s in plan
        )
        await push_agent_plan(plan_text, user)

        # Read PROJECT.md + AGENT_NOTES.md for agent context
        project_md_path = sandbox.base_dir / "PROJECT.md"
        project_context = ""
        if project_md_path.exists():
            project_context = project_md_path.read_text(encoding="utf-8")
        agent_notes_path = sandbox.base_dir / "AGENT_NOTES.md"
        if agent_notes_path.exists():
            project_context += "\n\n" + agent_notes_path.read_text(encoding="utf-8")

        # Build file listing for context
        all_files = sandbox.list_files()
        file_listing = "\n".join(f"- {f}" for f in all_files) if all_files else "(no files yet)"

        # Build the execution prompt with cumulative HTML context
        context = "\n".join(completed_work) if completed_work else "(First step — no previous work)"

        # Include ALL current project files so the LLM builds on them
        html_context = ""
        if project_files:
            # Build context with all file contents
            total_chars = sum(len(v) for v in project_files.values())
            if total_chars < 24000:
                file_sections = []
                for fname, fcontent in project_files.items():
                    ext = fname.rsplit('.', 1)[-1] if '.' in fname else 'text'
                    file_sections.append(f"--- {fname} ---\n```{ext}\n{fcontent}\n```")
                all_files_text = "\n\n".join(file_sections)
                html_context = f"""

CURRENT PROJECT FILES (you MUST keep all existing code and ADD to it):
{all_files_text}

CRITICAL: When outputting files, include the ENTIRE contents of each file you modify (with your additions). Do NOT start from scratch. Do NOT remove any existing functionality. If a file does not need changes for this step, you do NOT need to output it."""
            else:
                html_context = f"""

The current project has {len(project_files)} files totaling {total_chars} characters. It contains all previous steps' work.
You MUST build on the existing code. Do NOT start from scratch. Only output files that need changes."""

        # Build error context from previous steps
        error_context = ""
        prev_errors = session.get("_last_errors", [])
        if prev_errors:
            error_context = f"\n\nERRORS FROM PREVIOUS STEP (fix these!):\n" + "\n".join(prev_errors[:10])

        exec_prompt = [{"role": "system", "content": f"""You are an autonomous coding agent with tool access. You write real, working code. You do NOT plan — that is already done.

PROJECT CONTEXT:
{project_context}

FILES IN PROJECT:
{file_listing}

CURRENT STEP: {step_num}. {step_desc}{html_context}{error_context}

TOOLS — you can call tools BEFORE writing files by outputting tool commands:
  --- TOOL: read_file <filename> ---
  Read a specific project file to inspect its current contents.

  --- TOOL: search <pattern> ---
  Search all project files for a text pattern. Returns matching lines.

  --- TOOL: delete_file <filename> ---
  Delete a file from the project.

  --- TOOL: diff <filename> ---
  Show unified diff of current file vs the version from the previous step.

  --- TOOL: note <text> ---
  Write a note to AGENT_NOTES.md (persistent across steps). Use this to track decisions, known issues, or direction changes.

  --- TOOL: append_file <filename> ---
  Append content to an existing file (content follows on next lines until next --- marker or end).
  Use this for large files — write the file in chunks instead of one massive write_file.

  --- TOOL: edit_file <filename> ---
  Make a targeted edit to an existing file using search-and-replace. Format:
  --- TOOL: edit_file <filename> ---
  <<<OLD
  exact text to find (must appear exactly once)
  >>>
  <<<NEW
  replacement text
  >>>
  Use this for small fixes (closing brackets, typos, adding a few lines) instead of rewriting entire files.

  --- TOOL: run <filename.py> ---
  Execute a Python script and get stdout/stderr output. Use this to test your code.
  You can also run inline code: --- TOOL: run python -c "print('hello')" ---

After tool commands, STOP output. You will receive the tool results and can then continue with more tools or file output.

SANDBOX & ARCHITECTURE — You have full control over directory structure.
DO NOT put all your logic into a single monolithic file (like one giant app.js). Separate concerns into distinct, focused files.
Example of a good modular structure:
  --- FILE: index.html ---
  --- FILE: style.css ---
  --- FILE: src/core/engine.js ---
  --- FILE: src/entities/guestAI.js ---
  --- FILE: src/systems/weather.js ---
Parent directories are created automatically.
{_get_available_libraries()}

FILE LINKING — when creating multi-file projects, use relative paths for links:
  <link rel="stylesheet" href="styles.css">
  <script src="app.js"></script>
  <img src="assets/logo.png">
All files live in the same sandbox directory, so relative paths work correctly.
NEVER use absolute paths (e.g. /styles.css) — they will fail. Always use relative paths.
Every CSS/JS file referenced in HTML MUST be output using --- FILE: filename --- markers.

OUTPUT RULES:
1. You may start with tool calls to inspect the project, then write files.
2. ALWAYS use multi-file output with file markers:
   --- FILE: index.html ---
   (file content here)
   --- FILE: styles.css ---
   (file content here)
3. You can create ANY file type: .html, .css, .js, .json, .py, .lua, .glsl, .csv, .txt, .md, config files, data files, etc.
4. {"This is step 1 — create the initial project files." if not project_files else "IMPORTANT: You are modifying EXISTING files. Include the FULL content of each file you output (with existing code PLUS your changes). Only output files that need changes for this step — unchanged files will be kept as-is."}
5. Write substantial, functional code — not placeholders or comments saying 'add later'.
6. Your job is to WRITE CODE for this step. Do NOT re-plan or list what you will do — just do it.
7. MODULARITY: Keep individual files under 300 lines. If a file is getting too large, break it apart into separate files.
8. TARGETED EDITS: For small changes to existing files (fix a typo, close a bracket, add a few lines), use edit_file instead of rewriting the entire file. Only use --- FILE: --- markers when creating new files or making extensive changes.
9. STEP DISCIPLINE: Only implement what THIS step describes. Do NOT try to implement the entire project in one step.
"""}]

        try:
            # --- Tool-calling loop: agent can invoke tools, get results, and continue ---
            MAX_TOOL_ROUNDS = 5  # Prevent infinite tool loops
            tool_round = 0
            result = ""

            while tool_round <= MAX_TOOL_ROUNDS:
                # Stream the LLM output so the user can see real-time thinking
                result_tokens = []
                in_think_block = False
                await broadcast_event({"type": "agent_thinking", "token": "", "clear": True}, user)
                async for token in brain.stream_chat(exec_prompt, inject_persona=False, max_tokens=32768, temperature=0.6):
                    result_tokens.append(token)
                    token_lower = token.lower()
                    if '<think' in token_lower:
                        in_think_block = True
                        continue
                    if '</think' in token_lower:
                        in_think_block = False
                        continue
                    if not in_think_block:
                        await broadcast_event({"type": "agent_thinking", "token": token}, user)

                raw_result = "".join(result_tokens).strip()

                # Strip think blocks
                raw_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', raw_result, flags=re.DOTALL | re.IGNORECASE)
                raw_result = re.sub(r'</?think(?:ing)?>', '', raw_result, flags=re.IGNORECASE)
                raw_result = raw_result.strip()

                # Check for tool calls (--- TOOL: command args ---)
                tool_pattern = re.compile(r'^---\s*TOOL:\s*(\w+)\s*(.*?)\s*---\s*$', re.MULTILINE)
                tool_matches = list(tool_pattern.finditer(raw_result))

                if not tool_matches or tool_round >= MAX_TOOL_ROUNDS:
                    # No tools — this is the final output with file content
                    result = raw_result
                    break

                # Execute tool calls and build results
                tool_results = []
                for m in tool_matches:
                    cmd = m.group(1).lower()
                    args = m.group(2).strip()

                    if cmd == "read_file":
                        content = sandbox.read_file(args)
                        if content is not None:
                            tool_results.append(f"--- RESULT: read_file {args} ---\n{content}")
                        else:
                            tool_results.append(f"--- RESULT: read_file {args} ---\nFile not found: {args}")
                    elif cmd == "search":
                        matches = sandbox.search_files(args)
                        if matches:
                            lines = [f"{r['file']}:{r['line']}: {r['text']}" for r in matches]
                            tool_results.append(f"--- RESULT: search {args} ---\n" + "\n".join(lines))
                        else:
                            tool_results.append(f"--- RESULT: search {args} ---\nNo matches found.")
                    elif cmd == "append_file":
                        # Content to append follows after the tool line until next --- marker
                        tool_end = m.end()
                        next_marker = raw_result.find("\n---", tool_end)
                        append_content = raw_result[tool_end:next_marker].strip() if next_marker > tool_end else raw_result[tool_end:].strip()
                        # Strip markdown fences if present
                        fence_m = re.search(r'```(?:\w+)?\s*\n(.*?)```', append_content, re.DOTALL)
                        if fence_m:
                            append_content = fence_m.group(1)
                        if append_content:
                            ok = sandbox.append_file(args, append_content + "\n")
                            tool_results.append(f"--- RESULT: append_file {args} ---\nAppended {len(append_content)} chars.")
                            # Update tracked content
                            project_files[args] = (project_files.get(args, "") + append_content + "\n")
                        else:
                            tool_results.append(f"--- RESULT: append_file {args} ---\nNo content to append.")
                    elif cmd == "edit_file":
                        # Parse <<<OLD ... >>> <<<NEW ... >>> block
                        tool_end = m.end()
                        next_marker_pos = raw_result.find("\n--- TOOL:", tool_end)
                        next_file_pos = raw_result.find("\n--- FILE:", tool_end)
                        # Find the end boundary (next tool, next file, or end of output)
                        boundaries = [p for p in [next_marker_pos, next_file_pos] if p > tool_end]
                        edit_block = raw_result[tool_end:min(boundaries)] if boundaries else raw_result[tool_end:]
                        old_match = re.search(r'<<<OLD\s*\n(.*?)>>>', edit_block, re.DOTALL)
                        new_match = re.search(r'<<<NEW\s*\n(.*?)>>>', edit_block, re.DOTALL)
                        if old_match and new_match:
                            old_text = old_match.group(1).rstrip('\n')
                            new_text = new_match.group(1).rstrip('\n')
                            ok, msg = sandbox.edit_file(args, old_text, new_text)
                            tool_results.append(f"--- RESULT: edit_file {args} ---\n{msg}")
                            if ok:
                                # Update tracked content
                                updated = sandbox.read_file(args)
                                if updated is not None:
                                    project_files[args] = updated
                        else:
                            tool_results.append(f"--- RESULT: edit_file {args} ---\nInvalid format. Use <<<OLD ... >>> <<<NEW ... >>> blocks.")
                    elif cmd == "delete_file":
                        ok = sandbox.delete_file(args)
                        tool_results.append(f"--- RESULT: delete_file {args} ---\n{'Deleted.' if ok else 'File not found.'}")
                        if ok and args in project_files:
                            del project_files[args]
                    elif cmd == "diff":
                        current = sandbox.read_file(args)
                        if current is not None:
                            prev_content = project_files.get(args, "")
                            if prev_content:
                                import difflib
                                old_lines = prev_content.splitlines(keepends=True)
                                new_lines = current.splitlines(keepends=True)
                                diff_lines = list(difflib.unified_diff(old_lines, new_lines, fromfile=f"prev/{args}", tofile=f"current/{args}"))
                                diff_text = "".join(diff_lines) if diff_lines else "(no changes)"
                            else:
                                diff_text = f"(new file — no previous version of {args})"
                            tool_results.append(f"--- RESULT: diff {args} ---\n{diff_text}")
                        else:
                            tool_results.append(f"--- RESULT: diff {args} ---\nFile not found: {args}")
                    elif cmd == "run":
                        # Support both filename.py and inline python -c "code" / python3 -c "code"
                        inline_match = re.match(r'^python[3]?\s+-c\s+["\'](.+)["\']$', args, re.DOTALL)
                        if inline_match:
                            # Inline code: write to temp file and execute
                            inline_code = inline_match.group(1)
                            tmp_name = "_inline_exec.py"
                            sandbox.write_file(tmp_name, inline_code)
                            try:
                                output = await sandbox.run_python_script(tmp_name)
                                tool_results.append(f"--- RESULT: run {args} ---\n{output[:2000]}")
                            except Exception as run_err:
                                tool_results.append(f"--- RESULT: run {args} ---\nExecution error: {run_err}")
                            finally:
                                sandbox.delete_file(tmp_name)
                        elif args.endswith('.py'):
                            try:
                                output = await sandbox.run_python_script(args)
                                tool_results.append(f"--- RESULT: run {args} ---\n{output[:2000]}")
                            except Exception as run_err:
                                tool_results.append(f"--- RESULT: run {args} ---\nExecution error: {run_err}")
                        else:
                            tool_results.append(f"--- RESULT: run {args} ---\nOnly .py files can be executed. Use: run script.py or run python -c \"code\"")
                    elif cmd == "note":
                        # Append to AGENT_NOTES.md
                        notes_file = "AGENT_NOTES.md"
                        existing = sandbox.read_file(notes_file) or ""
                        timestamp = datetime.datetime.now().strftime("%H:%M")
                        new_note = f"\n- [{timestamp}] {args}" if existing else f"# Agent Notes\n\n- [{timestamp}] {args}"
                        sandbox.write_file(notes_file, existing + new_note)
                        tool_results.append(f"--- RESULT: note ---\nNote saved to AGENT_NOTES.md.")
                    else:
                        tool_results.append(f"--- RESULT: {cmd} ---\nUnknown tool: {cmd}")

                    logger.info(f"Workspace tool: {cmd} {args}")

                await broadcast_event({"type": "chat", "text": f"Agent used {len(tool_matches)} tool(s)..."}, user)

                # Feed tool results back as assistant output + tool results for next turn
                exec_prompt.append({"role": "assistant", "content": raw_result})
                exec_prompt.append({"role": "user", "content": "TOOL RESULTS:\n" + "\n\n".join(tool_results) + "\n\nNow continue with your file output (--- FILE: markers) or more tool calls."})
                tool_round += 1

            # Strip markdown fences if the LLM wraps output in them
            fence_match = re.search(r'```(?:html|css|javascript|js|python|py)?\s*\n(.*?)```', result, re.DOTALL)
            if fence_match:
                result = fence_match.group(1).strip()
            elif result.startswith("```"):
                lines = result.split("\n")
                lines = lines[1:]  # Remove first line (```html etc)
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                result = "\n".join(lines)

            # Check for multi-file output (--- FILE: path --- markers)
            file_blocks = re.split(r'^---\s*FILE:\s*(.+?)\s*---\s*$', result, flags=re.MULTILINE)
            step_errors = []  # Track console errors for PROJECT.md

            if len(file_blocks) >= 3:
                # Multi-file output: file_blocks = [preamble, name1, content1, name2, content2, ...]
                files_written = []
                html_file = None
                for i in range(1, len(file_blocks), 2):
                    fname = file_blocks[i].strip()
                    fcontent = file_blocks[i + 1].strip() if i + 1 < len(file_blocks) else ""
                    # Strip markdown fences from individual file content
                    fence_match = re.search(r'```(?:\w+)?\s*\n(.*?)```', fcontent, re.DOTALL)
                    if fence_match:
                        fcontent = fence_match.group(1).strip()
                    sandbox.write_file(fname, fcontent)
                    files_written.append(fname)
                    # Track ALL files for cumulative context
                    if fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                        project_files[fname] = fcontent
                    if fname.endswith(('.html', '.htm')):
                        html_file = fname
                        project_html = fcontent

                # Render the HTML file if one was written
                if html_file:
                    try:
                        screenshot, console_errors = await sandbox.render_and_screenshot(html_file)
                        if screenshot:
                            await push_agent_vision(f"{project_slug}/{os.path.basename(screenshot)}", user)
                        if console_errors:
                            step_errors = console_errors
                            logger.warning(f"Workspace step {step_num}: {len(console_errors)} console errors")
                    except Exception as e:
                        logger.warning(f"Workspace: render failed for step {step_num}: {e}")
                    await push_render_subpage(
                        f"/sandbox/{project_slug}/{html_file}",
                        sandbox.read_file(html_file) or "",
                        user,
                    )

                    # Auto-retry: if console errors found, give agent one chance to fix them
                    if step_errors and not session.get("_retry_used"):
                        session["_retry_used"] = True
                        await broadcast_event({"type": "chat", "text": f"Step {step_num}: {len(step_errors)} console errors detected — agent retrying fix..."}, user)
                        fix_prompt = exec_prompt.copy()
                        fix_prompt.append({"role": "assistant", "content": result})
                        error_text = "\n".join(step_errors[:10])
                        fix_prompt.append({"role": "user", "content": f"CONSOLE ERRORS after rendering:\n{error_text}\n\nDIAGNOSIS: If the error is 'Unexpected end of input', 'SyntaxError', or missing closing brackets/braces, your previous output was likely truncated mid-file. To fix this:\n1. Use --- TOOL: read_file <filename> --- to see the truncated file\n2. Use --- TOOL: edit_file <filename> --- to fix the specific issue (e.g., add missing closing brackets)\nDo NOT rewrite the entire file from scratch."})

                        fix_tokens = []
                        async for token in brain.stream_chat(fix_prompt, inject_persona=False, max_tokens=32768, temperature=0.6):
                            fix_tokens.append(token)
                        fix_result = "".join(fix_tokens).strip()
                        fix_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', fix_result, flags=re.DOTALL | re.IGNORECASE)
                        fix_result = fix_result.strip()

                        fix_blocks = re.split(r'^---\s*FILE:\s*(.+?)\s*---\s*$', fix_result, flags=re.MULTILINE)
                        if len(fix_blocks) >= 3:
                            for i in range(1, len(fix_blocks), 2):
                                fname = fix_blocks[i].strip()
                                fcontent = fix_blocks[i + 1].strip() if i + 1 < len(fix_blocks) else ""
                                fence_m = re.search(r'```(?:\w+)?\s*\n(.*?)```', fcontent, re.DOTALL)
                                if fence_m:
                                    fcontent = fence_m.group(1).strip()
                                sandbox.write_file(fname, fcontent)
                                if fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                                    project_files[fname] = fcontent
                                if fname.endswith(('.html', '.htm')):
                                    html_file = fname
                            # Re-render after fix
                            try:
                                screenshot2, errors2 = await sandbox.render_and_screenshot(html_file)
                                if screenshot2:
                                    await push_agent_vision(f"{project_slug}/{os.path.basename(screenshot2)}", user)
                                step_errors = errors2
                            except Exception:
                                pass
                            await push_render_subpage(
                                f"/sandbox/{project_slug}/{html_file}",
                                sandbox.read_file(html_file) or "",
                                user,
                            )
                            error_after = f" ({len(step_errors)} errors remain)" if step_errors else " (errors fixed!)"
                            await broadcast_event({"type": "chat", "text": f"Step {step_num} auto-fix applied{error_after}"}, user)
                    else:
                        session.pop("_retry_used", None)

                # Store errors so next step can see them
                session["_last_errors"] = step_errors

                completed_work.append(f"Step {step_num}: {step_desc} (DONE) — wrote {', '.join(files_written)}")
                error_summary = f" ({len(step_errors)} console errors)" if step_errors else ""
                await broadcast_event({"type": "chat", "text": f"Step {step_num} complete: {step_desc} (wrote {len(files_written)} files: {', '.join(files_written)}){error_summary}"}, user)

            else:
                # Single-file output — original behavior
                is_html = result.strip().lower().startswith(("<!doctype", "<html", "<div", "<head", "<style"))
                is_python = result.strip().startswith(("import ", "from ", "def ", "class ", "#!"))

                if is_html:
                    # Write to a single project file (cumulative)
                    filename = "project.html"
                    sandbox.write_file(filename, result)
                    project_html = result  # Update cumulative state
                    project_files[filename] = result  # Track for context

                    # Render, screenshot, and capture console errors
                    try:
                        screenshot, console_errors = await sandbox.render_and_screenshot(filename)
                        if screenshot:
                            await push_agent_vision(f"{project_slug}/{os.path.basename(screenshot)}", user)
                        if console_errors:
                            step_errors = console_errors
                    except Exception as e:
                        logger.warning(f"Workspace: render failed for step {step_num}: {e}")

                    session["_last_errors"] = step_errors

                    # Push rendered HTML to live render tab
                    await push_render_subpage(f"/sandbox/{project_slug}/{filename}", result, user)
                    error_summary = f" ({len(step_errors)} console errors)" if step_errors else ""
                    completed_work.append(f"Step {step_num}: {step_desc} (DONE)")
                    await broadcast_event({"type": "chat", "text": f"Step {step_num} complete: {step_desc} ({len(result)} chars written){error_summary}"}, user)

                elif is_python:
                    filename = "main.py"
                    sandbox.write_file(filename, result)
                    project_files[filename] = result
                    # Execute the script
                    await push_agent_state("testing", f"Running {filename}...", user)
                    try:
                        output = await sandbox.run_python_script(filename)
                        await push_agent_plan(
                            plan_text + f"\n\n--- Output from {filename} ---\n{output[:1000]}",
                            user
                        )
                        completed_work.append(f"Step {step_num}: {step_desc} (DONE)\nOutput: {output[:200]}")
                    except Exception as e:
                        completed_work.append(f"Step {step_num}: {step_desc} (ERROR) -> {e}")

                else:
                    # Generic text output — clean think blocks before display
                    clean_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', result, flags=re.DOTALL | re.IGNORECASE)
                    clean_result = clean_result.strip()
                    completed_work.append(f"Step {step_num}: {step_desc} (DONE)\nResult: {clean_result[:200]}")
                    await broadcast_event({"type": "chat", "text": f"Step {step_num} result: {clean_result[:500]}"}, user)

            step_data["status"] = "completed"

            # Update PROJECT.md with progress
            completed_steps_md = "\n".join(
                f"- [x] Step {s['step']}: {s['description']}" if s['status'] == 'completed'
                else f"- [ ] Step {s['step']}: {s['description']}"
                for s in plan
            )
            # List all project files (excluding step snapshots)
            current_files = sandbox.list_files()
            files_section = "\n".join(
                f"- {f}" for f in current_files
            ) or "- (no files yet)"
            # Include unresolved console errors in PROJECT.md
            errors_section = ""
            if step_errors:
                errors_section = f"\n## Known Issues\n" + "\n".join(f"- {e}" for e in step_errors[:10])

            updated_md = f"""# {task_desc}

## Goal
{task_desc}

## Plan
{completed_steps_md}

## Completed Steps
{chr(10).join(completed_work)}

## Files
{files_section}
{errors_section}
"""
            sandbox.write_file("PROJECT.md", updated_md)

        except asyncio.CancelledError:
            step_data["status"] = "pending"
            session["state"] = "stopped"
            await push_agent_state("idle", "Agent cancelled.", user)
            return
        except Exception as e:
            step_data["status"] = "pending"
            logger.error(f"Workspace step {step_num} failed: {e}")
            await push_agent_state("idle", f"Step {step_num} failed: {e}", user)
            await broadcast_event({"type": "chat", "text": f"Step {step_num} error: {e}"}, user)
            return

    # All steps completed
    session["state"] = "complete"
    plan_text = "\n".join(
        f"[x] {s['step']}. {s['description']}" for s in plan
    )
    await push_agent_plan(plan_text, user)
    await push_agent_state("complete", "All steps completed. Review the results.", user)
    await broadcast_event({"type": "chat", "text": "Execution complete. You can review the results or request reworks."}, user)


# --- PLAYLIST WORKSHOP (v3) ---
@app.post("/api/playlist/workshop/plan")
async def api_workshop_plan(request: Request):
    """Generate a tracklist plan for the workshop UI.

    Body: {"description": "...", "count": 8}
    Returns: {"name": "...", "artist_names": [...], "tracks": [{title, artist, style_hint, dj_intro}, ...]}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    playlist_mgr = _deps.get('playlist')
    if not brain or not playlist_mgr:
        return {"error": "Brain or playlist service not available"}

    data = await request.json()
    description = data.get("description", "").strip()
    count = data.get("count", 8)
    variation = data.get("variation", 2)  # 1=Faithful, 2=Medium, 3=Creative
    intro_creativity = data.get("intro_creativity", 2)  # 1=Faithful, 2=Medium, 3=Creative
    lyrics_density = data.get("lyrics_density", "full")  # "full", "sparse", "none"
    plan_dj_intros = data.get("dj_intros", True)  # Whether to include DJ intros in plan
    user_name = data.get("name", "").strip()
    try:
        count = max(3, min(int(count), 30))
    except (ValueError, TypeError):
        count = 8
    try:
        variation = max(1, min(int(variation), 3))
    except (ValueError, TypeError):
        variation = 2
    try:
        intro_creativity = max(1, min(int(intro_creativity), 3))
    except (ValueError, TypeError):
        intro_creativity = 2
    if lyrics_density not in ("full", "sparse", "none"):
        lyrics_density = "full"

    if not description:
        return {"error": "A style description is required"}

    # Use user-provided name or generate one via LLM
    if user_name:
        name = user_name
    else:
        name_prompt = [{"role": "system",
                        "content": f"Create a short, creative playlist name (2-4 words) for this music request: '{description}'. Output ONLY the name, nothing else."}]
        try:
            name = (await brain.chat_text(name_prompt)).strip().strip('"\'')
        except Exception:
            name = description[:30].title()

    # Generate artist names
    artist_prompt = [{"role": "system",
                      "content": f"Create 1-3 fictional artist/band names that fit this music style: '{description}'. Output ONLY the names, comma-separated. Nothing else."}]
    try:
        artist_raw = (await brain.chat_text(artist_prompt)).strip().strip('"\'')
        artist_names = [a.strip() for a in artist_raw.split(",") if a.strip()][:3]
    except Exception:
        artist_names = ["Amina"]

    # Generate tracklist plan
    tracks = await playlist_mgr._plan_tracklist(description, count, brain, artist_names, variation=variation, intro_creativity=intro_creativity, lyrics_density=lyrics_density, dj_intros=plan_dj_intros)

    return {
        "name": name,
        "description": description,
        "artist_names": artist_names,
        "tracks": tracks
    }

@app.post("/api/playlist/workshop/replan-track")
async def api_workshop_replan_track(request: Request):
    """Ask Amina to rework a single track's metadata.

    Body: {"track": {title, artist, style_hint, dj_intro}, "feedback": "...", "playlist_context": "..."}
    Returns: {"track": {title, artist, style_hint, dj_intro}}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    track = data.get("track", {})
    feedback = data.get("feedback", "").strip()
    context = data.get("playlist_context", "")

    prompt = [{"role": "system", "content": f"""You are a music producer. Rework this track based on the user's feedback.

Current track:
- Title: {track.get('title', '')}
- Artist: {track.get('artist', '')}
- Style: {track.get('style_hint', '')}
- DJ Intro: {track.get('dj_intro', '')}
- Lyrics Hint: {track.get('lyrics_hint', '')}

Playlist context: {context}
User feedback: {feedback}

Output EXACTLY one line in this format:
ARTIST | TITLE | STYLE_HINT | DJ_INTRO | LYRICS_HINT

Keep the format strict — pipe-separated, one line only."""}]

    try:
        raw = await brain.chat_text(prompt)
        line = raw.strip().splitlines()[0].strip()
        parts = [p.strip() for p in line.split('|')]
        if len(parts) >= 5:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": parts[3], "lyrics_hint": parts[4]}}
        elif len(parts) >= 4:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": parts[3], "lyrics_hint": ""}}
        elif len(parts) >= 3:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": "", "lyrics_hint": ""}}
        else:
            return {"error": "Could not parse Amina's response", "raw": raw}
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/playlist/workshop/regenerate-intro")
async def api_workshop_regenerate_intro(request: Request):
    """Regenerate the DJ intro for a single track.

    Body: {"track": {title, artist}, "intro_creativity": 2, "playlist_context": "..."}
    Returns: {"dj_intro": "..."}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    track = data.get("track", {})
    intro_creativity = data.get("intro_creativity", 2)
    playlist_context = data.get("playlist_context", "")
    try:
        intro_creativity = max(1, min(int(intro_creativity), 3))
    except (ValueError, TypeError):
        intro_creativity = 2

    title = track.get("title", "Unknown")
    artist = track.get("artist", "Unknown")

    from src.tools.playlist_manager import generate_intro_for_track
    intro = await generate_intro_for_track(brain, title, artist, intro_creativity, playlist_context)
    return {"dj_intro": intro}

@app.post("/api/playlist/workshop/generate")
async def api_workshop_generate(request: Request):
    """Start playlist generation from a finalized workshop plan.

    Body: {"name": "...", "request": "...", "artist_names": [...], "tracks": [...]}
    Returns: {"status": "generating", "name": "..."}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}

    playlist_mgr = _deps.get('playlist')
    brain = _deps.get('brain')
    router = _deps.get('router')
    if not playlist_mgr or not brain or not router:
        return {"error": "Required services not available"}

    data = await request.json()
    tracks = data.get("tracks", [])
    plan = {
        "name": data.get("name", "Workshop Playlist"),
        "request": data.get("request", ""),
        "artist_names": data.get("artist_names", ["Amina"]),
        "tracks": tracks,
        "dj_intros": data.get("dj_intros", True),
        "lyrics_density": data.get("lyrics_density", "full"),
    }

    if not plan["tracks"]:
        return {"error": "No tracks in plan"}

    # Only require composer if there are tracks to generate (not library-only)
    has_generated = any(t.get("source") != "library" for t in tracks)
    if has_generated and not _deps.get("composer"):
        return {"error": "Composer service is offline. Launch it first."}

    import src.tools.playlist_manager as pm
    task = asyncio.create_task(
        playlist_mgr.generate_playlist_from_plan(plan, brain, router, _deps, "text")
    )
    pm.PlaylistManager._background_tasks.add(task)
    task.add_done_callback(pm.PlaylistManager._background_tasks.discard)

    return {"status": "generating", "name": plan["name"], "track_count": len(plan["tracks"])}


@app.get("/api/gallery")
def api_gallery(request: Request):
    """List generated playlists and images. Auth required; scoped by user."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    result = {"playlists": [], "images": []}

    # --- Playlists ---
    playlists_dir = Path(os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music")) / "Amina Generations"
    if playlists_dir.is_dir():
        for entry in sorted(playlists_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_dir():
                continue
            track_files = [f for f in entry.iterdir() if f.suffix.lower() == ".mp3" and "(Full Mix)" not in f.name]
            track_files.sort(key=lambda f: f.name)
            tracks = []
            for tf in track_files:
                tracks.append({
                    "name": tf.name,
                    "download_url": f"/api/playlist_download/{entry.name}/{tf.name}",
                })
            full_mix = next((f for f in entry.iterdir() if "(Full Mix)" in f.name and f.suffix.lower() == ".mp3"), None)
            playlist_info = {
                "name": entry.name,
                "track_count": len(tracks),
                "tracks": tracks,
            }
            if full_mix:
                playlist_info["download_url"] = f"/api/playlist_download/{entry.name}/{full_mix.name}"
            result["playlists"].append(playlist_info)

    # --- Images (per-user directories under data/users/{user}/generated_images/) ---
    image_exts = {".png", ".jpg", ".jpeg", ".webp"}

    def _collect_images(directory, url_prefix=""):
        imgs = []
        if directory.is_dir():
            for img_file in sorted(directory.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if img_file.is_file() and img_file.suffix.lower() in image_exts:
                    url_path = f"{url_prefix}/{img_file.name}" if url_prefix else img_file.name
                    imgs.append({"filename": img_file.name, "url": f"/api/images/{url_path}"})
        return imgs

    # User's own images (new: data/users/{user}/generated_images/)
    result["images"].extend(_collect_images(get_user_images_dir(caller), caller))

    # Legacy fallback: data/generated_images/{user}/
    legacy_user_dir = data_dir / "generated_images" / caller
    if legacy_user_dir.is_dir():
        result["images"].extend(_collect_images(legacy_user_dir, caller))

    # Root-level images are legacy/default — visible to all authenticated users
    legacy_root = data_dir / "generated_images"
    result["images"].extend(_collect_images(legacy_root))

    # Cap at 50 most recent
    result["images"] = result["images"][:50]

    return result


# ── Leaderboard API ─────────────────────────────────────────────────────

_LEADERBOARD_PATH = Path(__file__).parent.parent.parent / "data" / "leaderboard.json"

# Accolades pool — randomly assigned when a track is first added to leaderboard
_ACCOLADE_POOL = [
    {"text": "Certified Banger", "type": "fire"},
    {"text": "Late Night Legend", "type": "legendary"},
    {"text": "Vibe Architect", "type": "chill"},
    {"text": "Instant Classic", "type": "legendary"},
    {"text": "Genre-Defying", "type": ""},
    {"text": "Absolutely Unhinged", "type": "fire"},
    {"text": "Peak Performance", "type": "legendary"},
    {"text": "Smooth Operator", "type": "chill"},
    {"text": "Beat Drop PhD", "type": "fire"},
    {"text": "Studio Sorcery", "type": ""},
    {"text": "Goosebump Generator", "type": "legendary"},
    {"text": "3 AM Anthem", "type": "chill"},
    {"text": "Dangerously Good", "type": "fire"},
    {"text": "Head-Nodder", "type": ""},
    {"text": "Main Character Energy", "type": "legendary"},
    {"text": "Replay Machine", "type": "fire"},
    {"text": "Soul Food", "type": "chill"},
    {"text": "Critical Hit", "type": "fire"},
    {"text": "A.I. Magnum Opus", "type": "legendary"},
    {"text": "Unmistakably Fresh", "type": ""},
    {"text": "Earworm Alert", "type": "fire"},
    {"text": "Chill Pill", "type": "chill"},
    {"text": "Dopamine Dealer", "type": "fire"},
    {"text": "No Skip Zone", "type": "legendary"},
]

# Rating weight: Ian and Maia count most, then Amina, then Default
_RATER_WEIGHTS = {"Ian": 3, "Maia": 3, "Amina": 1, "Default": 1}

# Max duration in seconds for singles (4 minutes)
_MAX_SINGLE_DURATION_S = 240

def _load_leaderboard() -> dict:
    """Load leaderboard data from disk."""
    if _LEADERBOARD_PATH.exists():
        try:
            return json.loads(_LEADERBOARD_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"tracks": {}}

def _save_leaderboard(data: dict):
    """Persist leaderboard data to disk."""
    _LEADERBOARD_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

def _get_track_id(playlist_name: str, filename: str) -> str:
    """Generate a stable ID for a track based on its playlist and filename."""
    import hashlib
    return hashlib.md5(f"{playlist_name}/{filename}".encode()).hexdigest()[:12]

def _get_mp3_duration(filepath: str) -> float:
    """Get duration of an MP3 file in seconds using ffprobe. Returns 0 on failure."""
    import subprocess
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", filepath],
            capture_output=True, text=True, timeout=5
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0

def _compute_weighted_rating(ratings: dict) -> float:
    """Compute weighted average rating from per-user ratings.

    Ian and Maia have weight 3 each, Amina and Default have weight 1.
    """
    if not ratings:
        return 0.0
    total_weight = 0
    total_score = 0.0
    for user, score in ratings.items():
        weight = _RATER_WEIGHTS.get(user, 1)
        total_weight += weight
        total_score += score * weight
    return round(total_score / total_weight, 2) if total_weight > 0 else 0.0

def _load_track_meta(track_path) -> dict:
    """Load metadata for a track. Checks centralized data/song_metadata/ first, then sidecar."""
    basename = track_path.stem  # filename without extension
    # Check centralized metadata directory first
    meta_dir = data_dir / "song_metadata"
    central_meta = meta_dir / (basename + ".meta.json")
    if central_meta.is_file():
        try:
            return json.loads(central_meta.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Fall back to sidecar file next to the audio (legacy)
    sidecar_path = track_path.with_suffix("").with_suffix(".meta.json")
    if not sidecar_path.is_file():
        sidecar_path = Path(str(track_path).rsplit(".", 1)[0] + ".meta.json")
    if sidecar_path.is_file():
        try:
            return json.loads(sidecar_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}

def _assign_accolades(track_id: str, existing_ids: set) -> list:
    """Assign 2-3 random accolades to a new track, favoring variety."""
    import random
    pool = list(_ACCOLADE_POOL)
    random.shuffle(pool)
    count = random.choice([2, 2, 3])  # Usually 2, sometimes 3
    return pool[:count]


@app.get("/api/leaderboard")
def api_leaderboard(request: Request):
    """Return sorted leaderboard: top 10 singles and top 3 full mixes."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    lb = _load_leaderboard()
    needs_save = False
    library_root = Path(os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music"))
    playlists_dir = library_root / "Amina Generations"

    # Scan filesystem for all tracks + merge with stored ratings
    singles = []
    mixes = []

    if playlists_dir.is_dir():
        for entry in sorted(playlists_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_dir():
                continue
            playlist_name = entry.name

            # Collect individual tracks
            track_files = sorted(
                [f for f in entry.iterdir()
                 if f.suffix.lower() == ".mp3" and "(Full Mix)" not in f.name and not f.name.startswith("_intro_")],
                key=lambda f: f.name
            )
            for tf in track_files:
                # Filter out tracks longer than 4 minutes
                duration = _get_mp3_duration(str(tf))
                if duration > _MAX_SINGLE_DURATION_S:
                    continue

                # Use library-relative path for consistent IDs with music browser
                rel_path = str(tf.relative_to(library_root)).replace("\\", "/")
                tid = _track_id_from_path(rel_path)
                # Migrate ratings stored under old ID format (playlist_name/filename)
                old_tid = _get_track_id(playlist_name, tf.name)
                if old_tid != tid and old_tid in lb["tracks"] and tid not in lb["tracks"]:
                    lb["tracks"][tid] = lb["tracks"].pop(old_tid)
                    needs_save = True
                stored = lb["tracks"].get(tid, {})
                meta = _load_track_meta(tf)
                # Parse artist from filename pattern: "Artist - Title.mp3"
                name_no_ext = tf.stem
                artist = meta.get("artist", "")
                title = meta.get("title", name_no_ext)
                if not artist and " - " in name_no_ext:
                    parts = name_no_ext.split(" - ", 1)
                    artist = parts[0].strip()
                    title = parts[1].strip()

                # Per-user ratings → weighted average
                ratings = stored.get("ratings", {})
                # Backwards compat: migrate old single "rating" field
                if not ratings and stored.get("rating"):
                    rated_by = stored.get("rated_by", "")
                    if rated_by:
                        ratings = {rated_by: stored["rating"]}
                weighted_rating = _compute_weighted_rating(ratings)

                # Retroactive accolade assignment for tracks rated before V2
                track_accolades = stored.get("accolades", [])
                if ratings and not track_accolades:
                    track_accolades = _assign_accolades(tid, set(lb["tracks"].keys()))
                    if tid not in lb["tracks"]:
                        lb["tracks"][tid] = stored
                    lb["tracks"].setdefault(tid, {})["accolades"] = track_accolades
                    needs_save = True

                singles.append({
                    "id": tid,
                    "title": title,
                    "name": tf.name,
                    "artist": artist,
                    "playlist": playlist_name,
                    "creator": stored.get("creator", ""),
                    "brain": stored.get("brain", ""),
                    "rating": weighted_rating,
                    "ratings": ratings,
                    "downloads": stored.get("downloads", 0),
                    "accolades": track_accolades,
                    "duration": round(duration),
                    "style": meta.get("style", stored.get("style", "")),
                    "bpm": meta.get("bpm", 0),
                    "key": meta.get("key", ""),
                    "download_url": f"/api/playlist_download/{playlist_name}/{tf.name}",
                    "play_url": f"/api/stream_music?path=" + str(entry / tf.name).replace("\\", "/"),
                })

            # Full mix
            full_mix = next(
                (f for f in entry.iterdir() if "(Full Mix)" in f.name and f.suffix.lower() == ".mp3"),
                None
            )
            if full_mix:
                mix_rel = str(full_mix.relative_to(library_root)).replace("\\", "/")
                mid = _track_id_from_path(mix_rel)
                # Migrate old mix IDs
                old_mid = _get_track_id(playlist_name, full_mix.name)
                if old_mid != mid and old_mid in lb["tracks"] and mid not in lb["tracks"]:
                    lb["tracks"][mid] = lb["tracks"].pop(old_mid)
                    needs_save = True
                stored = lb["tracks"].get(mid, {})
                ratings = stored.get("ratings", {})
                if not ratings and stored.get("rating"):
                    rated_by = stored.get("rated_by", "")
                    if rated_by:
                        ratings = {rated_by: stored["rating"]}
                weighted_rating = _compute_weighted_rating(ratings)

                # Retroactive accolade assignment for mixes rated before V2
                mix_accolades = stored.get("accolades", [])
                if ratings and not mix_accolades:
                    mix_accolades = _assign_accolades(mid, set(lb["tracks"].keys()))
                    lb["tracks"].setdefault(mid, {})["accolades"] = mix_accolades
                    needs_save = True

                mixes.append({
                    "id": mid,
                    "title": playlist_name,
                    "name": full_mix.name,
                    "artist": "",
                    "playlist": playlist_name,
                    "track_count": len(track_files),
                    "creator": stored.get("creator", ""),
                    "brain": stored.get("brain", ""),
                    "rating": weighted_rating,
                    "ratings": ratings,
                    "downloads": stored.get("downloads", 0),
                    "accolades": mix_accolades,
                    "download_url": f"/api/playlist_download/{playlist_name}/{full_mix.name}",
                    "play_url": f"/api/stream_music?path=" + str(entry / full_mix.name).replace("\\", "/"),
                })

    # Persist retroactive accolade assignments
    if needs_save:
        _save_leaderboard(lb)

    # Sort by composite score: weighted_rating * 20 + downloads * 2, then by rating tiebreak
    def sort_key(t):
        return (t["rating"] * 20 + t["downloads"] * 2, t["rating"])
    singles.sort(key=sort_key, reverse=True)
    mixes.sort(key=sort_key, reverse=True)

    return {"singles": singles[:10], "mixes": mixes[:3]}


@app.post("/api/leaderboard/rate")
async def api_leaderboard_rate(request: Request):
    """Rate a track (1-5 stars). Per-user ratings with weighted composite."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    body = await request.json()
    track_id = body.get("id", "")
    rating = body.get("rating", 0)
    if not track_id or not (1 <= rating <= 5):
        return {"error": "Invalid rating (1-5)"}

    lb = _load_leaderboard()
    existing = lb["tracks"].get(track_id, {})

    # First time this track gets rated — assign accolades
    if not existing:
        existing_ids = set(lb["tracks"].keys())
        accolades = _assign_accolades(track_id, existing_ids)
        existing["accolades"] = [{"text": a["text"], "type": a["type"]} for a in accolades]
        existing["creator"] = caller
        # Try to record brain model
        if _deps and _deps.get("brain"):
            brain = _deps["brain"]
            model_path = getattr(brain, "model_path", "")
            if model_path:
                existing["brain"] = Path(model_path).stem
        existing["downloads"] = 0
        existing["ratings"] = {}

    # Store per-user rating
    if "ratings" not in existing:
        existing["ratings"] = {}
    existing["ratings"][caller] = rating
    # Keep backwards-compat "rating" field as weighted average
    existing["rating"] = _compute_weighted_rating(existing["ratings"])
    existing["rated_by"] = caller
    lb["tracks"][track_id] = existing
    _save_leaderboard(lb)

    return {"ok": True, "rating": existing["rating"], "ratings": existing["ratings"]}


def rate_track_programmatic(track_id: str, rating: int, user: str = "Amina") -> dict:
    """Rate a track programmatically (no HTTP request needed).

    Used by scripts and the brain to rate songs as Amina or any user.
    Returns {"ok": True, "rating": weighted_avg} on success or {"error": "..."} on failure.
    """
    if not track_id or not (1 <= rating <= 5):
        return {"error": "Invalid rating (1-5)"}

    lb = _load_leaderboard()
    existing = lb["tracks"].get(track_id, {})

    if not existing:
        existing_ids = set(lb["tracks"].keys())
        accolades = _assign_accolades(track_id, existing_ids)
        existing["accolades"] = [{"text": a["text"], "type": a["type"]} for a in accolades]
        existing["creator"] = user
        existing["downloads"] = 0
        existing["ratings"] = {}

    if "ratings" not in existing:
        existing["ratings"] = {}
    existing["ratings"][user] = rating
    existing["rating"] = _compute_weighted_rating(existing["ratings"])
    existing["rated_by"] = user
    lb["tracks"][track_id] = existing
    _save_leaderboard(lb)

    return {"ok": True, "rating": existing["rating"], "ratings": existing["ratings"]}


@app.post("/api/leaderboard/download")
async def api_leaderboard_download(request: Request):
    """Increment download count for a track."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    body = await request.json()
    track_id = body.get("id", "")
    if not track_id:
        return {"error": "Missing track id"}

    lb = _load_leaderboard()
    if track_id not in lb["tracks"]:
        lb["tracks"][track_id] = {"downloads": 0, "rating": 0, "ratings": {}, "accolades": []}
    lb["tracks"][track_id]["downloads"] = lb["tracks"][track_id].get("downloads", 0) + 1
    _save_leaderboard(lb)

    return {"ok": True, "downloads": lb["tracks"][track_id]["downloads"]}


def _track_id_from_path(rel_path: str) -> str:
    """Generate a stable track ID from a library-relative path."""
    import hashlib
    return hashlib.md5(rel_path.replace("\\", "/").encode()).hexdigest()[:12]


@app.get("/api/music/library/search")
def api_music_library_search(request: Request, q: str = "", folder: str = "", ratings: str = ""):
    """Search or browse the music library. Returns matching songs.

    Query params:
        q: search query (optional, returns all if empty)
        folder: subfolder to browse (optional, relative to library root)
        ratings: if "1", include leaderboard ratings for each track
    Returns: {"songs": [{title, artist, rel_path, filename, description, id, rating, ratings, accolades}, ...], "folders": [...]}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}

    music = _deps.get("music") if _deps else None
    if not music:
        return {"error": "Music service not available"}

    # Ensure library is indexed
    if not music.library_index:
        music._scan_files()

    include_ratings = ratings == "1"
    lb = _load_leaderboard() if include_ratings else {"tracks": {}}

    result = {"songs": [], "folders": []}

    if q.strip():
        # Search mode — use existing search_library
        matches = music.search_library(q.strip())
        for m in matches[:30]:
            rel = m.get("rel_path", m.get("filename", "")).replace("\\", "/")
            tid = _track_id_from_path(rel)
            song_data = {
                "title": m.get("title", ""),
                "rel_path": rel,
                "filename": m.get("filename", ""),
                "description": m.get("description", ""),
                "score": round(m.get("score", 0), 2),
                "id": tid,
            }
            if include_ratings:
                stored = lb["tracks"].get(tid, {})
                song_data["rating"] = _compute_weighted_rating(stored.get("ratings", {}))
                song_data["ratings"] = stored.get("ratings", {})
                song_data["accolades"] = stored.get("accolades", [])
                song_data["downloads"] = stored.get("downloads", 0)
            result["songs"].append(song_data)
    else:
        # Browse mode — list songs and subfolders at given path
        library_root = Path(music.library_path)
        browse_dir = library_root
        if folder:
            safe_folder = Path(folder)
            # Prevent path traversal
            browse_dir = (library_root / safe_folder).resolve()
            if not str(browse_dir).startswith(str(library_root.resolve())):
                return {"error": "Access denied"}

        if not browse_dir.is_dir():
            return {"error": "Folder not found"}

        # List subfolders (return full relative paths for deep navigation)
        for entry in sorted(browse_dir.iterdir()):
            if entry.is_dir():
                rel_folder = str(entry.relative_to(library_root)).replace("\\", "/")
                result["folders"].append(rel_folder)

        # List songs in this folder (non-recursive)
        for entry in sorted(browse_dir.iterdir()):
            if entry.is_file() and entry.suffix.lower() == ".mp3":
                rel = str(entry.relative_to(library_root)).replace("\\", "/")
                tid = _track_id_from_path(rel)
                # Look up title from index (index uses OS separators)
                rel_os = str(entry.relative_to(library_root))
                idx_entry = next(
                    (e for e in music.library_index if e.get("rel_path") == rel_os),
                    None
                )
                title = idx_entry["title"] if idx_entry else entry.stem
                song_data = {
                    "title": title,
                    "rel_path": rel,
                    "filename": entry.name,
                    "description": idx_entry.get("description", "") if idx_entry else "",
                    "id": tid,
                }
                if include_ratings:
                    stored = lb["tracks"].get(tid, {})
                    song_data["rating"] = _compute_weighted_rating(stored.get("ratings", {}))
                    song_data["ratings"] = stored.get("ratings", {})
                    song_data["accolades"] = stored.get("accolades", [])
                    song_data["downloads"] = stored.get("downloads", 0)
                result["songs"].append(song_data)

    return result


@app.get("/api/images/{path:path}")
def api_serve_image(path: str, request: Request):
    """Serve generated images. Path is 'user/filename.png' or 'filename.png'."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}

    parts = Path(path).parts

    if len(parts) >= 2:
        # path is "user/filename.png" — check ownership
        owner = parts[0]
        if caller not in PROTECTED_USERS and owner != caller:
            return {"error": "Access denied"}
        filename = parts[1]
        # Try new per-user path first, then legacy
        image_path = resolve_media_path(owner, "generated_images", filename)
        if image_path is None:
            image_path = data_dir / "generated_images" / filename  # will 404 below
    else:
        # Root-level image — legacy/default, accessible to all authenticated users
        filename = parts[0] if parts else path
        image_path = data_dir / "generated_images" / filename

    image_path = image_path.resolve()
    # Must be under data_dir
    if not str(image_path).startswith(str(data_dir.resolve())):
        return {"error": "Access denied"}
    if not image_path.exists():
        return {"error": "Image not found"}

    return FileResponse(str(image_path), media_type="image/png", filename=image_path.name)

@app.get("/api/videos/{path:path}")
def api_serve_video(path: str, request: Request):
    """Serve generated videos. Path is 'user/filename.mp4' or 'filename.mp4'."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}

    parts = Path(path).parts

    if len(parts) >= 2:
        owner = parts[0]
        if caller not in PROTECTED_USERS and owner != caller:
            return {"error": "Access denied"}
        filename = parts[1]
        # Try new per-user path first, then legacy
        video_path = resolve_media_path(owner, "generated_videos", filename)
        if video_path is None:
            video_path = data_dir / "generated_videos" / filename  # will 404 below
    else:
        filename = parts[0] if parts else path
        video_path = data_dir / "generated_videos" / filename

    video_path = video_path.resolve()
    if not str(video_path).startswith(str(data_dir.resolve())):
        return {"error": "Access denied"}
    if not video_path.exists():
        return {"error": "Video not found"}

    return FileResponse(str(video_path), media_type="video/mp4", filename=video_path.name)


@app.post("/api/media/share")
async def api_share_media(request: Request):
    """Share a user-owned media file so all users can access it.

    Copies the file to the root-level legacy directory (data/generated_images/
    or data/generated_videos/) which is accessible to all authenticated users.
    Only PROTECTED_USERS can share media.

    Body: {"type": "image"|"video", "filename": "file.png"}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if user not in PROTECTED_USERS:
        return {"error": "Only admin users can share media"}

    body = await request.json()
    media_type = body.get("type", "")
    filename = body.get("filename", "")
    if media_type not in ("image", "video"):
        return {"error": "type must be 'image' or 'video'"}
    if not filename or "/" in filename or "\\" in filename:
        return {"error": "Invalid filename"}

    subdir = "generated_images" if media_type == "image" else "generated_videos"

    # Find the source file (new per-user path, then legacy user path)
    source = resolve_media_path(user, subdir, filename)
    if source is None:
        return {"error": f"File not found: {filename}"}

    # Destination: root-level shared directory
    shared_dir = data_dir / subdir
    shared_dir.mkdir(parents=True, exist_ok=True)
    dest = shared_dir / filename

    if dest.exists():
        return {"error": f"A shared file with name '{filename}' already exists"}

    try:
        shutil.copy2(str(source), str(dest))
        logger.info(f"Media shared: {user} shared {media_type} '{filename}' to {shared_dir}")
        return {"ok": True, "message": f"'{filename}' is now shared with all users",
                "url": f"/api/{'images' if media_type == 'image' else 'videos'}/{filename}"}
    except Exception as e:
        logger.error(f"Failed to share media: {e}")
        return {"error": f"Failed to share: {e}"}


# --- Reference image temp storage for Image Studio ---
_REFERENCE_IMAGE_DIR = Path(__file__).parent.parent.parent / "data" / "temp_references"
_REFERENCE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
_REFERENCE_MAX_AGE_HOURS = 24

def _cleanup_old_references():
    """Remove reference images older than _REFERENCE_MAX_AGE_HOURS."""
    try:
        cutoff = time.time() - (_REFERENCE_MAX_AGE_HOURS * 3600)
        for f in _REFERENCE_IMAGE_DIR.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
    except Exception:
        pass  # Non-critical cleanup

@app.post("/api/image-studio/upload-reference")
async def api_image_studio_upload_reference(request: Request):
    """Upload a reference image for Image Studio generation.

    Accepts raw image bytes with Content-Type header indicating the image type.
    Also accepts multipart form-data with field name 'image'.
    Returns: {"ref_path": "...", "ref_id": "..."}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    content_type = request.headers.get("content-type", "")
    ref_id = uuid.uuid4().hex[:12]

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("image")
        if not upload:
            return {"error": "No image field in form data"}
        image_data = await upload.read()
        ext = Path(upload.filename).suffix if upload.filename else ".png"
    else:
        image_data = await request.body()
        if not image_data:
            return {"error": "No image data received"}
        # Detect format from content-type or default to .png
        if "jpeg" in content_type or "jpg" in content_type:
            ext = ".jpg"
        elif "webp" in content_type:
            ext = ".webp"
        else:
            ext = ".png"

    # Validate extension
    if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        ext = ".png"

    _cleanup_old_references()

    filename = f"ref_{user}_{ref_id}{ext}"
    ref_path = _REFERENCE_IMAGE_DIR / filename
    ref_path.write_bytes(image_data)

    return {"ref_path": str(ref_path), "ref_id": ref_id}

@app.post("/api/image-studio/generate-video")
async def api_image_studio_generate_video(request: Request):
    """Generate a video from the Image Studio page.

    Body: {"prompt": "...", "negative": "...", "workflow": "t2v"|"i2v",
           "width": int, "height": int, "duration": int, "ref_path": "..."}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    ref_path = body.get("ref_path")
    # Auto-select i2v workflow when reference image is provided
    workflow = body.get("workflow", "t2v")
    if ref_path and workflow == "t2v":
        workflow = "i2v"

    from src.tools.comfyui import comfy_ltx
    result = await comfy_ltx.generate_video_studio(
        prompt_text=prompt,
        neg_prompt=body.get("negative", ""),
        workflow_name=workflow,
        input_image_path=ref_path,
        width=body.get("width", 768),
        height=body.get("height", 512),
        duration_seconds=body.get("duration", 9),
        user=user,
    )
    return result

@app.get("/api/gallery/videos")
async def api_gallery_videos(request: Request):
    """List generated videos for the current user."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    results = []

    # User-specific videos (new: data/users/{user}/generated_videos/)
    user_vid_dir = get_user_videos_dir(user)
    if user_vid_dir.is_dir():
        for f in sorted(user_vid_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix.lower() == ".mp4":
                results.append({
                    "filename": f.name,
                    "url": f"/api/videos/{user}/{f.name}",
                })

    # Legacy fallback: data/generated_videos/{user}/
    legacy_vid_dir = data_dir / "generated_videos" / user
    if legacy_vid_dir.is_dir():
        for f in sorted(legacy_vid_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix.lower() == ".mp4":
                results.append({
                    "filename": f.name,
                    "url": f"/api/videos/{user}/{f.name}",
                })

    # Root-level videos (legacy/default, accessible to all authenticated users)
    legacy_root = data_dir / "generated_videos"
    if legacy_root.is_dir():
        for f in sorted(legacy_root.iterdir(), key=lambda p: p.stat().st_mtime if p.is_file() else 0, reverse=True):
            if f.is_file() and f.suffix.lower() == ".mp4":
                results.append({
                    "filename": f.name,
                    "url": f"/api/videos/{f.name}",
                })
    return {"videos": results}

@app.post("/api/image-studio/generate")
async def api_image_studio_generate(request: Request):
    """Generate an image from the Image Studio page.

    Body: {"prompt": "...", "mode": "normal"|"manga", "negative": "...",
           "width": int, "height": int, "style": "color"|"bw"|"watercolor"|"custom"}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    mode = body.get("mode", "normal")
    if mode not in ("normal", "manga"):
        mode = "normal"

    negative = body.get("negative", "").strip() or None
    width = body.get("width")
    height = body.get("height")
    style = body.get("style", "color")

    # Auto-prepend manga style tags when not using compose (which bakes them in)
    if mode == "manga" and style != "custom":
        _style_tags = {
            "color": {"positive": "anime coloring, vibrant colors, cel shading, detailed", "negative": "monochrome, greyscale, sketch, lineart only"},
            "bw": {"positive": "monochrome, greyscale, manga, screentone, ink, traditional media, newspaper print", "negative": "color, vibrant, colorful, painting"},
            "watercolor": {"positive": "watercolor (medium), soft colors, painted, fluid brushstrokes, artistic, anime watercolor", "negative": "digital art, cel shading, flat color, screentone, monochrome"},
        }
        stags = _style_tags.get(style, _style_tags["color"])
        if stags["positive"]:
            prompt = f"{stags['positive']}, {prompt}"
        if stags["negative"]:
            if negative:
                negative = f"{stags['negative']}, {negative}"
            else:
                negative = stags["negative"]

    ref_path = body.get("ref_path")

    from src.tools.comfyui.comfy_image import generate_image_studio
    result = await generate_image_studio(
        prompt, workflow_name=mode,
        negative_text=negative, width=width, height=height,
        input_image_path=ref_path,
        user=user,
    )
    return result


@app.post("/api/image-studio/generate-manga-page")
async def api_image_studio_generate_manga_page(request: Request):
    """Generate a multi-panel manga page with character consistency.

    Body: {
        "storyboard": [{"prompt": "...", "negative": "...", "width": 832, "height": 1216,
                         "ip_weight": 0.65}, ...],
        "dialogues": ["Line 1", ...],
        "shapes": ["bubble", "box", ...],
        "ref_path": "...",
        "filter": "greyscale"|"ink"|"binary"|"none",
        "style": "color"|"bw"|"watercolor"|"custom"
    }
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    body = await request.json()
    storyboard = body.get("storyboard", [])
    if not storyboard or len(storyboard) > 5:
        return {"error": "Storyboard must have 1-5 panels"}

    for i, panel in enumerate(storyboard):
        if not panel.get("prompt", "").strip():
            return {"error": f"Panel {i+1} is missing a prompt"}

    dialogues = body.get("dialogues")
    shapes = body.get("shapes")
    ref_path = body.get("ref_path")
    manga_filter = body.get("filter", "none")
    style = body.get("style", "bw")
    if style == "custom":
        style = None

    from src.tools.comfyui.comfy_image import generate_manga_page
    result = await generate_manga_page(
        storyboard=storyboard,
        dialogues=dialogues,
        shapes=shapes,
        ref_image_path=ref_path,
        manga_filter=manga_filter,
        style=style,
        user=user,
    )
    return result


@app.post("/api/image-studio/compose-prompt")
async def api_image_studio_compose_prompt(request: Request):
    """Use the brain LLM to rewrite a user prompt into an optimized image generation prompt.

    Body: {"prompt": "...", "mode": "normal"|"manga"}
    Returns: {"composed_prompt": "...", "negative": "..."}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    mode = body.get("mode", "normal")
    style = body.get("style", "color")

    # Manga style keyword maps
    _manga_style_tags = {
        "color": {
            "positive": "anime coloring, vibrant colors, cel shading, detailed",
            "negative": "monochrome, greyscale, sketch, lineart only",
        },
        "bw": {
            "positive": "monochrome, greyscale, manga, screentone, ink, traditional media, newspaper print",
            "negative": "color, vibrant, colorful, painting",
        },
        "watercolor": {
            "positive": "watercolor (medium), soft colors, painted, fluid brushstrokes, artistic, anime watercolor",
            "negative": "digital art, cel shading, flat color, screentone, monochrome",
        },
        "custom": {"positive": "", "negative": ""},
    }

    if mode == "manga":
        style_info = _manga_style_tags.get(style, _manga_style_tags["color"])
        style_instruction = ""
        if style != "custom" and style_info["positive"]:
            style_instruction = f" The target style is: {style_info['positive']}. Incorporate these style tags into your prompt."
        system_msg = (
            "You are an expert Stable Diffusion prompt engineer specializing in anime/manga art with Illustrious-XL. "
            "Given a user's image request, rewrite it as an optimized prompt using danbooru-style tags and natural language. "
            "Include quality tags (masterpiece, best quality, highly detailed), character details, pose, expression, setting, "
            f"lighting, and art style tags.{style_instruction} Also provide a negative prompt to avoid common issues. "
            "Respond with ONLY a JSON object: {\"prompt\": \"...\", \"negative\": \"...\"}"
        )
    else:
        system_msg = (
            "You are an expert image prompt engineer for text-to-image AI models. "
            "Given a user's image request, rewrite it as a detailed, optimized prompt that will produce the best results. "
            "Include details about composition, lighting, style, colors, mood, and technical quality terms. "
            "Also provide a negative prompt listing things to avoid. "
            "Respond with ONLY a JSON object: {\"prompt\": \"...\", \"negative\": \"...\"}"
        )

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Rewrite this into an optimized image generation prompt: {prompt}"},
    ]

    try:
        text = await brain.chat_text(messages, inject_persona=False)
        text = text.strip()
        # Try to parse as JSON
        import json as _json
        # Strip markdown fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        parsed = _json.loads(text)
        return {
            "composed_prompt": parsed.get("prompt", prompt),
            "negative": parsed.get("negative", ""),
        }
    except Exception as e:
        logger.warning(f"Prompt compose failed: {e}")
        return {"error": f"Failed to compose prompt: {e}"}


@app.get("/api/playlist_download/{playlist_name}/{filename}")
def api_playlist_download(playlist_name: str, filename: str):
    """Serve generated playlist files (concatenated MP3) for download."""
    playlists_dir = Path(os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music")) / "Amina Generations"
    # Sanitize both components to prevent path traversal
    safe_playlist = Path(playlist_name).name
    safe_filename = Path(filename).name
    file_path = (playlists_dir / safe_playlist / safe_filename).resolve()
    if not str(file_path).startswith(str(playlists_dir.resolve())):
        return {"error": "Access denied"}
    if not file_path.exists():
        return {"error": "File not found"}
    return FileResponse(
        str(file_path), media_type="audio/mpeg", filename=safe_filename,
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'}
    )

@app.get("/api/stream_music")
async def stream_music(path: str, request: Request):
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}
    # Validate path is within the music library to prevent path traversal
    allowed_dir = Path(os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music")).resolve()
    # Support both absolute and library-relative paths
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = allowed_dir / candidate
    resolved = candidate.resolve()
    if not str(resolved).startswith(str(allowed_dir)):
        return {"error": "Access denied"}
    if not resolved.exists():
        return {"error": "File not found"}
    return FileResponse(str(resolved), media_type="audio/mpeg", filename=resolved.name)

# ---------------------------------------------------------------------------
# Story Studio API
# ---------------------------------------------------------------------------

@app.post("/api/story/plan")
async def api_story_plan(request: Request):
    """Generate a story chapter plan for the workshop UI.

    Body: {"title": "...", "genre": "fantasy", "perspective": "third",
           "chapter_count": 5, "description": "..."}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    title = data.get("title", "").strip()  # optional — empty is OK
    genre = data.get("genre", "fantasy").strip()
    perspective = data.get("perspective", "third")
    chapter_count = max(1, min(int(data.get("chapter_count", 5)), 30))
    description = data.get("description", "").strip()
    nsfw = bool(data.get("nsfw", False))

    # Personality injection (optional)
    personality = ""
    if data.get("use_personality"):
        user = _get_request_user(request)
        if user:
            p_path = _user_path(user, "personality.txt")
            if p_path.exists():
                try:
                    personality = p_path.read_text(encoding="utf-8").strip()
                except OSError:
                    pass

    from src.tools.story_manager import plan_story
    try:
        plan = await plan_story(brain, title, genre, perspective, chapter_count,
                                description, nsfw=nsfw, personality=personality)
        return plan
    except Exception as e:
        log.error("Story plan generation failed: %s", e)
        return {"error": str(e)}

@app.post("/api/story/replan-chapter")
async def api_story_replan_chapter(request: Request):
    """Re-plan a single chapter based on user feedback.

    Body: {"chapter": {...}, "feedback": "...", "story_context": "..."}
    """
    if not _get_request_user(request):
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    chapter = data.get("chapter", {})
    feedback = data.get("feedback", "").strip()
    story_context = data.get("story_context", "")

    if not feedback:
        return {"error": "No feedback provided"}

    from src.tools.story_manager import replan_chapter
    updated = await replan_chapter(brain, chapter, feedback, story_context)
    return {"chapter": updated}

@app.post("/api/story/generate")
async def api_story_generate(request: Request):
    """Start story generation from a finalized plan (fire-and-forget).

    Body: {"title": "...", "genre": "...", "perspective": "...", "chapters": [...]}
    """
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    if not _deps:
        return {"error": "Services not ready"}
    brain = _deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    chapters = data.get("chapters", [])
    if not chapters:
        return {"error": "No chapters in plan"}

    # Personality injection if requested
    personality = ""
    if data.get("use_personality"):
        p_path = _user_path(user, "personality.txt")
        if p_path.exists():
            try:
                personality = p_path.read_text(encoding="utf-8").strip()
            except OSError:
                pass

    plan = {
        "title": data.get("title", "") or "Untitled Story",
        "genre": data.get("genre", "fiction"),
        "perspective": data.get("perspective", "third"),
        "description": data.get("description", ""),
        "nsfw": bool(data.get("nsfw", False)),
        "personality": personality,
        "chapters": chapters,
    }

    from src.tools import story_manager as sm
    task = asyncio.create_task(
        sm.generate_story(plan, _deps, user, broadcast_fn=broadcast_event)
    )
    sm._background_tasks.add(task)
    task.add_done_callback(sm._background_tasks.discard)

    return {"status": "generating", "title": plan["title"], "chapter_count": len(chapters)}

@app.post("/api/story/cancel")
def api_story_cancel(request: Request):
    """Cancel the active story generation for the current user."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    from src.tools.story_manager import request_cancel
    cancelled = request_cancel(user)
    return {"cancelled": cancelled}

@app.get("/api/story/list")
def api_story_list(request: Request):
    """List all generated stories for the current user."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    from src.tools.story_manager import list_stories
    return {"stories": list_stories(user)}

@app.get("/api/story/chapter-text/{story_folder}/{chapter_num}")
def api_story_chapter_text(story_folder: str, chapter_num: int, request: Request):
    """Retrieve the text content of a specific chapter from a past story."""
    user = _get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.story_manager import get_story_chapter_text
    text = get_story_chapter_text(user, story_folder, chapter_num)
    if text is None:
        return {"error": "Chapter text not found"}
    return {"text": text}

@app.get("/api/story/audio/{user}/{story_folder}/{filename}")
def api_story_audio(user: str, story_folder: str, filename: str, request: Request):
    """Serve a chapter audio file."""
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}
    # Users can only access their own story audio
    if caller != user:
        return {"error": "Access denied"}
    from src.tools.story_manager import get_story_chapter_audio
    audio_path = get_story_chapter_audio(user, story_folder, filename)
    if not audio_path:
        return {"error": "Audio file not found"}
    return FileResponse(str(audio_path), media_type="audio/wav", filename=filename)