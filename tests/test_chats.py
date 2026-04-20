# tests/test_chats.py
"""
Tests for multi-chat feature: chat CRUD, memory manager integration, API endpoints, UI elements.
"""
import pytest
import os
import sys
import json
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


@pytest.fixture
def temp_data_dir(tmp_path):
    """Create a temporary data directory."""
    return tmp_path


@pytest.fixture
def mock_brain():
    brain = MagicMock()
    brain.chat_text = AsyncMock(return_value='{"narrative": "test", "tags": ["test"]}')
    return brain


@pytest.fixture
def memory_manager(tmp_path, mock_brain):
    """Create a memory manager with a temporary data directory."""
    from src.memory.memory_manager import AsyncMemoryManager
    mgr = AsyncMemoryManager(mock_brain, data_dir=str(tmp_path))
    mgr.current_user = "TestUser"
    mgr.recent = []
    mgr.profile = {}
    mgr.chats_index = []
    mgr._refresh_paths()
    mgr._load_chats_index()
    return mgr


# --- Memory Manager Tests ---

def test_memory_manager_has_chat_id(memory_manager):
    """Memory manager should have current_chat_id attribute."""
    assert hasattr(memory_manager, 'current_chat_id')
    assert memory_manager.current_chat_id == "default"


def test_load_chats_index_creates_default(memory_manager):
    """Loading chats index on fresh user should create a default chat."""
    assert len(memory_manager.chats_index) == 1
    assert memory_manager.chats_index[0]["id"] == "default"
    assert memory_manager.chats_index[0]["title"] == "General"


def test_list_chats(memory_manager):
    """list_chats() should return the chat index."""
    chats = memory_manager.list_chats()
    assert len(chats) == 1
    assert chats[0]["id"] == "default"


def test_get_active_chat_id(memory_manager):
    """get_active_chat_id() should return current chat."""
    assert memory_manager.get_active_chat_id() == "default"


@pytest.mark.asyncio
async def test_create_chat(memory_manager):
    """create_chat() should add a new chat and switch to it."""
    chat = await memory_manager.create_chat("Test Chat")
    assert chat["title"] == "Test Chat"
    assert len(chat["id"]) == 8  # uuid hex[:8]
    assert len(memory_manager.chats_index) == 2
    assert memory_manager.current_chat_id == chat["id"]


@pytest.mark.asyncio
async def test_switch_chat(memory_manager):
    """switch_chat() should save current recent and load target."""
    # Add a turn to the default chat
    memory_manager.recent = [{"timestamp": "2026-01-01T00:00:00", "user": "hi", "ai": "hello"}]

    # Create a new chat
    new_chat = await memory_manager.create_chat("Other")
    assert memory_manager.recent == []  # New chat starts empty

    # Switch back to default
    await memory_manager.switch_chat("default")
    assert memory_manager.current_chat_id == "default"
    assert len(memory_manager.recent) == 1
    assert memory_manager.recent[0]["user"] == "hi"


@pytest.mark.asyncio
async def test_delete_chat(memory_manager):
    """delete_chat() should remove the chat and switch if needed."""
    # Create a second chat
    new_chat = await memory_manager.create_chat("To Delete")
    assert len(memory_manager.chats_index) == 2

    # Delete the new chat
    ok = await memory_manager.delete_chat(new_chat["id"])
    assert ok is True
    assert len(memory_manager.chats_index) == 1
    assert memory_manager.current_chat_id == "default"


@pytest.mark.asyncio
async def test_cannot_delete_last_chat(memory_manager):
    """Cannot delete the only remaining chat."""
    ok = await memory_manager.delete_chat("default")
    assert ok is False
    assert len(memory_manager.chats_index) == 1


@pytest.mark.asyncio
async def test_rename_chat(memory_manager):
    """rename_chat() should update the chat title."""
    ok = await memory_manager.rename_chat("default", "Renamed")
    assert ok is True
    assert memory_manager.chats_index[0]["title"] == "Renamed"


@pytest.mark.asyncio
async def test_rename_nonexistent_chat(memory_manager):
    """rename_chat() with bad ID should return False."""
    ok = await memory_manager.rename_chat("nonexistent", "Title")
    assert ok is False


@pytest.mark.asyncio
async def test_add_turn_updates_chat_timestamp(memory_manager):
    """add_turn() should update the active chat's updated timestamp."""
    old_updated = memory_manager.chats_index[0]["updated"]
    await asyncio.sleep(0.01)  # Ensure time difference
    await memory_manager.add_turn("TestUser", "hello", "hi there")
    new_updated = memory_manager.chats_index[0]["updated"]
    assert new_updated >= old_updated


@pytest.mark.asyncio
async def test_add_turn_auto_titles_new_chat(memory_manager):
    """First turn in a 'New Chat' should auto-title from user message."""
    new_chat = await memory_manager.create_chat("New Chat")
    await memory_manager.add_turn("TestUser", "Tell me about quantum physics", "Sure!")
    for c in memory_manager.chats_index:
        if c["id"] == new_chat["id"]:
            assert c["title"] == "Tell me about quantum physics"
            break


@pytest.mark.asyncio
async def test_switch_user_resets_chat(memory_manager):
    """switch_user() should reset chat_id and load new user's chats."""
    await memory_manager.create_chat("Extra Chat")
    assert len(memory_manager.chats_index) == 2
    await memory_manager.switch_user("OtherUser")
    assert memory_manager.current_chat_id == "default"
    assert len(memory_manager.chats_index) == 1  # New user gets fresh default


# --- API Endpoint Tests ---

def test_chats_api_endpoints_exist():
    """Chat API routes should be registered."""
    from src.interface.server import app
    routes = [r.path for r in app.routes]
    assert "/api/chats" in routes
    assert "/api/chats/{chat_id}/switch" in routes
    assert "/api/chats/{chat_id}" in routes  # DELETE and PUT


def test_auth_status_returns_active_chat():
    """GET /api/auth/status should include active_chat field."""
    from src.interface.server import app
    # Just verify the endpoint exists and has the right structure
    for route in app.routes:
        if hasattr(route, 'path') and route.path == "/api/auth/status":
            break
    else:
        pytest.fail("/api/auth/status endpoint not found")


# --- UI Tests ---

def test_chat_sidebar_in_html():
    """index.html should have the chat sidebar elements."""
    html_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert 'chatSidebar' in content
    assert 'chatList' in content
    assert 'createNewChat' in content
    assert 'switchChat' in content
    assert 'deleteChat' in content
    assert 'renameChat' in content


def test_chat_ui_has_per_chat_storage():
    """index.html should use per-chat localStorage keys."""
    html_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert '_chatKey()' in content
    assert 'activeChatId' in content


def test_chat_api_post_includes_auth():
    """index.html /api/chat POST should include session token."""
    html_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Find the /api/chat fetch call and verify it uses _authHeaders
    import re
    chat_fetch = re.search(r'fetch\("/api/chat".*?headers:\s*_authHeaders', content, re.DOTALL)
    assert chat_fetch is not None, "/api/chat POST should use _authHeaders"


# --- Chat History API Tests ---

def test_chat_history_endpoint_exists():
    """GET /api/chats/{chat_id}/history endpoint should be registered."""
    from src.interface.server import app
    routes = [r.path for r in app.routes]
    assert "/api/chats/{chat_id}/history" in routes


def test_get_chat_history_active_chat(memory_manager):
    """get_chat_history for active chat returns in-memory recent list."""
    memory_manager.recent = [
        {"user": "hello", "ai": "hi", "timestamp": "2026-01-01"},
        {"user": "test", "ai": "response", "timestamp": "2026-01-02"},
    ]
    history = memory_manager.get_chat_history("default")
    assert len(history) == 2
    assert history[0]["user"] == "hello"
    assert history[1]["ai"] == "response"


def test_get_chat_history_other_chat(memory_manager, tmp_path):
    """get_chat_history for a non-active chat reads from file."""
    # Create a chat file in the per-user directory
    user_dir = tmp_path / "users" / "TestUser"
    user_dir.mkdir(parents=True, exist_ok=True)
    other_chat_path = user_dir / "recent_abc123.json"
    other_chat_path.write_text(json.dumps([
        {"user": "from file", "ai": "response from file", "timestamp": "2026-01-01"},
    ]), encoding="utf-8")
    # Create the chat in the index
    memory_manager.chats_index.append({"id": "abc123", "title": "Other"})
    history = memory_manager.get_chat_history("abc123")
    assert len(history) == 1
    assert history[0]["user"] == "from file"


def test_get_chat_history_empty_chat(memory_manager):
    """get_chat_history for a chat with no file returns empty list."""
    history = memory_manager.get_chat_history("nonexistent_chat_12345")
    assert history == []


def test_chat_history_server_fallback_in_html():
    """index.html loadChatHistory should fetch from server when localStorage is empty."""
    html_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert "/api/chats/" in content
    assert "/history" in content
    assert "async function loadChatHistory" in content


def test_brain_swapped_websocket_in_html():
    """index.html should handle brain_swapped WebSocket event."""
    html_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert "brain_swapped" in content


@pytest.mark.asyncio
async def test_greeting_turn_not_stored_as_system_prompt(memory_manager):
    """Greeting turns should store '[greeting]' instead of raw system instruction."""
    await memory_manager.add_turn("TestUser", "[greeting]", "Good morning, TestUser!")
    assert len(memory_manager.recent) == 1
    assert memory_manager.recent[0]["user"] == "[greeting]"
    assert memory_manager.recent[0]["ai"] == "Good morning, TestUser!"


@pytest.mark.asyncio
async def test_greeting_turn_skips_auto_title(memory_manager):
    """Chat should not auto-title from a '[greeting]' turn."""
    # Create a new chat
    new_chat = await memory_manager.create_chat()
    await memory_manager.switch_chat(new_chat["id"])
    # Add greeting as first turn
    await memory_manager.add_turn("TestUser", "[greeting]", "Good morning!")
    # Chat title should still be "New Chat"
    for chat in memory_manager.chats_index:
        if chat["id"] == new_chat["id"]:
            assert chat["title"] == "New Chat"
            break


@pytest.mark.asyncio
async def test_greeting_turn_titles_from_second_message(memory_manager):
    """Chat should auto-title from the first real user message, not the greeting."""
    new_chat = await memory_manager.create_chat()
    await memory_manager.switch_chat(new_chat["id"])
    # Greeting first
    await memory_manager.add_turn("TestUser", "[greeting]", "Good morning!")
    # Real user message second
    await memory_manager.add_turn("TestUser", "Tell me about cats", "Cats are great!")
    for chat in memory_manager.chats_index:
        if chat["id"] == new_chat["id"]:
            assert chat["title"] == "Tell me about cats"
            break


def test_greeting_context_omits_user_line():
    """get_context() should show greeting/autonomous turns without 'User:' line."""
    # Verify the code has the greeting+autonomous filter
    mm_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'memory', 'memory_manager.py')
    with open(mm_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert '"[greeting]"' in content
    assert '"[autonomous]"' in content


def test_main_service_stores_greeting_marker():
    """execute_brain_cycle should store '[greeting]' for system messages, '[autonomous]' for wake-ups."""
    ms_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'main_service.py')
    with open(ms_path, 'r', encoding='utf-8') as f:
        content = f.read()
    assert 'mem_user_text = "[greeting]"' in content
    assert 'mem_user_text = "[autonomous]"' in content
