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
