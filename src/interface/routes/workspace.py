"""Workspace routes — pi.dev terminal bridge + llama-server manager.

The old sandbox/workspace-agent code has been deprecated in favour of the pi
coding agent (https://pi.dev), which is already installed and configured in
~/.pi/agent/models.json to connect to Amina's local llama-server.

This module now exposes:
  GET  /workspace              — served by the page-route factory in server.py
  GET  /api/workspace/models   — list brain models available for llama-server
  GET  /api/workspace/status   — llama-server running state + current model
  POST /api/workspace/launch   — start llama-server with a selected model
  POST /api/workspace/stop     — stop the managed llama-server process
  WS   /ws/pi                  — PTY bridge: spawns `pi` in a Windows ConPTY and
                                 relays I/O to the browser xterm.js terminal

Old REST endpoints (/api/workspace/*) are stubbed out with a deprecation
message so existing client code fails gracefully.
"""

import asyncio
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import JSONResponse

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


# ── llama-server management ──────────────────────────────────────────────────

_LLAMA_SERVER_URL = os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:8080")

_LLAMA_SERVER_BINS = [
    *(
        [os.environ["LLAMA_SERVER_PATH"]]
        if "LLAMA_SERVER_PATH" in os.environ
        else []
    ),
    # Common install locations relative to the user's home directory
    str(Path.home() / ".unsloth" / "llama.cpp" / "build" / "bin" / "Release" / "llama-server.exe"),
    str(Path.home() / ".docker" / "bin" / "inference" / "llama-server.exe"),
]

# Default context sizes per model family.
# 64K is available but may exceed RTX 5090 VRAM for large models — use deliberately.
_CTX_DEFAULTS = [
    ("qwen3.6", 32768),
    ("qwen3.5", 16384),
    ("gemma-4", 16384),
    ("gemma4", 16384),
    ("openai-20b", 32768),
]

_lserver_proc: subprocess.Popen | None = None
_lserver_model: str = ""
_lserver_log_path: str = ""


def _find_llama_server() -> str | None:
    """Locate the llama-server binary."""
    for p in _LLAMA_SERVER_BINS:
        if os.path.exists(p):
            return p
    return shutil.which("llama-server")


def _default_ctx(model_name: str) -> int:
    name_lower = model_name.lower()
    for pattern, ctx in _CTX_DEFAULTS:
        if pattern in name_lower:
            return ctx
    return 16384


async def _is_server_ready() -> bool:
    """Return True if llama-server is accepting requests."""
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{_LLAMA_SERVER_URL}/health", timeout=1.0)
            return r.status_code == 200
    except Exception:
        return False


_SANDBOX_AGENTS_MD = """\
# Sandbox Workspace

This is a clean coding sandbox. You are a general-purpose coding assistant.

## Working directory
All files you create or modify live in this sandbox directory.
Do not reference or import files from the parent project unless explicitly asked.

## Virtual environment
A Python venv is pre-created at `./venv`.
- Windows: `venv\\Scripts\\activate` (or `venv\\Scripts\\python.exe script.py`)
- Requirements from requirements.txt are pre-installed.
- To add packages: `venv\\Scripts\\pip install <package>`

## Style
- Write clean, minimal, self-contained code.
- Prefer small, focused files over large monoliths.
- Test your code before declaring it done.
"""

_SANDBOX_DEFAULT_REQS = "requests\nhttpx\n"

# Path to pi agent's models.json — updated before each launch so context
# window and max_tokens reflect the user's selection.
_PI_MODELS_JSON = os.environ.get(
    "PI_MODELS_JSON",
    os.path.join(os.path.expanduser("~"), ".pi", "agent", "models.json"),
)


def _update_pi_models_json(ctx_size: int) -> None:
    """Rewrite pi's models.json so contextWindow/maxTokens match the launch config."""
    models_dir = os.path.dirname(_PI_MODELS_JSON)
    if not os.path.isdir(models_dir):
        logger.warning("workspace: pi models dir not found: %s", models_dir)
        return
    config = {
        "providers": {
            "openai": {
                "baseUrl": f"{_LLAMA_SERVER_URL}/v1",
                "apiKey": "none",
                "models": [
                    {
                        "id": "qwen-35b",
                        "contextWindow": ctx_size,
                        "maxTokens": ctx_size,
                    }
                ],
            }
        }
    }
    try:
        with open(_PI_MODELS_JSON, "w", encoding="utf-8") as fh:
            json.dump(config, fh, indent=2)
        logger.info("workspace: updated pi models.json ctx=%d", ctx_size)
    except Exception as exc:
        logger.warning("workspace: failed to update pi models.json: %s", exc)


def _setup_sandbox_venv(sandbox: Path) -> None:
    """Create a Python venv and install requirements.txt in the sandbox (idempotent)."""
    import sys

    requirements_file = sandbox / "requirements.txt"
    venv_dir = sandbox / "venv"
    marker = sandbox / ".venv_installed"

    # Seed default requirements.txt if none present
    if not requirements_file.exists():
        requirements_file.write_text(_SANDBOX_DEFAULT_REQS, encoding="utf-8")

    # Create venv synchronously (fast ~0.5s, only happens once)
    if not venv_dir.exists():
        try:
            result = subprocess.run(
                [sys.executable, "-m", "venv", str(venv_dir)],
                capture_output=True,
                timeout=60,
            )
            if result.returncode == 0:
                logger.info("workspace: created sandbox venv at %s", venv_dir)
            else:
                logger.warning("workspace: venv creation failed: %s",
                               result.stderr.decode(errors="replace"))
                return
        except Exception as exc:
            logger.warning("workspace: venv creation error: %s", exc)
            return

    # Install requirements in background if not done yet
    if not marker.exists() and requirements_file.exists():
        pip = venv_dir / "Scripts" / "pip.exe"
        if not pip.exists():
            pip = venv_dir / "bin" / "pip"
        if pip.exists():
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                subprocess.Popen(
                    [str(pip), "install", "-r", str(requirements_file),
                     "--quiet", "--disable-pip-version-check"],
                    creationflags=flags,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                marker.write_text("installing", encoding="utf-8")
                logger.info("workspace: pip install launched in background")
            except Exception as exc:
                logger.warning("workspace: pip install launch error: %s", exc)


def _resolve_scope(scope: str) -> str:
    """Map a scope name to an absolute working-directory path."""
    project_root = os.getcwd()
    if scope == "sandbox":
        sandbox = Path(project_root) / "data" / "sandbox"
        sandbox.mkdir(parents=True, exist_ok=True)
        # Seed AGENTS.md with sandbox context so pi doesn't inherit root CLAUDE.md context
        agents_md = sandbox / "AGENTS.md"
        if not agents_md.exists():
            agents_md.write_text(_SANDBOX_AGENTS_MD, encoding="utf-8")
        _setup_sandbox_venv(sandbox)
        return str(sandbox)
    if scope == "amina-core":
        return project_root
    if scope == "desktop":
        desktop = os.environ.get(
            "AMINA_DESKTOP_PATH",
            os.path.join(os.path.expanduser("~"), "Desktop"),
        )
        return desktop if os.path.isdir(desktop) else project_root
    # Custom path: accept if it exists
    if os.path.isdir(scope):
        return scope
    return project_root


# ── workspace API endpoints ──────────────────────────────────────────────────

@router.get("/api/workspace/models")
async def api_workspace_list_models(request: Request):
    """List brain models available for llama-server (size ≥ 4 GB)."""
    import src.interface.server as _srv
    token = (request.headers.get("x-session-token")
             or request.cookies.get("session_token"))
    if not _srv.get_session_user(token):
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    models = _srv.list_brain_models()
    return {"models": [m for m in models if m["size_gb"] >= 4.0]}


@router.get("/api/workspace/status")
async def api_workspace_server_status(request: Request):
    """Return llama-server running state and current model name."""
    import src.interface.server as _srv
    token = (request.headers.get("x-session-token")
             or request.cookies.get("session_token"))
    if not _srv.get_session_user(token):
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    running = await _is_server_ready()
    binary = _find_llama_server()
    # Detect early process death (crashed before /health was ready)
    proc_dead = False
    exit_code = None
    if _lserver_proc is not None and not running:
        rc = _lserver_proc.poll()
        if rc is not None:
            proc_dead = True
            exit_code = rc
    return {
        "running": running,
        "model": _lserver_model if running else "",
        "binary_found": binary is not None,
        "proc_dead": proc_dead,
        "exit_code": exit_code,
        "log_path": _lserver_log_path if proc_dead else "",
    }


@router.post("/api/workspace/launch")
async def api_workspace_launch_server(request: Request):
    """Start llama-server with the requested model.

    Body: {"model": "<filename.gguf>", "ctx_size": 16384}
    Returns immediately; caller should poll /api/workspace/status until running=true.
    """
    global _lserver_proc, _lserver_model, _lserver_log_path
    import src.interface.server as _srv
    token = (request.headers.get("x-session-token")
             or request.cookies.get("session_token"))
    if not _srv.get_session_user(token):
        return JSONResponse({"error": "Not authenticated"}, status_code=401)

    body = await request.json()
    model_name = body.get("model", "").strip()
    if not model_name:
        return JSONResponse({"error": "model is required"}, status_code=400)

    models_dir = Path(os.getcwd()) / "models"
    model_path = models_dir / model_name
    if not model_path.exists():
        return JSONResponse({"error": f"Model file not found: {model_name}"}, status_code=400)

    binary = _find_llama_server()
    if not binary:
        return JSONResponse({"error": "llama-server binary not found on this host"}, status_code=500)

    # If already running with the same model, nothing to do
    if await _is_server_ready() and _lserver_model == model_name:
        return {"ok": True, "status": "already_running", "model": model_name}

    # Stop any existing managed instance
    if _lserver_proc and _lserver_proc.poll() is None:
        _lserver_proc.terminate()
        try:
            _lserver_proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _lserver_proc.kill()
    _lserver_proc = None
    _lserver_model = ""

    ctx_size = int(body.get("ctx_size", _default_ctx(model_name)))

    # Update pi's models.json so contextWindow matches the selected ctx_size
    _update_pi_models_json(ctx_size)

    argv = [
        binary,
        "--model", str(model_path),
        "--port", "8080",
        "--n-gpu-layers", "99",
        "--ctx-size", str(ctx_size),
        "--n-predict", "-1",
        "--parallel", "1",
        "--flash-attn", "on",
        "--host", "127.0.0.1",
    ]

    log_path = str(Path(os.getcwd()) / "data" / "llama-server.log")
    logger.info("workspace: launching llama-server model=%s ctx=%d log=%s", model_name, ctx_size, log_path)
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        log_fh = open(log_path, "w", encoding="utf-8", buffering=1)
        _lserver_proc = subprocess.Popen(
            argv,
            stdout=log_fh,
            stderr=log_fh,
            creationflags=flags,
        )
        _lserver_model = model_name
        _lserver_log_path = log_path
    except Exception as exc:
        return JSONResponse({"error": f"Failed to start llama-server: {exc}"}, status_code=500)

    return {"ok": True, "status": "launched", "model": model_name, "pid": _lserver_proc.pid}


@router.post("/api/workspace/agent-md")
async def api_workspace_write_agent_md(request: Request):
    """Write session notes to AGENT.md in the scope working directory."""
    import src.interface.server as _srv
    token = (request.headers.get("x-session-token")
             or request.cookies.get("session_token"))
    if not _srv.get_session_user(token):
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    body = await request.json()
    scope = body.get("scope", "amina-core")
    content = body.get("content", "").strip()
    if not content:
        return {"ok": True, "skipped": True}
    cwd = _resolve_scope(scope)
    agents_md = Path(cwd) / "AGENTS.md"
    try:
        agents_md.write_text(content, encoding="utf-8")
        logger.info("workspace: wrote AGENTS.md to %s (%d chars)", cwd, len(content))
    except Exception as exc:
        return JSONResponse({"error": f"Failed to write AGENTS.md: {exc}"}, status_code=500)
    return {"ok": True, "path": str(agents_md)}


@router.post("/api/workspace/stop-server")
async def api_workspace_stop_server(request: Request):
    """Terminate the managed llama-server process."""
    global _lserver_proc, _lserver_model
    import src.interface.server as _srv
    token = (request.headers.get("x-session-token")
             or request.cookies.get("session_token"))
    if not _srv.get_session_user(token):
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    if _lserver_proc and _lserver_proc.poll() is None:
        _lserver_proc.terminate()
        try:
            _lserver_proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _lserver_proc.kill()
    _lserver_proc = None
    _lserver_model = ""
    return {"ok": True}


# ── pi terminal WebSocket ────────────────────────────────────────────────────

def _find_pi() -> list[str]:
    """Return the argv to launch pi on this Windows host."""
    pi = shutil.which("pi")
    if pi and pi.endswith(".cmd"):
        return ["cmd.exe", "/c", pi]
    if pi:
        return [pi]
    # Known npm install location as fallback
    fallback = os.path.join(
        os.environ.get("APPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Roaming")),
        "npm", "pi.cmd",
    )
    if os.path.exists(fallback):
        return ["cmd.exe", "/c", fallback]
    return ["cmd.exe", "/c", "pi"]


@router.websocket("/ws/pi")
async def ws_pi_terminal(
    websocket: WebSocket,
    session_token: str | None = Query(default=None),
    scope: str = "amina-core",
):
    """PTY bridge: spawn pi in a ConPTY and relay I/O over the WebSocket.

    Message protocol (browser → server):
      {"type": "input",  "data": "<raw keystrokes>"}
      {"type": "resize", "rows": N, "cols": N}

    Message protocol (server → browser):
      raw terminal bytes (UTF-8 / ANSI escape codes) sent as text frames
    """
    import src.interface.server as _srv
    from winpty import PtyProcess

    # Accept the WebSocket upgrade immediately (required before auth check)
    await websocket.accept()

    user = _srv.get_session_user(session_token)
    if not user:
        await websocket.close(code=4001, reason="Not authenticated")
        return

    cwd = _resolve_scope(scope)
    pi_argv = _find_pi() + ["--provider", "openai", "--model", "qwen-35b"]

    logger.info("pi terminal: spawning %s (scope=%s cwd=%s) for user=%s",
                pi_argv, scope, cwd, user)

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
