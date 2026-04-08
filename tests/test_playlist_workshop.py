# tests/test_playlist_workshop.py
"""
Tests for the Playlist Studio (v3 workshop) API endpoints.
Uses FastAPI TestClient — no running server needed.
"""
import pytest
import json
import sys
from unittest.mock import patch, MagicMock, AsyncMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def workshop_client(tmp_path):
    """Create a test client with mocked deps for workshop endpoints."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps

    # Create session token
    token = server_mod.create_session("TestUser")

    # Mock brain
    mock_brain = MagicMock()
    mock_brain.chat_text = AsyncMock(return_value="Test Playlist Name")

    # Mock playlist manager
    mock_playlist = MagicMock()
    mock_playlist._plan_tracklist = AsyncMock(return_value=[
        {"title": "Track One", "artist": "Artist A", "style_hint": "chill lo-fi", "dj_intro": "Let's start with a chill one."},
        {"title": "Track Two", "artist": "Artist B", "style_hint": "upbeat pop", "dj_intro": "Here comes the energy."},
    ])
    mock_playlist.generate_playlist_from_plan = AsyncMock(return_value={"name": "Test", "track_count": 2})

    mock_router = MagicMock()
    mock_router.dispatch = AsyncMock()

    server_mod._deps = {
        "brain": mock_brain,
        "playlist": mock_playlist,
        "router": mock_router,
        "composer": True,
    }

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, server_mod._deps, token

    server_mod._deps = original_deps


def test_workshop_plan_returns_tracklist(workshop_client):
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "chill lo-fi beats", "count": 2
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "name" in data
    assert "tracks" in data
    assert len(data["tracks"]) == 2
    assert data["tracks"][0]["title"] == "Track One"
    assert data["tracks"][1]["artist"] == "Artist B"


def test_workshop_plan_requires_login():
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "test", "count": 5
    })
    assert res.status_code == 200
    assert res.json()["error"] == "Not logged in"


def test_workshop_plan_requires_description(workshop_client):
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "", "count": 5
    }, headers=_h(token))
    assert res.status_code == 200
    assert "error" in res.json()


def test_workshop_plan_clamps_count(workshop_client):
    client, deps, token = workshop_client
    # Count should be clamped to 3-15
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "test beats", "count": 1
    }, headers=_h(token))
    assert res.status_code == 200
    # _plan_tracklist was called with clamped count
    deps["playlist"]._plan_tracklist.assert_called_once()
    call_args = deps["playlist"]._plan_tracklist.call_args
    assert call_args[0][1] == 3  # count clamped from 1 to 3


def test_workshop_plan_uses_provided_name(workshop_client):
    """Plan endpoint uses user-provided playlist name instead of LLM-generated one."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "chill beats", "count": 2, "name": "My Custom Playlist"
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "My Custom Playlist"


def test_workshop_plan_generates_name_when_not_provided(workshop_client):
    """Plan endpoint generates a name via LLM when user doesn't provide one."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "chill beats", "count": 2
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    # Name should come from the mock brain.chat_text
    assert data["name"] == "Test Playlist Name"


def test_workshop_replan_track(workshop_client):
    client, deps, token = workshop_client
    deps["brain"].chat_text = AsyncMock(
        return_value="New Artist | New Title | dark synthwave, heavy bass | Buckle up for this one. | A journey through the dark side of the city."
    )
    res = client.post("/api/playlist/workshop/replan-track", json={
        "track": {"title": "Old Title", "artist": "Old Artist", "style_hint": "pop", "dj_intro": "", "lyrics_hint": ""},
        "feedback": "Make it darker and heavier",
        "playlist_context": "synthwave playlist"
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "track" in data
    assert data["track"]["title"] == "New Title"
    assert data["track"]["artist"] == "New Artist"
    assert "dark synthwave" in data["track"]["style_hint"]
    assert data["track"]["lyrics_hint"] == "A journey through the dark side of the city."


def test_workshop_replan_track_4_field_compat(workshop_client):
    """Replan should handle 4-field LLM response (no lyrics_hint) gracefully."""
    client, deps, token = workshop_client
    deps["brain"].chat_text = AsyncMock(
        return_value="New Artist | New Title | dark synthwave | Buckle up."
    )
    res = client.post("/api/playlist/workshop/replan-track", json={
        "track": {"title": "Old Title", "artist": "Old Artist", "style_hint": "pop", "dj_intro": ""},
        "feedback": "Make it darker",
        "playlist_context": "test"
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["track"]["lyrics_hint"] == ""


def test_workshop_replan_requires_login():
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.post("/api/playlist/workshop/replan-track", json={
        "track": {}, "feedback": "test"
    })
    assert res.json()["error"] == "Not logged in"


def test_workshop_generate_starts_task(workshop_client):
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Test Playlist",
        "request": "chill vibes",
        "artist_names": ["Artist A"],
        "tracks": [
            {"title": "Song 1", "artist": "Artist A", "style_hint": "chill", "dj_intro": "Here we go."},
        ]
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "generating"
    assert data["name"] == "Test Playlist"
    assert data["track_count"] == 1


def test_workshop_generate_requires_composer(workshop_client):
    client, deps, token = workshop_client
    import src.interface.server as server_mod
    del server_mod._deps["composer"]
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Test", "request": "test", "artist_names": ["A"],
        "tracks": [{"title": "T", "artist": "A", "style_hint": "s", "dj_intro": ""}]
    }, headers=_h(token))
    assert "error" in res.json()
    assert "offline" in res.json()["error"].lower() or "composer" in res.json()["error"].lower()
    server_mod._deps["composer"] = True


def test_workshop_generate_requires_tracks(workshop_client):
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Test", "request": "test", "artist_names": ["A"],
        "tracks": []
    }, headers=_h(token))
    assert "error" in res.json()


def test_workshop_page_served(workshop_client):
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert res.status_code == 200
    assert "Playlist Studio" in res.text


def test_generate_playlist_from_plan_exists():
    """Verify the generate_playlist_from_plan method exists on PlaylistManager."""
    from src.tools.playlist_manager import PlaylistManager
    assert hasattr(PlaylistManager, "generate_playlist_from_plan")
    import inspect
    assert inspect.iscoroutinefunction(PlaylistManager.generate_playlist_from_plan)


def test_workshop_generate_with_lyrics_hint(workshop_client):
    """Generate endpoint should accept tracks with lyrics_hint field."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Lyrics Test",
        "request": "synthwave",
        "artist_names": ["Artist A"],
        "tracks": [
            {"title": "Song 1", "artist": "Artist A", "style_hint": "chill",
             "dj_intro": "Here we go.", "lyrics_hint": "About stargazing on a rooftop."},
        ]
    }, headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "generating"
    # Verify the plan was passed through with lyrics_hint
    call_args = deps["playlist"].generate_playlist_from_plan.call_args
    plan = call_args[0][0]
    assert plan["tracks"][0]["lyrics_hint"] == "About stargazing on a rooftop."


def test_workshop_page_has_lyrics_field(workshop_client):
    """Workshop page should include the lyrics hint UI elements."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "lyrics_hint" in res.text.lower() or "lyrics-hint" in res.text.lower() or "Lyrics Hint" in res.text


def test_workshop_plan_passes_variation(workshop_client):
    """Plan endpoint should pass the variation parameter to _plan_tracklist."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "Caribbean calypso like Under the Sea",
        "count": 5,
        "variation": 1  # Faithful mode
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"]._plan_tracklist.call_args
    assert call_args[1].get("variation") == 1 or (len(call_args[0]) >= 5 and call_args[0][4] == 1)


def test_workshop_plan_defaults_variation_to_medium(workshop_client):
    """Plan endpoint should default to variation=2 (Medium) if not provided."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "rock songs", "count": 3
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"]._plan_tracklist.call_args
    # variation should be 2 (medium) by default
    assert call_args[1].get("variation") == 2 or (len(call_args[0]) >= 5 and call_args[0][4] == 2)


def test_workshop_page_has_variation_slider(workshop_client):
    """Workshop page should include the style variation slider."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "variationInput" in res.text
    assert "Style Variation" in res.text
    assert "Faithful" in res.text


def test_workshop_page_has_composer_controls(workshop_client):
    """Workshop page should include composer status bar and toggle button."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "composerBar" in res.text
    assert "composerDot" in res.text
    assert "toggleComposer" in res.text
    assert "Launch Composer" in res.text


def test_composer_status_endpoint(workshop_client):
    """GET /api/service/composer should report composer state."""
    client, deps, token = workshop_client
    res = client.get("/api/service/composer")
    assert res.status_code == 200
    assert res.json()["active"] is True

    # Remove composer flag
    import src.interface.server as server_mod
    del server_mod._deps["composer"]
    res = client.get("/api/service/composer")
    assert res.json()["active"] is False
    server_mod._deps["composer"] = True


def test_workshop_page_has_lyrics_panel(workshop_client):
    """Workshop page should include the lyrics/style guide panel with copy button."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "lyricsPanel" in res.text
    assert "copyStyleGuide" in res.text
    assert "Style Guide" in res.text
    assert "Copy All" in res.text


def test_chat_page_has_persistence(workshop_client):
    """Main chat page should include localStorage chat persistence code."""
    client, _, token = workshop_client
    res = client.get("/chat")
    assert "CHAT_STORAGE_KEY" in res.text
    assert "saveChatHistory" in res.text
    assert "loadChatHistory" in res.text
    assert "amina_chat_history" in res.text


def test_chat_page_has_auto_reconnect(workshop_client):
    """Main chat page should include WebSocket auto-reconnect with visibility change."""
    client, _, token = workshop_client
    res = client.get("/chat")
    assert "connectWebSocket" in res.text
    assert "scheduleReconnect" in res.text
    assert "visibilitychange" in res.text
    assert "wsReconnectDelay" in res.text


def test_workshop_page_has_auto_reconnect(workshop_client):
    """Playlist Studio should include WebSocket auto-reconnect."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "connectWebSocket" in res.text
    assert "scheduleReconnect" in res.text
    assert "visibilitychange" in res.text


def test_workshop_page_has_mobile_styles(workshop_client):
    """Playlist Studio should have responsive mobile styles for phone layout."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    # Check the mobile media query covers key elements
    assert "max-width: 600px" in res.text
    assert "flex-wrap: wrap" in res.text
    assert "plan-artists input" in res.text  # Fixed-width input override


def test_workshop_page_has_live_progress_container(workshop_client):
    """Playlist Studio should include the live track progress container."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "progressLiveTracks" in res.text
    assert "progress-live-tracks" in res.text
    assert "progress-live-track" in res.text


def test_workshop_ws_handler_handles_track_done(workshop_client):
    """Workshop WebSocket handler should process track_done events."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "track_done" in res.text
    assert "live-track-" in res.text


def test_workshop_page_has_drag_handle(workshop_client):
    """Workshop page should include drag handles for track reorder."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "drag-handle" in res.text
    assert "draggable" in res.text or "onDragStart" in res.text


def test_workshop_page_has_move_buttons(workshop_client):
    """Workshop page should include move up/down buttons for track reorder."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "moveTrack" in res.text
    assert "Move up" in res.text or "move up" in res.text.lower()
    assert "Move down" in res.text or "move down" in res.text.lower()


def test_workshop_page_has_drag_and_drop_handlers(workshop_client):
    """Workshop page should include drag-and-drop JS handler functions."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "onDragStart" in res.text
    assert "onDragEnd" in res.text
    assert "onDrop" in res.text
    assert "drag-over" in res.text


def test_progress_event_includes_track_metadata():
    """Verify generate_playlist_from_plan broadcasts track metadata in progress events."""
    import asyncio
    from src.tools.playlist_manager import PlaylistManager

    captured_events = []
    async def mock_broadcast(payload):
        captured_events.append(payload)

    pm = PlaylistManager.__new__(PlaylistManager)

    # Verify the method source includes track metadata fields
    import inspect
    source = inspect.getsource(pm.generate_playlist_from_plan)
    assert "track_title" in source
    assert "track_artist" in source
    assert "track_style" in source
    assert "track_lyrics" in source
    assert '"status": "track_done"' in source or "'status': 'track_done'" in source or "track_done" in source


# --- Phase 2 tests ---


def test_workshop_generate_passes_dj_intros_flag(workshop_client):
    """Generate endpoint should pass dj_intros flag to plan."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "DJ Test",
        "request": "pop",
        "artist_names": ["A"],
        "tracks": [{"title": "T", "artist": "A", "style_hint": "pop", "dj_intro": ""}],
        "dj_intros": False
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"].generate_playlist_from_plan.call_args
    plan = call_args[0][0]
    assert plan["dj_intros"] is False


def test_workshop_generate_dj_intros_default_true(workshop_client):
    """Generate endpoint should default dj_intros to True if not provided."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Default DJ",
        "request": "pop",
        "artist_names": ["A"],
        "tracks": [{"title": "T", "artist": "A", "style_hint": "pop", "dj_intro": ""}]
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"].generate_playlist_from_plan.call_args
    plan = call_args[0][0]
    assert plan["dj_intros"] is True


def test_workshop_generate_library_only_no_composer(workshop_client):
    """Generate with only library tracks should NOT require composer."""
    client, deps, token = workshop_client
    import src.interface.server as server_mod
    del server_mod._deps["composer"]
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Library Only",
        "request": "chill",
        "artist_names": [],
        "tracks": [
            {"title": "Existing Song", "artist": "Real Artist", "source": "library",
             "library_path": "subfolder/song.mp3"}
        ]
    }, headers=_h(token))
    assert res.status_code == 200
    # Should NOT return error about composer being offline
    data = res.json()
    assert data.get("status") == "generating" or "error" not in data
    server_mod._deps["composer"] = True


def test_workshop_generate_mixed_requires_composer(workshop_client):
    """Generate with mix of library + generated tracks requires composer."""
    client, deps, token = workshop_client
    import src.interface.server as server_mod
    del server_mod._deps["composer"]
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Mixed",
        "request": "pop",
        "artist_names": ["A"],
        "tracks": [
            {"title": "Library Song", "artist": "X", "source": "library", "library_path": "a.mp3"},
            {"title": "New Song", "artist": "A", "style_hint": "pop", "dj_intro": ""},
        ]
    }, headers=_h(token))
    assert "error" in res.json()
    server_mod._deps["composer"] = True


def test_workshop_page_has_library_browser(workshop_client):
    """Workshop page should include library browser modal elements."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "libraryModal" in res.text
    assert "searchLibrary" in res.text
    assert "browseLibrary" in res.text
    assert "addLibraryTrack" in res.text


def test_workshop_page_has_dj_intros_toggle(workshop_client):
    """Workshop page should include DJ intros toggle."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "djIntrosToggle" in res.text
    assert "toggleDjIntros" in res.text
    assert "DJ Intros" in res.text


def test_workshop_page_has_source_badges(workshop_client):
    """Workshop page should include source badge CSS classes."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "track-source-badge" in res.text
    assert ".generate" in res.text
    assert ".library" in res.text


def test_generate_playlist_from_plan_supports_library_tracks():
    """Verify generate_playlist_from_plan handles library source tracks."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    source = inspect.getsource(PlaylistManager.generate_playlist_from_plan)
    # Should check track source field
    assert "source" in source
    assert "'library'" in source or '"library"' in source
    # Should support dj_intros toggle
    assert "dj_intros" in source or "enable_dj_intros" in source


def test_generate_playlist_normalizes_library_path():
    """Verify library_path forward slashes are normalized to OS separators."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    source = inspect.getsource(PlaylistManager.generate_playlist_from_plan)
    # Should normalize path separators for cross-platform compat
    assert "os.sep" in source or "replace" in source


def test_generate_playlist_detects_placeholder_titles():
    """Verify 'New Track N' placeholder titles are not passed as planned_title."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    source = inspect.getsource(PlaylistManager.generate_playlist_from_plan)
    # Should detect generic "New Track" placeholder pattern
    assert "New Track" in source


def test_workshop_page_has_playlist_name_input(workshop_client):
    """Workshop design form should include a playlist name input."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert 'id="nameInput"' in res.text
    assert "Playlist Name" in res.text


# --- Lyrics density + DJ intros planning fix tests ---


def test_workshop_generate_passes_lyrics_density(workshop_client):
    """Generate endpoint should pass lyrics_density to plan."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Instrumental Test",
        "request": "ambient soundscapes",
        "artist_names": ["Ambient A"],
        "tracks": [{"title": "T", "artist": "A", "style_hint": "ambient", "dj_intro": ""}],
        "lyrics_density": "none"
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"].generate_playlist_from_plan.call_args
    plan = call_args[0][0]
    assert plan["lyrics_density"] == "none"


def test_workshop_generate_lyrics_density_default(workshop_client):
    """Generate endpoint should default lyrics_density to 'full' if not provided."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/generate", json={
        "name": "Default Lyrics",
        "request": "pop",
        "artist_names": ["A"],
        "tracks": [{"title": "T", "artist": "A", "style_hint": "pop", "dj_intro": ""}]
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"].generate_playlist_from_plan.call_args
    plan = call_args[0][0]
    assert plan["lyrics_density"] == "full"


def test_workshop_plan_passes_dj_intros_to_planner(workshop_client):
    """Plan endpoint should pass dj_intros flag to _plan_tracklist."""
    client, deps, token = workshop_client
    res = client.post("/api/playlist/workshop/plan", json={
        "description": "ambient", "count": 3, "dj_intros": False
    }, headers=_h(token))
    assert res.status_code == 200
    call_args = deps["playlist"]._plan_tracklist.call_args
    assert call_args[1].get("dj_intros") is False


def test_generate_single_track_accepts_lyrics_density():
    """Verify generate_single_track accepts lyrics_density parameter."""
    import inspect
    from src.tools.comfyui.comfy_manager import generate_single_track
    sig = inspect.signature(generate_single_track)
    assert "lyrics_density" in sig.parameters
    assert sig.parameters["lyrics_density"].default == "full"


def test_generate_single_track_instrumental_forces_lyrics():
    """When lyrics_density='none', producer prompt should instruct INSTRUMENTAL."""
    import inspect
    from src.tools.comfyui.comfy_manager import generate_single_track
    source = inspect.getsource(generate_single_track)
    # Should contain instrumental override logic
    assert 'lyrics_density == "none"' in source
    assert 'lyrics = "instrumental"' in source


def test_generate_playlist_accepts_lyrics_density():
    """Verify generate_playlist accepts lyrics_density parameter."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    sig = inspect.signature(PlaylistManager.generate_playlist)
    assert "lyrics_density" in sig.parameters
    assert sig.parameters["lyrics_density"].default == "full"


def test_generate_playlist_from_plan_reads_lyrics_density():
    """Verify generate_playlist_from_plan reads lyrics_density from plan dict."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    source = inspect.getsource(PlaylistManager.generate_playlist_from_plan)
    assert "lyrics_density" in source


def test_plan_tracklist_accepts_dj_intros():
    """Verify _plan_tracklist accepts dj_intros parameter."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    sig = inspect.signature(PlaylistManager._plan_tracklist)
    assert "dj_intros" in sig.parameters
    assert sig.parameters["dj_intros"].default is True


def test_process_request_accepts_user():
    """Verify process_request accepts user parameter for per-user settings."""
    from src.tools.playlist_manager import PlaylistManager
    import inspect
    sig = inspect.signature(PlaylistManager.process_request)
    assert "user" in sig.parameters


def test_cosyvoice_reference_not_rainbow():
    """CosyVoice should use short neutral sentences, NOT the rainbow passage."""
    from src.tools.cosyvoice_manager import CosyVoiceManager
    import inspect
    source = inspect.getsource(CosyVoiceManager._find_default_voice)
    # Should use emo_neutral_sentences, not rainbow_01_regular
    assert "emo_neutral_sentences" in source
    assert "rainbow_01_regular" not in source


def test_cosyvoice_server_no_rainbow_default():
    """CosyVoice server startup should use short neutral sentences."""
    import inspect
    # Read the server script source
    with open("scripts/cosyvoice_server.py", "r", encoding="utf-8") as f:
        source = f.read()
    # The default voice path should use emo_neutral_sentences
    assert "emo_neutral_sentences.wav" in source
    # Should NOT hardcode the long rainbow passage as default transcript
    # (the fallback transcript is shortened)
    assert "That wall in the living room" in source


def test_workshop_sends_lyrics_density_on_generate(workshop_client):
    """Workshop HTML should send lyrics_density in the generate request."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    assert "lyrics_density" in res.text
    # The generate JS body should include lyrics_density
    assert "lyricsDensityInput" in res.text


def test_workshop_sends_dj_intros_on_plan(workshop_client):
    """Workshop HTML should send dj_intros flag in the plan request."""
    client, _, token = workshop_client
    res = client.get("/playlist-studio")
    # Plan request body should include dj_intros
    assert "dj_intros: djIntrosEnabled" in res.text
