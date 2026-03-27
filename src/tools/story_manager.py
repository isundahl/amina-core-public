"""Story Mode — interactive story planning, chapter generation with images + TTS narration.

Architecture mirrors playlist_manager.py:
  1. Workshop phase: LLM plans chapter outlines, user edits
  2. Generation phase: sequential chapter text + image generation with async pipelining
  3. Narration: TTS reads each chapter while next chapter generates in background
"""
import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

log = logging.getLogger("Amina.StoryManager")

_background_tasks = set()

STORIES_DIR = Path("data/generated_stories")


def get_story_chapter_text(user: str, story_folder: str, chapter_num: int) -> str | None:
    """Get the text content of a specific chapter, with path traversal protection."""
    safe_folder = Path(story_folder).name
    text_path = (STORIES_DIR / user / safe_folder / f"chapter_{chapter_num:02d}.txt").resolve()
    if not str(text_path).startswith(str(STORIES_DIR.resolve())):
        return None
    if not text_path.exists():
        return None
    try:
        return text_path.read_text(encoding="utf-8")
    except OSError:
        return None

# ---------------------------------------------------------------------------
# Chapter planning
# ---------------------------------------------------------------------------

async def plan_story(brain, title: str, genre: str, perspective: str,
                     chapter_count: int, description: str = "",
                     nsfw: bool = False, personality: str = "") -> dict:
    """Generate a structured story outline via LLM.

    Returns dict with keys: title, genre, perspective, chapters.
    Each chapter: {chapter_number, title, summary, visual_description, characters}.
    genre can be a comma-separated string of multiple genres.
    """
    chapter_count = max(1, min(chapter_count, 30))

    if chapter_count <= 10:
        chapters = await _plan_chapters_single(brain, title, genre, perspective,
                                               chapter_count, description,
                                               nsfw=nsfw, personality=personality)
    else:
        chapters = await _plan_chapters_batched(brain, title, genre, perspective,
                                                chapter_count, description,
                                                nsfw=nsfw, personality=personality)

    return {
        "title": title,
        "genre": genre,
        "perspective": perspective,
        "description": description,
        "nsfw": nsfw,
        "chapters": chapters,
    }


async def _plan_chapters_single(brain, title, genre, perspective, count, description,
                                nsfw=False, personality=""):
    perspective_label = "first person" if perspective == "first" else "third person"
    title_line = f' titled "{title}"' if title else ''
    nsfw_rule = "\n- Content may be explicit, mature, and uncensored" if nsfw else ""
    persona_block = f"\nNarrator personality:\n{personality}\n" if personality else ""
    prompt = [{
        "role": "system",
        "content": (
            f"You are a creative story planner. Generate exactly {count} chapter outlines "
            f"for a {genre} story{title_line} written in {perspective_label}.\n"
            f"{'Story premise: ' + description if description else ''}\n"
            f"{persona_block}\n"
            "Output ONLY a JSON array. Each element:\n"
            "{\n"
            '  "chapter_number": <int>,\n'
            '  "title": "<chapter title>",\n'
            '  "summary": "<2-3 sentence plot summary>",\n'
            '  "visual_description": "<1 sentence scene description for image generation>",\n'
            '  "characters": "<comma-separated character names appearing>"\n'
            "}\n\n"
            "Rules:\n"
            "- Each chapter should advance the plot naturally\n"
            "- Visual descriptions should be vivid and concrete (setting, lighting, mood)\n"
            "- Include a satisfying story arc: setup, rising action, climax, resolution\n"
            f"{nsfw_rule}\n"
            "- Output valid JSON only, no commentary"
        ),
    }]
    raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
    return _parse_chapter_plan(raw, count)


async def _plan_chapters_batched(brain, title, genre, perspective, count, description,
                                 nsfw=False, personality=""):
    """Plan chapters in batches of 10 (same pattern as playlist batched planner)."""
    all_chapters = []
    remaining = count
    batch_num = 0

    while remaining > 0:
        batch_size = min(10, remaining)
        start_num = batch_num * 10 + 1
        already_planned = ""
        if all_chapters:
            summaries = "\n".join(
                f"  Ch{c['chapter_number']}: {c['title']} - {c['summary']}"
                for c in all_chapters
            )
            already_planned = f"\nALREADY PLANNED chapters:\n{summaries}\n\nContinue from chapter {start_num}. Do NOT repeat earlier chapters.\n"

        perspective_label = "first person" if perspective == "first" else "third person"
        title_line = f' titled "{title}"' if title else ''
        nsfw_rule = "\n- Content may be explicit, mature, and uncensored" if nsfw else ""
        persona_block = f"\nNarrator personality:\n{personality}\n" if personality else ""
        prompt = [{
            "role": "system",
            "content": (
                f"You are a creative story planner. Generate exactly {batch_size} chapter outlines "
                f"(chapters {start_num}-{start_num + batch_size - 1}) "
                f"for a {genre} story{title_line} written in {perspective_label}.\n"
                f"{'Story premise: ' + description if description else ''}\n"
                f"{persona_block}"
                f"{already_planned}\n"
                "Output ONLY a JSON array. Each element:\n"
                "{\n"
                f'  "chapter_number": <int starting at {start_num}>,\n'
                '  "title": "<chapter title>",\n'
                '  "summary": "<2-3 sentence plot summary>",\n'
                '  "visual_description": "<1 sentence scene description for image generation>",\n'
                '  "characters": "<comma-separated character names appearing>"\n'
                "}\n"
                f"{nsfw_rule}\n"
                "Output valid JSON only, no commentary."
            ),
        }]
        raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
        batch = _parse_chapter_plan(raw, batch_size, start_number=start_num)
        all_chapters.extend(batch)
        remaining -= batch_size
        batch_num += 1

    return all_chapters


def _parse_chapter_plan(raw: str, expected_count: int, start_number: int = 1) -> list:
    """Extract JSON array of chapter dicts from LLM output."""
    # Strip think blocks
    raw = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', raw, flags=re.DOTALL)
    # Find JSON array
    match = re.search(r'\[.*\]', raw, re.DOTALL)
    if not match:
        log.warning("Could not find JSON array in chapter plan output")
        return _fallback_chapters(expected_count, start_number)
    try:
        chapters = json.loads(match.group(0))
        if not isinstance(chapters, list):
            return _fallback_chapters(expected_count, start_number)
        # Validate and normalize
        result = []
        for i, ch in enumerate(chapters[:expected_count]):
            result.append({
                "chapter_number": ch.get("chapter_number", start_number + i),
                "title": ch.get("title", f"Chapter {start_number + i}"),
                "summary": ch.get("summary", ""),
                "visual_description": ch.get("visual_description", ""),
                "characters": ch.get("characters", ""),
            })
        return result
    except (json.JSONDecodeError, TypeError) as e:
        log.warning("Failed to parse chapter plan JSON: %s", e)
        return _fallback_chapters(expected_count, start_number)


def _fallback_chapters(count: int, start: int = 1) -> list:
    """Generate placeholder chapters when LLM output parsing fails."""
    return [
        {
            "chapter_number": start + i,
            "title": f"Chapter {start + i}",
            "summary": "A new chapter unfolds...",
            "visual_description": "A dramatic scene",
            "characters": "",
        }
        for i in range(count)
    ]


# ---------------------------------------------------------------------------
# Chapter replanning (edit single chapter via LLM)
# ---------------------------------------------------------------------------

async def replan_chapter(brain, chapter: dict, feedback: str,
                         story_context: str = "") -> dict:
    """Re-plan a single chapter based on user feedback."""
    prompt = [{
        "role": "system",
        "content": (
            "You are a story planner. Revise this chapter outline based on the user's feedback.\n\n"
            f"Story context: {story_context}\n\n"
            f"Current chapter:\n"
            f"  Title: {chapter.get('title', '')}\n"
            f"  Summary: {chapter.get('summary', '')}\n"
            f"  Visual: {chapter.get('visual_description', '')}\n"
            f"  Characters: {chapter.get('characters', '')}\n\n"
            f"User feedback: {feedback}\n\n"
            "Output ONLY a JSON object with keys: title, summary, visual_description, characters.\n"
            "Keep chapter_number unchanged. Output valid JSON only."
        ),
    }]
    raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=512)
    raw = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', raw, flags=re.DOTALL)
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        try:
            updated = json.loads(match.group(0))
            return {
                "chapter_number": chapter.get("chapter_number", 1),
                "title": updated.get("title", chapter.get("title", "")),
                "summary": updated.get("summary", chapter.get("summary", "")),
                "visual_description": updated.get("visual_description", chapter.get("visual_description", "")),
                "characters": updated.get("characters", chapter.get("characters", "")),
            }
        except (json.JSONDecodeError, TypeError):
            pass
    return chapter  # Return unchanged on failure


# ---------------------------------------------------------------------------
# Story generation (the main execution loop)
# ---------------------------------------------------------------------------

async def generate_story(plan: dict, deps: dict, user: str,
                         broadcast_fn=None):
    """Generate a full story from a finalized plan.

    Each chapter is generated, broadcast to the UI immediately, and then
    the next chapter begins.  Image and TTS are optional — if the services
    are not running they are silently skipped (no blocking).
    """
    brain = deps.get('brain')
    if not brain:
        log.error("Cannot generate story: brain not available")
        return

    chapters = plan.get("chapters", [])
    if not chapters:
        log.error("Cannot generate story: no chapters in plan")
        return

    title = plan.get("title", "") or "Untitled Story"
    genre = plan.get("genre", "fiction")
    perspective = plan.get("perspective", "third")
    nsfw = plan.get("nsfw", False)
    personality = plan.get("personality", "")
    safe_name = _sanitize_name(title)

    # Create story directory
    story_dir = STORIES_DIR / user / safe_name
    story_dir.mkdir(parents=True, exist_ok=True)

    # Save the plan
    plan_path = story_dir / "story_plan.json"
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    total = len(chapters)
    generated_chapters = []  # accumulate for context
    previous_text = ""  # full previous chapter text for continuity

    async def _broadcast(payload):
        if broadcast_fn:
            try:
                await broadcast_fn(payload, user)
            except Exception:
                pass

    await _broadcast({
        "type": "story_progress",
        "story": title,
        "status": "starting",
        "current": 0,
        "total": total,
    })

    for i, chapter in enumerate(chapters):
        chapter_num = i + 1

        await _broadcast({
            "type": "story_progress",
            "story": title,
            "status": "generating",
            "current": chapter_num,
            "total": total,
            "chapter_title": chapter.get("title", f"Chapter {chapter_num}"),
        })

        # Generate chapter text
        chapter_text = await _generate_chapter_text(
            brain, plan, chapter, chapter_num, total,
            previous_text, perspective, nsfw=nsfw, personality=personality
        )

        # Save chapter text
        text_path = story_dir / f"chapter_{chapter_num:02d}.txt"
        text_path.write_text(chapter_text, encoding="utf-8")

        # Generate chapter image — skip gracefully if service unavailable
        image_url = None
        if deps.get('image_gen') is not None:
            try:
                from src.tools.comfyui.comfy_image import generate_image_studio
                visual = chapter.get("visual_description", chapter.get("title", ""))
                image_prompt = f"{visual}, {genre} style, cinematic lighting, detailed illustration"
                result = await generate_image_studio(
                    image_prompt,
                    workflow_name="normal",
                    user=user,
                )
                if result and not result.get("error"):
                    image_url = result.get("url")
            except Exception as e:
                log.warning("Chapter %d image generation failed: %s", chapter_num, e)

        # Generate narration audio — skip gracefully if TTS unavailable
        narration_url = None
        tts = deps.get('tts')
        if tts:
            try:
                wav_data = await asyncio.to_thread(tts.generate_audio_bytes, chapter_text)
                if wav_data and len(wav_data) > 44:  # WAV header is 44 bytes
                    audio_filename = f"chapter_{chapter_num:02d}.wav"
                    audio_path = story_dir / audio_filename
                    audio_path.write_bytes(wav_data)
                    narration_url = f"/api/story/audio/{user}/{safe_name}/{audio_filename}"
            except Exception as e:
                log.warning("Chapter %d narration failed: %s", chapter_num, e)

        # Build context for next chapter — full text for better continuity
        previous_text = chapter_text
        generated_chapters.append({
            "chapter_number": chapter_num,
            "title": chapter.get("title", ""),
            "text": chapter_text,
            "image_url": image_url,
            "narration_url": narration_url,
        })

        # Broadcast chapter ready — UI receives it in real time
        await _broadcast({
            "type": "chapter_ready",
            "story": title,
            "chapter": chapter_num,
            "total": total,
            "chapter_title": chapter.get("title", f"Chapter {chapter_num}"),
            "text": chapter_text,
            "image_url": image_url,
            "narration_url": narration_url,
        })

    # Save full story metadata
    meta = {
        "title": title,
        "genre": genre,
        "perspective": perspective,
        "total_chapters": total,
        "chapters": [
            {
                "chapter_number": c["chapter_number"],
                "title": c["title"],
                "image_url": c.get("image_url"),
                "narration_url": c.get("narration_url"),
            }
            for c in generated_chapters
        ],
        "created": time.time(),
    }
    meta_path = story_dir / "story_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    await _broadcast({
        "type": "story_progress",
        "story": title,
        "status": "complete",
        "current": total,
        "total": total,
    })

    log.warning("Story '%s' complete: %d chapters generated for user %s", title, total, user)


async def _generate_chapter_text(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective,
                                 nsfw=False, personality=""):
    """Generate the narrative text for a single chapter.

    previous_text is the FULL text of the preceding chapter so the narrator
    can continue seamlessly from where it left off.
    """
    perspective_label = "first person" if perspective == "first" else "third person"
    title = plan.get("title", "Untitled")
    genre = plan.get("genre", "fiction")

    context_block = ""
    if previous_text:
        # Include up to ~2000 chars of the previous chapter ending for continuity
        tail = previous_text[-2000:] if len(previous_text) > 2000 else previous_text
        context_block = (
            "\n--- PREVIOUS CHAPTER TEXT (continue directly from where this left off) ---\n"
            f"{tail}\n"
            "--- END OF PREVIOUS CHAPTER ---\n"
        )

    nsfw_rule = (
        "This story is NSFW and uncensored. Write mature, explicit content as the story requires. "
        "Do not censor or fade to black.\n"
    ) if nsfw else ""

    persona_block = f"\nYour narrator personality:\n{personality}\n" if personality else ""

    prompt = [{
        "role": "system",
        "content": (
            f"You are a skilled narrator writing chapter {chapter_num} of {total} "
            f"of a {genre} story titled \"{title}\" in {perspective_label}.\n\n"
            f"{nsfw_rule}"
            f"{persona_block}"
            f"Chapter title: {chapter.get('title', '')}\n"
            f"Chapter objective: {chapter.get('summary', '')}\n"
            f"Characters: {chapter.get('characters', '')}\n"
            f"{context_block}\n"
            "IMPORTANT: Write a LONG, detailed chapter — at least 800 words, ideally 1200-1500 words.\n"
            "Continue EXACTLY from where the previous chapter left off. Do not recap or repeat.\n"
            "Include vivid descriptions, dialogue, and emotional depth.\n"
            "End with a natural transition or hook for the next chapter.\n"
            "Output the story text only — no metadata, no chapter headers, no commentary."
        ),
    }]
    text = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
    # Strip think blocks
    text = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', text, flags=re.DOTALL).strip()
    return text


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _sanitize_name(name: str) -> str:
    """Sanitize a story name for use as a directory name."""
    safe = re.sub(r'[<>:"/\\|?*]', '', name).strip()
    safe = safe[:80] if safe else f"story_{int(time.time())}"
    return safe


def list_stories(user: str) -> list:
    """List all generated stories for a user."""
    user_dir = STORIES_DIR / user
    if not user_dir.is_dir():
        return []
    stories = []
    for entry in sorted(user_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_dir():
            continue
        meta_path = entry / "story_meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                meta["folder"] = entry.name
                stories.append(meta)
            except (json.JSONDecodeError, OSError):
                pass
        else:
            # Story in progress (has plan but no meta yet)
            plan_path = entry / "story_plan.json"
            if plan_path.exists():
                try:
                    plan = json.loads(plan_path.read_text(encoding="utf-8"))
                    stories.append({
                        "title": plan.get("title", entry.name),
                        "genre": plan.get("genre", ""),
                        "total_chapters": len(plan.get("chapters", [])),
                        "chapters": [],
                        "folder": entry.name,
                        "in_progress": True,
                    })
                except (json.JSONDecodeError, OSError):
                    pass
    return stories


def get_story_chapter_audio(user: str, story_folder: str, filename: str) -> Path | None:
    """Get the path to a chapter audio file, with path traversal protection."""
    safe_folder = Path(story_folder).name
    safe_file = Path(filename).name
    audio_path = (STORIES_DIR / user / safe_folder / safe_file).resolve()
    if not str(audio_path).startswith(str(STORIES_DIR.resolve())):
        return None
    if not audio_path.exists():
        return None
    return audio_path
