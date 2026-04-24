"""Workspace routes — pi.dev terminal bridge.

The old sandbox/workspace-agent code has been deprecated in favour of the pi
coding agent (https://pi.dev), which is already installed and configured in
~/.pi/agent/models.json to connect to Amina's local llama-server.

This module now exposes:
  GET  /workspace        — served by the page-route factory in server.py
  WS   /ws/pi            — PTY bridge: spawns `pi` in a Windows ConPTY and
                           relays I/O to the browser xterm.js terminal

Old REST endpoints (/api/workspace/*) are stubbed out with a deprecation
message so existing client code fails gracefully.
"""

import asyncio
import json
import logging
import os
import shutil

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Cookie

logger = logging.getLogger(__name__)

router = APIRouter()

# ── backward-compat stubs (server.py still imports these names) ──────────────

_workspace_sessions: dict = {}
_run_workspace_agent = None  # no longer used


def _get_available_libraries() -> str:
    return ""


async def api_workspace_preflight(request=None):
    return {"error": "Workspace sandbox deprecated. Use /workspace for pi terminal."}


async def api_workspace_deload(request=None):
    return {"error": "Workspace sandbox deprecated."}


async def api_workspace_plan(request=None):
    return {"error": "Workspace sandbox deprecated."}


async def api_workspace_approve(request=None):
    return {"error": "Workspace sandbox deprecated."}


async def api_workspace_stop(request=None):
    return {"error": "Workspace sandbox deprecated."}


async def api_workspace_rework(request=None):
    return {"error": "Workspace sandbox deprecated."}


# ── pi terminal WebSocket ────────────────────────────────────────────────────

def _find_pi() -> list[str]:
    """Return the argv to launch pi on this Windows host."""
    pi = shutil.which("pi")
    if pi and pi.endswith(".cmd"):
        return ["cmd.exe", "/c", pi]
    if pi:
        return [pi]
    # Known npm install location as fallback
    fallback = r"C:\Users\Ian\AppData\Roaming\npm\pi.cmd"
    if os.path.exists(fallback):
        return ["cmd.exe", "/c", fallback]
    return ["cmd.exe", "/c", "pi"]


@router.websocket("/ws/pi")
async def ws_pi_terminal(websocket: WebSocket, session_token: str | None = Cookie(default=None)):
    """PTY bridge: spawn pi in a ConPTY and relay I/O over the WebSocket.

    Message protocol (browser → server):
      {"type": "input",  "data": "<raw keystrokes>"}
      {"type": "resize", "rows": N, "cols": N}

    Message protocol (server → browser):
      raw terminal bytes (UTF-8 / ANSI escape codes) sent as text frames
    """
    import src.interface.server as _srv
    from winpty import PtyProcess
    
    # 1. Accept the protocol upgrade immediately
    await websocket.accept()

    user = _srv.get_session_user(session_token)
    if not user:
        await websocket.close(code=4001, reason="Not authenticated")
        return

    # 3. Spawn the pi agent
    pi_argv = _find_pi() + [
        "--provider", "openai", 
        "--model", "qwen-35b"
    ]

    cwd = os.getcwd()
    logger.info("pi terminal: spawning %s (cwd=%s) for user=%s", pi_argv, cwd, user)

    try:
        pty = PtyProcess.spawn(pi_argv, cwd=cwd, dimensions=(24, 200))
    except Exception as exc:
        logger.error("pi terminal: failed to spawn pi: %s", exc)
        await websocket.send_text(f"\r\n\x1b[31mFailed to start pi: {exc}\x1b[0m\r\n")
        await websocket.close()
        return

    loop = asyncio.get_event_loop()

    async def _read_pty():
        """Forward PTY output → WebSocket."""
        while pty.isalive():
            try:
                data = await loop.run_in_executor(None, pty.read, 4096)
                if data:
                    await websocket.send_text(data)
            except WebSocketDisconnect:
                break
            except Exception:
                break

    read_task = asyncio.create_task(_read_pty())

    try:
        async for raw in websocket.iter_text():
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = msg.get("type")
            if mtype == "input":
                pty.write(msg.get("data", ""))
            elif mtype == "resize":
                try:
                    pty.setwinsize(int(msg["rows"]), int(msg["cols"]))
                except Exception:
                    pass
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("pi terminal: ws error: %s", exc)
    finally:
        read_task.cancel()
        try:
            pty.close(force=True)
        except Exception:
            pass
        logger.info("pi terminal: session closed for user=%s", user)
