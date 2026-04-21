"""Playlist workshop routes — extracted from server.py."""

import asyncio
import logging

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/playlist/workshop/plan")
async def api_workshop_plan(request: Request):
    """Generate a tracklist plan for the workshop UI.

    Body: {"description": "...", "count": 8}
    Returns: {"name": "...", "artist_names": [...], "tracks": [{title, artist, style_hint, dj_intro}, ...]}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    playlist_mgr = _srv._deps.get('playlist')
    if not brain or not playlist_mgr:
        return {"error": "Brain or playlist service not available"}

    data = await request.json()
    description = data.get("description", "").strip()
    count = data.get("count", 8)
    variation = data.get("variation", 2)  # 1=Faithful, 2=Medium, 3=Creative
    intro_creativity = data.get("intro_creativity", 2)  # 1=Faithful, 2=Medium, 3=Creative
    lyrics_density = data.get("lyrics_density", "full")  # "full", "sparse", "none"
    plan_dj_intros = data.get("dj_intros", True)  # Whether to include DJ intros in plan
    user_name = data.get("name", "").strip()
    try:
        count = max(3, min(int(count), 30))
    except (ValueError, TypeError):
        count = 8
    try:
        variation = max(1, min(int(variation), 3))
    except (ValueError, TypeError):
        variation = 2
    try:
        intro_creativity = max(1, min(int(intro_creativity), 3))
    except (ValueError, TypeError):
        intro_creativity = 2
    if lyrics_density not in ("full", "sparse", "none"):
        lyrics_density = "full"

    if not description:
        return {"error": "A style description is required"}

    # Use user-provided name or generate one via LLM
    if user_name:
        name = user_name
    else:
        name_prompt = [{"role": "system",
                        "content": f"Create a short, creative playlist name (2-4 words) for this music request: '{description}'. Output ONLY the name, nothing else."}]
        try:
            name = (await brain.chat_text(name_prompt)).strip().strip('"\'')
        except Exception:
            name = description[:30].title()

    # Generate artist names
    artist_prompt = [{"role": "system",
                      "content": f"Create 1-3 fictional artist/band names that fit this music style: '{description}'. Output ONLY the names, comma-separated. Nothing else."}]
    try:
        artist_raw = (await brain.chat_text(artist_prompt)).strip().strip('"\'')
        artist_names = [a.strip() for a in artist_raw.split(",") if a.strip()][:3]
    except Exception:
        artist_names = ["Amina"]

    # Generate tracklist plan
    tracks = await playlist_mgr._plan_tracklist(description, count, brain, artist_names, variation=variation, intro_creativity=intro_creativity, lyrics_density=lyrics_density, dj_intros=plan_dj_intros)

    return {
        "name": name,
        "description": description,
        "artist_names": artist_names,
        "tracks": tracks
    }

@router.post("/api/playlist/workshop/replan-track")
async def api_workshop_replan_track(request: Request):
    """Ask Amina to rework a single track's metadata.

    Body: {"track": {title, artist, style_hint, dj_intro}, "feedback": "...", "playlist_context": "..."}
    Returns: {"track": {title, artist, style_hint, dj_intro}}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    track = data.get("track", {})
    feedback = data.get("feedback", "").strip()
    context = data.get("playlist_context", "")

    prompt = [{"role": "system", "content": f"""You are a music producer. Rework this track based on the user's feedback.

Current track:
- Title: {track.get('title', '')}
- Artist: {track.get('artist', '')}
- Style: {track.get('style_hint', '')}
- DJ Intro: {track.get('dj_intro', '')}
- Lyrics Hint: {track.get('lyrics_hint', '')}

Playlist context: {context}
User feedback: {feedback}

Output EXACTLY one line in this format:
ARTIST | TITLE | STYLE_HINT | DJ_INTRO | LYRICS_HINT

Keep the format strict — pipe-separated, one line only."""}]

    try:
        raw = await brain.chat_text(prompt)
        line = raw.strip().splitlines()[0].strip()
        parts = [p.strip() for p in line.split('|')]
        if len(parts) >= 5:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": parts[3], "lyrics_hint": parts[4]}}
        elif len(parts) >= 4:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": parts[3], "lyrics_hint": ""}}
        elif len(parts) >= 3:
            return {"track": {"title": parts[1], "artist": parts[0], "style_hint": parts[2], "dj_intro": "", "lyrics_hint": ""}}
        else:
            return {"error": "Could not parse Amina's response", "raw": raw}
    except Exception as e:
        return {"error": str(e)}

@router.post("/api/playlist/workshop/regenerate-intro")
async def api_workshop_regenerate_intro(request: Request):
    """Regenerate the DJ intro for a single track.

    Body: {"track": {title, artist}, "intro_creativity": 2, "playlist_context": "..."}
    Returns: {"dj_intro": "..."}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    track = data.get("track", {})
    intro_creativity = data.get("intro_creativity", 2)
    playlist_context = data.get("playlist_context", "")
    try:
        intro_creativity = max(1, min(int(intro_creativity), 3))
    except (ValueError, TypeError):
        intro_creativity = 2

    title = track.get("title", "Unknown")
    artist = track.get("artist", "Unknown")

    from src.tools.playlist_manager import generate_intro_for_track
    intro = await generate_intro_for_track(brain, title, artist, intro_creativity, playlist_context)
    return {"dj_intro": intro}

@router.post("/api/playlist/workshop/generate")
async def api_workshop_generate(request: Request):
    """Start playlist generation from a finalized workshop plan.

    Body: {"name": "...", "request": "...", "artist_names": [...], "tracks": [...]}
    Returns: {"status": "generating", "name": "..."}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}

    playlist_mgr = _srv._deps.get('playlist')
    brain = _srv._deps.get('brain')
    router_dep = _srv._deps.get('router')
    if not playlist_mgr or not brain or not router_dep:
        return {"error": "Required services not available"}

    data = await request.json()
    tracks = data.get("tracks", [])
    plan = {
        "name": data.get("name", "Workshop Playlist"),
        "request": data.get("request", ""),
        "artist_names": data.get("artist_names", ["Amina"]),
        "tracks": tracks,
        "dj_intros": data.get("dj_intros", True),
        "lyrics_density": data.get("lyrics_density", "full"),
    }

    if not plan["tracks"]:
        return {"error": "No tracks in plan"}

    # Only require composer if there are tracks to generate (not library-only)
    has_generated = any(t.get("source") != "library" for t in tracks)
    if has_generated and not _srv._deps.get("composer"):
        return {"error": "Composer service is offline. Launch it first."}

    import src.tools.playlist_manager as pm
    task = asyncio.create_task(
        playlist_mgr.generate_playlist_from_plan(plan, brain, router_dep, _srv._deps, "text")
    )
    pm.PlaylistManager._background_tasks.add(task)
    task.add_done_callback(pm.PlaylistManager._background_tasks.discard)

    return {"status": "generating", "name": plan["name"], "track_count": len(plan["tracks"])}
