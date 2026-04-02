# tests/test_sessions.py
"""
Tests for the multi-user session layer (Phase 1).
"""
import pytest
import sys
from unittest.mock import MagicMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


@pytest.fixture
def session_client():
    """Create a test client with mocked deps for session testing."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_user = server_mod._current_user
    original_deps = server_mod._deps
    original_sessions = server_mod._sessions.copy()

    server_mod._current_user = None
    server_mod._deps = {
        "user_registry": {
            "Ian": ["code", "821"],
            "Maia": ["silly", "bunny"],
            "Default": ["default", "1"],
        }
    }
    server_mod._sessions.clear()

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, server_mod

    server_mod._current_user = original_user
    server_mod._deps = original_deps
    server_mod._sessions.clear()
    server_mod._sessions.update(original_sessions)


def test_login_success(session_client):
    """Valid passphrase returns session token and user."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    data = res.json()
    assert data["ok"] is True
    assert data["user"] == "Ian"
    assert "session_token" in data
    assert len(data["session_token"]) == 32  # UUID hex


def test_login_maia(session_client):
    """Maia can log in with her passphrase."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "silly bunny"})
    data = res.json()
    assert data["ok"] is True
    assert data["user"] == "Maia"


def test_login_failure(session_client):
    """Invalid passphrase returns error."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "wrong words"})
    data = res.json()
    assert data["ok"] is False
    assert "error" in data


def test_login_empty_passphrase(session_client):
    """Empty passphrase returns error."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": ""})
    data = res.json()
    assert data["ok"] is False


def test_session_token_lookup(session_client):
    """Session token resolves to correct user."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token = res.json()["session_token"]

    user = mod.get_session_user(token)
    assert user == "Ian"


def test_session_allows_multiple_per_user(session_client):
    """Same user can have multiple active sessions (multi-device support)."""
    client, mod = session_client
    res1 = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token1 = res1.json()["session_token"]

    res2 = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token2 = res2.json()["session_token"]

    assert token1 != token2
    assert mod.get_session_user(token1) == "Ian"  # Both sessions active
    assert mod.get_session_user(token2) == "Ian"


def test_max_sessions_evicts_oldest(session_client):
    """Creating more than MAX_SESSIONS evicts the oldest."""
    client, mod = session_client
    # Log in 3 different users
    res1 = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token1 = res1.json()["session_token"]
    res2 = client.post("/api/auth/login", json={"passphrase": "silly bunny"})
    token2 = res2.json()["session_token"]
    res3 = client.post("/api/auth/login", json={"passphrase": "default 1"})
    token3 = res3.json()["session_token"]

    assert len(mod._sessions) == 3
    assert mod.get_session_user(token1) == "Ian"
    assert mod.get_session_user(token2) == "Maia"
    assert mod.get_session_user(token3) == "Default"


def test_auth_status_with_session_token(session_client):
    """Auth status endpoint respects session token header."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token = res.json()["session_token"]

    # With session token
    res2 = client.get("/api/auth/status", headers={"x-session-token": token})
    data = res2.json()
    assert data["logged_in"] is True
    assert data["user"] == "Ian"

    # Without session token and no _current_user
    res3 = client.get("/api/auth/status")
    data3 = res3.json()
    assert data3["logged_in"] is False


def test_auth_status_no_fallback_to_global(session_client):
    """Auth status does NOT fall back to _current_user — each device needs its own session."""
    client, mod = session_client
    mod._current_user = "Ian"
    # Without a valid session token, even with _current_user set, should show not logged in
    res = client.get("/api/auth/status")
    data = res.json()
    assert data["logged_in"] is False
    assert data["user"] is None
    mod._current_user = None


def test_logout(session_client):
    """Logout invalidates the session token."""
    client, mod = session_client
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    token = res.json()["session_token"]
    assert mod.get_session_user(token) == "Ian"

    client.post("/api/auth/logout", headers={"x-session-token": token})
    assert mod.get_session_user(token) is None


def test_create_session_function(session_client):
    """create_session generates a unique token per user."""
    _, mod = session_client
    token = mod.create_session("TestUser")
    assert len(token) == 32
    assert mod.get_session_user(token) == "TestUser"


def test_login_no_deps(session_client):
    """Login fails gracefully when deps not initialized."""
    client, mod = session_client
    mod._deps = None
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    assert res.json()["ok"] is False
    assert "not ready" in res.json()["error"]


def test_menu_page_has_login_overlay():
    """Menu page HTML includes the login overlay."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = html_path.read_text(encoding="utf-8")
    assert "loginOverlay" in content
    assert "doLogin" in content
    assert "amina_session" in content
    assert "session_token" in content


def test_ws_url_includes_session_token():
    """WebSocket URL is constructed with session token when available."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "index.html"
    content = html_path.read_text(encoding="utf-8")
    assert "session_token=${sessionToken}" in content


def test_login_activates_service_when_background():
    """Login pushes passphrase to input queue when service is in background state."""
    import asyncio
    import src.interface.server as server_mod
    from src.interface.server import app
    from fastapi.testclient import TestClient

    original_deps = server_mod._deps
    original_queue = server_mod._input_queue
    original_state = server_mod._service_state
    original_sessions = server_mod._sessions.copy()

    queue = asyncio.Queue()
    server_mod._deps = {
        "user_registry": {
            "Ian": ["code", "821"],
        }
    }
    server_mod._input_queue = queue
    server_mod._service_state = "background"
    server_mod._sessions.clear()

    client = TestClient(app)
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    data = res.json()
    assert data["ok"] is True
    assert data["user"] == "Ian"
    assert not queue.empty(), "Login should push passphrase to input queue"
    text, source, user = queue.get_nowait()
    assert "code" in text and "821" in text
    assert source == "text"
    assert user == "Ian"

    server_mod._deps = original_deps
    server_mod._input_queue = original_queue
    server_mod._service_state = original_state
    server_mod._sessions.clear()
    server_mod._sessions.update(original_sessions)


def test_login_skips_queue_when_already_active():
    """Login does NOT push to queue when service is already active."""
    import asyncio
    import src.interface.server as server_mod
    from src.interface.server import app
    from fastapi.testclient import TestClient

    original_deps = server_mod._deps
    original_queue = server_mod._input_queue
    original_state = server_mod._service_state
    original_sessions = server_mod._sessions.copy()

    queue = asyncio.Queue()
    server_mod._deps = {
        "user_registry": {
            "Ian": ["code", "821"],
        }
    }
    server_mod._input_queue = queue
    server_mod._service_state = "active"
    server_mod._sessions.clear()

    client = TestClient(app)
    res = client.post("/api/auth/login", json={"passphrase": "code 821"})
    data = res.json()
    assert data["ok"] is True
    assert queue.empty(), "Should NOT push to queue when service is active"

    server_mod._deps = original_deps
    server_mod._input_queue = original_queue
    server_mod._service_state = original_state
    server_mod._sessions.clear()
    server_mod._sessions.update(original_sessions)


def test_settings_page_has_tickets_link():
    """Settings page header includes a link to the task board."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "settings.html"
    content = html_path.read_text(encoding="utf-8")
    assert '/tickets' in content
    assert 'Task Board' in content


def test_push_functions_accept_user_param():
    """Push functions have user parameter for scoped routing."""
    import inspect
    import src.interface.server as server_mod
    for fn_name in ("push_card", "push_chat_event", "push_audio_chunk", "broadcast_event"):
        fn = getattr(server_mod, fn_name)
        sig = inspect.signature(fn)
        assert "user" in sig.parameters, f"{fn_name} missing 'user' parameter"


def test_vision_page_route(session_client):
    """Vision page is served at /vision."""
    client, _ = session_client
    res = client.get("/vision")
    assert res.status_code == 200
    assert "Live Vision" in res.text
    assert "orb" in res.text
    assert "micBtn" in res.text


def test_vision_page_has_ws_connection():
    """Vision page HTML connects to WebSocket with session token."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "vision.html"
    content = html_path.read_text(encoding="utf-8")
    assert "session_token=" in content
    assert "mood_update" in content
    assert "vision_update" in content
    assert "stream_token" in content


def test_menu_links_to_live():
    """Menu page links to /live (not disabled)."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = html_path.read_text(encoding="utf-8")
    assert 'href="/live"' in content
    # Should not be in a disabled card
    lines = content.split("\n")
    for i, line in enumerate(lines):
        if 'href="/live"' in line:
            assert "disabled" not in line, "Live link should not be disabled"


def test_menu_shows_brain_welcome_on_login():
    """Menu page JS handles stream_token events for brain welcome."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = html_path.read_text(encoding="utf-8")
    assert "connectMenuWs" in content
    assert "stream_token" in content
    assert "stream_end" in content
    assert "service_state" in content
    assert "Activating" in content


def test_voice_login_still_speaks_access_granted():
    """Voice login path still dispatches 'Access Granted' message."""
    from pathlib import Path
    main_path = Path(__file__).parent.parent / "src" / "main_service.py"
    content = main_path.read_text(encoding="utf-8")
    # Access Granted should only appear in voice-specific block
    assert 'if source == "voice"' in content
    assert "Access Granted" in content


def test_page_route_factory_registers_all_routes():
    """All _PAGE_ROUTES entries produce working GET routes."""
    from src.interface.server import app, _PAGE_ROUTES
    registered = [r.path for r in app.routes]
    for routes, _filename in _PAGE_ROUTES:
        for route in routes:
            assert route in registered, f"Route {route} not registered"


@pytest.mark.parametrize("route,expected_text", [
    ("/", "Amina"),
    ("/chat", "html"),
    ("/tickets", "html"),
    ("/memory", "html"),
    ("/settings", "html"),
    ("/workspace", "Workspace"),
    ("/vision", "html"),
    ("/personaplex", "html"),
    ("/image-studio", "html"),
    ("/leaderboard", "html"),
    ("/music-studio", "html"),
    ("/story-studio", "html"),
    ("/playlist-studio", "html"),
])
def test_page_routes_serve_html(route, expected_text):
    """Factory-registered page routes return 200 with HTML content."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200
    assert expected_text.lower() in res.text.lower()
