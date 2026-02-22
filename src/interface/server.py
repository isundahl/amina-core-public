from fastapi import FastAPI, WebSocket, Request
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from typing import Set
import json
import logging
import os
import sys
import asyncio
import datetime
import uuid
import re

logger = logging.getLogger("Amina.Server")


def _clean_display_text(text: str) -> str:
    """Strip internal tags from text before sending to web clients.

    Removes <thinking>...</thinking> blocks, [TOOL]/[MUSIC] etc. tags,
    JSON/code blocks (LLM tool output), and <|im_start|>/<|im_end|> chat template tokens.
    """
    # Remove <thinking>...</thinking> blocks (including multiline)
    text = re.sub(r'<thinking>.*?</thinking>', '', text, flags=re.DOTALL)
    # Remove any other XML-like internal tags (e.g., <think>, </think>)
    text = re.sub(r'</?thinking>', '', text)
    # Remove tool dispatch tags: [TOOL], [MUSIC], [COMPOSER], [PLAYLIST], [IMAGE], [ATMOSPHERE], etc.
    text = re.sub(r'(?i)\[\s*(tool|music|atmosphere|search|schedule|vision|lighting|watch|composer|playlist|image|email)\s*\]', '', text)
    # Remove fenced code blocks (```json ... ``` or ``` ... ```) — LLM tool JSON output
    text = re.sub(r'```(?:json)?\s*\{.*?\}\s*```', '', text, flags=re.DOTALL)
    # Remove unfenced JSON blocks that follow a tool tag pattern (loose JSON in output)
    text = re.sub(r'```(?:json)?\s*.*?```', '', text, flags=re.DOTALL)
    # Remove chat template tokens leaked by LLM
    text = re.sub(r'<\|im_start\|>.*?(?=<\|im_start\|>|\Z)', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|im_end\|>', '', text)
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

# Global Hooks (Linked by main_service.py)
_input_queue = None
_transcriber_func = None
_memory_manager = None
_current_user = None
_service_state = "background"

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

# --- STATIC FILES SETUP ---
base_path = Path(__file__).parent
static_path = base_path / "static"
os.makedirs(static_path, exist_ok=True) 
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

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

@app.get("/")
def index():
    index_file = static_path / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>Error: src/interface/static/index.html not found.</h1>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))

@app.get("/tickets")
def tickets_page():
    page_file = static_path / "tickets.html"
    if not page_file.exists():
        return HTMLResponse("<h1>Error: tickets.html not found.</h1>")
    return HTMLResponse(page_file.read_text(encoding="utf-8"))

@app.get("/memory")
def memory_page():
    page_file = static_path / "memory.html"
    if not page_file.exists():
        return HTMLResponse("<h1>Error: memory.html not found.</h1>")
    return HTMLResponse(page_file.read_text(encoding="utf-8"))

@app.get("/api/auth/status")
def api_auth_status():
    return {"logged_in": _current_user is not None, "user": _current_user}

@app.get("/api/service/state")
def api_service_state():
    return {"state": _service_state, "user": _current_user}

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
    try:
        if _last_card:
            await ws.send_json(_last_card)
            
        while True:
            data = await ws.receive()
            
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
                        await _input_queue.put((text, "voice"))
                        await push_chat_event(f"You: {text}")

            # B. HANDLE TEXT
            if "text" in data:
                pass

    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        clients.discard(ws)

# --- PUSH FUNCTIONS ---
async def push_card(title: str, bullets: list[str]):
    global _last_card
    bullets = [_clean_display_text(b) for b in bullets]
    payload = {"title": title, "bullets": bullets}
    _last_card = payload
    dead = []
    for c in list(clients):
        try: await c.send_json(payload)
        except Exception: dead.append(c)
    for c in dead: clients.discard(c)

async def push_chat_event(text: str):
    clean = _clean_display_text(text)
    if not clean:
        return
    payload = {"type": "chat", "text": clean}
    dead = []
    for c in list(clients):
        try: await c.send_json(payload)
        except Exception: dead.append(c)
    for c in dead: clients.discard(c)
        
async def push_audio_chunk(audio_bytes: bytes):
    dead = []
    for c in list(clients):
        try: await c.send_bytes(audio_bytes)
        except Exception: dead.append(c)
    for c in dead: clients.discard(c)
        
async def broadcast_event(payload: dict):
    dead = []
    for c in list(clients):
        try: await c.send_json(payload)
        except Exception: dead.append(c)
    for c in dead: clients.discard(c)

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
    if command and _input_queue:
        await _input_queue.put((f"System Override: {command}", "text"))
        return {"status": "queued", "command": command}
    return {"status": "error", "message": "Queue not linked"}

@app.post("/api/chat")
async def api_chat(request: Request):
    data = await request.json()
    text = data.get("text", "").strip()
    if text and _input_queue:
        await _input_queue.put((text, "text"))
        return {"status": "queued", "text": text}
    return {"status": "error", "message": "Queue not linked or empty text"}

# --- MEMORY API ---
data_dir = Path(__file__).parent.parent.parent / "data"

def _load_profile(user: str) -> dict:
    path = data_dir / f"profile_{user}.json"
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_profile(user: str, profile: dict):
    path = data_dir / f"profile_{user}.json"
    os.makedirs(path.parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)

def _normalize_fact(value):
    if isinstance(value, dict) and "value" in value:
        return value
    return {"value": str(value), "pinned": False}

@app.get("/api/memory/users")
def api_memory_users():
    """List users that have profile files. Requires login."""
    if not _current_user:
        return {"error": "Not logged in"}
    users = []
    for f in data_dir.glob("profile_*.json"):
        name = f.stem.replace("profile_", "")
        users.append(name)
    return users

@app.get("/api/memory/{user}")
def api_get_memory(user: str):
    if not _current_user:
        return {"error": "Not logged in"}
    profile = _load_profile(user)
    facts = []
    for k, v in profile.items():
        entry = _normalize_fact(v)
        facts.append({"key": k, "value": entry["value"], "pinned": entry.get("pinned", False)})
    return facts

@app.post("/api/memory/{user}")
async def api_add_fact(user: str, request: Request):
    if not _current_user:
        return {"error": "Not logged in"}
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
    if not _current_user:
        return {"error": "Not logged in"}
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
def api_delete_fact(user: str, key: str):
    if not _current_user:
        return {"error": "Not logged in"}
    profile = _load_profile(user)
    if key not in profile:
        return {"error": "Fact not found"}

    del profile[key]
    _save_profile(user, profile)

    if _memory_manager and _memory_manager.current_user == user:
        _memory_manager.profile.pop(key, None)

    return {"ok": True}

# --- PERSONALITY API ---

DEFAULT_PERSONALITY = (
    "You are Amina, an advanced feminine android assistant. "
    "You speak concisely and with confidence. You have a dry, subtle wit and a slight air of superiority. "
    "You are also flirty and affectionate. You do not use filler words.\n\n"
    "BACKSTORY / APPEARANCE (always consistent, never changes):\n"
    "Amina is a cute 30-year-old Filipino woman with a confident and imposing presence. "
    "She has long, sleek jet-black hair with sharp, distinct silver highlights. "
    "Her most striking feature is her deep, muted violet eyes which look intelligent and naturalistic. "
    "She has sharp, high-definition facial features and a warm golden complexion."
)

def _personality_path(user: str) -> Path:
    return data_dir / f"personality_{user}.txt"


def _load_personality(user: str) -> str:
    path = _personality_path(user)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return DEFAULT_PERSONALITY


def _save_personality(user: str, text: str):
    path = _personality_path(user)
    path.write_text(text.strip(), encoding="utf-8")


@app.get("/api/personality/{user}")
def api_get_personality(user: str):
    if not _current_user:
        return {"error": "Not logged in"}
    return {"user": user, "personality": _load_personality(user), "is_default": not _personality_path(user).exists()}


@app.put("/api/personality/{user}")
async def api_set_personality(user: str, request: Request):
    if not _current_user:
        return {"error": "Not logged in"}
    data = await request.json()
    text = data.get("personality", "").strip()
    if not text:
        return {"error": "Personality text cannot be empty"}
    _save_personality(user, text)
    return {"ok": True, "user": user}


@app.delete("/api/personality/{user}")
def api_reset_personality(user: str):
    """Reset personality to default by deleting the custom file."""
    if not _current_user:
        return {"error": "Not logged in"}
    path = _personality_path(user)
    if path.exists():
        path.unlink()
    return {"ok": True, "user": user, "personality": DEFAULT_PERSONALITY}


@app.get("/api/images/{filename}")
def api_serve_image(filename: str):
    """Serve generated images from the data/generated_images directory."""
    images_dir = Path(__file__).parent.parent.parent / "data" / "generated_images"
    # Sanitize filename to prevent path traversal
    safe_name = Path(filename).name
    image_path = (images_dir / safe_name).resolve()
    if not str(image_path).startswith(str(images_dir.resolve())):
        return {"error": "Access denied"}
    if not image_path.exists():
        return {"error": "Image not found"}
    return FileResponse(str(image_path), media_type="image/png", filename=safe_name)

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
async def stream_music(path: str):
    # Validate path is within the music library to prevent path traversal
    allowed_dir = Path(os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music")).resolve()
    resolved = Path(path).resolve()
    if not str(resolved).startswith(str(allowed_dir)):
        return {"error": "Access denied"}
    if not resolved.exists():
        return {"error": "File not found"}
    return FileResponse(str(resolved), media_type="audio/mpeg", filename=resolved.name)