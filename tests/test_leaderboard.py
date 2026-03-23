# tests/test_leaderboard.py
"""
Tests for the Hall of Fame / Leaderboard feature.
Covers: API endpoints, rating, download tracking, accolades, sorting, HTML page.
"""
import pytest
import sys
import os
import json
from pathlib import Path
from unittest.mock import MagicMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def lb_client(tmp_path):
    """Create a test client with temp dirs for leaderboard testing."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    server_mod._deps = {}

    original_protected = server_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    # Point leaderboard file to temp dir
    original_lb_path = server_mod._LEADERBOARD_PATH
    server_mod._LEADERBOARD_PATH = tmp_path / "leaderboard.json"

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, tmp_path, token

    server_mod._deps = original_deps
    server_mod.PROTECTED_USERS = original_protected
    server_mod._LEADERBOARD_PATH = original_lb_path


@pytest.fixture
def populated_library(tmp_path):
    """Create a fake Amina Generations folder with playlists."""
    gen_dir = tmp_path / "Amina Generations"
    gen_dir.mkdir(parents=True)

    # Playlist 1: 3 tracks + full mix
    p1 = gen_dir / "Night Vibes"
    p1.mkdir()
    (p1 / "DJ Shadow - Midnight Run.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
    (p1 / "Synth Wave - Neon Drive.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
    (p1 / "Chill Producer - Starlight.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
    (p1 / "Night Vibes (Full Mix).mp3").write_bytes(b"\xff\xfb" + b"\x00" * 200)

    # Playlist 2: 2 tracks, no full mix
    p2 = gen_dir / "Morning Coffee"
    p2.mkdir()
    (p2 / "Lo-Fi Beats - Sunrise.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
    (p2 / "Ambient - Fog.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)

    return tmp_path


def test_leaderboard_endpoint_returns_structure(lb_client, populated_library, monkeypatch):
    """Leaderboard returns singles and mixes arrays."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "singles" in data
    assert "mixes" in data
    assert isinstance(data["singles"], list)
    assert isinstance(data["mixes"], list)


def test_leaderboard_scans_tracks(lb_client, populated_library, monkeypatch):
    """Leaderboard discovers all tracks from Amina Generations."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    data = res.json()
    # 3 tracks in Night Vibes + 2 in Morning Coffee = 5 singles
    assert len(data["singles"]) == 5
    # 1 full mix (Night Vibes)
    assert len(data["mixes"]) == 1


def test_leaderboard_parses_artist(lb_client, populated_library, monkeypatch):
    """Track artist is parsed from 'Artist - Title' filename pattern."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    data = res.json()
    artists = [t["artist"] for t in data["singles"]]
    assert "DJ Shadow" in artists
    assert "Lo-Fi Beats" in artists


def test_leaderboard_rate_track(lb_client, populated_library, monkeypatch):
    """Rating a track persists and returns in leaderboard."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    # Get a track id
    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]
    tid = track["id"]

    # Rate it
    rate_res = client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": tid, "rating": 5})
    assert rate_res.json()["ok"] is True

    # Check it stuck
    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == tid][0]
    assert rated["rating"] == 5


def test_leaderboard_accolades_assigned_on_first_rate(lb_client, populated_library, monkeypatch):
    """First rating assigns 1-2 accolades to the track."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]

    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": track["id"], "rating": 4})

    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == track["id"]][0]
    assert len(rated["accolades"]) >= 1
    assert "text" in rated["accolades"][0]


def test_leaderboard_download_tracking(lb_client, populated_library, monkeypatch):
    """Download endpoint increments track download count."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]

    # Track download
    dl_res = client.post("/api/leaderboard/download",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": track["id"]})
    assert dl_res.json()["ok"] is True
    assert dl_res.json()["downloads"] == 1

    # Download again
    dl_res2 = client.post("/api/leaderboard/download",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": track["id"]})
    assert dl_res2.json()["downloads"] == 2


def test_leaderboard_sort_by_score(lb_client, populated_library, monkeypatch):
    """Tracks with higher ratings appear first."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    tracks = res.json()["singles"]
    t1, t2 = tracks[0]["id"], tracks[1]["id"]

    # Rate second track higher
    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": t2, "rating": 5})
    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": t1, "rating": 1})

    # Check order
    res2 = client.get("/api/leaderboard", headers=_h(token))
    sorted_tracks = res2.json()["singles"]
    assert sorted_tracks[0]["id"] == t2  # 5-star should be first


def test_leaderboard_rating_validation(lb_client):
    """Invalid ratings are rejected."""
    client, tmp_path, token = lb_client
    res = client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": "fake", "rating": 0})
    assert "error" in res.json()

    res2 = client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": "fake", "rating": 6})
    assert "error" in res2.json()


def test_leaderboard_auth_required(lb_client):
    """Leaderboard endpoints require auth."""
    client, tmp_path, token = lb_client
    res = client.get("/api/leaderboard")
    assert "error" in res.json()


def test_leaderboard_mixes_capped_at_3(lb_client, monkeypatch, tmp_path):
    """Full mixes leaderboard shows max 3 entries."""
    client, _, token = lb_client
    gen_dir = tmp_path / "Music" / "Amina Generations"
    gen_dir.mkdir(parents=True)
    for i in range(5):
        p = gen_dir / f"Playlist {i}"
        p.mkdir()
        (p / f"Playlist {i} (Full Mix).mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
        (p / f"Track.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path / "Music"))

    res = client.get("/api/leaderboard", headers=_h(token))
    assert len(res.json()["mixes"]) <= 3


def test_leaderboard_page_served(lb_client):
    """Leaderboard HTML page is served at /leaderboard."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert res.status_code == 200
    assert "Hall of Fame" in res.text


def test_leaderboard_html_has_tab_bar(lb_client):
    """Leaderboard page has Singles and Full Mixes tabs."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "Singles" in res.text
    assert "Full Mixes" in res.text


def test_leaderboard_html_has_auth(lb_client):
    """Leaderboard page includes session auth check."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "_getSessionToken" in res.text
    assert "/api/auth/status" in res.text


def test_leaderboard_html_has_player(lb_client):
    """Leaderboard page has an audio player bar."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "playerBar" in res.text
    assert "audioEl" in res.text


def test_menu_has_leaderboard_card():
    """Menu page includes Hall of Fame card."""
    menu_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = menu_path.read_text(encoding="utf-8")
    assert "Hall of Fame" in content
    assert "/leaderboard" in content


def test_leaderboard_excludes_intro_files(lb_client, monkeypatch, tmp_path):
    """DJ intro files (_intro_*.mp3) are excluded from singles."""
    client, _, token = lb_client
    gen_dir = tmp_path / "Music" / "Amina Generations" / "TestPL"
    gen_dir.mkdir(parents=True)
    (gen_dir / "Artist - Real Track.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)
    (gen_dir / "_intro_1.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path / "Music"))

    res = client.get("/api/leaderboard", headers=_h(token))
    names = [t["name"] for t in res.json()["singles"]]
    assert "Artist - Real Track.mp3" in names
    assert "_intro_1.mp3" not in names
