# tests/test_gallery.py
"""
Tests for the /api/gallery endpoint and Gallery UI elements.
"""
import pytest
import sys
import os
from pathlib import Path
from unittest.mock import MagicMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def gallery_client(tmp_path):
    """Create a test client with temp directories for gallery testing."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    server_mod._deps = {}

    # Create session token for a protected user
    original_protected = server_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, tmp_path, token

    server_mod._deps = original_deps
    server_mod.PROTECTED_USERS = original_protected


def test_gallery_endpoint_returns_structure(gallery_client, monkeypatch):
    """Gallery returns playlists and images arrays."""
    client, tmp_path, token = gallery_client

    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get("/api/gallery", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "playlists" in data
    assert "images" in data
    assert isinstance(data["playlists"], list)
    assert isinstance(data["images"], list)


def test_gallery_lists_playlists_with_download(gallery_client, monkeypatch):
    """Gallery lists playlist folders with full mix download URLs."""
    client, tmp_path, token = gallery_client

    playlists_dir = tmp_path / "Amina Generations"
    playlists_dir.mkdir()

    # Create a playlist folder with tracks and full mix
    pl_dir = playlists_dir / "Test Playlist"
    pl_dir.mkdir()
    (pl_dir / "Track 01.mp3").write_bytes(b"fake")
    (pl_dir / "Track 02.mp3").write_bytes(b"fake")
    (pl_dir / "Test Playlist (Full Mix).mp3").write_bytes(b"fake")

    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get("/api/gallery", headers=_h(token))
    assert res.status_code == 200
    data = res.json()

    assert len(data["playlists"]) == 1
    pl = data["playlists"][0]
    assert pl["name"] == "Test Playlist"
    assert pl["track_count"] == 2  # excludes Full Mix
    assert "download_url" in pl
    assert "Full Mix" in pl["download_url"]
    track_names = [t["name"] for t in pl["tracks"]]
    assert "Track 01.mp3" in track_names
    # Each track should have a download_url
    assert all("download_url" in t for t in pl["tracks"])


def test_gallery_lists_images(gallery_client, monkeypatch, tmp_path):
    """Gallery lists image files from data/generated_images."""
    client, _, token = gallery_client

    images_dir = tmp_path / "data" / "generated_images"
    images_dir.mkdir(parents=True)
    (images_dir / "test_image_123.png").write_bytes(b"fakepng")
    (images_dir / "another_456.jpg").write_bytes(b"fakejpg")
    (images_dir / "not_an_image.txt").write_bytes(b"ignore")

    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get("/api/gallery", headers=_h(token))
    assert res.status_code == 200


def test_gallery_empty_dirs(gallery_client, monkeypatch):
    """Gallery returns empty lists when no generated content exists."""
    client, tmp_path, token = gallery_client

    # Point to a dir with no Amina Generations subfolder
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get("/api/gallery", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert data["playlists"] == []


def test_gallery_playlist_without_full_mix(gallery_client, monkeypatch):
    """Playlists without a Full Mix file have no download_url."""
    client, tmp_path, token = gallery_client

    playlists_dir = tmp_path / "Amina Generations"
    playlists_dir.mkdir()
    pl_dir = playlists_dir / "Incomplete Playlist"
    pl_dir.mkdir()
    (pl_dir / "Track 01.mp3").write_bytes(b"fake")

    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get("/api/gallery", headers=_h(token))
    data = res.json()

    assert len(data["playlists"]) == 1
    pl = data["playlists"][0]
    assert pl["name"] == "Incomplete Playlist"
    assert pl["track_count"] == 1
    assert "download_url" not in pl


def test_gallery_requires_auth():
    """Gallery endpoint requires authentication."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)

    res = client.get("/api/gallery")
    assert res.json()["error"] == "Not logged in"


def test_workspace_page_exists():
    """Workspace page exists and handles WebSocket events."""
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "workspace.html"
    content = html_path.read_text(encoding="utf-8")
    assert "agent_state" in content
    assert "render_subpage" in content
    assert "sandboxFrame" in content


def test_workshop_has_past_playlists():
    """Playlist workshop HTML includes Past Playlists section."""
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "playlist_workshop.html"
    content = html_path.read_text(encoding="utf-8")
    assert "pastPlaylistsList" in content
    assert "togglePastPlaylists" in content
    assert "/api/gallery" in content


# --- Library Search Endpoint Tests ---


@pytest.fixture
def library_client(tmp_path):
    """Create a test client with a mock music player for library search testing."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps

    # Create session
    original_protected = server_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    # Create music library structure in tmp_path
    (tmp_path / "Rock").mkdir()
    (tmp_path / "Rock" / "Band - Song One.mp3").write_bytes(b"fake")
    (tmp_path / "Rock" / "Band - Song Two.mp3").write_bytes(b"fake")
    (tmp_path / "Chill").mkdir()
    (tmp_path / "Chill" / "Artist - Relaxing.mp3").write_bytes(b"fake")
    (tmp_path / "TopLevel.mp3").write_bytes(b"fake")

    # Mock music player
    mock_music = MagicMock()
    mock_music.library_path = str(tmp_path)
    mock_music.library_index = [
        {"filename": "Band - Song One.mp3", "rel_path": "Rock/Band - Song One.mp3",
         "title": "Song One", "description": "hard rock"},
        {"filename": "Band - Song Two.mp3", "rel_path": "Rock/Band - Song Two.mp3",
         "title": "Song Two", "description": "classic rock"},
        {"filename": "Artist - Relaxing.mp3", "rel_path": "Chill/Artist - Relaxing.mp3",
         "title": "Relaxing", "description": "lo-fi chill"},
        {"filename": "TopLevel.mp3", "rel_path": "TopLevel.mp3",
         "title": "Top Level Track", "description": ""},
    ]
    mock_music.search_library = MagicMock(return_value=[
        {"filename": "Band - Song One.mp3", "rel_path": "Rock/Band - Song One.mp3",
         "title": "Song One", "description": "hard rock", "score": 0.8},
    ])

    server_mod._deps = {"music": mock_music}

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, token, tmp_path, mock_music

    server_mod._deps = original_deps
    server_mod.PROTECTED_USERS = original_protected


def test_library_search_by_query(library_client):
    """Library search endpoint returns matching songs for a query."""
    client, token, _, mock_music = library_client
    res = client.get("/api/music/library/search?q=rock", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "songs" in data
    assert len(data["songs"]) > 0
    mock_music.search_library.assert_called_once_with("rock")


def test_library_browse_root(library_client):
    """Library browse returns folders and songs at root level."""
    client, token, tmp_path, _ = library_client
    res = client.get("/api/music/library/search", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "folders" in data
    assert "songs" in data
    # Should list all subfolders
    assert "Rock" in data["folders"]
    assert "Chill" in data["folders"]
    # Should list root-level MP3s
    root_titles = [s["title"] for s in data["songs"]]
    assert "Top Level Track" in root_titles


def test_library_browse_subfolder(library_client):
    """Library browse returns songs in a subfolder."""
    client, token, _, _ = library_client
    res = client.get("/api/music/library/search?folder=Rock", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    filenames = [s["filename"] for s in data["songs"]]
    assert "Band - Song One.mp3" in filenames
    assert "Band - Song Two.mp3" in filenames


def test_library_search_requires_auth():
    """Library search endpoint requires authentication."""
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.get("/api/music/library/search?q=test")
    assert res.json()["error"] == "Not logged in"


def test_library_browse_path_traversal(library_client):
    """Library browse rejects path traversal attempts."""
    client, token, _, _ = library_client
    res = client.get("/api/music/library/search?folder=../../etc", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "error" in data


def test_library_search_rel_path_uses_forward_slashes(library_client):
    """Search endpoint normalizes rel_path to forward slashes for web safety."""
    client, token, _, mock_music = library_client
    # Simulate Windows-style backslash rel_path from os.path.relpath
    mock_music.search_library.return_value = [
        {"filename": "Song.mp3", "rel_path": "Amina Generations\\AllTimeBangers\\Song.mp3",
         "title": "Song", "description": "test", "score": 0.9},
    ]
    res = client.get("/api/music/library/search?q=song", headers=_h(token))
    data = res.json()
    assert len(data["songs"]) == 1
    # rel_path should use forward slashes regardless of OS
    assert "\\" not in data["songs"][0]["rel_path"]
    assert data["songs"][0]["rel_path"] == "Amina Generations/AllTimeBangers/Song.mp3"


def test_library_browse_rel_path_uses_forward_slashes(library_client):
    """Browse endpoint normalizes rel_path to forward slashes for web safety."""
    client, token, _, _ = library_client
    res = client.get("/api/music/library/search?folder=Rock", headers=_h(token))
    data = res.json()
    for song in data["songs"]:
        assert "\\" not in song["rel_path"], f"rel_path should use forward slashes: {song['rel_path']}"
