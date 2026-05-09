"""Tests for the character management system.

Non-Amina characters have separate journal, recent history, and profile per personality.
The Amina character (default) uses the user-root data files.
"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


@pytest.fixture
def char_client(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    user_dir = data_dir / "users" / "TestUser"
    user_dir.mkdir(parents=True)
    (user_dir / ".migrated").write_text("test")
    (user_dir / "profile.json").write_text(json.dumps({"Location": {"value": "NYC", "pinned": False, "importance": 3}}))

    from src.interface.server import app
    import src.interface.server as server_mod
    import src.interface.routes.memory as memory_mod

    original_data_dir = server_mod.data_dir
    original_mem_data_dir = memory_mod.data_dir
    server_mod.data_dir = data_dir
    memory_mod.data_dir = data_dir

    original_protected = server_mod.PROTECTED_USERS.copy()
    original_mem_protected = memory_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    memory_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, data_dir, token

    server_mod.data_dir = original_data_dir
    memory_mod.data_dir = original_mem_data_dir
    server_mod.PROTECTED_USERS.clear()
    server_mod.PROTECTED_USERS.update(original_protected)
    memory_mod.PROTECTED_USERS.clear()
    memory_mod.PROTECTED_USERS.update(original_mem_protected)


def _h(token):
    return {"x-session-token": token}


# --- Character listing ---

def test_list_characters_default_user_blocked(char_client):
    """Default user has no character management."""
    client, data_dir, token = char_client
    import src.interface.routes.memory as memory_mod
    memory_mod.PROTECTED_USERS.add("Default")
    token2 = __import__("src.interface.server", fromlist=["create_session"]).create_session("Default")
    res = client.get("/api/characters/Default", headers=_h(token2))
    assert "error" in res.json()
    memory_mod.PROTECTED_USERS.discard("Default")


def test_list_characters_initially_amina_only(char_client):
    """New user starts with only the default Amina character."""
    client, _, token = char_client
    res = client.get("/api/characters/TestUser", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["active"] == "Amina"
    assert len(data["characters"]) == 1
    assert data["characters"][0]["name"] == "Amina"


# --- Character creation ---

def test_create_character(char_client):
    client, data_dir, token = char_client
    res = client.post("/api/characters/TestUser", json={
        "name": "Luna",
        "personality": "You are Luna, a calm and wise AI.",
        "public": True,
    }, headers=_h(token))
    assert res.json()["ok"] is True

    char_dir = data_dir / "users" / "TestUser" / "characters" / "Luna"
    assert char_dir.is_dir()
    assert (char_dir / "personality.txt").exists()
    personality = (char_dir / "personality.txt").read_text()
    assert "Luna" in personality


def test_create_duplicate_character_rejected(char_client):
    client, _, token = char_client
    client.post("/api/characters/TestUser", json={"name": "Luna"}, headers=_h(token))
    res = client.post("/api/characters/TestUser", json={"name": "Luna"}, headers=_h(token))
    assert "error" in res.json()
    assert "already exists" in res.json()["error"]


def test_create_character_requires_name(char_client):
    client, _, token = char_client
    res = client.post("/api/characters/TestUser", json={"name": ""}, headers=_h(token))
    assert "error" in res.json()


# --- Character listing after create ---

def test_list_shows_new_character(char_client):
    client, _, token = char_client
    client.post("/api/characters/TestUser", json={"name": "Zara"}, headers=_h(token))
    res = client.get("/api/characters/TestUser", headers=_h(token))
    names = [c["name"] for c in res.json()["characters"]]
    assert "Amina" in names
    assert "Zara" in names


# --- Character switching ---

def test_switch_character_persists(char_client):
    client, data_dir, token = char_client
    client.post("/api/characters/TestUser", json={"name": "Zara"}, headers=_h(token))

    with patch("src.interface.routes.memory._srv") as mock_srv:
        mock_srv._get_request_user = lambda req: "TestUser"
        mock_srv._memory_manager = None  # No live memory manager in test

        res = client.post("/api/characters/TestUser/switch", json={"character": "Zara"}, headers=_h(token))
    assert res.json()["ok"] is True
    assert res.json()["active"] == "Zara"

    active_path = data_dir / "users" / "TestUser" / "active_character.json"
    assert active_path.exists()
    assert json.loads(active_path.read_text())["character"] == "Zara"


def test_switch_nonexistent_character_rejected(char_client):
    client, _, token = char_client
    res = client.post("/api/characters/TestUser/switch", json={"character": "Ghost"}, headers=_h(token))
    assert "error" in res.json()


def test_personality_reflects_active_character(char_client):
    client, data_dir, token = char_client

    # Create character with a custom personality
    client.post("/api/characters/TestUser", json={
        "name": "Zara", "personality": "You are Zara, a fierce warrior AI."
    }, headers=_h(token))

    # Switch to Zara (patching memory manager to None)
    with patch("src.interface.routes.memory._srv") as mock_srv:
        mock_srv._get_request_user = lambda req: "TestUser"
        mock_srv._memory_manager = None
        client.post("/api/characters/TestUser/switch", json={"character": "Zara"}, headers=_h(token))

    # Now GET personality should return Zara's prompt
    res = client.get("/api/personality/TestUser", headers=_h(token))
    data = res.json()
    assert data["character"] == "Zara"
    assert "Zara" in data["personality"]


def test_personality_no_file_does_not_inherit_amina(char_client):
    """Custom character without a personality file should not return Amina's identity."""
    client, data_dir, token = char_client
    import src.interface.routes.memory as memory_mod

    # Create character without a personality
    client.post("/api/characters/TestUser", json={"name": "Rex"}, headers=_h(token))

    with patch("src.interface.routes.memory._srv") as mock_srv:
        mock_srv._get_request_user = lambda req: "TestUser"
        mock_srv._memory_manager = None
        client.post("/api/characters/TestUser/switch", json={"character": "Rex"}, headers=_h(token))

    personality = memory_mod._load_personality("TestUser", character="Rex")
    assert "Amina" not in personality
    assert "Rex" in personality


# --- Character deletion ---

def test_delete_character(char_client):
    client, data_dir, token = char_client
    client.post("/api/characters/TestUser", json={"name": "Temp"}, headers=_h(token))

    res = client.delete("/api/characters/TestUser/Temp", headers=_h(token))
    assert res.json()["ok"] is True

    char_dir = data_dir / "users" / "TestUser" / "characters" / "Temp"
    assert not char_dir.exists()


def test_delete_amina_rejected(char_client):
    client, _, token = char_client
    res = client.delete("/api/characters/TestUser/Amina", headers=_h(token))
    assert "error" in res.json()
    assert "Cannot delete" in res.json()["error"]


def test_delete_active_character_reverts_to_amina(char_client):
    client, data_dir, token = char_client
    client.post("/api/characters/TestUser", json={"name": "TempChar"}, headers=_h(token))

    # Make TempChar active
    active_path = data_dir / "users" / "TestUser" / "active_character.json"
    active_path.write_text(json.dumps({"character": "TempChar"}))

    client.delete("/api/characters/TestUser/TempChar", headers=_h(token))

    assert json.loads(active_path.read_text())["character"] == "Amina"


# --- Overwrite character ---

def test_overwrite_character_clears_recent(char_client):
    client, data_dir, token = char_client
    client.post("/api/characters/TestUser", json={"name": "Muse"}, headers=_h(token))

    char_dir = data_dir / "users" / "TestUser" / "characters" / "Muse"
    recent = char_dir / "recent.json"
    recent.write_text(json.dumps([{"user": "hello", "ai": "hi"}]))

    res = client.post("/api/characters/TestUser", json={"name": "Muse", "overwrite": True}, headers=_h(token))
    assert res.json()["ok"] is True
    assert not recent.exists()


# --- Memory manager character paths ---

def test_memory_manager_default_paths(tmp_path):
    """Memory manager uses user-root paths for Amina (default) character."""
    from unittest.mock import MagicMock
    from src.memory.memory_manager import AsyncMemoryManager

    mm = AsyncMemoryManager(MagicMock(), data_dir=str(tmp_path / "data"))
    mm.current_user = "Ian"
    mm.current_character = "Amina"
    import os; os.makedirs(str(tmp_path / "data" / "users" / "Ian"), exist_ok=True)
    (tmp_path / "data" / "users" / "Ian" / ".migrated").write_text("ok")
    mm._refresh_paths()

    assert "characters" not in mm.recent_file
    assert "characters" not in mm.journal_file
    assert mm.recent_file.endswith("recent.json")
    assert mm.journal_file.endswith("journal.json")


def test_memory_manager_character_paths(tmp_path):
    """Memory manager uses characters/ subdirectory for all data for non-Amina characters."""
    from unittest.mock import MagicMock
    from src.memory.memory_manager import AsyncMemoryManager

    mm = AsyncMemoryManager(MagicMock(), data_dir=str(tmp_path / "data"))
    mm.current_user = "Ian"
    mm.current_character = "Luna"
    import os; os.makedirs(str(tmp_path / "data" / "users" / "Ian"), exist_ok=True)
    (tmp_path / "data" / "users" / "Ian" / ".migrated").write_text("ok")
    mm._refresh_paths()

    assert "characters" in mm.recent_file
    assert "Luna" in mm.recent_file
    assert "characters" in mm.journal_file
    assert "Luna" in mm.journal_file
    # Profile is per-character for non-Amina characters
    assert "characters" in mm.profile_file
    assert "Luna" in mm.profile_file


def test_memory_manager_amina_paths_at_user_root(tmp_path):
    """Amina (default character) keeps data files at the user root, not in characters/."""
    from unittest.mock import MagicMock
    from src.memory.memory_manager import AsyncMemoryManager

    mm = AsyncMemoryManager(MagicMock(), data_dir=str(tmp_path / "data"))
    mm.current_user = "Ian"
    mm.current_character = "Amina"
    import os; os.makedirs(str(tmp_path / "data" / "users" / "Ian"), exist_ok=True)
    (tmp_path / "data" / "users" / "Ian" / ".migrated").write_text("ok")
    mm._refresh_paths()

    assert "characters" not in mm.recent_file
    assert "characters" not in mm.journal_file
    assert "characters" not in mm.profile_file


def test_memory_manager_embedding_paths_per_character(tmp_path):
    """Embedding cache lives alongside the character's journal."""
    from unittest.mock import MagicMock
    from src.memory.memory_manager import AsyncMemoryManager

    mm = AsyncMemoryManager(MagicMock(), data_dir=str(tmp_path / "data"))
    mm.current_user = "Ian"
    mm.current_character = "Zara"
    import os; os.makedirs(str(tmp_path / "data" / "users" / "Ian"), exist_ok=True)
    (tmp_path / "data" / "users" / "Ian" / ".migrated").write_text("ok")
    mm._refresh_paths()

    npy, idx = mm._get_embeddings_cache_paths()
    assert "characters" in npy
    assert "Zara" in npy
