from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from typing import Set
import json
import os
import sys

# Ensure we can import state.py from the same directory
sys.path.append(os.path.dirname(__file__))
from state import get_state, update_state

app = FastAPI()
clients: Set[WebSocket] = set()
_last_card: dict | None = None

# --- STATIC FILES SETUP ---
# Correctly locates the 'static' folder relative to this script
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

# --- STATE API (Keeps your UI buttons working) ---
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

# --- WEBSOCKETS ---
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        if _last_card:
            await ws.send_json(_last_card)
        while True:
            msg = await ws.receive_text()
            # print("Feedback received:", msg)
    except Exception:
        pass
    finally:
        clients.discard(ws)

async def push_card(title: str, bullets: list[str]):
    global _last_card
    payload = {"title": title, "bullets": bullets}
    _last_card = payload
    dead = []
    for c in list(clients):
        try:
            await c.send_json(payload)
        except Exception:
            dead.append(c)
    for c in dead:
        clients.discard(c)