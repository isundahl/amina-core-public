"""Memory (profile facts), journal, personality, & character routes — extracted from server.py."""

import datetime
import json
import os
import logging
import shutil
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
    except Exception as e:
        logger.debug(f"_load_profile({user}): {e}")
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


# --- Character helpers ---

def _character_dir(user: str, char_name: str) -> Path:
    """Return the data directory for a named character."""
    if char_name == "Amina":
        return Path(_user_data_dir(str(data_dir), user))
    return Path(_user_data_dir(str(data_dir), user)) / "characters" / char_name


def _characters_index_path(user: str) -> Path:
    return Path(_user_data_dir(str(data_dir), user)) / "characters_index.json"


def _load_characters_index(user: str) -> list:
    path = _characters_index_path(user)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.debug(f"_load_characters_index({user}): {e}")
    return [{"name": "Amina", "public": True, "is_default": True}]


def _save_characters_index(user: str, index: list):
    path = _characters_index_path(user)
    path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")


def _active_character_path(user: str) -> Path:
    return Path(_user_data_dir(str(data_dir), user)) / "active_character.json"


def _active_character_for_user(user: str) -> str:
    path = _active_character_path(user)
    try:
        return json.loads(path.read_text(encoding="utf-8"))["character"]
    except Exception:
        return "Amina"


def _personality_path(user: str, character: str = None) -> Path:
    if character is None:
        character = _active_character_for_user(user)
    return _character_dir(user, character) / "personality.txt"


def _load_personality(user: str, character: str = None) -> str:
    resolved = character if character is not None else _active_character_for_user(user)
    path = _personality_path(user, resolved)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    # Custom characters without a personality file must not inherit Amina's identity
    if resolved and resolved != "Amina":
        return f"You are {resolved}. Respond naturally and helpfully."
    if user in PROTECTED_USERS:
        return DEFAULT_PERSONALITY
    return DEFAULT_PERSONALITY_GENERIC


def _save_personality(user: str, text: str, character: str = None):
    path = _personality_path(user, character)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip(), encoding="utf-8")


@router.get("/api/personality/{user}")
def api_get_personality(user: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    active_char = _active_character_for_user(user)
    path = _personality_path(user, active_char)
    return {
        "user": user,
        "character": active_char,
        "personality": _load_personality(user, active_char),
        "is_default": not path.exists(),
    }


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
    active_char = _active_character_for_user(user)
    _save_personality(user, text, character=active_char)
    return {"ok": True, "user": user, "character": active_char}


@router.delete("/api/personality/{user}")
def api_reset_personality(user: str, request: Request):
    """Reset active character's personality to default by deleting the custom file."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    active_char = _active_character_for_user(user)
    path = _personality_path(user, active_char)
    if path.exists():
        path.unlink()
    return {"ok": True, "user": user, "character": active_char, "personality": DEFAULT_PERSONALITY}


# --- Character Management API ---

@router.get("/api/characters/{user}")
def api_list_characters(user: str, request: Request):
    """List all characters for a user, including the active one."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    if user == "Default":
        return {"error": "Default user does not have character management"}
    characters = _load_characters_index(user)
    active = _active_character_for_user(user)
    return {"characters": characters, "active": active}


@router.post("/api/characters/{user}")
async def api_create_character(user: str, request: Request):
    """Create a new character, or overwrite an existing one (clears its recent history)."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    if user == "Default":
        return {"error": "Default user does not have character management"}
    data = await request.json()
    name = data.get("name", "").strip()
    personality = data.get("personality", "").strip()
    public = bool(data.get("public", True))
    overwrite = bool(data.get("overwrite", False))

    if not name:
        return {"error": "Character name is required"}

    index = _load_characters_index(user)
    existing = next((c for c in index if c["name"] == name), None)

    if existing and not overwrite:
        return {"error": f"Character '{name}' already exists. Use overwrite=true to replace."}

    if name != "Amina":
        char_dir = _character_dir(user, name)
        char_dir.mkdir(parents=True, exist_ok=True)
        if overwrite and existing:
            recent_path = char_dir / "recent.json"
            if recent_path.exists():
                recent_path.unlink()
    else:
        if overwrite:
            recent_path = Path(_user_data_dir(str(data_dir), user)) / "recent.json"
            if recent_path.exists():
                recent_path.unlink()

    if personality:
        _save_personality(user, personality, character=name)

    if existing:
        existing["public"] = public
    else:
        index.append({
            "name": name,
            "public": public,
            "is_default": name == "Amina",
            "created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
    _save_characters_index(user, index)

    return {"ok": True, "name": name}


@router.delete("/api/characters/{user}/{char_name}")
def api_delete_character(user: str, char_name: str, request: Request):
    """Delete a character and its memory files. Cannot delete the default 'Amina' character."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    if char_name == "Amina":
        return {"error": "Cannot delete the default character"}

    index = _load_characters_index(user)
    if not any(c["name"] == char_name for c in index):
        return {"error": f"Character '{char_name}' not found"}

    char_dir = _character_dir(user, char_name)
    if char_dir.is_dir():
        shutil.rmtree(char_dir)

    index = [c for c in index if c["name"] != char_name]
    _save_characters_index(user, index)

    # If this was the active character, revert to Amina
    if _active_character_for_user(user) == char_name:
        _active_character_path(user).write_text(
            json.dumps({"character": "Amina"}), encoding="utf-8"
        )

    return {"ok": True}


@router.post("/api/characters/{user}/switch")
async def api_switch_character(user: str, request: Request):
    """Switch the active character for a user."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()
    char_name = data.get("character", "Amina")

    index = _load_characters_index(user)
    if char_name != "Amina" and not any(c["name"] == char_name for c in index):
        return {"error": f"Character '{char_name}' not found"}

    # Persist the active character choice
    _active_character_path(user).write_text(
        json.dumps({"character": char_name}), encoding="utf-8"
    )

    # If the memory manager is holding this user in memory, switch it live
    mm = _srv._memory_manager
    if mm and mm.current_user == user:
        await mm.switch_character(char_name)

    return {"ok": True, "active": char_name}


@router.patch("/api/characters/{user}/{char_name}")
async def api_update_character(user: str, char_name: str, request: Request):
    """Update character metadata (e.g., public/private visibility)."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if caller not in PROTECTED_USERS and user != caller:
        return {"error": "Access denied"}
    data = await request.json()

    index = _load_characters_index(user)
    char = next((c for c in index if c["name"] == char_name), None)
    if not char:
        return {"error": f"Character '{char_name}' not found"}

    if "public" in data:
        char["public"] = bool(data["public"])
    _save_characters_index(user, index)

    return {"ok": True}
