"""Leaderboard & music library search routes — extracted from server.py."""

import os
import json
import hashlib
import subprocess
import random
import logging

from pathlib import Path
from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Leaderboard helpers ───────────────────────────────���──────────────────

_LEADERBOARD_PATH = Path(__file__).parent.parent.parent.parent / "data" / "leaderboard.json"

# Accolades pool — randomly assigned when a track is first added to leaderboard
_ACCOLADE_POOL = [
    {"text": "Certified Banger", "type": "fire"},
    {"text": "Late Night Legend", "type": "legendary"},
    {"text": "Vibe Architect", "type": "chill"},
    {"text": "Instant Classic", "type": "legendary"},
    {"text": "Genre-Defying", "type": ""},
    {"text": "Absolutely Unhinged", "type": "fire"},
    {"text": "Peak Performance", "type": "legendary"},
    {"text": "Smooth Operator", "type": "chill"},
    {"text": "Beat Drop PhD", "type": "fire"},
    {"text": "Studio Sorcery", "type": ""},
    {"text": "Goosebump Generator", "type": "legendary"},
    {"text": "3 AM Anthem", "type": "chill"},
    {"text": "Dangerously Good", "type": "fire"},
    {"text": "Head-Nodder", "type": ""},
    {"text": "Main Character Energy", "type": "legendary"},
    {"text": "Replay Machine", "type": "fire"},
    {"text": "Soul Food", "type": "chill"},
    {"text": "Critical Hit", "type": "fire"},
    {"text": "A.I. Magnum Opus", "type": "legendary"},
    {"text": "Unmistakably Fresh", "type": ""},
    {"text": "Earworm Alert", "type": "fire"},
    {"text": "Chill Pill", "type": "chill"},
    {"text": "Dopamine Dealer", "type": "fire"},
    {"text": "No Skip Zone", "type": "legendary"},
]

# Rating weight: Ian and Maia count most, then Amina, then Default
_RATER_WEIGHTS = {"Ian": 3, "Maia": 3, "Amina": 1, "Default": 1}

# Max duration in seconds for singles (4 minutes)
_MAX_SINGLE_DURATION_S = 240


def _load_leaderboard() -> dict:
    """Load leaderboard data from disk."""
    if _LEADERBOARD_PATH.exists():
        try:
            return json.loads(_LEADERBOARD_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"tracks": {}}


def _save_leaderboard(data: dict):
    """Persist leaderboard data to disk."""
    _LEADERBOARD_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _get_track_id(playlist_name: str, filename: str) -> str:
    """Generate a stable ID for a track based on its playlist and filename."""
    return hashlib.md5(f"{playlist_name}/{filename}".encode()).hexdigest()[:12]


def _get_mp3_duration(filepath: str) -> float:
    """Get duration of an MP3 file in seconds using ffprobe. Returns 0 on failure."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", filepath],
            capture_output=True, text=True, timeout=5
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def _compute_weighted_rating(ratings: dict) -> float:
    """Compute weighted average rating from per-user ratings.

    Ian and Maia have weight 3 each, Amina and Default have weight 1.
    """
    if not ratings:
        return 0.0
    total_weight = 0
    total_score = 0.0
    for user, score in ratings.items():
        weight = _RATER_WEIGHTS.get(user, 1)
        total_weight += weight
        total_score += score * weight
    return round(total_score / total_weight, 2) if total_weight > 0 else 0.0


def _load_track_meta(track_path) -> dict:
    """Load metadata for a track. Checks centralized data/song_metadata/ first, then sidecar."""
    basename = track_path.stem  # filename without extension
    data_dir = _srv.data_dir
    # Check centralized metadata directory first
    meta_dir = data_dir / "song_metadata"
    central_meta = meta_dir / (basename + ".meta.json")
    if central_meta.is_file():
        try:
            return json.loads(central_meta.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Fall back to sidecar file next to the audio (legacy)
    sidecar_path = track_path.with_suffix("").with_suffix(".meta.json")
    if not sidecar_path.is_file():
        sidecar_path = Path(str(track_path).rsplit(".", 1)[0] + ".meta.json")
    if sidecar_path.is_file():
        try:
            return json.loads(sidecar_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _assign_accolades(track_id: str, existing_ids: set) -> list:
    """Assign 2-3 random accolades to a new track, favoring variety."""
    pool = list(_ACCOLADE_POOL)
    random.shuffle(pool)
    count = random.choice([2, 2, 3])  # Usually 2, sometimes 3
    return pool[:count]


def _track_id_from_path(rel_path: str) -> str:
    """Generate a stable track ID from a library-relative path."""
    return hashlib.md5(rel_path.replace("\\", "/").encode()).hexdigest()[:12]


def rate_track_programmatic(track_id: str, rating: int, user: str = "Amina") -> dict:
    """Rate a track programmatically (no HTTP request needed).

    Used by scripts and the brain to rate songs as Amina or any user.
    Returns {"ok": True, "rating": weighted_avg} on success or {"error": "..."} on failure.
    """
    if not track_id or not (1 <= rating <= 5):
        return {"error": "Invalid rating (1-5)"}

    lb = _load_leaderboard()
    existing = lb["tracks"].get(track_id, {})

    if not existing:
        existing_ids = set(lb["tracks"].keys())
        accolades = _assign_accolades(track_id, existing_ids)
        existing["accolades"] = [{"text": a["text"], "type": a["type"]} for a in accolades]
        existing["creator"] = user
        existing["downloads"] = 0
        existing["ratings"] = {}

    if "ratings" not in existing:
        existing["ratings"] = {}
    existing["ratings"][user] = rating
    existing["rating"] = _compute_weighted_rating(existing["ratings"])
    existing["rated_by"] = user
    lb["tracks"][track_id] = existing
    _save_leaderboard(lb)

    return {"ok": True, "rating": existing["rating"], "ratings": existing["ratings"]}


# ── Leaderboard routes ───────────────────────────────────────────────────

@router.get("/api/leaderboard")
def api_leaderboard(request: Request):
    """Return sorted leaderboard: top 10 singles and top 3 full mixes."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    lb = _load_leaderboard()
    needs_save = False
    library_root = Path(os.environ.get("AMINA_MUSIC_DIR", os.path.join(os.path.expanduser("~"), "Music")))
    playlists_dir = library_root / "Amina Generations"

    # Scan filesystem for all tracks + merge with stored ratings
    singles = []
    mixes = []

    if playlists_dir.is_dir():
        for entry in sorted(playlists_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_dir():
                continue
            playlist_name = entry.name

            # Collect individual tracks
            track_files = sorted(
                [f for f in entry.iterdir()
                 if f.suffix.lower() == ".mp3" and "(Full Mix)" not in f.name and not f.name.startswith("_intro_")],
                key=lambda f: f.name
            )
            for tf in track_files:
                # Filter out tracks longer than 4 minutes
                duration = _get_mp3_duration(str(tf))
                if duration > _MAX_SINGLE_DURATION_S:
                    continue

                # Use library-relative path for consistent IDs with music browser
                rel_path = str(tf.relative_to(library_root)).replace("\\", "/")
                tid = _track_id_from_path(rel_path)
                # Migrate ratings stored under old ID format (playlist_name/filename)
                old_tid = _get_track_id(playlist_name, tf.name)
                if old_tid != tid and old_tid in lb["tracks"] and tid not in lb["tracks"]:
                    lb["tracks"][tid] = lb["tracks"].pop(old_tid)
                    needs_save = True
                stored = lb["tracks"].get(tid, {})
                meta = _load_track_meta(tf)
                # Parse artist from filename pattern: "Artist - Title.mp3"
                name_no_ext = tf.stem
                artist = meta.get("artist", "")
                title = meta.get("title", name_no_ext)
                if not artist and " - " in name_no_ext:
                    parts = name_no_ext.split(" - ", 1)
                    artist = parts[0].strip()
                    title = parts[1].strip()

                # Per-user ratings → weighted average
                ratings = stored.get("ratings", {})
                # Backwards compat: migrate old single "rating" field
                if not ratings and stored.get("rating"):
                    rated_by = stored.get("rated_by", "")
                    if rated_by:
                        ratings = {rated_by: stored["rating"]}
                weighted_rating = _compute_weighted_rating(ratings)

                # Retroactive accolade assignment for tracks rated before V2
                track_accolades = stored.get("accolades", [])
                if ratings and not track_accolades:
                    track_accolades = _assign_accolades(tid, set(lb["tracks"].keys()))
                    if tid not in lb["tracks"]:
                        lb["tracks"][tid] = stored
                    lb["tracks"].setdefault(tid, {})["accolades"] = track_accolades
                    needs_save = True

                singles.append({
                    "id": tid,
                    "title": title,
                    "name": tf.name,
                    "artist": artist,
                    "playlist": playlist_name,
                    "creator": stored.get("creator", ""),
                    "brain": stored.get("brain", ""),
                    "rating": weighted_rating,
                    "ratings": ratings,
                    "downloads": stored.get("downloads", 0),
                    "accolades": track_accolades,
                    "duration": round(duration),
                    "style": meta.get("style", stored.get("style", "")),
                    "bpm": meta.get("bpm", 0),
                    "key": meta.get("key", ""),
                    "download_url": f"/api/playlist_download/{playlist_name}/{tf.name}",
                    "play_url": f"/api/stream_music?path=" + str(entry / tf.name).replace("\\", "/"),
                })

            # Full mix
            full_mix = next(
                (f for f in entry.iterdir() if "(Full Mix)" in f.name and f.suffix.lower() == ".mp3"),
                None
            )
            if full_mix:
                mix_rel = str(full_mix.relative_to(library_root)).replace("\\", "/")
                mid = _track_id_from_path(mix_rel)
                # Migrate old mix IDs
                old_mid = _get_track_id(playlist_name, full_mix.name)
                if old_mid != mid and old_mid in lb["tracks"] and mid not in lb["tracks"]:
                    lb["tracks"][mid] = lb["tracks"].pop(old_mid)
                    needs_save = True
                stored = lb["tracks"].get(mid, {})
                ratings = stored.get("ratings", {})
                if not ratings and stored.get("rating"):
                    rated_by = stored.get("rated_by", "")
                    if rated_by:
                        ratings = {rated_by: stored["rating"]}
                weighted_rating = _compute_weighted_rating(ratings)

                # Retroactive accolade assignment for mixes rated before V2
                mix_accolades = stored.get("accolades", [])
                if ratings and not mix_accolades:
                    mix_accolades = _assign_accolades(mid, set(lb["tracks"].keys()))
                    lb["tracks"].setdefault(mid, {})["accolades"] = mix_accolades
                    needs_save = True

                mixes.append({
                    "id": mid,
                    "title": playlist_name,
                    "name": full_mix.name,
                    "artist": "",
                    "playlist": playlist_name,
                    "track_count": len(track_files),
                    "creator": stored.get("creator", ""),
                    "brain": stored.get("brain", ""),
                    "rating": weighted_rating,
                    "ratings": ratings,
                    "downloads": stored.get("downloads", 0),
                    "accolades": mix_accolades,
                    "download_url": f"/api/playlist_download/{playlist_name}/{full_mix.name}",
                    "play_url": f"/api/stream_music?path=" + str(entry / full_mix.name).replace("\\", "/"),
                })

    # Persist retroactive accolade assignments
    if needs_save:
        _save_leaderboard(lb)

    # Sort by composite score: weighted_rating * 20 + downloads * 2, then by rating tiebreak
    def sort_key(t):
        return (t["rating"] * 20 + t["downloads"] * 2, t["rating"])
    singles.sort(key=sort_key, reverse=True)
    mixes.sort(key=sort_key, reverse=True)

    return {"singles": singles[:10], "mixes": mixes[:3]}


@router.post("/api/leaderboard/rate")
async def api_leaderboard_rate(request: Request):
    """Rate a track (1-5 stars). Per-user ratings with weighted composite."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    body = await request.json()
    track_id = body.get("id", "")
    rating = body.get("rating", 0)
    if not track_id or not (1 <= rating <= 5):
        return {"error": "Invalid rating (1-5)"}

    lb = _load_leaderboard()
    existing = lb["tracks"].get(track_id, {})

    # First time this track gets rated — assign accolades
    if not existing:
        existing_ids = set(lb["tracks"].keys())
        accolades = _assign_accolades(track_id, existing_ids)
        existing["accolades"] = [{"text": a["text"], "type": a["type"]} for a in accolades]
        existing["creator"] = caller
        # Try to record brain model
        if _srv._deps and _srv._deps.get("brain"):
            brain = _srv._deps["brain"]
            model_path = getattr(brain, "model_path", "")
            if model_path:
                existing["brain"] = Path(model_path).stem
        existing["downloads"] = 0
        existing["ratings"] = {}

    # Store per-user rating
    if "ratings" not in existing:
        existing["ratings"] = {}
    existing["ratings"][caller] = rating
    # Keep backwards-compat "rating" field as weighted average
    existing["rating"] = _compute_weighted_rating(existing["ratings"])
    existing["rated_by"] = caller
    lb["tracks"][track_id] = existing
    _save_leaderboard(lb)

    return {"ok": True, "rating": existing["rating"], "ratings": existing["ratings"]}


@router.post("/api/leaderboard/download")
async def api_leaderboard_download(request: Request):
    """Increment download count for a track."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    body = await request.json()
    track_id = body.get("id", "")
    if not track_id:
        return {"error": "Missing track id"}

    lb = _load_leaderboard()
    if track_id not in lb["tracks"]:
        lb["tracks"][track_id] = {"downloads": 0, "rating": 0, "ratings": {}, "accolades": []}
    lb["tracks"][track_id]["downloads"] = lb["tracks"][track_id].get("downloads", 0) + 1
    _save_leaderboard(lb)

    return {"ok": True, "downloads": lb["tracks"][track_id]["downloads"]}


# ── Music Library Search ─────────────────────────────────────────────────

@router.get("/api/music/library/search")
def api_music_library_search(request: Request, q: str = "", folder: str = "", ratings: str = ""):
    """Search or browse the music library. Returns matching songs.

    Query params:
        q: search query (optional, returns all if empty)
        folder: subfolder to browse (optional, relative to library root)
        ratings: if "1", include leaderboard ratings for each track
    Returns: {"songs": [{title, artist, rel_path, filename, description, id, rating, ratings, accolades}, ...], "folders": [...]}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}

    music = _srv._deps.get("music") if _srv._deps else None
    if not music:
        return {"error": "Music service not available"}

    # Ensure library is indexed
    if not music.library_index:
        music._scan_files()

    include_ratings = ratings == "1"
    lb = _load_leaderboard() if include_ratings else {"tracks": {}}

    result = {"songs": [], "folders": []}

    if q.strip():
        # Search mode — use existing search_library
        matches = music.search_library(q.strip())
        for m in matches[:30]:
            rel = m.get("rel_path", m.get("filename", "")).replace("\\", "/")
            tid = _track_id_from_path(rel)
            song_data = {
                "title": m.get("title", ""),
                "rel_path": rel,
                "filename": m.get("filename", ""),
                "description": m.get("description", ""),
                "score": round(m.get("score", 0), 2),
                "id": tid,
            }
            if include_ratings:
                stored = lb["tracks"].get(tid, {})
                song_data["rating"] = _compute_weighted_rating(stored.get("ratings", {}))
                song_data["ratings"] = stored.get("ratings", {})
                song_data["accolades"] = stored.get("accolades", [])
                song_data["downloads"] = stored.get("downloads", 0)
            result["songs"].append(song_data)
    else:
        # Browse mode — list songs and subfolders at given path
        library_root = Path(music.library_path)
        browse_dir = library_root
        if folder:
            safe_folder = Path(folder)
            # Prevent path traversal
            browse_dir = (library_root / safe_folder).resolve()
            if not str(browse_dir).startswith(str(library_root.resolve())):
                return {"error": "Access denied"}

        if not browse_dir.is_dir():
            return {"error": "Folder not found"}

        # List subfolders (return full relative paths for deep navigation)
        for entry in sorted(browse_dir.iterdir()):
            if entry.is_dir():
                rel_folder = str(entry.relative_to(library_root)).replace("\\", "/")
                result["folders"].append(rel_folder)

        # List songs in this folder (non-recursive)
        for entry in sorted(browse_dir.iterdir()):
            if entry.is_file() and entry.suffix.lower() == ".mp3":
                rel = str(entry.relative_to(library_root)).replace("\\", "/")
                tid = _track_id_from_path(rel)
                # Look up title from index (index uses OS separators)
                rel_os = str(entry.relative_to(library_root))
                idx_entry = next(
                    (e for e in music.library_index if e.get("rel_path") == rel_os),
                    None
                )
                title = idx_entry["title"] if idx_entry else entry.stem
                song_data = {
                    "title": title,
                    "rel_path": rel,
                    "filename": entry.name,
                    "description": idx_entry.get("description", "") if idx_entry else "",
                    "id": tid,
                }
                if include_ratings:
                    stored = lb["tracks"].get(tid, {})
                    song_data["rating"] = _compute_weighted_rating(stored.get("ratings", {}))
                    song_data["ratings"] = stored.get("ratings", {})
                    song_data["accolades"] = stored.get("accolades", [])
                    song_data["downloads"] = stored.get("downloads", 0)
                result["songs"].append(song_data)

    return result
