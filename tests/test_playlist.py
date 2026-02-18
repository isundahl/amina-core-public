# tests/test_playlist.py
"""
Playlist manager unit tests.
Tests playlist CRUD operations without needing real audio or LLM.
"""
import pytest
import os
import sys
import json
import tempfile
import shutil

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


@pytest.fixture
def temp_library(tmp_path):
    """Create a temporary music library with fake MP3 files."""
    lib_dir = tmp_path / "Music"
    lib_dir.mkdir()

    # Create fake MP3 files
    songs = ["song_a.mp3", "song_b.mp3", "song_c.mp3", "song_d.mp3", "song_e.mp3"]
    for song in songs:
        (lib_dir / song).write_bytes(b"\xff\xfb\x90\x00" * 100)  # Fake MP3 header

    # Create Amina Generations directory
    gen_dir = lib_dir / "Amina Generations"
    gen_dir.mkdir()

    return lib_dir, songs


@pytest.fixture
def mock_music_player(temp_library):
    """Create a minimal mock music player with the temp library."""
    lib_dir, songs = temp_library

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


def test_playlist_manager_imports():
    from src.tools.playlist_manager import PlaylistManager
    assert PlaylistManager is not None


def test_list_playlists_empty(playlist_mgr):
    result = playlist_mgr.list_playlists()
    assert result == []


def test_create_playlist(playlist_mgr, mock_music_player, temp_library):
    lib_dir, songs = temp_library
    result = playlist_mgr.create_playlist("Test Mix", songs[:3])
    assert result["name"] == "Test Mix"
    assert result["song_count"] == 3

    # Verify files were copied
    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Test Mix")
    assert os.path.isdir(playlist_dir)
    assert len(os.listdir(playlist_dir)) == 3


def test_list_playlists_after_create(playlist_mgr, temp_library):
    lib_dir, songs = temp_library
    playlist_mgr.create_playlist("Chill Vibes", songs[:2])
    playlists = playlist_mgr.list_playlists()
    assert len(playlists) == 1
    assert playlists[0]["name"] == "Chill Vibes"
    assert playlists[0]["song_count"] == 2


def test_get_playlist_songs(playlist_mgr, temp_library):
    lib_dir, songs = temp_library
    playlist_mgr.create_playlist("My Mix", songs[:3])
    result = playlist_mgr.get_playlist_songs("My Mix")
    assert result is not None
    assert len(result) == 3
    assert set(result) == set(songs[:3])


def test_get_nonexistent_playlist(playlist_mgr):
    result = playlist_mgr.get_playlist_songs("Does Not Exist")
    assert result is None


def test_delete_playlist(playlist_mgr, temp_library):
    lib_dir, songs = temp_library
    playlist_mgr.create_playlist("To Delete", songs[:1])
    assert playlist_mgr.delete_playlist("To Delete") is True
    assert playlist_mgr.get_playlist_songs("To Delete") is None


def test_delete_nonexistent(playlist_mgr):
    assert playlist_mgr.delete_playlist("Ghost") is False


def test_create_playlist_sanitizes_name(playlist_mgr, temp_library):
    lib_dir, songs = temp_library
    result = playlist_mgr.create_playlist('Bad:Name/Here?', songs[:1])
    assert ":" not in result["name"]
    assert "/" not in result["name"]
    assert "?" not in result["name"]


def test_create_playlist_no_duplicate_copies(playlist_mgr, temp_library):
    """Copying the same songs twice shouldn't duplicate files."""
    lib_dir, songs = temp_library
    playlist_mgr.create_playlist("Dupes", songs[:2])
    result = playlist_mgr.create_playlist("Dupes", songs[:2])
    assert result["song_count"] == 2

    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Dupes")
    assert len([f for f in os.listdir(playlist_dir) if f.endswith('.mp3')]) == 2


def test_pre_filter_matches_keywords(playlist_mgr):
    """Pre-filter should return songs whose title/description match request keywords."""
    # Add descriptions to index entries
    playlist_mgr.music_player.library_index = [
        {"filename": "a.mp3", "rel_path": "a.mp3", "title": "Daft Punk - Around The World",
         "description": "electronic, house, dance", "size": 400},
        {"filename": "b.mp3", "rel_path": "b.mp3", "title": "Country Road",
         "description": "country, folk, acoustic", "size": 400},
        {"filename": "c.mp3", "rel_path": "c.mp3", "title": "Prodigy - Firestarter",
         "description": "electronic, breakbeat, rave", "size": 400},
    ]
    result = playlist_mgr._pre_filter("electronic dance", playlist_mgr.music_player.library_index)
    # Electronic/dance songs should rank higher
    titles = [e['title'] for e in result]
    assert titles[0] == "Daft Punk - Around The World"  # matches both keywords


def test_pre_filter_empty_keywords_returns_all(playlist_mgr):
    """Pre-filter with only stop words should return entries up to max."""
    result = playlist_mgr._pre_filter("make me a playlist", playlist_mgr.music_player.library_index)
    assert len(result) == len(playlist_mgr.music_player.library_index)


def test_pre_filter_pads_short_results(playlist_mgr):
    """When fewer than 20 keyword matches, pre-filter should pad with other entries."""
    # Only 1 entry matches "jazz"
    playlist_mgr.music_player.library_index = [
        {"filename": f"song{i}.mp3", "rel_path": f"song{i}.mp3",
         "title": f"Song {i}", "description": "rock, alt", "size": 400}
        for i in range(50)
    ]
    playlist_mgr.music_player.library_index[0]["description"] = "jazz, smooth"
    result = playlist_mgr._pre_filter("jazz", playlist_mgr.music_player.library_index)
    assert len(result) >= 20
    assert result[0]["description"] == "jazz, smooth"  # keyword match first


def test_create_playlist_with_rel_path(playlist_mgr, temp_library):
    """create_playlist should handle rel_path strings with subdirectories."""
    lib_dir, songs = temp_library
    # Create a subdirectory with a song
    sub_dir = lib_dir / "EDM"
    sub_dir.mkdir()
    (sub_dir / "banger.mp3").write_bytes(b"\xff\xfb\x90\x00" * 100)

    result = playlist_mgr.create_playlist("Sub Test", ["EDM/banger.mp3"])
    assert result["song_count"] == 1
    playlist_dir = os.path.join(str(lib_dir), "Amina Generations", "Sub Test")
    assert os.path.exists(os.path.join(playlist_dir, "banger.mp3"))
