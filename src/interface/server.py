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

logger = logging.getLogger("Amina.Server")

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

def set_transcriber(func):
    global _transcriber_func
    _transcriber_func = func

def set_input_queue(queue):
    global _input_queue
    _input_queue = queue

# --- STATIC FILES SETUP ---
base_path = Path(__file__).parent
static_path = base_path / "static"
os.makedirs(static_path, exist_ok=True) 
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

@app.get("/")
def index():
    index_file = static_path / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>Error: src/interface/static/index.html not found.</h1>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))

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
                    # Save to temp file for Whisper
                    temp_filename = "temp_web_audio.webm"
                    with open(temp_filename, "wb") as f:
                        f.write(audio_bytes)
                        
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
    payload = {"title": title, "bullets": bullets}
    _last_card = payload
    dead = []
    for c in list(clients):
        try: await c.send_json(payload)
        except Exception: dead.append(c)
    for c in dead: clients.discard(c)

async def push_chat_event(text: str):
    payload = {"type": "chat", "text": text}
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

# --- COMMAND API ---
@app.post("/api/command")
async def api_handle_command(request: Request):
    data = await request.json()
    command = data.get("command")
    if command and _input_queue:
        await _input_queue.put((f"System Override: {command}", "text"))
        return {"status": "queued", "command": command}
    return {"status": "error", "message": "Queue not linked"}

@app.get("/api/stream_music")
async def stream_music(path: str):
    if not os.path.exists(path):
        return {"error": "File not found"}
    return FileResponse(path, media_type="audio/mpeg", filename=os.path.basename(path))