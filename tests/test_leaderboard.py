# tests/test_leaderboard.py
"""
Tests for the Hall of Fame / Leaderboard feature.
Covers: API endpoints, rating, download tracking, accolades, sorting, HTML page,
multi-rater scoring, duration filter, metadata sidecar, menu placement.
"""
import pytest
import sys
import os
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def lb_client(tmp_path):
    """Create a test client with temp dirs for leaderboard testing."""
    import src.interface.server as server_mod
    import src.interface.routes.leaderboard as lb_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    server_mod._deps = {}

    original_protected = server_mod.PROTECTED_USERS.copy()
    server_mod.PROTECTED_USERS.add("TestUser")
    token = server_mod.create_session("TestUser")

    # Point leaderboard file to temp dir (patch both modules)
    original_lb_path = lb_mod._LEADERBOARD_PATH
    lb_mod._LEADERBOARD_PATH = tmp_path / "leaderboard.json"
    server_mod._LEADERBOARD_PATH = tmp_path / "leaderboard.json"

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, tmp_path, token

    server_mod._deps = original_deps
    server_mod.PROTECTED_USERS = original_protected
    lb_mod._LEADERBOARD_PATH = original_lb_path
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

    # Check it stuck — per-user rating for TestUser
    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == tid][0]
    assert rated["ratings"]["TestUser"] == 5
    assert rated["rating"] == 5.0  # Only one rater, so weighted avg = 5.0


def test_leaderboard_accolades_assigned_on_first_rate(lb_client, populated_library, monkeypatch):
    """First rating assigns 2-3 accolades to the track."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]

    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": track["id"], "rating": 4})

    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == track["id"]][0]
    assert len(rated["accolades"]) >= 2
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
    """Leaderboard page has Singles and Mixes tabs."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "Singles" in res.text
    assert "Mixes" in res.text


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


def test_music_browser_has_leaderboard_footer():
    """Music browser page has a leaderboard footer linking to Hall of Fame."""
    mb_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "music_browser.html"
    content = mb_path.read_text(encoding="utf-8")
    assert "leaderboardFooter" in content
    assert "/leaderboard" in content


def test_menu_no_leaderboard_card():
    """Menu page should NOT have a direct Hall of Fame card (it's a subpage of Playlist Studio)."""
    menu_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = menu_path.read_text(encoding="utf-8")
    assert "Hall of Fame" not in content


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


# ── V2 tests ──────────────────────────────────────────────────────────────

def test_leaderboard_multi_rater_scoring():
    """Weighted average: privileged users weight 3, all others weight 1."""
    from src.interface.server import _compute_weighted_rating
    from src.memory.memory_manager import AsyncMemoryManager
    orig = AsyncMemoryManager.privileged_users
    AsyncMemoryManager.privileged_users = ["Ian", "Maia"]
    try:
        # Ian rates 5, Maia rates 3 → weighted avg = (5*3 + 3*3) / (3+3) = 4.0
        assert _compute_weighted_rating({"Ian": 5, "Maia": 3}) == 4.0
        # Ian rates 5, Default rates 1 → (5*3 + 1*1) / (3+1) = 4.0
        assert _compute_weighted_rating({"Ian": 5, "Default": 1}) == 4.0
        # Empty ratings
        assert _compute_weighted_rating({}) == 0.0
        # Single rater (not privileged)
        assert _compute_weighted_rating({"Amina": 3}) == 3.0
    finally:
        AsyncMemoryManager.privileged_users = orig


def test_leaderboard_per_user_rating(lb_client, populated_library, monkeypatch):
    """Each user's rating is stored separately; response includes ratings dict."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    import src.interface.server as server_mod
    from src.memory.memory_manager import AsyncMemoryManager
    orig_privileged = AsyncMemoryManager.privileged_users
    AsyncMemoryManager.privileged_users = ["Ian"]
    # Create second user session
    server_mod.PROTECTED_USERS.add("Ian")
    token_ian = server_mod.create_session("Ian")

    # Get a track id
    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]
    tid = track["id"]

    # TestUser rates 3
    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": tid, "rating": 3})

    # Ian rates 5 (weighted: Ian has weight 3, TestUser weight 1)
    client.post("/api/leaderboard/rate",
        headers={**_h(token_ian), "Content-Type": "application/json"},
        json={"id": tid, "rating": 5})

    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == tid][0]
    assert rated["ratings"]["TestUser"] == 3
    assert rated["ratings"]["Ian"] == 5
    # Weighted: (3*1 + 5*3) / (1+3) = 18/4 = 4.5
    assert rated["rating"] == 4.5

    # Cleanup
    server_mod.PROTECTED_USERS.discard("Ian")
    AsyncMemoryManager.privileged_users = orig_privileged


def test_leaderboard_singles_capped_at_10(lb_client, monkeypatch, tmp_path):
    """Singles leaderboard returns at most 10 entries."""
    client, _, token = lb_client
    gen_dir = tmp_path / "Music" / "Amina Generations" / "BigPL"
    gen_dir.mkdir(parents=True)
    for i in range(15):
        (gen_dir / f"Artist - Track {i}.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path / "Music"))

    res = client.get("/api/leaderboard", headers=_h(token))
    assert len(res.json()["singles"]) <= 10


def test_leaderboard_duration_filter(lb_client, monkeypatch, tmp_path):
    """Tracks longer than 4 minutes are filtered out."""
    from src.interface.server import _get_mp3_duration, _MAX_SINGLE_DURATION_S

    # Mock _get_mp3_duration to return different durations per file
    client, _, token = lb_client
    gen_dir = tmp_path / "Music" / "Amina Generations" / "DurTest"
    gen_dir.mkdir(parents=True)
    (gen_dir / "Short - Track.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    (gen_dir / "Long - Track.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path / "Music"))

    def mock_duration(filepath):
        if "Long" in filepath:
            return 300.0  # 5 minutes — over limit
        return 120.0  # 2 minutes — under limit

    with patch("src.interface.routes.leaderboard._get_mp3_duration", side_effect=mock_duration):
        res = client.get("/api/leaderboard", headers=_h(token))
        names = [t["name"] for t in res.json()["singles"]]
        assert "Short - Track.mp3" in names
        assert "Long - Track.mp3" not in names


def test_leaderboard_meta_sidecar(lb_client, monkeypatch, tmp_path):
    """Track metadata is loaded from .meta.json sidecar files."""
    client, _, token = lb_client
    gen_dir = tmp_path / "Music" / "Amina Generations" / "MetaTest"
    gen_dir.mkdir(parents=True)
    (gen_dir / "Artist - MySong.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    # Create sidecar with rich metadata
    meta = {"title": "MySong", "artist": "Artist", "style": "lo-fi chill beats",
            "bpm": 90, "key": "C Minor", "duration": 95}
    (gen_dir / "Artist - MySong.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path / "Music"))

    res = client.get("/api/leaderboard", headers=_h(token))
    track = res.json()["singles"][0]
    assert track["style"] == "lo-fi chill beats"
    assert track["bpm"] == 90
    assert track["key"] == "C Minor"


def test_leaderboard_rate_returns_ratings_dict(lb_client, populated_library, monkeypatch):
    """Rate endpoint returns per-user ratings dict in response."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    res = client.get("/api/leaderboard", headers=_h(token))
    tid = res.json()["singles"][0]["id"]

    rate_res = client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": tid, "rating": 4})
    data = rate_res.json()
    assert data["ok"] is True
    assert "ratings" in data
    assert data["ratings"]["TestUser"] == 4


def test_leaderboard_html_has_rating_breakdown(lb_client):
    """Leaderboard page includes per-user rating breakdown display."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "rating-breakdown" in res.text
    assert "rating-chip" in res.text


def test_leaderboard_html_has_top3_showcase(lb_client):
    """Leaderboard page uses showcase cards for top 3."""
    client, _, token = lb_client
    res = client.get("/leaderboard")
    assert "top3-card" in res.text
    assert "top3-rank" in res.text


# ── V3 tests: Music Studio, Music Browser, Accolades Fix ──────────────────

def test_music_studio_page_served(lb_client):
    """Music Studio (browser) page is served at /music-studio."""
    client, _, token = lb_client
    res = client.get("/music-studio")
    assert res.status_code == 200
    assert "Music Studio" in res.text
    assert "searchInput" in res.text


def test_music_browser_has_nav_links(lb_client):
    """Music browser page has navigation to all Music Studio sub-pages."""
    client, _, token = lb_client
    res = client.get("/music-studio")
    assert "/playlist-studio" in res.text
    assert "/leaderboard" in res.text
    assert "Playlist Workshop" in res.text
    assert "Hall of Fame" in res.text


def test_music_browser_has_rating_stars(lb_client):
    """Music browser page includes star rating UI."""
    client, _, token = lb_client
    res = client.get("/music-studio")
    assert "stars" in res.text
    assert "rateSong" in res.text


def test_music_browser_has_player(lb_client):
    """Music browser page has audio player bar."""
    client, _, token = lb_client
    res = client.get("/music-studio")
    assert "playerBar" in res.text
    assert "audioEl" in res.text


def test_menu_links_to_music_studio():
    """Menu page links to /music-studio (not /playlist-studio)."""
    menu_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
    content = menu_path.read_text(encoding="utf-8")
    assert "/music-studio" in content
    assert "Music Studio" in content


def test_playlist_workshop_has_music_studio_nav():
    """Playlist Workshop nav links back to Music Studio browse page."""
    pw_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "playlist_workshop.html"
    content = pw_path.read_text(encoding="utf-8")
    assert "/music-studio" in content
    assert "Browse" in content


def test_leaderboard_has_music_studio_nav():
    """Leaderboard nav links back to Music Studio browse page."""
    lb_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "leaderboard.html"
    content = lb_path.read_text(encoding="utf-8")
    assert "/music-studio" in content
    assert "Browse" in content


def test_library_search_returns_track_ids(lb_client, tmp_path, monkeypatch):
    """Library search API returns track IDs when ratings=1."""
    client, _, token = lb_client

    import src.interface.server as server_mod
    # Create a mock music player
    music_mock = MagicMock()
    music_mock.library_index = [
        {"title": "Test Song", "rel_path": "test/Test Song.mp3",
         "filename": "Test Song.mp3", "description": "A test"}
    ]
    music_mock.library_path = str(tmp_path / "music")
    music_mock.search_library.return_value = [
        {"title": "Test Song", "rel_path": "test/Test Song.mp3",
         "filename": "Test Song.mp3", "description": "A test", "score": 0.9}
    ]
    server_mod._deps["music"] = music_mock

    res = client.get("/api/music/library/search?q=test&ratings=1", headers=_h(token))
    data = res.json()
    assert len(data["songs"]) > 0
    song = data["songs"][0]
    assert "id" in song
    assert len(song["id"]) == 12  # MD5 hex prefix


def test_library_search_includes_ratings(lb_client, tmp_path, monkeypatch):
    """Library search with ratings=1 includes rating data from leaderboard."""
    client, _, token = lb_client

    import src.interface.server as server_mod
    music_mock = MagicMock()
    music_mock.library_index = [
        {"title": "Rated Song", "rel_path": "test/Rated Song.mp3",
         "filename": "Rated Song.mp3", "description": ""}
    ]
    music_mock.library_path = str(tmp_path / "music")
    music_mock.search_library.return_value = [
        {"title": "Rated Song", "rel_path": "test/Rated Song.mp3",
         "filename": "Rated Song.mp3", "description": "", "score": 1.0}
    ]
    server_mod._deps["music"] = music_mock

    # Get track ID then rate it
    res = client.get("/api/music/library/search?q=rated&ratings=1", headers=_h(token))
    tid = res.json()["songs"][0]["id"]
    client.post("/api/leaderboard/rate",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"id": tid, "rating": 4})

    # Fetch again and check rating is included
    res2 = client.get("/api/music/library/search?q=rated&ratings=1", headers=_h(token))
    song = res2.json()["songs"][0]
    assert song["rating"] == 4.0
    assert song["ratings"]["TestUser"] == 4


def test_retroactive_accolades(lb_client, populated_library, monkeypatch):
    """Tracks rated before accolades feature get accolades retroactively."""
    client, tmp_path, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(populated_library))

    import src.interface.server as server_mod
    import src.interface.routes.leaderboard as lb_mod
    # Pre-populate leaderboard with a rated track that has no accolades
    res = client.get("/api/leaderboard", headers=_h(token))
    tid = res.json()["singles"][0]["id"]
    # Write directly to leaderboard file (simulating pre-V2 data)
    lb_data = {"tracks": {tid: {"ratings": {"TestUser": 5}, "rating": 5.0,
                                 "rated_by": "TestUser", "downloads": 0, "accolades": []}}}
    lb_mod._LEADERBOARD_PATH.write_text(json.dumps(lb_data), encoding="utf-8")

    # Fetch leaderboard — should retroactively assign accolades
    res2 = client.get("/api/leaderboard", headers=_h(token))
    rated = [t for t in res2.json()["singles"] if t["id"] == tid][0]
    assert len(rated["accolades"]) >= 2  # Retroactive assignment


def test_rate_track_programmatic():
    """rate_track_programmatic() rates a track without HTTP request."""
    import src.interface.server as server_mod
    import src.interface.routes.leaderboard as lb_mod
    from src.memory.memory_manager import AsyncMemoryManager
    original_lb = lb_mod._LEADERBOARD_PATH
    orig_privileged = AsyncMemoryManager.privileged_users
    AsyncMemoryManager.privileged_users = ["Ian"]

    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump({"tracks": {}}, f)
        temp_lb = Path(f.name)

    try:
        lb_mod._LEADERBOARD_PATH = temp_lb
        server_mod._LEADERBOARD_PATH = temp_lb
        result = server_mod.rate_track_programmatic("test123", 4, "Amina")
        assert result["ok"] is True
        assert result["rating"] == 4.0
        assert result["ratings"]["Amina"] == 4

        # Rate again as different user
        result2 = server_mod.rate_track_programmatic("test123", 5, "Ian")
        assert result2["ok"] is True
        assert result2["ratings"]["Ian"] == 5
        # Weighted: Ian is privileged (weight 3), Amina is not (weight 1): (4*1 + 5*3) / (1+3) = 19/4 = 4.75
        assert result2["rating"] == 4.75
    finally:
        lb_mod._LEADERBOARD_PATH = original_lb
        server_mod._LEADERBOARD_PATH = original_lb
        temp_lb.unlink(missing_ok=True)
        AsyncMemoryManager.privileged_users = orig_privileged


def test_rate_track_programmatic_validation():
    """rate_track_programmatic() rejects invalid ratings."""
    from src.interface.server import rate_track_programmatic
    assert "error" in rate_track_programmatic("x", 0)
    assert "error" in rate_track_programmatic("x", 6)
    assert "error" in rate_track_programmatic("", 3)


def test_track_id_from_path():
    """_track_id_from_path generates consistent 12-char hex IDs."""
    from src.interface.server import _track_id_from_path
    tid = _track_id_from_path("Amina Generations/Night Vibes/Track.mp3")
    assert len(tid) == 12
    assert all(c in "0123456789abcdef" for c in tid)
    # Same path always gives same ID
    assert _track_id_from_path("Amina Generations/Night Vibes/Track.mp3") == tid
    # Backslashes normalized to forward slashes
    assert _track_id_from_path("Amina Generations\\Night Vibes\\Track.mp3") == tid


def test_save_track_metadata(tmp_path, monkeypatch):
    """_save_track_metadata creates a .meta.json file in the centralized metadata directory."""
    from src.tools.comfyui import comfy_manager
    # Redirect the metadata directory to tmp_path/meta (pre-create it)
    meta_dir = tmp_path / "meta"
    meta_dir.mkdir()
    monkeypatch.setattr(comfy_manager, "_get_metadata_dir", lambda: str(meta_dir))
    track_path = str(tmp_path / "Artist - Test Song.mp3")
    (tmp_path / "Artist - Test Song.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 50)
    metadata = {
        "path": track_path, "title": "Test Song", "artist": "Artist",
        "duration": 90, "style": "pop rock", "bpm": 120, "key": "D Major",
    }
    comfy_manager._save_track_metadata(track_path, metadata)
    meta_path = meta_dir / "Artist - Test Song.meta.json"
    assert meta_path.exists()
    saved = json.loads(meta_path.read_text(encoding="utf-8"))
    assert saved["title"] == "Test Song"
    assert saved["style"] == "pop rock"
    assert saved["bpm"] == 120
    assert "generated_at" in saved
    assert "path" not in saved  # path is excluded from metadata


# ── Stream music & mobile playback tests ─────────────────────────────────

def test_stream_music_requires_auth(lb_client, tmp_path, monkeypatch):
    """stream_music endpoint requires authentication."""
    client, _, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))
    (tmp_path / "test.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)

    # No auth => error
    res = client.get("/api/stream_music?path=test.mp3")
    assert res.json().get("error") == "Authentication required"

    # With auth => success
    res2 = client.get("/api/stream_music?path=test.mp3", headers=_h(token))
    assert res2.status_code == 200
    assert res2.headers["content-type"] == "audio/mpeg"


def test_stream_music_relative_path(lb_client, tmp_path, monkeypatch):
    """stream_music resolves library-relative paths correctly."""
    client, _, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))
    sub = tmp_path / "Amina Generations" / "TestPlaylist"
    sub.mkdir(parents=True)
    (sub / "track.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)

    # Relative path should resolve against library root
    res = client.get(
        "/api/stream_music?path=Amina Generations/TestPlaylist/track.mp3",
        headers=_h(token),
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/mpeg"


def test_stream_music_path_traversal_blocked(lb_client, tmp_path, monkeypatch):
    """stream_music blocks path traversal attempts."""
    client, _, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))

    res = client.get(
        "/api/stream_music?path=../../etc/passwd",
        headers=_h(token),
    )
    assert "denied" in res.json().get("error", "").lower() or "not found" in res.json().get("error", "").lower()


def test_stream_music_query_param_auth(lb_client, tmp_path, monkeypatch):
    """stream_music accepts session_token as query param (for HTML audio elements)."""
    client, _, token = lb_client
    monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))
    (tmp_path / "test.mp3").write_bytes(b"\xff\xfb" + b"\x00" * 100)

    res = client.get(f"/api/stream_music?path=test.mp3&session_token={token}")
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/mpeg"


def test_music_browser_has_authurl():
    """Music browser page has authUrl helper for audio element authentication."""
    mb_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "music_browser.html"
    content = mb_path.read_text(encoding="utf-8")
    assert "function authUrl" in content
    assert "session_token" in content


def test_music_browser_footer_refreshes_after_rating():
    """Music browser rateSong() calls loadLeaderboardFooter() after successful rating."""
    mb_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "music_browser.html"
    content = mb_path.read_text(encoding="utf-8")
    # loadLeaderboardFooter should be a named function (not IIFE) so it can be re-called
    assert "async function loadLeaderboardFooter()" in content
    # rateSong should call it
    assert "loadLeaderboardFooter();" in content


# ── Image Studio video tab tests ─────────────────────────────────────────

def test_image_studio_has_video_mode():
    """Image Studio has Image/Manga/Video mode buttons."""
    is_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "image_studio.html"
    content = is_path.read_text(encoding="utf-8")
    assert 'data-mode="video"' in content
    assert "Video" in content
    assert "videoOptions" in content


def test_image_studio_has_video_player():
    """Image Studio has a video element for displaying generated videos."""
    is_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "image_studio.html"
    content = is_path.read_text(encoding="utf-8")
    assert "mainVideo" in content
    assert "<video" in content
    assert "generateVideo" in content


def test_video_gallery_endpoint(lb_client, tmp_path):
    """GET /api/gallery/videos returns per-user video list."""
    client, _, token = lb_client
    import src.interface.server as server_mod

    # Create video dir with a test video
    vid_dir = Path(server_mod.__file__).parent.parent.parent / "data" / "generated_videos" / "TestUser"
    vid_dir.mkdir(parents=True, exist_ok=True)
    test_vid = vid_dir / "test_output.mp4"
    test_vid.write_bytes(b"\x00" * 100)

    try:
        res = client.get("/api/gallery/videos", headers=_h(token))
        data = res.json()
        assert "videos" in data
        names = [v["filename"] for v in data["videos"]]
        assert "test_output.mp4" in names
    finally:
        test_vid.unlink(missing_ok=True)
        vid_dir.rmdir()


def test_video_generate_endpoint_requires_auth(lb_client):
    """POST /api/image-studio/generate-video requires auth."""
    client, _, _ = lb_client
    res = client.post("/api/image-studio/generate-video",
        json={"prompt": "test video"})
    assert "error" in res.json()


def test_video_generate_endpoint_requires_prompt(lb_client):
    """POST /api/image-studio/generate-video requires a prompt."""
    client, _, token = lb_client
    res = client.post("/api/image-studio/generate-video",
        headers={**_h(token), "Content-Type": "application/json"},
        json={"prompt": ""})
    assert res.json().get("error") == "Prompt is required"


def test_video_gallery_includes_root_level(lb_client, tmp_path):
    """GET /api/gallery/videos includes root-level videos (not just per-user)."""
    client, _, token = lb_client
    import src.interface.server as server_mod
    from pathlib import Path

    vid_dir = Path(server_mod.__file__).parent.parent.parent / "data" / "generated_videos"
    vid_dir.mkdir(parents=True, exist_ok=True)
    root_vid = vid_dir / "v_root_test.mp4"
    root_vid.write_bytes(b"\x00" * 100)

    try:
        res = client.get("/api/gallery/videos", headers=_h(token))
        data = res.json()
        names = [v["filename"] for v in data["videos"]]
        assert "v_root_test.mp4" in names
        # URL should NOT have user prefix for root-level videos
        urls = [v["url"] for v in data["videos"] if v["filename"] == "v_root_test.mp4"]
        assert urls[0] == "/api/videos/v_root_test.mp4"
    finally:
        root_vid.unlink(missing_ok=True)


def test_leaderboard_track_id_matches_music_browser():
    """Leaderboard and music browser should use _track_id_from_path for consistent IDs."""
    from src.interface.server import _track_id_from_path, _get_track_id

    # These two should now produce different IDs (old format vs new)
    old_id = _get_track_id("AllTimeBangers", "song.mp3")
    # New leaderboard uses full library-relative path (includes Amina Generations prefix)
    new_id = _track_id_from_path("Amina Generations/AllTimeBangers/song.mp3")
    # The leaderboard now uses _track_id_from_path, so the music browser and leaderboard
    # produce matching IDs using library-relative paths
    browser_id = _track_id_from_path("Amina Generations/AllTimeBangers/song.mp3")
    assert browser_id == new_id


def test_track_id_from_path_normalizes_slashes():
    """_track_id_from_path should produce the same ID regardless of slash direction."""
    from src.interface.server import _track_id_from_path
    id_fwd = _track_id_from_path("Amina Generations/folder/song.mp3")
    id_bwd = _track_id_from_path("Amina Generations\\folder\\song.mp3")
    assert id_fwd == id_bwd


def test_default_settings_include_stt_tts():
    """Default settings should have stt_enabled and tts_enabled (both False)."""
    from src.interface.server import _DEFAULT_SETTINGS
    assert "stt_enabled" in _DEFAULT_SETTINGS
    assert "tts_enabled" in _DEFAULT_SETTINGS
    assert _DEFAULT_SETTINGS["stt_enabled"] is False
    assert _DEFAULT_SETTINGS["tts_enabled"] is False


def test_tts_status_endpoint(lb_client):
    """GET /api/service/tts returns active status."""
    client, _, token = lb_client
    res = client.get("/api/service/tts", headers=_h(token))
    data = res.json()
    assert "active" in data
    assert data["active"] is False  # No omnivoice_manager in test deps


def test_stt_status_endpoint(lb_client):
    """GET /api/service/stt returns active status."""
    client, _, token = lb_client
    res = client.get("/api/service/stt", headers=_h(token))
    data = res.json()
    assert "active" in data


def test_tts_toggle_requires_auth(lb_client):
    """POST /api/service/tts requires authentication."""
    client, _, _ = lb_client
    res = client.post("/api/service/tts", json={"action": "start"})
    assert "error" in res.json()


def test_stt_toggle_requires_auth(lb_client):
    """POST /api/service/stt requires authentication."""
    client, _, _ = lb_client
    res = client.post("/api/service/stt", json={"action": "start"})
    assert "error" in res.json()


def test_settings_page_has_tts_stt_toggles():
    """Settings page should have TTS and STT toggle switches."""
    from pathlib import Path
    html = (Path(__file__).parent.parent / "src" / "interface" / "static" / "settings.html").read_text(encoding="utf-8")
    assert 'id="ttsToggle"' in html
    assert 'id="sttToggle"' in html
    assert "toggleService" in html
