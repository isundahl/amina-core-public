# tests/test_memory_api.py
"""
Tests for the memory API endpoints in server.py.
Uses FastAPI TestClient — no running server needed.
"""
import pytest
import json
import os
import sys
from unittest.mock import patch, MagicMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


@pytest.fixture
def memory_client(tmp_path):
    """Create a test client with a temporary data directory and logged-in user."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    # Write a test profile
    profile = {
        "Color": {"value": "Blue", "pinned": False},
        "Name": {"value": "Ian", "pinned": True},
    }
    with open(data_dir / "profile_TestUser.json", "w") as f:
        json.dump(profile, f)

    from src.interface.server import app, data_dir as server_data_dir
    import src.interface.server as server_mod

    # Patch data_dir to use temp
    original_data_dir = server_mod.data_dir
    server_mod.data_dir = data_dir

    # Set current user so auth gates pass
    original_user = server_mod._current_user
    server_mod._current_user = "TestUser"

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, data_dir

    # Restore
    server_mod.data_dir = original_data_dir
    server_mod._current_user = original_user


def test_get_memory_returns_facts(memory_client):
    client, data_dir = memory_client
    res = client.get("/api/memory/TestUser")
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
    client, _ = memory_client
    res = client.get("/api/memory/NonExistentUser")
    assert res.status_code == 200
    assert res.json() == []


def test_add_fact(memory_client):
    client, data_dir = memory_client
    res = client.post("/api/memory/TestUser", json={
        "key": "Pet",
        "value": "Dog",
        "pinned": False,
    })
    assert res.status_code == 200
    assert res.json()["ok"] is True

    # Verify in file
    with open(data_dir / "profile_TestUser.json") as f:
        profile = json.load(f)
    assert profile["Pet"] == {"value": "Dog", "pinned": False}


def test_add_duplicate_fact_rejected(memory_client):
    client, _ = memory_client
    res = client.post("/api/memory/TestUser", json={
        "key": "Color",
        "value": "Red",
    })
    assert res.status_code == 200
    assert "error" in res.json()


def test_update_fact_value(memory_client):
    client, data_dir = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "value": "Red",
    })
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with open(data_dir / "profile_TestUser.json") as f:
        profile = json.load(f)
    assert profile["Color"]["value"] == "Red"


def test_update_fact_pin(memory_client):
    client, data_dir = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "pinned": True,
    })
    assert res.status_code == 200

    with open(data_dir / "profile_TestUser.json") as f:
        profile = json.load(f)
    assert profile["Color"]["pinned"] is True


def test_rename_fact(memory_client):
    client, data_dir = memory_client
    res = client.patch("/api/memory/TestUser/Color", json={
        "new_key": "Favorite Color",
    })
    assert res.status_code == 200

    with open(data_dir / "profile_TestUser.json") as f:
        profile = json.load(f)
    assert "Color" not in profile
    assert "Favorite Color" in profile
    assert profile["Favorite Color"]["value"] == "Blue"


def test_delete_fact(memory_client):
    client, data_dir = memory_client
    res = client.delete("/api/memory/TestUser/Color")
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with open(data_dir / "profile_TestUser.json") as f:
        profile = json.load(f)
    assert "Color" not in profile
    assert "Name" in profile  # Untouched


def test_delete_nonexistent_fact(memory_client):
    client, _ = memory_client
    res = client.delete("/api/memory/TestUser/NonExistent")
    assert res.status_code == 200
    assert "error" in res.json()


def test_list_users(memory_client):
    client, _ = memory_client
    res = client.get("/api/memory/users")
    assert res.status_code == 200
    users = res.json()
    assert "TestUser" in users


def test_auth_status_logged_in(memory_client):
    client, _ = memory_client
    # Auth status requires a valid session token (no fallback to _current_user)
    import src.interface.server as server_mod
    token = server_mod.create_session("TestUser")
    res = client.get("/api/auth/status", headers={"x-session-token": token})
    assert res.status_code == 200
    data = res.json()
    assert data["logged_in"] is True
    assert data["user"] == "TestUser"


def test_auth_status_not_logged_in(tmp_path):
    """When no user is logged in, auth status shows not logged in."""
    import src.interface.server as server_mod
    original_user = server_mod._current_user
    server_mod._current_user = None

    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/auth/status")
    assert res.status_code == 200
    data = res.json()
    assert data["logged_in"] is False
    assert data["user"] is None

    server_mod._current_user = original_user


def test_memory_api_blocked_without_login(tmp_path):
    """Memory API endpoints return error when not logged in."""
    import src.interface.server as server_mod
    original_user = server_mod._current_user
    server_mod._current_user = None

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

    server_mod._current_user = original_user


# --- PERSONALITY API TESTS ---

def test_get_personality_default(memory_client):
    client, data_dir = memory_client
    res = client.get("/api/personality/TestUser")
    assert res.status_code == 200
    data = res.json()
    assert data["user"] == "TestUser"
    assert "Amina" in data["personality"]
    assert data["is_default"] is True


def test_set_and_get_personality(memory_client):
    client, data_dir = memory_client
    custom = "You are Amina, a sarcastic robot who loves cats."
    res = client.put("/api/personality/TestUser", json={"personality": custom})
    assert res.status_code == 200
    assert res.json()["ok"] is True

    # Verify file was written
    path = data_dir / "personality_TestUser.txt"
    assert path.exists()
    assert path.read_text(encoding="utf-8") == custom

    # Verify GET returns custom
    res = client.get("/api/personality/TestUser")
    data = res.json()
    assert data["personality"] == custom
    assert data["is_default"] is False


def test_reset_personality(memory_client):
    client, data_dir = memory_client
    # First save custom
    client.put("/api/personality/TestUser", json={"personality": "custom text"})
    assert (data_dir / "personality_TestUser.txt").exists()

    # Reset
    res = client.delete("/api/personality/TestUser")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "Amina" in data["personality"]
    assert not (data_dir / "personality_TestUser.txt").exists()


def test_set_personality_empty_rejected(memory_client):
    client, _ = memory_client
    res = client.put("/api/personality/TestUser", json={"personality": ""})
    assert "error" in res.json()


def test_personality_blocked_without_login(tmp_path):
    import src.interface.server as server_mod
    original_user = server_mod._current_user
    server_mod._current_user = None

    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/personality/TestUser")
    assert res.json()["error"] == "Not logged in"

    res = client.put("/api/personality/TestUser", json={"personality": "test"})
    assert res.json()["error"] == "Not logged in"

    res = client.delete("/api/personality/TestUser")
    assert res.json()["error"] == "Not logged in"

    server_mod._current_user = original_user
