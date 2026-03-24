"""Script to let Amina rate all songs in the Amina Generations folder.

Uses the brain LLM to evaluate song metadata (title, artist, style, BPM, key)
and assigns a 1-5 star rating as the "Amina" user.

Usage:
    python scripts/amina_rate_songs.py              # rate unrated songs only
    python scripts/amina_rate_songs.py --all        # re-rate all songs
    python scripts/amina_rate_songs.py --dry-run    # preview without saving

Requires Amina to be running (uses /api/leaderboard endpoint).
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Add project root to path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

try:
    import requests
except ImportError:
    print("Error: requests library not installed. Run: pip install requests")
    sys.exit(1)


BASE_URL = "http://localhost:8000"
GENERATIONS_DIR = Path(r"C:\Users\Ian\Music\Amina Generations")
LEADERBOARD_PATH = ROOT / "data" / "leaderboard.json"


def get_track_id(playlist_name: str, filename: str) -> str:
    return hashlib.md5(f"{playlist_name}/{filename}".encode()).hexdigest()[:12]


def load_meta(track_path: Path) -> dict:
    meta_path = Path(str(track_path).rsplit(".", 1)[0] + ".meta.json")
    if meta_path.is_file():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def get_session_token() -> str | None:
    """Try to get a session token for Amina user (or use existing)."""
    # First check if we can login as Default (no password needed for scripts)
    try:
        resp = requests.get(f"{BASE_URL}/api/service/state", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("state") == "BACKGROUND":
                print("Amina is in BACKGROUND mode. Please login first.")
                return None
    except requests.ConnectionError:
        print("Error: Amina server not running on port 8000.")
        return None

    # Try to get existing sessions
    print("Note: Using direct leaderboard file access (no auth needed for local script).")
    return "__local__"


def rate_with_llm(title: str, artist: str, style: str, bpm: int, key: str) -> int:
    """Use the brain LLM to rate a song based on its metadata."""
    # Build a descriptive prompt
    parts = [f'"{title}"']
    if artist:
        parts.append(f"by {artist}")
    if style:
        parts.append(f"(Style: {style})")
    if bpm:
        parts.append(f"BPM: {bpm}")
    if key:
        parts.append(f"Key: {key}")

    song_desc = " ".join(parts)

    prompt = (
        f"Rate this AI-generated song on a scale of 1-5 based ONLY on how interesting "
        f"the title, style, and musical choices sound. Be honest and varied in your ratings.\n\n"
        f"Song: {song_desc}\n\n"
        f"Reply with ONLY a single number 1-5. Nothing else."
    )

    try:
        resp = requests.post(
            f"{BASE_URL}/api/chat",
            json={"message": prompt, "context": "rating"},
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        if resp.status_code == 200:
            text = resp.json().get("reply", "").strip()
            # Extract first digit 1-5
            for ch in text:
                if ch in "12345":
                    return int(ch)
    except Exception as e:
        print(f"  LLM rating failed: {e}")

    # Fallback: random-ish rating based on metadata richness
    import random
    base = 3
    if style:
        base += random.choice([-1, 0, 0, 1])
    if bpm and 90 <= bpm <= 140:
        base += random.choice([0, 1])
    return max(1, min(5, base))


def rate_without_llm(title: str, artist: str, style: str, bpm: int, key: str) -> int:
    """Rate a song using heuristics when LLM is not available."""
    import random
    score = 3
    # Songs with richer metadata get slight bonus
    if style and len(style) > 20:
        score += random.choice([0, 1])
    if bpm and 80 <= bpm <= 150:
        score += random.choice([0, 0, 1])
    if key:
        score += random.choice([-1, 0, 0])
    # Add variety
    score += random.choice([-1, 0, 0, 0, 1])
    return max(1, min(5, score))


def main():
    parser = argparse.ArgumentParser(description="Let Amina rate songs in Amina Generations")
    parser.add_argument("--all", action="store_true", help="Re-rate all songs (including already rated)")
    parser.add_argument("--dry-run", action="store_true", help="Preview ratings without saving")
    parser.add_argument("--no-llm", action="store_true", help="Use heuristic rating instead of LLM")
    args = parser.parse_args()

    if not GENERATIONS_DIR.is_dir():
        print(f"Error: Amina Generations folder not found at {GENERATIONS_DIR}")
        sys.exit(1)

    # Load existing leaderboard
    lb = {"tracks": {}}
    if LEADERBOARD_PATH.exists():
        try:
            lb = json.loads(LEADERBOARD_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    # Scan all tracks
    tracks_to_rate = []
    for playlist_dir in sorted(GENERATIONS_DIR.iterdir()):
        if not playlist_dir.is_dir():
            continue
        for track_file in sorted(playlist_dir.iterdir()):
            if track_file.suffix.lower() != ".mp3":
                continue
            if "_intro_" in track_file.name:
                continue

            tid = get_track_id(playlist_dir.name, track_file.name)
            stored = lb["tracks"].get(tid, {})
            amina_rated = stored.get("ratings", {}).get("Amina")

            if amina_rated and not args.all:
                continue

            meta = load_meta(track_file)
            name_no_ext = track_file.stem
            artist = meta.get("artist", "")
            title = meta.get("title", name_no_ext)
            if not artist and " - " in name_no_ext:
                parts = name_no_ext.split(" - ", 1)
                artist = parts[0].strip()
                title = parts[1].strip()

            tracks_to_rate.append({
                "tid": tid,
                "title": title,
                "artist": artist,
                "style": meta.get("style", ""),
                "bpm": meta.get("bpm", 0),
                "key": meta.get("key", ""),
                "playlist": playlist_dir.name,
                "filename": track_file.name,
                "is_mix": "(Full Mix)" in track_file.name,
            })

    if not tracks_to_rate:
        print("No songs to rate! All songs already have Amina ratings.")
        print("Use --all to re-rate everything.")
        return

    print(f"Found {len(tracks_to_rate)} songs to rate.\n")

    rated_count = 0
    for i, track in enumerate(tracks_to_rate, 1):
        if args.no_llm:
            rating = rate_without_llm(
                track["title"], track["artist"], track["style"],
                track["bpm"], track["key"]
            )
        else:
            rating = rate_with_llm(
                track["title"], track["artist"], track["style"],
                track["bpm"], track["key"]
            )

        stars = "*" * rating + "." * (5 - rating)
        kind = "MIX" if track["is_mix"] else "SONG"
        print(f"[{i}/{len(tracks_to_rate)}] [{stars}] {kind}: {track['title']}"
              f"{' by ' + track['artist'] if track['artist'] else ''}"
              f" ({track['playlist']})")

        if not args.dry_run:
            # Direct file write (no auth needed)
            existing = lb["tracks"].get(track["tid"], {})
            if not existing:
                # Import locally to avoid circular deps
                import random
                pool = [
                    {"text": "Certified Banger", "type": "fire"},
                    {"text": "Late Night Legend", "type": "legendary"},
                    {"text": "Vibe Architect", "type": "chill"},
                    {"text": "Instant Classic", "type": "legendary"},
                    {"text": "Genre-Defying", "type": ""},
                    {"text": "Peak Performance", "type": "legendary"},
                    {"text": "Smooth Operator", "type": "chill"},
                    {"text": "Beat Drop PhD", "type": "fire"},
                    {"text": "Goosebump Generator", "type": "legendary"},
                    {"text": "3 AM Anthem", "type": "chill"},
                    {"text": "Dangerously Good", "type": "fire"},
                    {"text": "Head-Nodder", "type": ""},
                    {"text": "Main Character Energy", "type": "legendary"},
                    {"text": "Replay Machine", "type": "fire"},
                    {"text": "A.I. Magnum Opus", "type": "legendary"},
                    {"text": "Earworm Alert", "type": "fire"},
                    {"text": "Dopamine Dealer", "type": "fire"},
                    {"text": "No Skip Zone", "type": "legendary"},
                ]
                random.shuffle(pool)
                existing["accolades"] = pool[:random.choice([2, 2, 3])]
                existing["creator"] = "Amina"
                existing["downloads"] = 0
                existing["ratings"] = {}

            if "ratings" not in existing:
                existing["ratings"] = {}
            existing["ratings"]["Amina"] = rating

            # Compute weighted average
            weights = {"Ian": 3, "Maia": 3, "Amina": 1, "Default": 1}
            total_w = sum(weights.get(u, 1) for u in existing["ratings"])
            total_s = sum(s * weights.get(u, 1) for u, s in existing["ratings"].items())
            existing["rating"] = round(total_s / total_w, 2) if total_w > 0 else 0.0
            existing["rated_by"] = "Amina"

            lb["tracks"][track["tid"]] = existing
            rated_count += 1

    if not args.dry_run and rated_count > 0:
        LEADERBOARD_PATH.write_text(json.dumps(lb, indent=2), encoding="utf-8")
        print(f"\nSaved {rated_count} ratings to {LEADERBOARD_PATH}")
    elif args.dry_run:
        print(f"\n[DRY RUN] Would have rated {len(tracks_to_rate)} songs.")
    else:
        print("\nNo new ratings to save.")


if __name__ == "__main__":
    main()
