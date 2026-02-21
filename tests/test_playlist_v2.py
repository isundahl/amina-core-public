# tests/test_playlist_v2.py
"""
Playlist v2 (generated playlist) unit tests.
Tests AI-generated playlist creation, concatenation, download endpoint,
and orchestrator integration without needing real ComfyUI or LLM.
"""
import pytest
import os
import sys
import asyncio
import json
import subprocess
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


@pytest.fixture
def temp_library(tmp_path):
    """Create a temporary music library with fake MP3 files."""
    lib_dir = tmp_path / "Music"
    lib_dir.mkdir()
    gen_dir = lib_dir / "Amina Generations"
    gen_dir.mkdir()
    return lib_dir


@pytest.fixture
def mock_music_player(temp_library):
    lib_dir = temp_library

    class MockPlayer:
        def __init__(self):
            self.library_path = str(lib_dir)
            self.library_index = []
            self.autoplay_mode = None
            self.radio_queue = []

        def _scan_files(self):
            pass

        def stop_loop(self):
            self.autoplay_mode = None

    return MockPlayer()


@pytest.fixture
def playlist_mgr(mock_music_player):
    from src.tools.playlist_manager import PlaylistManager
    return PlaylistManager(mock_music_player)


@pytest.fixture
def fake_mp3_files(temp_library):
    """Create fake MP3 files in Amina Generations to test concatenation."""
    gen_dir = temp_library / "Amina Generations"
    paths = []
    for i in range(3):
        p = gen_dir / f"Artist - Track {i+1}.mp3"
        p.write_bytes(b"\xff\xfb\x90\x00" * 100)
        paths.append(str(p))
    return paths


# --- Concatenation Tests ---

def test_concatenate_tracks_creates_list_file_and_calls_ffmpeg(playlist_mgr, fake_mp3_files, temp_library):
    """_concatenate_tracks should call ffmpeg with concat demuxer."""
    output_path = str(temp_library / "Amina Generations" / "test_concat.mp3")

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        result = playlist_mgr._concatenate_tracks(fake_mp3_files, output_path)

    assert result is True
    mock_run.assert_called_once()
    args = mock_run.call_args
    cmd = args[0][0]
    assert "ffmpeg" in cmd[0]
    assert "-f" in cmd
    assert "concat" in cmd


def test_concatenate_tracks_empty_list(playlist_mgr, temp_library):
    output_path = str(temp_library / "out.mp3")
    result = playlist_mgr._concatenate_tracks([], output_path)
    assert result is False


def test_concatenate_tracks_ffmpeg_failure(playlist_mgr, fake_mp3_files, temp_library):
    output_path = str(temp_library / "Amina Generations" / "fail.mp3")

    with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "ffmpeg")):
        result = playlist_mgr._concatenate_tracks(fake_mp3_files, output_path)

    assert result is False


# --- generate_playlist Tests ---

@pytest.mark.asyncio
async def test_generate_playlist_requires_composer(playlist_mgr):
    """generate_playlist returns error if composer is offline."""
    deps = {}  # No 'composer' key
    brain = AsyncMock()
    router = AsyncMock()
    result = await playlist_mgr.generate_playlist(
        request="EDM beats", count=3, name="Test",
        brain=brain, router=router, deps=deps, source="text"
    )
    assert "offline" in result.lower()


@pytest.mark.asyncio
async def test_generate_playlist_clamps_count(playlist_mgr, temp_library):
    """Count should be clamped between 3 and 15."""
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(return_value="Test Name")
    router = AsyncMock()

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", new_callable=AsyncMock, return_value=None) as mock_gen, \
         patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
        await playlist_mgr.generate_playlist(
            request="jazz", count=1, name="Clamp Test",
            brain=brain, router=router, deps=deps, source="text"
        )
        # Count was 1, clamped to 3
        assert mock_gen.call_count == 3


@pytest.mark.asyncio
async def test_generate_playlist_success_flow(playlist_mgr, temp_library):
    """Full happy-path: generates tracks, moves them, concatenates."""
    gen_dir = temp_library / "Amina Generations"
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    # First call: artist names, second+: track details
    brain.chat_text = AsyncMock(side_effect=["Cool Artist, DJ Test", "Generated Playlist"])
    router = AsyncMock()

    # Create fake output files that generate_single_track will "produce"
    track_results = []
    for i in range(3):
        fake_path = str(gen_dir / f"Cool Artist - Song {i+1}.mp3")
        with open(fake_path, "wb") as f:
            f.write(b"\xff\xfb\x90\x00" * 100)
        track_results.append({"path": fake_path, "title": f"Song {i+1}", "artist": "Cool Artist", "duration": 120})

    call_count = [0]
    async def mock_gen(*args, **kwargs):
        idx = call_count[0]
        call_count[0] += 1
        if idx < len(track_results):
            return track_results[idx]
        return None

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", side_effect=mock_gen), \
         patch("src.interface.server.broadcast_event", new_callable=AsyncMock) as mock_broadcast, \
         patch("subprocess.run") as mock_ffmpeg:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        result = await playlist_mgr.generate_playlist(
            request="jazz vibes", count=3, name="Jazz Mix",
            brain=brain, router=router, deps=deps, source="text"
        )

    assert isinstance(result, dict)
    assert result["name"] == "Jazz Mix"
    assert result["track_count"] == 3
    assert len(result["tracklist"]) == 3

    # Verify broadcast was called with complete status
    complete_calls = [c for c in mock_broadcast.call_args_list
                      if c[0][0].get("status") == "complete"]
    assert len(complete_calls) == 1
    assert complete_calls[0][0][0]["track_count"] == 3


@pytest.mark.asyncio
async def test_generate_playlist_handles_track_failures(playlist_mgr, temp_library):
    """If some tracks fail, playlist should still complete with available tracks."""
    gen_dir = temp_library / "Amina Generations"
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(return_value="Test Artist")
    router = AsyncMock()

    # Only first track succeeds
    fake_path = str(gen_dir / "Test Artist - Only Song.mp3")
    with open(fake_path, "wb") as f:
        f.write(b"\xff\xfb\x90\x00" * 100)

    call_count = [0]
    async def mock_gen(*args, **kwargs):
        idx = call_count[0]
        call_count[0] += 1
        if idx == 0:
            return {"path": fake_path, "title": "Only Song", "artist": "Test Artist", "duration": 60}
        return None

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", side_effect=mock_gen), \
         patch("src.interface.server.broadcast_event", new_callable=AsyncMock), \
         patch("subprocess.run") as mock_ffmpeg:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        result = await playlist_mgr.generate_playlist(
            request="rock", count=3, name="Partial",
            brain=brain, router=router, deps=deps, source="text"
        )

    assert isinstance(result, dict)
    assert result["track_count"] == 1


@pytest.mark.asyncio
async def test_generate_playlist_all_failures(playlist_mgr, temp_library):
    """If all tracks fail, return error string."""
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(return_value="Test")
    router = AsyncMock()

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", new_callable=AsyncMock, return_value=None), \
         patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
        result = await playlist_mgr.generate_playlist(
            request="ambient", count=3, name="Empty",
            brain=brain, router=router, deps=deps, source="text"
        )

    assert isinstance(result, str)
    assert "failed" in result.lower()


# --- process_request 'generate' action Tests ---

@pytest.mark.asyncio
async def test_process_request_generate_action_no_description(playlist_mgr):
    """generate action without description should return error."""
    result = await playlist_mgr.process_request(
        args={"action": "generate"}, brain=AsyncMock(), router=AsyncMock(),
        source="text", music_player=MagicMock(), deps={}
    )
    assert "style description" in result.lower()


@pytest.mark.asyncio
async def test_process_request_generate_action_no_deps(playlist_mgr):
    """generate action without deps should return error."""
    result = await playlist_mgr.process_request(
        args={"action": "generate", "description": "EDM"},
        brain=AsyncMock(), router=AsyncMock(),
        source="text", music_player=MagicMock(), deps=None
    )
    assert "services" in result.lower()


@pytest.mark.asyncio
async def test_process_request_generate_fires_task(playlist_mgr):
    """generate action should fire-and-forget a background task and return None."""
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(return_value="Test")
    router = AsyncMock()

    with patch.object(playlist_mgr, "generate_playlist", new_callable=AsyncMock) as mock_gen:
        result = await playlist_mgr.process_request(
            args={"action": "generate", "description": "lo-fi", "count": 5},
            brain=brain, router=router, source="text",
            music_player=MagicMock(), deps=deps
        )
    # Returns None (fire-and-forget)
    assert result is None


# --- comfy_manager.generate_single_track Tests ---

@pytest.mark.asyncio
async def test_generate_single_track_calls_brain_and_comfy():
    """generate_single_track should call brain for plan, then _run_comfy_job."""
    from src.tools.comfyui.comfy_manager import generate_single_track

    mock_brain = AsyncMock()
    mock_brain.chat_text = AsyncMock(return_value=(
        "TITLE: Test Song\n"
        "ARTIST: Cool Band\n"
        "STYLE: electronic, chill, 120 bpm\n"
        "LYRICS_START:\n[Verse]\nHello world\nLYRICS_END\n"
        "DURATION: 60\n"
    ))
    deps = {"brain": mock_brain}

    with patch("src.tools.comfyui.comfy_manager._run_comfy_job", return_value="/fake/path.mp3") as mock_job, \
         patch("src.tools.comfyui.comfy_manager._apply_fade_out", return_value=True):
        result = await generate_single_track(
            style_context="Make an EDM track",
            track_number=1, total_tracks=5,
            artist_names=["Cool Band", "DJ Test"],
            deps=deps
        )

    assert result is not None
    assert result["title"] == "Test Song"
    assert result["artist"] == "Cool Band"
    assert result["path"] == "/fake/path.mp3"
    mock_job.assert_called_once()


@pytest.mark.asyncio
async def test_generate_single_track_handles_comfy_failure():
    """If ComfyUI returns None, generate_single_track should return None."""
    from src.tools.comfyui.comfy_manager import generate_single_track

    mock_brain = AsyncMock()
    mock_brain.chat_text = AsyncMock(return_value="TITLE: X\nARTIST: Y\nSTYLE: z\nDURATION: 60\n")
    deps = {"brain": mock_brain}

    with patch("src.tools.comfyui.comfy_manager._run_comfy_job", return_value=None), \
         patch("src.tools.comfyui.comfy_manager._apply_fade_out"):
        result = await generate_single_track(
            style_context="test", track_number=1, total_tracks=1,
            artist_names=["Test"], deps=deps
        )

    assert result is None


# --- Orchestrator Integration Tests ---

def test_orchestrator_playlist_prompt_includes_generate():
    """The playlist tool prompt in the orchestrator should mention 'generate' action."""
    from src.brain.orchestrator import TOOL_REGISTRY
    prompt = TOOL_REGISTRY["playlist"]["prompt"]
    assert "generate" in prompt.lower()


def test_orchestrator_playlist_prompt_mentions_count():
    """The playlist prompt should mention the count arg."""
    from src.brain.orchestrator import TOOL_REGISTRY
    prompt = TOOL_REGISTRY["playlist"]["prompt"]
    assert "count" in prompt.lower()


# --- Download Endpoint Tests ---

def test_playlist_download_endpoint_exists():
    """The playlist download API route should be registered."""
    from src.interface.server import app
    routes = [r.path for r in app.routes]
    assert "/api/playlist_download/{playlist_name}/{filename}" in routes
