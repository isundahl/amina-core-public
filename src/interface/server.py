from fastapi import FastAPI, WebSocket, Request
from starlette.websockets import WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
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

_startup_hook = None


def set_startup_hook(fn):
    """Register a coroutine function to run on FastAPI startup."""
    global _startup_hook
    _startup_hook = fn


@asynccontextmanager
async def lifespan(app: FastAPI):
    if _startup_hook is not None:
        asyncio.create_task(_startup_hook())
    yield


app = FastAPI(lifespan=lifespan)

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

# Tickets data helpers moved to routes/tickets.py — re-export for backwards compat
from src.interface.routes.tickets import _load_tickets, _save_tickets, tickets_file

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

# Service management, TTS/STT, schedule, and vision routes extracted to routes/services.py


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
# Tickets, chat, and chats routes moved to routes/tickets.py and routes/chat.py


# Memory, profile, and personality routes moved to routes/memory.py
# Re-export commonly used symbols for backwards compatibility
from src.interface.routes.memory import (
    data_dir, PROTECTED_USERS, _user_path, _load_profile, _save_profile,
    _normalize_fact, _load_personality, _save_personality, _personality_path,
    DEFAULT_PERSONALITY, DEFAULT_PERSONALITY_GENERIC,
)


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


@app.post("/api/brain/reload")
async def api_brain_reload(request: Request):
    """Reload the current user's brain model (re-swap to the same configured model).

    Called by workspace.html when the user exits the workspace, so that Amina's
    main llama-cpp-python brain is reloaded after llama-server has been in use.
    Returns immediately — the reload runs as a background task.
    """
    caller = _get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    try:
        from src.main_service import swap_brain_model
        import asyncio
        asyncio.create_task(swap_brain_model(caller))
        return {"ok": True, "message": "Brain reload queued"}
    except Exception as e:
        logger.error(f"Brain reload failed: {e}")
        return {"error": f"Brain reload failed: {e}"}


# Workspace routes extracted to src/interface/routes/workspace.py

# Playlist workshop routes extracted to routes/playlist.py


# Gallery, leaderboard, and media routes extracted to src/interface/routes/leaderboard.py and image_studio.py

# Image Studio, playlist download, and music streaming routes extracted to src/interface/routes/image_studio.py

# ---------------------------------------------------------------------------
# Extracted route modules — included at end of file to avoid circular imports
# ---------------------------------------------------------------------------
from src.interface.routes.tickets import router as _tickets_router
from src.interface.routes.chat import router as _chat_router
from src.interface.routes.chat import (
    api_handle_command, api_chat, api_list_chats, api_create_chat,
    api_switch_chat, api_delete_chat, api_chat_history, api_rename_chat,
)
from src.interface.routes.memory import router as _memory_router
from src.interface.routes.workspace import router as _workspace_router
from src.interface.routes.workspace import _workspace_sessions  # compat stub
from src.interface.routes.story import router as _story_router
from src.interface.routes.image_studio import router as _image_studio_router
from src.interface.routes.image_studio import (
    _REFERENCE_IMAGE_DIR, _cleanup_old_references,
    api_image_studio_generate, api_image_studio_compose_prompt,
    api_image_studio_generate_video, api_image_studio_generate_manga_page,
    api_image_studio_upload_reference,
    api_serve_image, api_gallery, api_gallery_videos,
    api_share_media, api_serve_video,
    api_playlist_download, stream_music,
)
from src.interface.routes.leaderboard import router as _leaderboard_router
from src.interface.routes.leaderboard import (
    _load_leaderboard, _save_leaderboard, _get_track_id, _get_mp3_duration,
    _compute_weighted_rating, _load_track_meta, _assign_accolades,
    _track_id_from_path, rate_track_programmatic,
    _LEADERBOARD_PATH, _MAX_SINGLE_DURATION_S,
)
from src.interface.routes.services import router as _services_router
from src.interface.routes.services import (
    api_service_state, api_vram_check,
    api_composer_status, api_composer_toggle,
    api_image_gen_status, api_image_gen_toggle,
    api_desktop_agent_status, api_desktop_agent_toggle,
    api_personaplex_status, api_personaplex_toggle,
    api_service_owners, api_deload_response,
    _apply_voice_preference,
    api_tts_status, api_tts_toggle,
    api_stt_status, api_stt_toggle,
    api_personaplex_generate_prompts,
    api_schedule_list, api_schedule_add, api_schedule_delete,
    api_vision_frame, api_vision_screenshot,
)
from src.interface.routes.playlist import router as _playlist_router
from src.interface.routes.playlist import (
    api_workshop_plan, api_workshop_replan_track,
    api_workshop_regenerate_intro, api_workshop_generate,
)

app.include_router(_tickets_router)
app.include_router(_chat_router)
app.include_router(_memory_router)
app.include_router(_workspace_router)
app.include_router(_story_router)
app.include_router(_image_studio_router)
app.include_router(_leaderboard_router)
app.include_router(_services_router)
app.include_router(_playlist_router)