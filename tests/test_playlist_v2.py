# tests/test_playlist_v2.py
"""
Playlist manager unit tests — V1 CRUD + V2 generated playlists.
Tests playlist CRUD, AI-generated playlist creation, concatenation, download endpoint,
tracklist pre-planning, filename deduplication, DJ intros, and orchestrator integration.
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
def temp_library_with_songs(tmp_path):
    """Create a temporary music library with fake MP3 files for CRUD tests."""
    lib_dir = tmp_path / "Music"
    lib_dir.mkdir()
    gen_dir = lib_dir / "Amina Generations"
    gen_dir.mkdir()
    songs = ["song_a.mp3", "song_b.mp3", "song_c.mp3", "song_d.mp3", "song_e.mp3"]
    for song in songs:
        (lib_dir / song).write_bytes(b"\xff\xfb\x90\x00" * 100)
    return lib_dir, songs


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

        def _get_duration(self, path):
            return 180

        def stop_loop(self):
            self.autoplay_mode = None

    return MockPlayer()


@pytest.fixture
def mock_music_player_with_songs(temp_library_with_songs):
    lib_dir, songs = temp_library_with_songs

    class MockPlayer:
        def __init__(self):
            self.library_path = str(lib_dir)
            self.library_index = [
                {"filename": s, "rel_path": s,
                 "title": s.replace('.mp3', '').replace('_', ' ').title(),
                 "path": str(lib_dir / s), "description": "", "size": 400}
                for s in songs
            ]
            self.autoplay_mode = None
            self.radio_queue = []

        def _scan_files(self):
            pass

        def _get_duration(self, path):
            return 180

        def stop_loop(self):
            self.autoplay_mode = None

    return MockPlayer()


@pytest.fixture
def playlist_mgr(mock_music_player):
    from src.tools.playlist_manager import PlaylistManager
    return PlaylistManager(mock_music_player)


@pytest.fixture
def playlist_mgr_crud(mock_music_player_with_songs):
    from src.tools.playlist_manager import PlaylistManager
    return PlaylistManager(mock_music_player_with_songs)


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

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stderr=b"ffmpeg error")
        result = playlist_mgr._concatenate_tracks(fake_mp3_files, output_path)

    assert result is False


def test_concatenate_tracks_skips_missing_files(playlist_mgr, fake_mp3_files, temp_library):
    """Missing files should be skipped, valid files still concatenated."""
    output_path = str(temp_library / "Amina Generations" / "test_skip.mp3")
    # Add a non-existent file to the list
    mixed_paths = fake_mp3_files + [str(temp_library / "nonexistent.mp3")]

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        result = playlist_mgr._concatenate_tracks(mixed_paths, output_path)

    assert result is True
    # Should have only written 3 valid files to the list, not 4
    mock_run.assert_called_once()


def test_concatenate_tracks_skips_empty_files(playlist_mgr, temp_library):
    """Empty files should be skipped."""
    gen_dir = temp_library / "Amina Generations"
    # Create one valid and one empty file
    valid = gen_dir / "valid.mp3"
    valid.write_bytes(b"\xff\xfb\x90\x00" * 100)
    empty = gen_dir / "empty.mp3"
    empty.write_bytes(b"")

    output_path = str(gen_dir / "test_empty.mp3")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        result = playlist_mgr._concatenate_tracks([str(valid), str(empty)], output_path)

    assert result is True


def test_concatenate_tracks_all_missing(playlist_mgr, temp_library):
    """If all files are missing, should return False."""
    output_path = str(temp_library / "out.mp3")
    result = playlist_mgr._concatenate_tracks(
        [str(temp_library / "a.mp3"), str(temp_library / "b.mp3")],
        output_path
    )
    assert result is False


# --- _plan_tracklist Tests ---

@pytest.mark.asyncio
async def test_plan_tracklist_parses_pipe_delimited_output(playlist_mgr):
    """_plan_tracklist should parse ARTIST | TITLE | STYLE | DJ_INTRO | LYRICS_HINT lines."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave, driving | Buckle up, this one hits different. | A hacker navigating neon-lit virtual reality.\n"
        "Glass Cathedral | Sunlit Frequencies | ambient chillwave | Let's slow it down and vibe. | Peaceful morning reflections on a quiet beach.\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave | You wanted energy? Here it is. | Racing through a futuristic city at night.\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift", "Glass Cathedral"])
    assert len(result) == 3
    assert result[0]["title"] == "Midnight Circuit"
    assert result[0]["artist"] == "Neon Drift"
    assert result[0]["dj_intro"] == "Buckle up, this one hits different."
    assert result[0]["lyrics_hint"] == "A hacker navigating neon-lit virtual reality."
    assert result[1]["title"] == "Sunlit Frequencies"
    assert result[1]["dj_intro"] == "Let's slow it down and vibe."
    assert result[1]["lyrics_hint"] == "Peaceful morning reflections on a quiet beach."
    assert result[2]["style_hint"] == "upbeat retrowave"
    assert result[2]["lyrics_hint"] == "Racing through a futuristic city at night."


@pytest.mark.asyncio
async def test_plan_tracklist_handles_4_field_format(playlist_mgr):
    """_plan_tracklist should handle 4-field format (no lyrics hint) gracefully."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave | Buckle up.\n"
        "Glass Cathedral | Sunlit Frequencies | ambient chillwave | Slow it down.\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave | Energy incoming.\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift", "Glass Cathedral"])
    assert len(result) == 3
    assert result[0]["dj_intro"] == "Buckle up."
    assert result[0]["lyrics_hint"] == ""
    assert result[1]["lyrics_hint"] == ""


@pytest.mark.asyncio
async def test_plan_tracklist_handles_3_field_format(playlist_mgr):
    """_plan_tracklist should handle old 3-field format (no DJ intro or lyrics) gracefully."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave\n"
        "Glass Cathedral | Sunlit Frequencies | ambient chillwave\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift", "Glass Cathedral"])
    assert len(result) == 3
    assert result[0]["dj_intro"] == ""
    assert result[0]["lyrics_hint"] == ""
    assert result[1]["dj_intro"] == ""


@pytest.mark.asyncio
async def test_plan_tracklist_deduplicates_titles(playlist_mgr):
    """Duplicate titles should get a suffix."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Artist A | Same Song | style1 | intro one\n"
        "Artist B | Same Song | style2 | intro two\n"
        "Artist A | Different | style3 | intro three\n"
    ))
    result = await playlist_mgr._plan_tracklist("test", 3, brain, ["Artist A", "Artist B"])
    titles = [t["title"] for t in result]
    assert titles[0] == "Same Song"
    assert titles[1] == "Same Song (2)"  # Deduplicated
    assert titles[2] == "Different"


@pytest.mark.asyncio
async def test_plan_tracklist_pads_if_too_few(playlist_mgr):
    """If LLM returns fewer tracks than requested, pad with defaults."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value="Artist | One Song | chill | opening vibes\n")
    result = await playlist_mgr._plan_tracklist("test", 3, brain, ["Artist"])
    assert len(result) == 3
    assert result[0]["title"] == "One Song"
    assert result[0]["dj_intro"] == "opening vibes"
    assert result[1]["title"] == "Track 2"
    assert result[1]["dj_intro"] == ""  # Padded tracks have no intro
    assert result[2]["title"] == "Track 3"


@pytest.mark.asyncio
async def test_plan_tracklist_fallback_on_error(playlist_mgr):
    """On brain error, return numbered fallback tracks."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(side_effect=RuntimeError("brain died"))
    result = await playlist_mgr._plan_tracklist("test", 3, brain, ["Amina"])
    assert len(result) == 3
    assert result[0]["title"] == "Track 1"
    assert result[0]["dj_intro"] == ""  # Fallback tracks have no intro


# --- _deduplicated_path Tests ---

def test_deduplicated_path_no_conflict(playlist_mgr, tmp_path):
    """If no file exists, return original path."""
    result = playlist_mgr._deduplicated_path(str(tmp_path), "song.mp3")
    assert result == os.path.join(str(tmp_path), "song.mp3")


def test_deduplicated_path_with_conflict(playlist_mgr, tmp_path):
    """If file exists, append (2)."""
    existing = tmp_path / "song.mp3"
    existing.write_bytes(b"fake")
    result = playlist_mgr._deduplicated_path(str(tmp_path), "song.mp3")
    assert result == os.path.join(str(tmp_path), "song (2).mp3")


def test_deduplicated_path_multiple_conflicts(playlist_mgr, tmp_path):
    """If file and (2) both exist, go to (3)."""
    (tmp_path / "song.mp3").write_bytes(b"fake")
    (tmp_path / "song (2).mp3").write_bytes(b"fake")
    result = playlist_mgr._deduplicated_path(str(tmp_path), "song.mp3")
    assert result == os.path.join(str(tmp_path), "song (3).mp3")


# --- _generate_dj_intro Tests ---

def _make_cosyvoice_deps(running=True):
    """Helper: build deps dict with a mock cosyvoice_manager."""
    mgr = MagicMock()
    mgr.running = running
    mgr.get_url.return_value = "http://localhost:8999"
    return {"cosyvoice_manager": mgr}, mgr


@pytest.mark.asyncio
async def test_generate_dj_intro_returns_none_without_tts(playlist_mgr, tmp_path):
    """If no CosyVoice manager available, return None gracefully."""
    deps = {}
    result = await playlist_mgr._generate_dj_intro("Title", "Artist", str(tmp_path), 1, deps)
    assert result is None


@pytest.mark.asyncio
async def test_generate_dj_intro_generates_mp3(playlist_mgr, tmp_path):
    """DJ intro should synthesize via CosyVoice, convert to MP3, and clean up WAV."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b"RIFF" + b"\x00" * 40  # Fake WAV
    mock_resp.raise_for_status = MagicMock()

    with patch("subprocess.run") as mock_ffmpeg, \
         patch("src.tools.playlist_manager.requests.post", return_value=mock_resp) as mock_post:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        mp3_path = os.path.join(str(tmp_path), "_intro_2.mp3")
        with open(mp3_path, "wb") as f:
            f.write(b"fake mp3")

        result = await playlist_mgr._generate_dj_intro("Cool Song", "Artist X", str(tmp_path), 2, deps)

    assert result is not None
    assert result.endswith("_intro_2.mp3")
    mock_post.assert_called_once()
    sent_text = mock_post.call_args[1]["json"]["text"]
    assert "Cool Song" in sent_text
    assert "Artist X" in sent_text


@pytest.mark.asyncio
async def test_generate_dj_intro_first_track_fallback_text(playlist_mgr, tmp_path):
    """First track without custom intro should use 'Kicking things off' fallback."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b"RIFF" + b"\x00" * 40
    mock_resp.raise_for_status = MagicMock()

    with patch("subprocess.run") as mock_ffmpeg, \
         patch("src.tools.playlist_manager.requests.post", return_value=mock_resp) as mock_post:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        mp3_path = os.path.join(str(tmp_path), "_intro_1.mp3")
        with open(mp3_path, "wb") as f:
            f.write(b"fake mp3")

        await playlist_mgr._generate_dj_intro("First Song", "Artist", str(tmp_path), 1, deps, is_first=True)

    sent_text = mock_post.call_args[1]["json"]["text"]
    assert "Kicking things off" in sent_text


@pytest.mark.asyncio
async def test_generate_dj_intro_subsequent_track_fallback_text(playlist_mgr, tmp_path):
    """Subsequent track without custom intro should use 'Next up' fallback."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b"RIFF" + b"\x00" * 40
    mock_resp.raise_for_status = MagicMock()

    with patch("subprocess.run") as mock_ffmpeg, \
         patch("src.tools.playlist_manager.requests.post", return_value=mock_resp) as mock_post:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        mp3_path = os.path.join(str(tmp_path), "_intro_3.mp3")
        with open(mp3_path, "wb") as f:
            f.write(b"fake mp3")

        await playlist_mgr._generate_dj_intro("Song Three", "Artist", str(tmp_path), 3, deps, is_first=False)

    sent_text = mock_post.call_args[1]["json"]["text"]
    assert "Next up" in sent_text


@pytest.mark.asyncio
async def test_generate_dj_intro_uses_custom_intro_text(playlist_mgr, tmp_path):
    """When intro_text is provided, it should be used instead of fallback."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b"RIFF" + b"\x00" * 40
    mock_resp.raise_for_status = MagicMock()

    with patch("subprocess.run") as mock_ffmpeg, \
         patch("src.tools.playlist_manager.requests.post", return_value=mock_resp) as mock_post:
        mock_ffmpeg.return_value = MagicMock(returncode=0)
        mp3_path = os.path.join(str(tmp_path), "_intro_2.mp3")
        with open(mp3_path, "wb") as f:
            f.write(b"fake mp3")

        await playlist_mgr._generate_dj_intro(
            "Cool Song", "Artist", str(tmp_path), 2, deps,
            intro_text="Buckle up, this one hits different."
        )

    sent_text = mock_post.call_args[1]["json"]["text"]
    assert sent_text == "Buckle up, this one hits different."


@pytest.mark.asyncio
async def test_generate_dj_intro_handles_tts_failure(playlist_mgr, tmp_path):
    """If CosyVoice returns empty bytes, return None."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b""
    mock_resp.raise_for_status = MagicMock()

    with patch("src.tools.playlist_manager.requests.post", return_value=mock_resp):
        result = await playlist_mgr._generate_dj_intro("Title", "Artist", str(tmp_path), 1, deps)
    assert result is None


@pytest.mark.asyncio
async def test_generate_dj_intro_handles_ffmpeg_failure(playlist_mgr, tmp_path):
    """If ffmpeg fails to convert WAV to MP3, return None."""
    deps, _ = _make_cosyvoice_deps()
    mock_resp = MagicMock()
    mock_resp.content = b"RIFF" + b"\x00" * 40
    mock_resp.raise_for_status = MagicMock()

    with patch("subprocess.run") as mock_ffmpeg, \
         patch("src.tools.playlist_manager.requests.post", return_value=mock_resp):
        mock_ffmpeg.return_value = MagicMock(returncode=1, stderr=b"ffmpeg error")
        result = await playlist_mgr._generate_dj_intro("Title", "Artist", str(tmp_path), 1, deps)

    assert result is None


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
    # Calls: artist names, tracklist plan (returns 3 planned tracks)
    brain.chat_text = AsyncMock(side_effect=[
        "Test Artist",
        "Test Artist | Track A | style1 | intro a\nTest Artist | Track B | style2 | intro b\nTest Artist | Track C | style3 | intro c\n"
    ])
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
    """Full happy-path: plans tracks, generates them, moves them, concatenates."""
    gen_dir = temp_library / "Amina Generations"
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    # Calls: artist names, tracklist plan
    brain.chat_text = AsyncMock(side_effect=[
        "Cool Artist, DJ Test",
        "Cool Artist | Song Alpha | jazzy smooth | smooth start to the evening\nDJ Test | Song Beta | upbeat swing | time to get moving\nCool Artist | Song Gamma | mellow | wind it down now\n"
    ])
    router = AsyncMock()

    # Create fake output files that generate_single_track will "produce"
    track_results = []
    for i, name in enumerate(["Song Alpha", "Song Beta", "Song Gamma"]):
        fake_path = str(gen_dir / f"Cool Artist - {name}.mp3")
        with open(fake_path, "wb") as f:
            f.write(b"\xff\xfb\x90\x00" * 100)
        track_results.append({"path": fake_path, "title": name, "artist": "Cool Artist", "duration": 120})

    call_count = [0]
    async def mock_gen(*args, **kwargs):
        idx = call_count[0]
        call_count[0] += 1
        if idx < len(track_results):
            return track_results[idx]
        return None

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", side_effect=mock_gen) as mock_gen_fn, \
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
async def test_generate_playlist_passes_planned_names(playlist_mgr, temp_library):
    """generate_playlist should pass planned_title and planned_artist to generate_single_track."""
    gen_dir = temp_library / "Amina Generations"
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(side_effect=[
        "TestArtist",
        "TestArtist | Unique Title | chill | opening vibes\nTestArtist | Another Title | upbeat | let's go\nTestArtist | Third Title | mellow | take it easy\n"
    ])
    router = AsyncMock()

    captured_kwargs = []
    async def capture_gen(*args, **kwargs):
        captured_kwargs.append(kwargs)
        return None

    with patch("src.tools.comfyui.comfy_manager.generate_single_track", side_effect=capture_gen), \
         patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
        await playlist_mgr.generate_playlist(
            request="chill", count=3, name="PlanTest",
            brain=brain, router=router, deps=deps, source="text"
        )

    assert len(captured_kwargs) == 3
    assert captured_kwargs[0]["planned_title"] == "Unique Title"
    assert captured_kwargs[1]["planned_title"] == "Another Title"
    assert captured_kwargs[2]["planned_title"] == "Third Title"


@pytest.mark.asyncio
async def test_generate_playlist_handles_track_failures(playlist_mgr, temp_library):
    """If some tracks fail, playlist should still complete with available tracks."""
    gen_dir = temp_library / "Amina Generations"
    deps = {"composer": True, "brain": AsyncMock()}
    brain = deps["brain"]
    brain.chat_text = AsyncMock(side_effect=[
        "Test Artist",
        "Test Artist | Only Song | rock | rock and roll baby\nTest Artist | Failed Song | punk | punk it up\nTest Artist | Another Fail | metal | heavy vibes incoming\n"
    ])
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
    brain.chat_text = AsyncMock(side_effect=[
        "Test",
        "Test | A | x | intro a\nTest | B | y | intro b\nTest | C | z | intro c\n"
    ])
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
async def test_generate_single_track_uses_planned_names():
    """When planned_title/planned_artist are provided, they override LLM output."""
    from src.tools.comfyui.comfy_manager import generate_single_track

    mock_brain = AsyncMock()
    mock_brain.chat_text = AsyncMock(return_value=(
        "TITLE: LLM Generated Title\n"
        "ARTIST: LLM Artist\n"
        "STYLE: rock\n"
        "DURATION: 90\n"
    ))
    deps = {"brain": mock_brain}

    with patch("src.tools.comfyui.comfy_manager._run_comfy_job", return_value="/fake/path.mp3") as mock_job, \
         patch("src.tools.comfyui.comfy_manager._apply_fade_out", return_value=True):
        result = await generate_single_track(
            style_context="test",
            track_number=1, total_tracks=3,
            artist_names=["Planned Band"],
            deps=deps,
            planned_title="My Planned Title",
            planned_artist="Planned Band"
        )

    assert result is not None
    assert result["title"] == "My Planned Title"
    assert result["artist"] == "Planned Band"
    # Verify filename_override used planned names
    call_kwargs = mock_job.call_args
    assert "My Planned Title" in call_kwargs.kwargs.get("filename_override", call_kwargs[1].get("filename_override", ""))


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


# --- Lyrics Density Tests ---

@pytest.mark.asyncio
async def test_plan_tracklist_lyrics_density_none_passes_instrumental(playlist_mgr):
    """lyrics_density='none' should include instrumental guidance in the prompt."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave, driving | Intro. | instrumental, no vocals\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave | Energy. | instrumental, no vocals\n"
        "Neon Drift | Solar Wind | ambient | Chill. | instrumental, no vocals\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift"], lyrics_density="none")
    assert len(result) == 3
    # Verify the prompt sent to brain included instrumental guidance
    call_args = brain.chat_text.call_args[0][0]
    prompt_content = call_args[0]["content"]
    assert "INSTRUMENTAL" in prompt_content or "instrumental" in prompt_content.lower()


@pytest.mark.asyncio
async def test_plan_tracklist_lyrics_density_sparse_passes_sparse(playlist_mgr):
    """lyrics_density='sparse' should include sparse guidance in the prompt."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave | Intro. | minimal hook\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave | Energy. | repeated phrase\n"
        "Neon Drift | Solar Wind | ambient | Chill. | whispered vocals\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift"], lyrics_density="sparse")
    assert len(result) == 3
    call_args = brain.chat_text.call_args[0][0]
    prompt_content = call_args[0]["content"]
    assert "MINIMAL" in prompt_content or "sparse" in prompt_content.lower()


@pytest.mark.asyncio
async def test_plan_tracklist_lyrics_density_full_is_default(playlist_mgr):
    """lyrics_density='full' (default) should include standard lyrics guidance."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value=(
        "Neon Drift | Midnight Circuit | dark synthwave | Intro. | A hacker story.\n"
        "Neon Drift | Chrome Horizon | upbeat retrowave | Energy. | Chasing dreams.\n"
        "Neon Drift | Solar Wind | ambient | Chill. | Morning reflections.\n"
    ))
    result = await playlist_mgr._plan_tracklist("synthwave", 3, brain, ["Neon Drift"])
    assert len(result) == 3
    # Default should include full lyrics guidance (10-25 words)
    call_args = brain.chat_text.call_args[0][0]
    prompt_content = call_args[0]["content"]
    assert "10-25 word" in prompt_content


# --- Batched Planning Tests ---

@pytest.mark.asyncio
async def test_plan_tracklist_batches_over_10(playlist_mgr):
    """_plan_tracklist should batch planning when count > 10."""
    brain = AsyncMock()
    # First call returns 10 tracks, second call returns 2 tracks
    brain.chat_text = AsyncMock(side_effect=[
        "\n".join([f"Artist{i} | Track{i} | style{i} | intro{i} | lyrics{i}" for i in range(1, 11)]),
        "\n".join([f"Artist{i} | Track{i} | style{i} | intro{i} | lyrics{i}" for i in range(11, 13)]),
    ])
    result = await playlist_mgr._plan_tracklist("test", 12, brain, ["ArtistA"])
    assert len(result) == 12
    # Should have called brain.chat_text twice (two batches)
    assert brain.chat_text.call_count == 2
    # Second batch prompt should contain "ALREADY PLANNED" context
    second_call = brain.chat_text.call_args_list[1][0][0]
    assert "ALREADY PLANNED" in second_call[0]["content"]


@pytest.mark.asyncio
async def test_plan_tracklist_single_batch_under_10(playlist_mgr):
    """_plan_tracklist should NOT batch when count <= 10."""
    brain = AsyncMock()
    brain.chat_text = AsyncMock(return_value="\n".join(
        [f"Artist{i} | Track{i} | style{i} | intro{i} | lyrics{i}" for i in range(1, 9)]
    ))
    result = await playlist_mgr._plan_tracklist("test", 8, brain, ["ArtistA"])
    assert len(result) == 8
    assert brain.chat_text.call_count == 1


# --- Count Limit Tests ---

def test_generate_playlist_count_max_30():
    """generate_playlist should accept up to 30 tracks (raised from 15)."""
    from src.tools.playlist_manager import PlaylistManager
    # The method clamps count to max(3, min(count, 30))
    # We just verify the constant by reading the source
    import inspect
    source = inspect.getsource(PlaylistManager.generate_playlist)
    assert "min(count, 30)" in source


# --- Voice & Settings API Tests ---

def test_voice_settings_in_defaults():
    """voice and lyrics_density should be in _DEFAULT_SETTINGS."""
    from src.interface.server import _DEFAULT_SETTINGS
    assert "voice" in _DEFAULT_SETTINGS
    assert "lyrics_density" in _DEFAULT_SETTINGS
    assert _DEFAULT_SETTINGS["voice"] == "p014"
    assert _DEFAULT_SETTINGS["lyrics_density"] == "full"


def test_voice_api_endpoints_exist():
    """Voice API routes should be registered."""
    from src.interface.server import app
    routes = [r.path for r in app.routes]
    assert "/api/voices" in routes
    assert "/api/voice/switch" in routes


def test_dj_intro_tts_unavailable_logs_warning():
    """When TTS is not available, _generate_dj_intro should log at WARNING, not DEBUG."""
    import inspect
    from src.tools.playlist_manager import PlaylistManager
    source = inspect.getsource(PlaylistManager._generate_dj_intro)
    # The TTS unavailable path should use logger.warning, not logger.debug
    assert "logger.warning" in source
    assert 'TTS not available' in source


def test_dj_intro_loop_has_summary_log():
    """generate_playlist_from_plan should log a summary of DJ intro generation."""
    import inspect
    from src.tools.playlist_manager import PlaylistManager
    source = inspect.getsource(PlaylistManager.generate_playlist_from_plan)
    assert "DJ intros:" in source
    assert "intro_count" in source


def test_brain_state_check_in_subpages():
    """All sub-pages should check /api/service/state and redirect if BACKGROUND."""
    pages = ['index.html', 'vision.html', 'workspace.html', 'image_studio.html',
             'settings.html', 'playlist_workshop.html']
    static_dir = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static')
    for page in pages:
        with open(os.path.join(static_dir, page), 'r', encoding='utf-8') as f:
            content = f.read()
        assert '/api/service/state' in content, f"{page} missing brain state check"
        assert 'BACKGROUND' in content, f"{page} missing BACKGROUND redirect"


# --- V1 Playlist CRUD Tests (merged from test_playlist.py) ---

def test_playlist_manager_imports():
    from src.tools.playlist_manager import PlaylistManager
    assert PlaylistManager is not None


def test_list_playlists_empty(playlist_mgr_crud):
    assert playlist_mgr_crud.list_playlists() == []


def test_create_playlist(playlist_mgr_crud, temp_library_with_songs):
    lib_dir, songs = temp_library_with_songs
    result = playlist_mgr_crud.create_playlist("Test Mix", songs[:3])
    assert result["name"] == "Test Mix"
    assert result["song_count"] == 3
    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Test Mix")
    assert os.path.isdir(playlist_dir)
    assert len(os.listdir(playlist_dir)) == 3


def test_list_playlists_after_create(playlist_mgr_crud, temp_library_with_songs):
    _, songs = temp_library_with_songs
    playlist_mgr_crud.create_playlist("Chill Vibes", songs[:2])
    playlists = playlist_mgr_crud.list_playlists()
    assert len(playlists) == 1
    assert playlists[0]["name"] == "Chill Vibes"


def test_get_playlist_songs(playlist_mgr_crud, temp_library_with_songs):
    _, songs = temp_library_with_songs
    playlist_mgr_crud.create_playlist("My Mix", songs[:3])
    result = playlist_mgr_crud.get_playlist_songs("My Mix")
    assert result is not None
    assert len(result) == 3
    assert set(result) == set(songs[:3])


def test_get_nonexistent_playlist(playlist_mgr_crud):
    assert playlist_mgr_crud.get_playlist_songs("Does Not Exist") is None


def test_delete_playlist(playlist_mgr_crud, temp_library_with_songs):
    _, songs = temp_library_with_songs
    playlist_mgr_crud.create_playlist("To Delete", songs[:1])
    assert playlist_mgr_crud.delete_playlist("To Delete") is True
    assert playlist_mgr_crud.get_playlist_songs("To Delete") is None


def test_delete_nonexistent(playlist_mgr_crud):
    assert playlist_mgr_crud.delete_playlist("Ghost") is False


def test_create_playlist_sanitizes_name(playlist_mgr_crud, temp_library_with_songs):
    _, songs = temp_library_with_songs
    result = playlist_mgr_crud.create_playlist('Bad:Name/Here?', songs[:1])
    assert ":" not in result["name"]
    assert "/" not in result["name"]
    assert "?" not in result["name"]


def test_create_playlist_no_duplicate_copies(playlist_mgr_crud, temp_library_with_songs):
    lib_dir, songs = temp_library_with_songs
    playlist_mgr_crud.create_playlist("Dupes", songs[:2])
    result = playlist_mgr_crud.create_playlist("Dupes", songs[:2])
    assert result["song_count"] == 2
    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Dupes")
    assert len([f for f in os.listdir(playlist_dir) if f.endswith('.mp3')]) == 2


def test_pre_filter_matches_keywords(playlist_mgr_crud):
    playlist_mgr_crud.music_player.library_index = [
        {"filename": "a.mp3", "rel_path": "a.mp3", "title": "Daft Punk - Around The World",
         "description": "electronic, house, dance", "size": 400},
        {"filename": "b.mp3", "rel_path": "b.mp3", "title": "Country Road",
         "description": "country, folk, acoustic", "size": 400},
        {"filename": "c.mp3", "rel_path": "c.mp3", "title": "Prodigy - Firestarter",
         "description": "electronic, breakbeat, rave", "size": 400},
    ]
    result = playlist_mgr_crud._pre_filter("electronic dance", playlist_mgr_crud.music_player.library_index)
    titles = [e['title'] for e in result]
    assert titles[0] == "Daft Punk - Around The World"


def test_pre_filter_empty_keywords_returns_all(playlist_mgr_crud):
    result = playlist_mgr_crud._pre_filter("make me a playlist", playlist_mgr_crud.music_player.library_index)
    assert len(result) == len(playlist_mgr_crud.music_player.library_index)


def test_pre_filter_pads_short_results(playlist_mgr_crud):
    playlist_mgr_crud.music_player.library_index = [
        {"filename": f"song{i}.mp3", "rel_path": f"song{i}.mp3",
         "title": f"Song {i}", "description": "rock, alt", "size": 400}
        for i in range(50)
    ]
    playlist_mgr_crud.music_player.library_index[0]["description"] = "jazz, smooth"
    result = playlist_mgr_crud._pre_filter("jazz", playlist_mgr_crud.music_player.library_index)
    assert len(result) >= 20
    assert result[0]["description"] == "jazz, smooth"


def test_create_playlist_with_rel_path(playlist_mgr_crud, temp_library_with_songs):
    lib_dir, _ = temp_library_with_songs
    sub_dir = lib_dir / "EDM"
    sub_dir.mkdir()
    (sub_dir / "banger.mp3").write_bytes(b"\xff\xfb\x90\x00" * 100)
    result = playlist_mgr_crud.create_playlist("Sub Test", ["EDM/banger.mp3"])
    assert result["song_count"] == 1
    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Sub Test")
    assert os.path.exists(os.path.join(playlist_dir, "banger.mp3"))
