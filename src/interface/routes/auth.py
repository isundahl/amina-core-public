"""Authentication routes — extracted from server.py.

Covers: login, logout, session status.
"""

import logging

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/auth/status")
def api_auth_status(request: Request):
    user = _srv._get_request_user(request)
    active_chat = None
    if user and _srv._deps and _srv._deps.get("memory"):
        active_chat = _srv._deps["memory"].get_active_chat_id()
    return {"logged_in": user is not None, "user": user, "active_chat": active_chat}


@router.post("/api/auth/login")
async def api_auth_login(request: Request):
    """Web login: authenticate with passphrase, get session token.

    Body: {"passphrase": "code 821"}
    Returns: {"ok": true, "user": "Ian", "session_token": "abc..."}
    """
    body = await request.json()
    passphrase = (body.get("passphrase") or "").lower().strip()
    if not passphrase:
        return {"ok": False, "error": "Passphrase required"}

    if not _srv._deps or "user_registry" not in _srv._deps:
        return {"ok": False, "error": "Auth system not ready"}

    matched_user = None
    for user, keywords in _srv._deps["user_registry"].items():
        if all(k in passphrase for k in keywords):
            matched_user = user
            break

    if not matched_user:
        return {"ok": False, "error": "Invalid passphrase"}

    token = _srv.create_session(matched_user)

    # Also activate the main service if it's in background state
    if _srv._input_queue and _srv._service_state == "background":
        await _srv._input_queue.put((passphrase, "text", matched_user))

    return {"ok": True, "user": matched_user, "session_token": token}


@router.post("/api/auth/logout")
async def api_auth_logout(request: Request):
    """Invalidate session and transition to background."""
    token = request.headers.get("x-session-token")
    if token and token in _srv._sessions:
        del _srv._sessions[token]

    # Unconditionally trigger the callback. main_service handles the logic.
    if _srv._logout_callback:
        try:
            logger.info("Logout triggered: Executing background transition...")
            await _srv._logout_callback()
        except Exception as e:
            logger.error(f"❌ Background transition during logout failed: {e}")

    return {"ok": True}
