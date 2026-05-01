"""Memory (profile facts), journal, & personality routes — extracted from server.py."""

import json
import os
import logging
from pathlib import Path

from fastapi import APIRouter, Request

import src.interface.server as _srv
from src.memory.memory_manager import user_data_dir as _user_data_dir

logger = logging.getLogger(__name__)

router = APIRouter()

# Data directory root
data_dir = Path(__file__).parent.parent.parent.parent / "data"

# Privileged/protected users whose data is private from Default and can see each other.
# Populated at startup from user_registry["_privileged"] via main_service.py.
PROTECTED_USERS: set = set()


# --- Helpers ---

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
        if "importance" not in value:
            value = dict(value)
            value["importance"] = 3
        return value
    return {"value": str(value), "pinned": False, "importance": 3}


# --- Memory routes ---

@router.get("/api/memory/users")
def api_memory_users(request: Request):
    """List users that have profile files. Requires login."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    users = []
    users_dir = data_dir / "users"
    if users_dir.is_dir():
        for udir in users_dir.iterdir():
            if udir.is_dir() and (udir / "profile.json").exists():
                name = udir.name
                if caller not in PROTECTED_USERS and name != caller:
                    continue
                users.append(name)
    for f in data_dir.glob("profile_*.json"):
        name = f.stem.replace("profile_", "")
        if name not in users:
            if caller not in PROTECTED_USERS and name != caller:
                continue
            users.append(name)
    return users


@router.get("/api/memory/{user}")
def api_get_memory(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    profile = _load_profile(user)
    facts = []
    for k, v in profile.items():
        entry = _normalize_fact(v)
        facts.append({
            "key": k,
            "value": entry["value"],
            "pinned": entry.get("pinned", False),
            "importance": entry.get("importance", 3),
        })
    return facts


@router.post("/api/memory/{user}")
async def api_add_fact(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    key = data.get("key", "").strip()
    value = data.get("value", "").strip()
    pinned = bool(data.get("pinned", False))
    importance = max(1, min(5, int(data.get("importance", 3))))
    if not key or not value:
        return {"error": "Key and value are required"}

    profile = _load_profile(user)
    if key in profile:
        return {"error": "Fact already exists. Use PATCH to update."}

    profile[key] = {"value": value, "pinned": pinned, "importance": importance}
    _save_profile(user, profile)

    if _srv._memory_manager and _srv._memory_manager.current_user == user:
        _srv._memory_manager.profile[key] = {"value": value, "pinned": pinned, "importance": importance}

    return {"ok": True, "key": key}


@router.patch("/api/memory/{user}/{key}")
async def api_update_fact(user: str, key: str, request: Request):
    caller = _srv._get_request_user(request)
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
    if "importance" in data:
        entry["importance"] = max(1, min(5, int(data["importance"])))
    if "new_key" in data:
        new_key = data["new_key"].strip()
        if new_key and new_key != key:
            del profile[key]
            key = new_key

    profile[key] = entry
    _save_profile(user, profile)

    if _srv._memory_manager and _srv._memory_manager.current_user == user:
        _srv._memory_manager.profile = profile.copy()
        _srv._memory_manager._normalize_profile()

    return {"ok": True, "key": key}


@router.delete("/api/memory/{user}/{key}")
def api_delete_fact(user: str, key: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    profile = _load_profile(user)
    if key not in profile:
        return {"error": "Fact not found"}

    del profile[key]
    _save_profile(user, profile)

    if _srv._memory_manager and _srv._memory_manager.current_user == user:
        _srv._memory_manager.profile.pop(key, None)

    return {"ok": True}


# --- Journal API ---

@router.get("/api/journal/{user}")
def api_get_journal(user: str, request: Request):
    """Return journal entries for user in reverse-chronological order."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    journal_path = _user_path(user, "journal.json")
    if not journal_path.exists():
        return []
    entries = []
    try:
        with open(journal_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except Exception as exc:
        logger.warning("Failed to read journal for %s: %s", user, exc)
        return {"error": "Failed to read journal"}
    entries.reverse()
    return entries


# --- Personality API ---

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
    if user in PROTECTED_USERS:
        return DEFAULT_PERSONALITY
    return DEFAULT_PERSONALITY_GENERIC


def _save_personality(user: str, text: str):
    path = _personality_path(user)
    path.write_text(text.strip(), encoding="utf-8")


@router.get("/api/personality/{user}")
def api_get_personality(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    return {"user": user, "personality": _load_personality(user), "is_default": not _personality_path(user).exists()}


@router.put("/api/personality/{user}")
async def api_set_personality(user: str, request: Request):
    caller = _srv._get_request_user(request)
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


@router.delete("/api/personality/{user}")
def api_reset_personality(user: str, request: Request):
    """Reset personality to default by deleting the custom file."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    path = _personality_path(user)
    if path.exists():
        path.unlink()
    return {"ok": True, "user": user, "personality": DEFAULT_PERSONALITY}
