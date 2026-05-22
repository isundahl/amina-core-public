"""Story Studio API routes — extracted from server.py lines 4247-4414."""

import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/story/plan")
async def api_story_plan(request: Request):
    """Generate a story chapter plan for the workshop UI.

    Body: {"title": "...", "genre": "fantasy", "perspective": "third",
           "chapter_count": 5, "description": "..."}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    title = data.get("title", "").strip()  # optional — empty is OK
    genre = data.get("genre", "fantasy").strip()
    perspective = data.get("perspective", "third")
    chapter_count = max(1, min(int(data.get("chapter_count", 5)), 30))
    description = data.get("description", "").strip()
    nsfw = bool(data.get("nsfw", False))

    # Personality injection (optional)
    personality = ""
    if data.get("use_personality"):
        p_path = _srv._user_path(user, "personality.txt")
        if p_path.exists():
            try:
                personality = p_path.read_text(encoding="utf-8").strip()
            except OSError:
                pass

    from src.tools.story_manager import plan_story
    try:
        plan = await plan_story(brain, title, genre, perspective, chapter_count,
                                description, nsfw=nsfw, personality=personality, user=user)
        return plan
    except Exception as e:
        logger.error("Story plan generation failed: %s", e)
        return {"error": str(e)}

@router.post("/api/story/replan-chapter")
async def api_story_replan_chapter(request: Request):
    """Re-plan a single chapter based on user feedback.

    Body: {"chapter": {...}, "feedback": "...", "story_context": "..."}
    """
    if not _srv._get_request_user(request):
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    chapter = data.get("chapter", {})
    feedback = data.get("feedback", "").strip()
    story_context = data.get("story_context", "")

    if not feedback:
        return {"error": "No feedback provided"}

    from src.tools.story_manager import replan_chapter
    updated = await replan_chapter(brain, chapter, feedback, story_context)
    return {"chapter": updated}

@router.post("/api/story/generate")
async def api_story_generate(request: Request):
    """Start story generation from a finalized plan (fire-and-forget).

    Body: {"title": "...", "genre": "...", "perspective": "...", "chapters": [...]}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    chapters = data.get("chapters", [])
    if not chapters:
        return {"error": "No chapters in plan"}

    # Personality injection if requested
    personality = ""
    if data.get("use_personality"):
        p_path = _srv._user_path(user, "personality.txt")
        if p_path.exists():
            try:
                personality = p_path.read_text(encoding="utf-8").strip()
            except OSError:
                pass

    plan = {
        "title": data.get("title", "") or "Untitled Story",
        "genre": data.get("genre", "fiction"),
        "perspective": data.get("perspective", "third"),
        "description": data.get("description", ""),
        "nsfw": bool(data.get("nsfw", False)),
        "personality": personality,
        "chapters": chapters,
        "character_visuals": data.get("character_visuals") or {},
        "use_ipadapter": bool(data.get("use_ipadapter", False)),
        "use_img2img": bool(data.get("use_img2img", False)),
    }

    from src.tools import story_manager as sm
    task = asyncio.create_task(
        sm.generate_story(plan, _srv._deps, user, broadcast_fn=_srv.broadcast_event)
    )
    sm._background_tasks.add(task)
    task.add_done_callback(sm._background_tasks.discard)

    return {"status": "generating", "title": plan["title"], "chapter_count": len(chapters)}

@router.post("/api/story/cancel")
def api_story_cancel(request: Request):
    """Cancel the active story generation for the current user."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    from src.tools.story_manager import request_cancel
    cancelled = request_cancel(user)
    return {"cancelled": cancelled}

@router.get("/api/story/list")
def api_story_list(request: Request):
    """List all generated stories for the current user."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    from src.tools.story_manager import list_stories
    return {"stories": list_stories(user)}

@router.delete("/api/story/{story_folder}")
def api_story_delete(story_folder: str, request: Request):
    """Delete a past story and all its files."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.story_manager import delete_story
    ok = delete_story(user, story_folder)
    if not ok:
        return {"error": "Story not found"}
    return {"status": "deleted"}

@router.get("/api/story/{story_folder}/export")
def api_story_export(story_folder: str, request: Request):
    """Download a story as a zip archive (chapter text + images + metadata)."""
    import io
    from fastapi.responses import StreamingResponse

    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.story_manager import export_story_zip
    zip_bytes = export_story_zip(user, story_folder)
    if zip_bytes is None:
        return {"error": "Story not found"}
    safe_name = story_folder.replace("/", "_").replace("\\", "_")
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.zip"'},
    )


@router.get("/api/story/{story_folder}/export-epub")
def api_story_export_epub(story_folder: str, request: Request):
    """Download a story as an EPUB 3 e-book (chapter text + images)."""
    import io
    from fastapi.responses import StreamingResponse

    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.story_manager import export_story_epub
    epub_bytes = export_story_epub(user, story_folder)
    if epub_bytes is None:
        return {"error": "Story not found"}
    safe_name = story_folder.replace("/", "_").replace("\\", "_")
    return StreamingResponse(
        io.BytesIO(epub_bytes),
        media_type="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.epub"'},
    )


@router.post("/api/story/{story_folder}/plan-extension")
async def api_story_plan_extension(story_folder: str, request: Request):
    """Plan additional chapters that continue an existing story.

    Body: {"new_count": 3, "direction": "optional guidance for where to take the story"}
    Returns the same plan shape as /api/story/plan, with extend_folder set.
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    new_count = max(1, min(int(data.get("new_count", 3)), 20))
    direction = data.get("direction", "").strip()

    from src.tools.story_manager import plan_story_extension
    try:
        plan = await plan_story_extension(brain, story_folder, user, new_count, direction)
        if plan is None:
            return {"error": "Story not found or has no completed chapters"}
        return plan
    except Exception as e:
        logger.error("Story extension planning failed: %s", e)
        return {"error": str(e)}


@router.get("/api/story/chapter-text/{story_folder}/{chapter_num}")
def api_story_chapter_text(story_folder: str, chapter_num: int, request: Request):
    """Retrieve the text content of a specific chapter from a past story."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.story_manager import get_story_chapter_text
    text = get_story_chapter_text(user, story_folder, chapter_num)
    if text is None:
        return {"error": "Chapter text not found"}
    return {"text": text}

@router.get("/api/story/audio/{user}/{story_folder}/{filename}")
def api_story_audio(user: str, story_folder: str, filename: str, request: Request):
    """Serve a chapter audio file."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}
    # Users can only access their own story audio
    if caller != user:
        return {"error": "Access denied"}
    from src.tools.story_manager import get_story_chapter_audio
    audio_path = get_story_chapter_audio(user, story_folder, filename)
    if not audio_path:
        return {"error": "Audio file not found"}
    return FileResponse(str(audio_path), media_type="audio/wav", filename=filename)
