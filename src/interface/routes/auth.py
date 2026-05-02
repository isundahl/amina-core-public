"""Authentication routes — extracted from server.py.

Covers: login, logout, session status, user management.
"""

import json
import logging
import os
from pathlib import Path

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()

_REGISTRY_FILE = "user_registry.json"


def _save_registry(registry: dict):
    """Persist the in-memory registry to disk."""
    with open(_REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=4)
    logger.info("💾 User registry saved.")


def _get_registry():
    """Return the live registry from deps, or load from disk."""
    if _srv._deps and "user_registry" in _srv._deps:
        return _srv._deps["user_registry"]
    if os.path.exists(_REGISTRY_FILE):
        with open(_REGISTRY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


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


# ─── User Management ────────────────────────────────────────────────────────

def _is_privileged(user: str) -> bool:
    """Return True if user is in the _privileged list or is Admin."""
    if user == "Admin":
        return True
    registry = _get_registry()
    return user in registry.get("_privileged", [])


@router.get("/api/users")
def api_list_users(request: Request):
    """List usernames (privileged users only).

    Returns: {"users": ["Ian", "Maia", "Default"], "privileged": ["Ian", "Maia"]}
    """
    caller = _srv._get_request_user(request)
    if not caller or not _is_privileged(caller):
        return {"error": "Access denied"}

    registry = _get_registry()
    # Exclude internal keys (starting with _) and return usernames only
    users = [k for k in registry if not k.startswith("_")]
    privileged = list(registry.get("_privileged", []))
    return {"users": users, "privileged": privileged}


@router.post("/api/users")
async def api_add_user(request: Request):
    """Add a new user (privileged users only).

    Body: {"username": "Maia", "keywords": ["code", "9876"]}
    """
    caller = _srv._get_request_user(request)
    if not caller or not _is_privileged(caller):
        return {"error": "Access denied"}

    body = await request.json()
    username = (body.get("username") or "").strip()
    keywords = body.get("keywords") or []

    if not username or username.startswith("_"):
        return {"error": "Invalid username"}
    if not keywords or not isinstance(keywords, list):
        return {"error": "keywords must be a non-empty list"}
    keywords = [str(k).lower().strip() for k in keywords if str(k).strip()]
    if not keywords:
        return {"error": "keywords cannot be empty after cleaning"}

    registry = _get_registry()
    if username in registry:
        return {"error": f"User '{username}' already exists"}

    registry[username] = keywords
    # Any newly created user is automatically privileged.
    # Only Default and Admin are non-privileged by default.
    privileged = list(registry.get("_privileged", []))
    if username not in privileged:
        privileged.append(username)
        registry["_privileged"] = privileged
    _save_registry(registry)

    # Sync live in-memory PROTECTED_USERS so it takes effect without restart
    try:
        from src.interface.routes.memory import PROTECTED_USERS
        from src.memory.memory_manager import AsyncMemoryManager
        PROTECTED_USERS.update(privileged)
        AsyncMemoryManager.privileged_users = list(privileged)
    except Exception as e:
        logger.warning(f"Could not update live PROTECTED_USERS after user creation: {e}")

    return {"ok": True, "username": username}


@router.delete("/api/users/{username}")
def api_delete_user(username: str, request: Request):
    """Delete a user (privileged users only). Cannot delete own account or Admin."""
    caller = _srv._get_request_user(request)
    if not caller or not _is_privileged(caller):
        return {"error": "Access denied"}
    if username == caller:
        return {"error": "Cannot delete your own account"}
    if username == "Admin":
        return {"error": "Cannot delete Admin"}
    if username.startswith("_"):
        return {"error": "Cannot delete internal keys"}

    registry = _get_registry()
    if username not in registry:
        return {"error": f"User '{username}' not found"}

    del registry[username]
    # Also remove from _privileged list if present
    privileged = registry.get("_privileged", [])
    if username in privileged:
        privileged.remove(username)
        registry["_privileged"] = privileged
    _save_registry(registry)
    return {"ok": True}


@router.put("/api/users/{username}/pin")
async def api_update_pin(username: str, request: Request):
    """Update a user's passphrase keywords.

    Privileged users can update anyone's PIN.
    Any user can update their own PIN.

    Body: {"keywords": ["code", "1234"]}
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    # Allow if caller is privileged OR caller is updating own PIN
    if not _is_privileged(caller) and caller != username:
        return {"error": "Access denied"}

    body = await request.json()
    keywords = body.get("keywords") or []
    if not keywords or not isinstance(keywords, list):
        return {"error": "keywords must be a non-empty list"}
    keywords = [str(k).lower().strip() for k in keywords if str(k).strip()]
    if not keywords:
        return {"error": "keywords cannot be empty after cleaning"}

    registry = _get_registry()
    if username not in registry or username.startswith("_"):
        return {"error": f"User '{username}' not found"}

    registry[username] = keywords
    _save_registry(registry)

    # Invalidate all sessions for this user so they must re-login with new PIN
    if _srv._sessions:
        stale = [t for t, u in _srv._sessions.items() if u == username]
        for t in stale:
            del _srv._sessions[t]

    return {"ok": True, "username": username}


@router.put("/api/users/{username}/privileged")
async def api_set_privileged(username: str, request: Request):
    """Grant or revoke privileged status for a user (Admin only).

    Body: {"privileged": true}
    """
    caller = _srv._get_request_user(request)
    if not caller or caller != "Admin" and not _is_privileged(caller):
        return {"error": "Access denied"}

    body = await request.json()
    grant = bool(body.get("privileged", False))

    registry = _get_registry()
    if username not in registry or username.startswith("_"):
        return {"error": f"User '{username}' not found"}

    privileged = list(registry.get("_privileged", []))
    if grant and username not in privileged:
        privileged.append(username)
    elif not grant and username in privileged:
        privileged.remove(username)
    registry["_privileged"] = privileged
    _save_registry(registry)

    # Update the live in-memory PROTECTED_USERS set
    try:
        from src.interface.routes.memory import PROTECTED_USERS
        from src.memory.memory_manager import AsyncMemoryManager
        PROTECTED_USERS.clear()
        PROTECTED_USERS.update(privileged)
        AsyncMemoryManager.privileged_users = list(privileged)
    except Exception as e:
        logger.warning(f"Could not update live PROTECTED_USERS: {e}")

    return {"ok": True, "username": username, "privileged": grant}
