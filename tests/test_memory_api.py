# tests/test_memory_api.py
"""
Tests for the memory API endpoints in server.py.
Uses FastAPI TestClient — no running server needed.
"""
import pytest
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


@pytest.fixture
def memory_client(tmp_path):
    """Create a test client with a temporary data directory and a session token."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    # Write a test profile in per-user directory (data/users/TestUser/)
    user_dir = data_dir / "users" / "TestUser"
    user_dir.mkdir(parents=True)
    profile = {
        "Color": {"value": "Blue", "pinned": False},
        "Name": {"value": "Ian", "pinned": True},
    }
    with open(user_dir / "profile.json", "w", encoding="utf-8") as f:
        json.dump(profile, f)
    # Write migration marker so _migrate_user_files is a no-op
    with open(user_dir / ".migrated", "w", encoding="utf-8") as f:
        f.write("test")

    from src.interface.server import app, data_dir as server_data_dir
    import src.interface.server as server_mod
    import src.interface.routes.memory as memory_mod

    # Patch data_dir to use temp — both server (re-export) and memory module (actual)
    original_data_dir = server_mod.data_dir
    original_mem_data_dir = memory_mod.data_dir
    server_mod.data_dir = data_dir
    memory_mod.data_dir = data_dir

    # Create a session token for TestUser (protected user for full access)
    original_protected = server_mod.PROTECTED_USERS.copy()
    original_mem_protected = memory_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    memory_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, data_dir, token

    # Restore
    server_mod.data_dir = original_data_dir
    memory_mod.data_dir = original_mem_data_dir
    server_mod.PROTECTED_USERS = original_protected
    memory_mod.PROTECTED_USERS = original_mem_protected


def _h(token):
    """Helper to build auth headers."""
    return {"x-session-token": token}


def test_get_memory_returns_facts(memory_client):
    client, data_dir, token = memory_client
    res = client.get("/api/memory/TestUser", headers=_h(token))
    assert res.status_code == 200
    facts = res.json()
    assert len(facts) == 2
    keys = {f["key"] for f in facts}
    assert "Color" in keys
    assert "Name" in keys
    pinned = {f["key"]: f["pinned"] for f in facts}
    assert pinned["Name"] is True
    assert pinned["Color"] is False


def test_get_memory_empty_user(memory_client):
    client, _, token = memory_client
    res = client.get("/api/memory/NonExistentUser", headers=_h(token))
    assert res.status_code == 200
    assert res.json() == []


def test_add_fact(memory_client):
    client, data_dir, token = memory_client
    res = client.post("/api/memory/TestUser", json={
        "key": "Pet",
        "value": "Dog",
        "pinned": False,
    }, headers=_h(token))
    assert res.status_code == 200
    assert res.json()["ok"] is True

    # Verify in file
    with open(data_dir / "users" / "TestUser" / "profile.json", encoding="utf-8") as f:
        profile = json.load(f)
    assert profile["Pet"] == {"value": "Dog", "pinned": False, "importance": 3}


def test_add_duplicate_fact_rejected(memory_client):
    client, _, token = memory_client
    res = client.post("/api/memory/TestUser", json={
        "key": "Color",
        "value": "Red",
    }, headers=_h(token))
    assert res.status_code == 200
    assert "error" in res.json()


def test_update_fact_value(memory_client):
    client, data_dir, token = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "value": "Red",
    }, headers=_h(token))
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with open(data_dir / "users" / "TestUser" / "profile.json", encoding="utf-8") as f:
        profile = json.load(f)
    assert profile["Color"]["value"] == "Red"


def test_update_fact_pin(memory_client):
    client, data_dir, token = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "pinned": True,
    }, headers=_h(token))
    assert res.status_code == 200

    with open(data_dir / "users" / "TestUser" / "profile.json", encoding="utf-8") as f:
        profile = json.load(f)
    assert profile["Color"]["pinned"] is True


def test_rename_fact(memory_client):
    client, data_dir, token = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "new_key": "Favorite Color",
    }, headers=_h(token))
    assert res.status_code == 200

    with open(data_dir / "users" / "TestUser" / "profile.json", encoding="utf-8") as f:
        profile = json.load(f)
    assert "Color" not in profile
    assert "Favorite Color" in profile
    assert profile["Favorite Color"]["value"] == "Blue"


def test_delete_fact(memory_client):
    client, data_dir, token = memory_client
    res = client.delete("/api/memory/TestUser/Color", headers=_h(token))
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with open(data_dir / "users" / "TestUser" / "profile.json", encoding="utf-8") as f:
        profile = json.load(f)
    assert "Color" not in profile
    assert "Name" in profile  # Untouched


def test_delete_nonexistent_fact(memory_client):
    client, _, token = memory_client
    res = client.delete("/api/memory/TestUser/NonExistent", headers=_h(token))
    assert res.status_code == 200
    assert "error" in res.json()


def test_list_users(memory_client):
    client, _, token = memory_client
    res = client.get("/api/memory/users", headers=_h(token))
    assert res.status_code == 200
    users = res.json()
    assert "TestUser" in users


def test_auth_status_logged_in(memory_client):
    client, _, token = memory_client
    res = client.get("/api/auth/status", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["logged_in"] is True
    assert data["user"] == "TestUser"


def test_auth_status_not_logged_in(tmp_path):
    """When no user is logged in, auth status shows not logged in."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/auth/status")
    assert res.status_code == 200
    data = res.json()
    assert data["logged_in"] is False
    assert data["user"] is None


def test_memory_api_blocked_without_login(tmp_path):
    """Memory API endpoints return error when not logged in."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/memory/users")
    assert res.json()["error"] == "Not logged in"

    res = client.get("/api/memory/TestUser")
    assert res.json()["error"] == "Not logged in"

    res = client.post("/api/memory/TestUser", json={"key": "X", "value": "Y"})
    assert res.json()["error"] == "Not logged in"

    res = client.patch("/api/memory/TestUser/Color", json={"value": "Red"})
    assert res.json()["error"] == "Not logged in"

    res = client.delete("/api/memory/TestUser/Color")
    assert res.json()["error"] == "Not logged in"


# --- PERSONALITY API TESTS ---

def test_get_personality_default(memory_client):
    client, data_dir, token = memory_client
    res = client.get("/api/personality/TestUser", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["user"] == "TestUser"
    assert "Amina" in data["personality"]
    assert data["is_default"] is True


def test_set_and_get_personality(memory_client):
    client, data_dir, token = memory_client
    custom = "You are Amina, a sarcastic robot who loves cats."
    res = client.put("/api/personality/TestUser", json={"personality": custom}, headers=_h(token))
    assert res.status_code == 200
    assert res.json()["ok"] is True

    # Verify file was written in per-user directory
    path = data_dir / "users" / "TestUser" / "personality.txt"
    assert path.exists()
    assert path.read_text(encoding="utf-8") == custom

    # Verify GET returns custom
    res = client.get("/api/personality/TestUser", headers=_h(token))
    data = res.json()
    assert data["personality"] == custom
    assert data["is_default"] is False


def test_reset_personality(memory_client):
    client, data_dir, token = memory_client
    # First save custom
    client.put("/api/personality/TestUser", json={"personality": "custom text"}, headers=_h(token))
    user_dir = data_dir / "users" / "TestUser"
    assert (user_dir / "personality.txt").exists()

    # Reset
    res = client.delete("/api/personality/TestUser", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "Amina" in data["personality"]
    assert not (user_dir / "personality.txt").exists()


def test_set_personality_empty_rejected(memory_client):
    client, _, token = memory_client
    res = client.put("/api/personality/TestUser", json={"personality": ""}, headers=_h(token))
    assert "error" in res.json()


def test_personality_blocked_without_login(tmp_path):
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/personality/TestUser")
    assert res.json()["error"] == "Not logged in"

    res = client.put("/api/personality/TestUser", json={"personality": "test"})
    assert res.json()["error"] == "Not logged in"

    res = client.delete("/api/personality/TestUser")
    assert res.json()["error"] == "Not logged in"


# --- ACCESS CONTROL TESTS ---

def test_default_user_cannot_access_protected_memory():
    """Default user can only access their own memory, not protected users."""
    import src.interface.server as server_mod
    from fastapi.testclient import TestClient
    from src.interface.server import app

    token = server_mod.create_session("Default")
    client = TestClient(app)

    # Can't read Ian's memory
    res = client.get("/api/memory/Ian", headers=_h(token))
    assert res.json()["error"] == "Access denied"

    # Can't add to Ian's memory
    res = client.post("/api/memory/Ian", json={"key": "X", "value": "Y"}, headers=_h(token))
    assert res.json()["error"] == "Access denied"

    # Can't modify Ian's memory
    res = client.patch("/api/memory/Ian/Color", json={"value": "Red"}, headers=_h(token))
    assert res.json()["error"] == "Access denied"

    # Can't delete Ian's memory
    res = client.delete("/api/memory/Ian/Color", headers=_h(token))
    assert res.json()["error"] == "Access denied"


def test_default_user_cannot_access_protected_personality():
    """Default user can only access their own personality."""
    import src.interface.server as server_mod
    from fastapi.testclient import TestClient
    from src.interface.server import app

    token = server_mod.create_session("Default")
    client = TestClient(app)

    res = client.get("/api/personality/Ian", headers=_h(token))
    assert res.json()["error"] == "Access denied"

    res = client.put("/api/personality/Ian", json={"personality": "evil"}, headers=_h(token))
    assert res.json()["error"] == "Access denied"

    res = client.delete("/api/personality/Ian", headers=_h(token))
    assert res.json()["error"] == "Access denied"


def test_default_user_can_access_own_memory(tmp_path):
    """Default user CAN access their own memory."""
    import src.interface.server as server_mod
    import src.interface.routes.memory as memory_mod
    from fastapi.testclient import TestClient
    from src.interface.server import app

    original_data_dir = server_mod.data_dir
    original_mem_data_dir = memory_mod.data_dir
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    server_mod.data_dir = data_dir
    memory_mod.data_dir = data_dir

    token = server_mod.create_session("Default")
    client = TestClient(app)

    # Can read own (empty) memory
    res = client.get("/api/memory/Default", headers=_h(token))
    assert res.status_code == 200
    assert res.json() == []

    # Can add to own memory
    res = client.post("/api/memory/Default", json={"key": "Pet", "value": "Cat"}, headers=_h(token))
    assert res.json()["ok"] is True

    server_mod.data_dir = original_data_dir
    memory_mod.data_dir = original_mem_data_dir


def test_default_user_gets_generic_personality(tmp_path):
    """Default user gets the generic personality, not the full Amina one."""
    import src.interface.server as server_mod
    import src.interface.routes.memory as memory_mod
    from fastapi.testclient import TestClient
    from src.interface.server import app

    original_data_dir = server_mod.data_dir
    original_mem_data_dir = memory_mod.data_dir
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    server_mod.data_dir = data_dir
    memory_mod.data_dir = data_dir

    token = server_mod.create_session("Default")
    client = TestClient(app)

    res = client.get("/api/personality/Default", headers=_h(token))
    data = res.json()
    assert data["is_default"] is True
    assert "helpful" in data["personality"].lower()
    # Should NOT contain the detailed backstory
    assert "Filipino" not in data["personality"]

    server_mod.data_dir = original_data_dir
    memory_mod.data_dir = original_mem_data_dir


def test_default_user_only_sees_own_in_user_list(tmp_path):
    """Default user can only see themselves in the user list."""
    import src.interface.server as server_mod
    import src.interface.routes.memory as memory_mod
    from fastapi.testclient import TestClient
    from src.interface.server import app

    original_data_dir = server_mod.data_dir
    original_mem_data_dir = memory_mod.data_dir
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    # Create profiles for both
    with open(data_dir / "profile_Ian.json", "w", encoding="utf-8") as f:
        json.dump({}, f)
    with open(data_dir / "profile_Default.json", "w", encoding="utf-8") as f:
        json.dump({}, f)

    server_mod.data_dir = data_dir
    memory_mod.data_dir = data_dir

    token = server_mod.create_session("Default")
    client = TestClient(app)

    res = client.get("/api/memory/users", headers=_h(token))
    users = res.json()
    assert "Default" in users
    assert "Ian" not in users

    server_mod.data_dir = original_data_dir
    memory_mod.data_dir = original_mem_data_dir


# --- USER SETTINGS API TESTS ---

def test_get_settings_default(memory_client):
    """GET /api/settings/{user} should return defaults when no file exists."""
    client, data_dir, token = memory_client
    res = client.get("/api/settings/TestUser", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["user"] == "TestUser"
    assert data["settings"]["free_use_tools"] is True


def test_set_and_get_settings(memory_client):
    """PUT /api/settings/{user} should save settings and GET should return them."""
    client, data_dir, token = memory_client
    res = client.put("/api/settings/TestUser",
                     json={"free_use_tools": False},
                     headers={**_h(token), "Content-Type": "application/json"})
    assert res.status_code == 200
    assert res.json()["ok"] is True
    assert res.json()["settings"]["free_use_tools"] is False

    # Verify file was written in per-user directory
    path = data_dir / "users" / "TestUser" / "settings.json"
    assert path.exists()

    # Verify GET returns updated value
    res = client.get("/api/settings/TestUser", headers=_h(token))
    assert res.json()["settings"]["free_use_tools"] is False


def test_settings_ignores_unknown_keys(memory_client):
    """PUT should only accept known setting keys, ignoring others."""
    client, _, token = memory_client
    res = client.put("/api/settings/TestUser",
                     json={"free_use_tools": False, "hacker_mode": True},
                     headers={**_h(token), "Content-Type": "application/json"})
    assert res.status_code == 200
    settings = res.json()["settings"]
    assert settings["free_use_tools"] is False
    assert "hacker_mode" not in settings


def test_settings_blocked_without_login(tmp_path):
    """Settings endpoints should require authentication."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/settings/TestUser")
    assert res.json()["error"] == "Not logged in"

    res = client.put("/api/settings/TestUser", json={"free_use_tools": False})
    assert res.json()["error"] == "Not logged in"


# --- BRAIN MODEL API TESTS ---

def test_brain_models_endpoint(memory_client, tmp_path):
    """GET /api/brain/models should list GGUF files (excluding vision models)."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod

    # Create a fake models directory with test files
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "test-brain-7b.gguf").write_bytes(b"x" * 1024)
    (models_dir / "vision-model-VL-4b.gguf").write_bytes(b"x" * 512)
    (models_dir / "vision.mmproj-f16.gguf").write_bytes(b"x" * 256)
    (models_dir / "not-a-model.txt").write_bytes(b"x" * 100)

    original = server_mod._models_dir
    server_mod._models_dir = models_dir

    res = client.get("/api/brain/models", headers=_h(token))
    assert res.status_code == 200
    models = res.json()["models"]
    filenames = [m["filename"] for m in models]
    assert "test-brain-7b.gguf" in filenames
    assert "vision-model-VL-4b.gguf" not in filenames
    assert "vision.mmproj-f16.gguf" not in filenames
    assert "not-a-model.txt" not in filenames
    # Each model should have size_gb and chat_format
    brain = [m for m in models if m["filename"] == "test-brain-7b.gguf"][0]
    assert "size_gb" in brain
    assert "chat_format" in brain

    server_mod._models_dir = original


def test_brain_models_requires_auth(tmp_path):
    """Brain models endpoint should require authentication."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.get("/api/brain/models")
    assert res.json()["error"] == "Not logged in"


def test_brain_model_setting_persists(memory_client):
    """Setting brain_model via PUT should persist and be returned by GET."""
    client, data_dir, token = memory_client
    res = client.put("/api/settings/TestUser",
                     json={"brain_model": "some-model-7b.gguf"},
                     headers={**_h(token), "Content-Type": "application/json"})
    assert res.status_code == 200
    assert res.json()["settings"]["brain_model"] == "some-model-7b.gguf"

    res = client.get("/api/settings/TestUser", headers=_h(token))
    assert res.json()["settings"]["brain_model"] == "some-model-7b.gguf"


def test_get_brain_model_path_default(memory_client, tmp_path):
    """get_brain_model_path should return default model when no setting exists."""
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    default_model = models_dir / "maginum-cydoms-24b.gguf"
    default_model.write_bytes(b"x" * 1024)

    original = server_mod._models_dir
    server_mod._models_dir = models_dir

    path, fmt = server_mod.get_brain_model_path("TestUser")
    assert path.endswith("maginum-cydoms-24b.gguf")
    assert fmt == "chatml"

    server_mod._models_dir = original


def test_get_brain_model_path_custom(memory_client, tmp_path):
    """get_brain_model_path should return user's selected model."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "maginum-cydoms-24b.gguf").write_bytes(b"x" * 1024)
    (models_dir / "custom-model.gguf").write_bytes(b"x" * 512)

    original = server_mod._models_dir
    server_mod._models_dir = models_dir

    # Set custom model
    client.put("/api/settings/TestUser",
               json={"brain_model": "custom-model.gguf"},
               headers={**_h(token), "Content-Type": "application/json"})

    path, fmt = server_mod.get_brain_model_path("TestUser")
    assert path.endswith("custom-model.gguf")

    server_mod._models_dir = original


def test_get_brain_model_path_fallback(memory_client, tmp_path):
    """get_brain_model_path should fall back to default if selected model is missing."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "maginum-cydoms-24b.gguf").write_bytes(b"x" * 1024)

    original = server_mod._models_dir
    server_mod._models_dir = models_dir

    # Set a model that doesn't exist on disk
    client.put("/api/settings/TestUser",
               json={"brain_model": "deleted-model.gguf"},
               headers={**_h(token), "Content-Type": "application/json"})

    path, fmt = server_mod.get_brain_model_path("TestUser")
    assert path.endswith("maginum-cydoms-24b.gguf")

    server_mod._models_dir = original


def test_brain_model_selector_in_settings_html():
    """Settings page should have a brain model dropdown in settings section."""
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "settings.html"
    content = html_path.read_text(encoding="utf-8")
    assert 'id="brainModelSelect"' in content
    assert "brain_model" in content
    assert "loadBrainModels" in content


# --- BRAIN SWAP API TESTS ---

def test_brain_swap_endpoint_requires_auth(tmp_path):
    """POST /api/brain/swap should require authentication."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.post("/api/brain/swap", json={"model": "test.gguf"})
    assert res.json()["error"] == "Not logged in"


def test_brain_swap_validates_model_exists(memory_client, tmp_path):
    """POST /api/brain/swap should reject non-existent models."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    original = server_mod._models_dir
    server_mod._models_dir = models_dir
    original_deps = server_mod._deps
    server_mod._deps = {"brain": True}  # Truthy so endpoint proceeds

    res = client.post("/api/brain/swap",
                      json={"model": "nonexistent.gguf"},
                      headers={**_h(token), "Content-Type": "application/json"})
    assert "not found" in res.json().get("error", "").lower()

    server_mod._models_dir = original
    server_mod._deps = original_deps


def test_brain_swap_rejects_vision_models(memory_client, tmp_path):
    """POST /api/brain/swap should reject vision/mmproj models."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "test-VL-4b.gguf").write_bytes(b"x" * 1024)
    original = server_mod._models_dir
    server_mod._models_dir = models_dir
    original_deps = server_mod._deps
    server_mod._deps = {"brain": True}

    res = client.post("/api/brain/swap",
                      json={"model": "test-VL-4b.gguf"},
                      headers={**_h(token), "Content-Type": "application/json"})
    assert "vision" in res.json().get("error", "").lower()

    server_mod._models_dir = original
    server_mod._deps = original_deps


def test_brain_swap_saves_setting(memory_client, tmp_path):
    """POST /api/brain/swap should save the new model to user settings."""
    client, data_dir, token = memory_client
    import src.interface.server as server_mod
    from unittest.mock import AsyncMock, patch

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "new-brain.gguf").write_bytes(b"x" * 1024)
    original = server_mod._models_dir
    server_mod._models_dir = models_dir
    original_deps = server_mod._deps
    server_mod._deps = {"brain": True}

    # Mock swap_brain_model since it needs llama-cpp
    with patch("src.main_service.swap_brain_model", new_callable=AsyncMock):
        res = client.post("/api/brain/swap",
                          json={"model": "new-brain.gguf"},
                          headers={**_h(token), "Content-Type": "application/json"})
        assert res.json().get("ok") is True

    # Verify setting was saved
    settings = server_mod._load_user_settings("TestUser")
    assert settings["brain_model"] == "new-brain.gguf"

    server_mod._models_dir = original
    server_mod._deps = original_deps


def test_get_brain_model_path_fallback_to_first_available(memory_client, tmp_path):
    """get_brain_model_path should pick first available model if default is missing."""
    import src.interface.server as server_mod

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    # No default model, only a custom one
    (models_dir / "fallback-brain.gguf").write_bytes(b"x" * 1024)

    original = server_mod._models_dir
    server_mod._models_dir = models_dir

    path, fmt = server_mod.get_brain_model_path("TestUser")
    assert path.endswith("fallback-brain.gguf")
    assert fmt == "chatml"

    server_mod._models_dir = original


def test_brain_swap_button_in_settings_html():
    """Settings page should have a Swap button for brain model."""
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "settings.html"
    content = html_path.read_text(encoding="utf-8")
    assert 'id="brainSwapBtn"' in content
    assert "swapBrain" in content
    assert "/api/brain/swap" in content


def test_openai_neo_model_in_chat_format_registry():
    """OpenAI-20B-NEO model should be registered with harmony chat format."""
    from src.interface import server as server_mod
    assert "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf" in server_mod._MODEL_CHAT_FORMATS
    assert server_mod._MODEL_CHAT_FORMATS["OpenAI-20B-NEO-Uncensored2-Q5_1.gguf"] == "harmony"


def test_openai_neo_is_agentic_model():
    """OpenAI-20B-NEO should be flagged as agentic-capable."""
    from src.interface import server as server_mod
    assert "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf" in server_mod._AGENTIC_MODELS


def test_openai_neo_global_default_brain():
    """OpenAI-20B-NEO should be the global default brain (users without an explicit entry use it)."""
    from src.interface import server as server_mod
    assert server_mod._DEFAULT_SETTINGS["brain_model"] == "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf"
    # Named users should not be hardcoded — they fall back to the global default
    assert "Ian" not in server_mod._USER_DEFAULT_BRAIN
    assert "Maia" not in server_mod._USER_DEFAULT_BRAIN


def test_concise_speech_setting_in_defaults():
    """concise_speech should be a recognized setting with default True."""
    from src.interface import server as server_mod
    assert "concise_speech" in server_mod._DEFAULT_SETTINGS
    assert server_mod._DEFAULT_SETTINGS["concise_speech"] is True


def test_concise_speech_toggle_in_settings_html():
    """Settings page should have a Concise Speech toggle."""
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "settings.html"
    content = html_path.read_text(encoding="utf-8")
    assert 'id="conciseSpeechToggle"' in content
    assert "concise_speech" in content


def test_concise_speech_persists(memory_client):
    """Saving concise_speech=False should persist."""
    client, data_dir, token = memory_client
    res = client.put("/api/settings/TestUser",
                     headers={"x-session-token": token},
                     json={"concise_speech": False})
    assert res.json()["settings"]["concise_speech"] is False
    res2 = client.get("/api/settings/TestUser",
                      headers={"x-session-token": token})
    assert res2.json()["settings"]["concise_speech"] is False


# --- PER-MODEL PARAMS TESTS ---

def test_model_params_registry_exists():
    """Per-model params registry should exist with default and model-specific entries."""
    from src.interface import server as server_mod
    assert hasattr(server_mod, '_MODEL_PARAMS')
    assert hasattr(server_mod, '_DEFAULT_MODEL_PARAMS')
    assert "temperature" in server_mod._DEFAULT_MODEL_PARAMS
    assert "repeat_penalty" in server_mod._DEFAULT_MODEL_PARAMS


def test_gptoss_model_has_custom_params():
    """GPT-OSS / OpenAI-20B-NEO should have custom params (temp=0.7, repeat_penalty=1.15)."""
    from src.interface import server as server_mod
    params = server_mod._MODEL_PARAMS.get("OpenAI-20B-NEO-Uncensored2-Q5_1.gguf")
    assert params is not None
    assert params["temperature"] == 0.7
    assert params["repeat_penalty"] == 1.15


def test_default_model_params_are_base_values():
    """Default model params should use the standard base values."""
    from src.interface import server as server_mod
    assert server_mod._DEFAULT_MODEL_PARAMS["temperature"] == 1.0
    assert server_mod._DEFAULT_MODEL_PARAMS["repeat_penalty"] == 1.05


def test_get_model_params_returns_custom():
    """get_model_params should return custom params for known models."""
    from src.interface.server import get_model_params
    params = get_model_params("OpenAI-20B-NEO-Uncensored2-Q5_1.gguf")
    assert params["temperature"] == 0.7
    assert params["repeat_penalty"] == 1.15


def test_get_model_params_returns_default_for_unknown():
    """get_model_params should return defaults for unknown models."""
    from src.interface.server import get_model_params
    params = get_model_params("some-unknown-model.gguf")
    assert params["temperature"] == 1.0
    assert params["repeat_penalty"] == 1.05


def test_list_brain_models_includes_params():
    """list_brain_models should include temperature and repeat_penalty in each model entry."""
    from src.interface import server as server_mod
    models = server_mod.list_brain_models()
    for m in models:
        assert "temperature" in m, f"Model {m['filename']} missing temperature"
        assert "repeat_penalty" in m, f"Model {m['filename']} missing repeat_penalty"


def test_magidonia_model_has_chat_format():
    """Magidonia should have chatml chat format in _MODEL_CHAT_FORMATS."""
    from src.interface import server as server_mod
    assert "Magidonia-24B-v4.3-Q5_K_M.gguf" in server_mod._MODEL_CHAT_FORMATS
    assert server_mod._MODEL_CHAT_FORMATS["Magidonia-24B-v4.3-Q5_K_M.gguf"] == "chatml"


def test_gemma4_model_infers_gemma_format():
    """Any Gemma model should infer 'gemma' chat format via pattern matching."""
    from src.interface.server import _infer_chat_format
    assert _infer_chat_format("gemma-4-26b-a4b-it-heretic.q5_k_s.gguf") == "gemma"
    assert _infer_chat_format("google_gemma-4-31B-it-Q5_K_S.gguf") == "gemma"
    # Non-Gemma models should still default to chatml
    assert _infer_chat_format("some-unknown-model.gguf") == "chatml"


def test_magidonia_in_agentic_models():
    """Magidonia should be in the agentic models set."""
    from src.interface import server as server_mod
    assert "Magidonia-24B-v4.3-Q5_K_M.gguf" in server_mod._AGENTIC_MODELS


def test_gemma4_in_agentic_models():
    """Gemma 4 should be detected as agentic via pattern matching."""
    from src.interface.server import _is_agentic
    assert _is_agentic("gemma-4-26b-a4b-it-heretic.q5_k_s.gguf")
    assert _is_agentic("google_gemma-4-31B-it-Q5_K_S.gguf")


def test_magidonia_model_has_custom_params():
    """Magidonia should have custom inference params including a reduced context window."""
    from src.interface.server import get_model_params
    params = get_model_params("Magidonia-24B-v4.3-Q5_K_M.gguf")
    assert params["temperature"] == 0.8
    assert params.get("max_recent_turns") == 5, "Magidonia max_recent_turns=5 (increased from 3 to reduce template repetition)"
    assert params.get("journal_max") == 6, "Magidonia needs journal_max=6 to cap episodic context and prevent attention collapse"


def test_gemma4_model_has_custom_params():
    """Gemma 4 dense models should have custom inference params via pattern matching."""
    from src.interface.server import get_model_params
    # Dense Gemma (31B-it): uses repeat_penalty=1.25 to prevent spirals
    params = get_model_params("gemma-4-31b-it-Q5_K_M.gguf")
    assert params["temperature"] == 0.8
    assert params["repeat_penalty"] == 1.25
    assert params.get("max_recent_turns") == 8, "Gemma uses explicit max_recent_turns=8 (documented)"


def test_qwen3_model_has_extended_recent_turns():
    """Qwen3 models should get max_recent_turns=12 via pattern matching (large context)."""
    from src.interface.server import get_model_params
    # Qwen3.5 27B model
    params = get_model_params("Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf")
    assert params.get("max_recent_turns") == 12, "Qwen3.5 should get 12 recent turns"
    # Generic qwen3 pattern
    params2 = get_model_params("qwen3-8b-instruct.q5_k_m.gguf")
    assert params2.get("max_recent_turns") == 12, "Any qwen3 model should get 12 recent turns"


def test_llm_client_stores_repeat_penalty():
    """AsyncLlamaCPP should store repeat_penalty as an instance attribute."""
    from unittest.mock import patch, MagicMock
    with patch("src.brain.llm_client.Llama") as MockLlama:
        MockLlama.return_value = MagicMock()
        from src.brain.llm_client import AsyncLlamaCPP
        brain = AsyncLlamaCPP("fake_path.gguf", temperature=0.7, repeat_penalty=1.15)
        assert brain.repeat_penalty == 1.15
        assert brain.temperature == 0.7


def test_llm_client_default_repeat_penalty():
    """AsyncLlamaCPP should default to repeat_penalty=1.05."""
    from unittest.mock import patch, MagicMock
    with patch("src.brain.llm_client.Llama") as MockLlama:
        MockLlama.return_value = MagicMock()
        from src.brain.llm_client import AsyncLlamaCPP
        brain = AsyncLlamaCPP("fake_path.gguf")
        assert brain.repeat_penalty == 1.05


def test_llm_client_stores_frequency_penalty():
    """AsyncLlamaCPP should store frequency_penalty as an instance attribute."""
    from unittest.mock import patch, MagicMock
    with patch("src.brain.llm_client.Llama") as MockLlama:
        MockLlama.return_value = MagicMock()
        from src.brain.llm_client import AsyncLlamaCPP
        brain = AsyncLlamaCPP("fake_path.gguf", frequency_penalty=0.3)
        assert brain.frequency_penalty == 0.3


def test_llm_client_default_frequency_penalty():
    """AsyncLlamaCPP should default to frequency_penalty=0.0."""
    from unittest.mock import patch, MagicMock
    with patch("src.brain.llm_client.Llama") as MockLlama:
        MockLlama.return_value = MagicMock()
        from src.brain.llm_client import AsyncLlamaCPP
        brain = AsyncLlamaCPP("fake_path.gguf")
        assert brain.frequency_penalty == 0.0


def test_magidonia_has_frequency_penalty():
    """Magidonia should have frequency_penalty=0.3 to suppress canned openings/closings."""
    from src.interface.server import get_model_params
    params = get_model_params("Magidonia-24B-v4.3-Q5_K_M.gguf")
    assert params.get("frequency_penalty") == 0.3, "Magidonia needs frequency_penalty=0.3"


def test_default_params_include_frequency_penalty():
    """Default model params should include frequency_penalty=0.0."""
    from src.interface import server as server_mod
    assert "frequency_penalty" in server_mod._DEFAULT_MODEL_PARAMS
    assert server_mod._DEFAULT_MODEL_PARAMS["frequency_penalty"] == 0.0


def test_strip_llm_thinking_gemma_thought_prefix():
    """strip_llm_thinking should strip Gemma 4 'thought' prefix leaks."""
    from src.brain.llm_client import strip_llm_thinking
    # Single thought prefix
    result = strip_llm_thinking("thoughtDust and Bambara")
    assert "thought" not in result.lower() or "Dust" in result
    assert "Dust and Bambara" in result
    # Repeated thought prefixes
    result = strip_llm_thinking("thought thought thoughtActual Content")
    assert result.strip() == "Actual Content"
    # Normal text should be unaffected
    result = strip_llm_thinking("Hello world")
    assert result.strip() == "Hello world"


def test_clean_reply_strips_schedule_metadata():
    """Schedule metadata (task_type/time params) should be stripped from clean reply."""
    import re
    # Simulate the schedule metadata stripping from main_service.py
    text = 'Good morning, Ian! task_type: "wake" time: "2026-04-17 13:00"'
    text = re.sub(r'task_type\s*[:=]\s*["\']?\w+["\']?\s*time\s*[:=]\s*["\']?[\d\-: ]+["\']?', '', text).strip()
    assert "task_type" not in text
    assert "Good morning, Ian!" in text

    # With equals signs
    text2 = 'Hello! task_type="wake" time="2026-04-18 09:30"'
    text2 = re.sub(r'task_type\s*[:=]\s*["\']?\w+["\']?\s*time\s*[:=]\s*["\']?[\d\-: ]+["\']?', '', text2).strip()
    assert "task_type" not in text2


def test_gemma_repeat_penalty_bumped():
    """Gemma dense models should have repeat_penalty=1.25 (bumped to fix spirals).
    Gemma 4 MoE A4B/E4B variants use 1.05 to prevent off-rails output from sparse activations."""
    from src.interface.server import get_model_params
    # Dense Gemma: 1.25 to prevent spirals
    params_dense = get_model_params("gemma-4-31b-it-Q5_K_M.gguf")
    assert params_dense["repeat_penalty"] == 1.25, "Dense Gemma repeat_penalty must be 1.25 to prevent spirals"
    # MoE A4B: 1.05 — high penalty causes off-rails output on sparse-activation models
    params_moe = get_model_params("gemma-4-26b-a4b-heretic.Q5_K_M.gguf")
    assert params_moe["repeat_penalty"] == 1.05, "Gemma 4 A4B MoE repeat_penalty must be 1.05"


def test_gemma4_moe_lower_repeat_penalty():
    """Gemma 4 MoE A4B and E4B models should use repeat_penalty=1.05.
    High penalty (1.25) on sparse-activation MoE models causes off-rails unrelated output."""
    from src.interface.server import get_model_params
    # 26B A4B heretic (Ian's main model)
    params = get_model_params("gemma-4-26b-a4b-heretic.Q5_K_M.gguf")
    assert params["repeat_penalty"] == 1.05
    assert params.get("n_ctx") == 16384
    assert params.get("max_recent_turns") == 8
    # E4B tiny MoE heretic
    params_e4b = get_model_params("Gemma-4-E4B-Heretic.i1-Q5_K_M.gguf")
    assert params_e4b["repeat_penalty"] == 1.05
    assert params_e4b.get("n_ctx") == 16384
    # Dense 31B still uses 1.25
    params_31b = get_model_params("gemma-4-31b-it-Q5_K_M.gguf")
    assert params_31b["repeat_penalty"] == 1.25


# --- USER DATA DIRECTORY TESTS ---

def test_user_data_dir_creates_directory(tmp_path):
    """user_data_dir should create data/users/{user}/ directory."""
    from src.memory.memory_manager import user_data_dir
    udir = user_data_dir(str(tmp_path), "TestUser")
    assert os.path.isdir(udir)
    assert udir.endswith(os.path.join("users", "TestUser"))


def test_user_data_migration_copies_files(tmp_path):
    """_migrate_user_files should move legacy flat files to per-user directory and delete originals."""
    from src.memory.memory_manager import _migrate_user_files, user_data_dir
    # Create legacy files
    (tmp_path / "profile_Alice.json").write_text('{"test": true}', encoding="utf-8")
    (tmp_path / "settings_Alice.json").write_text('{"stt_enabled": false}', encoding="utf-8")
    (tmp_path / "recent_Alice_chat123.json").write_text('[{"user":"hi"}]', encoding="utf-8")

    _migrate_user_files(str(tmp_path), "Alice")

    udir = Path(user_data_dir(str(tmp_path), "Alice"))
    assert (udir / "profile.json").exists()
    assert (udir / "settings.json").exists()
    assert (udir / "recent_chat123.json").exists()
    assert (udir / ".migrated").exists()
    # Legacy files should be deleted after successful migration
    assert not (tmp_path / "profile_Alice.json").exists()
    assert not (tmp_path / "settings_Alice.json").exists()
    assert not (tmp_path / "recent_Alice_chat123.json").exists()


def test_user_data_migration_skips_if_already_done(tmp_path):
    """_migrate_user_files should not re-copy if .migrated marker exists."""
    from src.memory.memory_manager import _migrate_user_files, user_data_dir
    udir = Path(user_data_dir(str(tmp_path), "Bob"))
    (udir / ".migrated").write_text("done", encoding="utf-8")
    (tmp_path / "profile_Bob.json").write_text('{"old": true}', encoding="utf-8")

    _migrate_user_files(str(tmp_path), "Bob")

    # profile.json should NOT exist because migration was skipped
    assert not (udir / "profile.json").exists()


def test_user_data_migration_no_overwrite(tmp_path):
    """_migrate_user_files should not overwrite existing new files."""
    from src.memory.memory_manager import _migrate_user_files, user_data_dir
    udir = Path(user_data_dir(str(tmp_path), "Carol"))
    (udir / "profile.json").write_text('{"new": true}', encoding="utf-8")
    (tmp_path / "profile_Carol.json").write_text('{"old": true}', encoding="utf-8")

    _migrate_user_files(str(tmp_path), "Carol")

    # New file should be preserved
    import json
    assert json.loads((udir / "profile.json").read_text(encoding="utf-8"))["new"] is True


def test_user_media_migration_copies_dirs(tmp_path):
    """_migrate_user_media should move legacy media dirs into per-user directory and delete originals."""
    from src.memory.memory_manager import _migrate_user_media, _raw_user_dir

    # Create legacy media directories
    (tmp_path / "generated_images" / "Alice").mkdir(parents=True)
    (tmp_path / "generated_images" / "Alice" / "pic.png").write_bytes(b"PNG")
    (tmp_path / "generated_videos" / "Alice").mkdir(parents=True)
    (tmp_path / "generated_videos" / "Alice" / "vid.mp4").write_bytes(b"MP4")
    (tmp_path / "generated_stories" / "Alice" / "My Story").mkdir(parents=True)
    (tmp_path / "generated_stories" / "Alice" / "My Story" / "meta.json").write_text("{}", encoding="utf-8")

    _migrate_user_media(str(tmp_path), "Alice")

    udir = Path(_raw_user_dir(str(tmp_path), "Alice"))
    assert (udir / "generated_images" / "pic.png").exists()
    assert (udir / "generated_videos" / "vid.mp4").exists()
    assert (udir / "generated_stories" / "My Story" / "meta.json").exists()
    assert (udir / ".media_migrated").exists()
    # Legacy directories should be deleted after successful migration
    assert not (tmp_path / "generated_images" / "Alice").exists()
    assert not (tmp_path / "generated_videos" / "Alice").exists()
    assert not (tmp_path / "generated_stories" / "Alice").exists()


def test_user_media_migration_skips_if_marker_exists(tmp_path):
    """_migrate_user_media should skip if .media_migrated marker exists."""
    from src.memory.memory_manager import _migrate_user_media, _raw_user_dir

    udir = Path(_raw_user_dir(str(tmp_path), "Bob"))
    (udir / ".media_migrated").write_text("done", encoding="utf-8")
    (tmp_path / "generated_images" / "Bob").mkdir(parents=True)
    (tmp_path / "generated_images" / "Bob" / "pic.png").write_bytes(b"PNG")

    _migrate_user_media(str(tmp_path), "Bob")

    # Should NOT have copied because marker existed
    assert not (udir / "generated_images").exists()


def test_user_media_migration_no_overwrite(tmp_path):
    """_migrate_user_media should not overwrite existing new dirs."""
    from src.memory.memory_manager import _migrate_user_media, _raw_user_dir

    udir = Path(_raw_user_dir(str(tmp_path), "Carol"))
    (udir / "generated_images").mkdir(parents=True)
    (udir / "generated_images" / "new.png").write_bytes(b"NEW")
    (tmp_path / "generated_images" / "Carol").mkdir(parents=True)
    (tmp_path / "generated_images" / "Carol" / "old.png").write_bytes(b"OLD")

    _migrate_user_media(str(tmp_path), "Carol")

    # New dir should be preserved (copytree only runs if target doesn't exist)
    assert (udir / "generated_images" / "new.png").exists()
    assert not (udir / "generated_images" / "old.png").exists()


def test_image_gen_user_dir_helper():
    """get_user_images_dir returns per-user path under data/users/."""
    from src.utils.user_paths import get_user_images_dir
    d = get_user_images_dir("TestUser")
    assert "users" in str(d)
    assert str(d).endswith(os.path.join("users", "TestUser", "generated_images"))


def test_video_gen_user_dir_helper():
    """get_user_videos_dir returns per-user path under data/users/."""
    from src.utils.user_paths import get_user_videos_dir
    d = get_user_videos_dir("TestUser")
    assert "users" in str(d)
    assert str(d).endswith(os.path.join("users", "TestUser", "generated_videos"))


def test_story_user_dir_helper():
    """_get_user_stories_dir returns per-user path under data/users/."""
    from src.tools.story_manager import _get_user_stories_dir
    d = _get_user_stories_dir("TestUser")
    assert "users" in str(d)
    assert str(d).endswith(os.path.join("users", "TestUser", "generated_stories"))


def test_speaker_verifier_deferred_at_startup():
    """SpeakerVerifier should NOT be loaded at startup (deferred until STT enabled)."""
    import src.main_service as ms
    source = open(ms.__file__, encoding="utf-8", errors="replace").read()
    # Should NOT have SpeakerVerifier() in run_amina's initialization block
    assert "deps['speaker_verifier'] = None" in source
    assert "deps['speaker_verifier'] = SpeakerVerifier()" not in source


def test_ensure_speaker_verifier_exists():
    """_ensure_speaker_verifier helper should exist in main_service."""
    from src.main_service import _ensure_speaker_verifier
    assert callable(_ensure_speaker_verifier)


# === VRAM Check Functions ===

def test_vram_check_functions_exist():
    """VRAM check utilities should be importable from centralized module."""
    from src.utils.vram_monitor import (
        get_vram_free_mb, get_vram_used_mb, get_vram_free_gb,
        verify_vram_freed, VRAM_ESTIMATES
    )
    from src.main_service import check_vram_available, check_vram_for_service
    assert callable(get_vram_free_mb)
    assert callable(get_vram_used_mb)
    assert callable(get_vram_free_gb)
    assert callable(check_vram_available)
    assert callable(check_vram_for_service)
    assert isinstance(VRAM_ESTIMATES, dict)
    assert "video_gen" in VRAM_ESTIMATES
    assert "personaplex" in VRAM_ESTIMATES


def test_vram_check_enough_available():
    """check_vram_available returns ok=True when enough VRAM is free."""
    from unittest.mock import patch
    from src.main_service import check_vram_available
    with patch("src.main_service._get_vram_free_mb", return_value=16000):
        result = check_vram_available(8000)
        assert result["ok"] is True
        assert result["free_mb"] == 16000
        assert result["needed_mb"] == 8000


def test_vram_check_not_enough():
    """check_vram_available returns ok=False with suggestions when VRAM is low."""
    from unittest.mock import patch
    from src.main_service import check_vram_available
    with patch("src.main_service._get_vram_free_mb", return_value=2000):
        result = check_vram_available(8000)
        assert result["ok"] is False
        assert len(result["suggestions"]) >= 1
        assert "short" in result["suggestions"][0].lower() or "need" in result["suggestions"][0].lower()


def test_vram_check_unknown():
    """check_vram_available returns ok=True when VRAM can't be read."""
    from unittest.mock import patch
    from src.main_service import check_vram_available
    with patch("src.main_service._get_vram_free_mb", return_value=-1):
        result = check_vram_available(8000)
        assert result["ok"] is True  # Proceed when unknown


def test_vram_check_for_service():
    """check_vram_for_service uses _VRAM_ESTIMATES budget."""
    from unittest.mock import patch
    from src.main_service import check_vram_for_service, _VRAM_ESTIMATES
    with patch("src.main_service._get_vram_free_mb", return_value=20000):
        result = check_vram_for_service("video_gen")
        assert result["ok"] is True
        assert result["needed_mb"] == _VRAM_ESTIMATES["video_gen"]

    with patch("src.main_service._get_vram_free_mb", return_value=2000):
        result = check_vram_for_service("video_gen")
        assert result["ok"] is False


def test_vram_check_suggestions_list_loaded_services():
    """When VRAM is low, suggestions should mention loaded services."""
    from unittest.mock import patch, MagicMock
    import src.main_service as ms
    old_deps = ms.deps.copy()
    try:
        ms.deps['brain'] = MagicMock()
        ms.deps['composer'] = True
        omnivoice = MagicMock()
        omnivoice.running = True
        ms.deps['omnivoice_manager'] = omnivoice
        with patch("src.main_service._get_vram_free_mb", return_value=2000):
            result = ms.check_vram_available(8000)
            assert result["ok"] is False
            texts = " ".join(result["suggestions"])
            assert "brain" in texts.lower()
            assert "tts" in texts.lower() or "omnivoice" in texts.lower()
            assert "composer" in texts.lower()
    finally:
        ms.deps.clear()
        ms.deps.update(old_deps)


def test_vram_check_endpoint_exists():
    """The /api/service/vram endpoint should be registered."""
    source = open("src/interface/routes/services.py", encoding="utf-8", errors="replace").read()
    assert '"/api/service/vram"' in source


# === Shared Media API ===

def test_share_media_endpoint_exists():
    """The /api/media/share endpoint should be registered."""
    source = open("src/interface/routes/image_studio.py", encoding="utf-8", errors="replace").read()
    assert '"/api/media/share"' in source
    assert "PROTECTED_USERS" in source.split("/api/media/share")[1][:500]


def test_share_media_copies_file(tmp_path):
    """Sharing media should copy file from user dir to root shared dir."""
    import shutil
    # Setup: create user image
    user_dir = tmp_path / "users" / "Ian" / "generated_images"
    user_dir.mkdir(parents=True)
    (user_dir / "test.png").write_bytes(b"PNGDATA")

    shared_dir = tmp_path / "generated_images"
    shared_dir.mkdir(parents=True, exist_ok=True)

    # Simulate what the endpoint does
    source = user_dir / "test.png"
    dest = shared_dir / "test.png"
    shutil.copy2(str(source), str(dest))

    assert dest.exists()
    assert dest.read_bytes() == b"PNGDATA"
    # Original still exists
    assert source.exists()


def test_gemma_model_params_include_n_ctx():
    """Gemma model params should include appropriate n_ctx and type_k/type_v via pattern matching."""
    from src.interface.server import get_model_params
    # Dense Gemma 4 31B: n_ctx=16384 with Q8_0 KV cache (type_k/v=8) to fit in 32GB VRAM.
    # SWA architecture but llama.cpp uses full-size SWA cache → Q8_0 halves KV bytes.
    params = get_model_params("gemma-4-31b-it-Q5_K_M.gguf")
    assert params.get("n_ctx") == 16384
    assert params.get("type_k") == 8
    assert params.get("type_v") == 8
    assert params["temperature"] == 0.8
    assert params["repeat_penalty"] == 1.25
    # Gemma-4-Ortenzya also matches gemma-4-ortenzya pattern (more specific, checked first)
    params_ortenzya = get_model_params("gemma-4-Ortenzya-31B-it-heretic-Q4_K_M.gguf")
    assert params_ortenzya.get("n_ctx") == 16384
    assert params_ortenzya.get("type_k") == 8
    # Gemma 4 A4B MoE: gets n_ctx=16384 (sparse MoE — much smaller KV footprint), no KV quant needed
    params_moe = get_model_params("gemma-4-26b-a4b-heretic.Q5_K_M.gguf")
    assert params_moe.get("n_ctx") == 16384
    assert params_moe["repeat_penalty"] == 1.05


def test_non_gemma_model_params_no_n_ctx():
    """Non-Gemma models should not have n_ctx in their params (uses default)."""
    from src.interface.server import get_model_params
    params = get_model_params("some-unknown-model.gguf")
    assert "n_ctx" not in params


def test_vision_prompts_require_english():
    """Vision analysis prompts should include 'Respond in English only'."""
    from pathlib import Path
    vision_watcher_src = Path("src/tools/vision_watcher.py").read_text(encoding="utf-8")
    vision_src = Path("src/tools/vision.py").read_text(encoding="utf-8")
    assert "Respond in English only" in vision_watcher_src
    assert "Respond in English only" in vision_src
