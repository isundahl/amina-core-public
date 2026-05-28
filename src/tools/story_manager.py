"""Story Mode — interactive story planning, chapter generation with images + TTS narration.

Architecture mirrors playlist_manager.py:
  1. Workshop phase: LLM plans chapter outlines, user edits
  2. Generation phase: sequential chapter text + image generation with async pipelining
  3. Narration: TTS reads each chapter while next chapter generates in background
"""
import asyncio
import json
import logging
import random
import re
import time
import wave
from pathlib import Path

from src.brain.llm_client import strip_llm_thinking

log = logging.getLogger("Amina.StoryManager")

_background_tasks = set()
_cancel_events: dict[str, asyncio.Event] = {}  # per-user cancel signals

from src.utils.user_paths import get_data_dir, _is_user_encrypted

# Base data directory (project_root/data) — tests override this via sm._DATA_DIR = tmp_path
_DATA_DIR = get_data_dir()

# Legacy path (kept for backward-compat migration check)
STORIES_DIR = _DATA_DIR / "generated_stories"


def _get_user_stories_dir(user: str) -> Path:
    """Return the stories directory for a user. Creates it if needed."""
    d = _DATA_DIR / "users" / user / "generated_stories"
    if _is_user_encrypted(user):
        return d
    d.mkdir(parents=True, exist_ok=True)
    return d


def request_cancel(user: str):
    """Signal cancellation for the active story generation for a user."""
    ev = _cancel_events.get(user)
    if ev:
        ev.set()
        log.warning("Story cancellation requested for user %s", user)
        return True
    return False


def get_story_chapter_text(user: str, story_folder: str, chapter_num: int) -> str | None:
    """Get the text content of a specific chapter, with path traversal protection."""
    safe_folder = Path(story_folder).name
    user_dir = _get_user_stories_dir(user)
    text_path = (user_dir / safe_folder / f"chapter_{chapter_num:02d}.txt").resolve()
    if not str(text_path).startswith(str(user_dir.resolve())):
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
                     nsfw: bool = False, personality: str = "",
                     user: str = "User") -> dict:
    """Generate a structured story outline via LLM.

    Returns dict with keys: title, genre, perspective, chapters.
    Each chapter: {chapter_number, title, summary, visual_description, characters}.
    genre can be a comma-separated string of multiple genres.
    """
    chapter_count = max(1, min(chapter_count, 30))

    # Auto-generate title if blank
    if not title:
        title = await _generate_title(brain, genre, description, personality)

    if chapter_count <= 10:
        chapters = await _plan_chapters_single(brain, title, genre, perspective,
                                               chapter_count, description,
                                               nsfw=nsfw, personality=personality,
                                               user=user)
    else:
        chapters = await _plan_chapters_batched(brain, title, genre, perspective,
                                                chapter_count, description,
                                                nsfw=nsfw, personality=personality,
                                                user=user)

    # Extract per-character visual descriptions (skip for direct/conversational mode)
    character_visuals = {}
    if perspective != "direct" and chapters:
        character_visuals = await _plan_character_visuals(
            brain, title, genre, chapters, description, personality)

    return {
        "title": title,
        "genre": genre,
        "perspective": perspective,
        "description": description,
        "nsfw": nsfw,
        "chapters": chapters,
        "character_visuals": character_visuals,
    }


async def plan_story_extension(brain, story_folder: str, user: str,
                               new_count: int, direction: str = "") -> "dict | None":
    """Plan additional chapters that continue an existing story.

    Loads existing metadata to understand the story so far, then asks the LLM
    to plan new continuation chapters starting from chapter N+1.

    Returns a plan dict (same shape as plan_story()) with extend_folder set,
    or None if the story cannot be found / has no chapters.
    """
    safe_folder = Path(story_folder).name
    story_dir = _get_user_stories_dir(user) / safe_folder
    if not story_dir.is_dir():
        return None

    meta_path = story_dir / "story_meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    title = meta.get("title", safe_folder)
    genre = meta.get("genre", "fiction")
    perspective = meta.get("perspective", "third")
    existing_chapters = meta.get("chapters", [])
    last_chapter_num = len(existing_chapters)
    if last_chapter_num == 0:
        return None

    new_count = max(1, min(new_count, 20))
    start_num = last_chapter_num + 1
    is_dir = _is_direct(perspective)
    perspective_label = _perspective_label(perspective)

    # Build context summary from existing chapters (text[:200] as a stand-in for summary)
    summary_lines = []
    for ch in existing_chapters:
        ch_num = ch.get("chapter_number", "?")
        ch_title = ch.get("title", f"Chapter {ch_num}")
        snippet = (ch.get("text") or "")[:200].replace("\n", " ")
        summary_lines.append(f"  Ch{ch_num}: {ch_title} — {snippet}")

    already_planned = (
        f"STORY SO FAR ({last_chapter_num} chapters completed):\n"
        + "\n".join(summary_lines)
        + f"\n\nContinue from chapter {start_num}."
    )
    if direction:
        already_planned += f"\nDirection for continuation: {direction}"

    if is_dir:
        json_example = (
            f'[{{"chapter_number": {start_num}, "summary": "Detailed outline of the turn.", '
            f'"visual_description": "A vivid scene description."}}]'
        )
        prompt = [{
            "role": "system",
            "content": (
                f"You are continuing a {genre} conversation for the story '{title}'. "
                f"Plan exactly {new_count} more turns (turns {start_num}–{start_num + new_count - 1}).\n"
                f"{already_planned}\n\n"
                f"Output ONLY a valid JSON array of exactly {new_count} objects:\n{json_example}\n"
                "Output valid JSON only, no markdown, no commentary."
            ),
        }]
    else:
        json_example = (
            f'[{{"chapter_number": {start_num}, "title": "Example Title", '
            f'"summary": "Detailed outline of the events.", '
            f'"visual_description": "A vivid scene description.", "characters": "Amina, User"}}]'
        )
        prompt = [{
            "role": "system",
            "content": (
                f"You are a creative story planner continuing the existing {genre} story "
                f"'{title}' written in {perspective_label}.\n"
                f"{already_planned}\n\n"
                f"Plan exactly {new_count} continuation chapters "
                f"(chapters {start_num}–{start_num + new_count - 1}).\n"
                f"Output ONLY a valid JSON array of exactly {new_count} objects:\n{json_example}\n"
                "Output valid JSON only, no markdown, no commentary."
            ),
        }]

    raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
    new_chapters = _parse_chapter_plan(raw, new_count, start_number=start_num, is_direct=is_dir)

    return {
        "title": title,
        "genre": genre,
        "perspective": perspective,
        "description": meta.get("description", ""),
        "nsfw": meta.get("nsfw", False),
        "chapters": new_chapters,
        "character_visuals": meta.get("character_visuals") or {},
        "extend_folder": safe_folder,
    }


async def _generate_title(brain, genre: str, description: str, personality: str = "") -> str:
    """Ask the LLM to generate a story title when the user leaves it blank."""
    prompt = [{
        "role": "system",
        "content": (
            f"Generate a single creative title for a {genre} story.\n"
            f"{'Premise: ' + description if description else ''}\n"
            f"{('Narrator: ' + personality[:200]) if personality else ''}\n"
            "Output ONLY the title text — no quotes, no commentary, no punctuation besides the title itself."
        ),
    }]
    try:
        raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=64)
        raw = strip_llm_thinking(raw).strip()
        # Strip surrounding quotes if present
        raw = raw.strip('"\'')
        # Take only the first line
        title = raw.split('\n')[0].strip()
        if title:
            return title
    except Exception as e:
        log.warning("Auto-title generation failed: %s", e)
    return f"Story {int(time.time()) % 100000}"


def _perspective_label(perspective: str) -> str:
    """Convert perspective key to a descriptive label for prompts."""
    if perspective == "first":
        return "first person (CRITICAL: Write from YOUR own perspective. YOU are Amina, the 'I' in the story)"
    elif perspective == "direct":
        return "direct conversational speech"
    return "third person"


def _is_direct(perspective: str) -> bool:
    """Check if this is the direct/conversational perspective."""
    return perspective == "direct"


async def _plan_chapters_single(brain, title, genre, perspective, count, description,
                                nsfw=False, personality="", user="User"):
    perspective_label = _perspective_label(perspective)
    title_line = f' titled "{title}"' if title else ''
    nsfw_rule = "\n- Content should be explicit, mature, and uncensored" if nsfw else ""
    persona_block = f"\nNarrator personality:\n{personality}\n" if personality else ""
    is_dir = _is_direct(perspective)

    if is_dir:
        json_example = """[
  {
    "chapter_number": 1,
    "summary": "Detailed 2-3 sentence sample of your first response to the user.",
    "visual_description": "A vivid 1 sentence scene description for image generation."
  },
  {
    "chapter_number": 2,
    "summary": "Detailed sample of the specific thoughts and topics YOU will express to the user.",
    "visual_description": "A vivid scene description."
  }
]"""
        prompt = [{
            "role": "system",
            "content": (
                f"You are responding to a prompt in multiple turns. Plan exactly {count} turns "
                f"for a {genre} conversation{title_line}. Each turn should be a long, detailed response.\n"
                f"{'Topic: ' + description if description else ''}\n"
                f"{persona_block}\n"
                f"Output ONLY a valid JSON array containing EXACTLY {count} objects matching this structure:\n"
                f"{json_example}\n\n"
                "Rules:\n"
                f"- You MUST generate all {count} turns in the array.\n"
                "- Each turn should build on the last naturally.\n"
                "- Visual descriptions should be vivid and concrete.\n"
                f"{nsfw_rule}\n"
                "- Output valid JSON only, no markdown, no commentary."
            ),
        }]
    else:
        json_example = f"""[
  {{
    "chapter_number": 1,
    "title": "Example Title 1",
    "summary": "Detailed 2-3 sentence outline of the events.",
    "visual_description": "A vivid 1 sentence scene description.",
    "characters": "Amina, {user}"
  }},
  {{
    "chapter_number": 2,
    "title": "Example Title 2",
    "summary": "Outline of the next events.",
    "visual_description": "A vivid scene description.",
    "characters": "Amina, {user}"
  }}
]"""
        prompt = [{
            "role": "system",
            "content": (
                f"You are a creative story planner. Generate exactly {count} chapter outlines "
                f"for a {genre} story{title_line} written in {perspective_label}.\n"
                f"{'Story premise: ' + description if description else ''}\n"
                f"{persona_block}\n"
                f"Output ONLY a valid JSON array containing EXACTLY {count} objects matching this structure:\n"
                f"{json_example}\n\n"
                "Rules:\n"
                f"- You MUST generate all {count} chapters in the array.\n"
                "- Each chapter should advance the plot naturally.\n"
                "- Include a satisfying story arc.\n"
                f"{nsfw_rule}\n"
                "- Output valid JSON only, no markdown, no commentary."
            ),
        }]
        
    raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
    return _parse_chapter_plan(raw, count, is_direct=is_dir)


async def _plan_chapters_batched(brain, title, genre, perspective, count, description,
                                 nsfw=False, personality="", user="User"):
    """Plan chapters in batches of 10."""
    all_chapters = []
    remaining = count
    batch_num = 0

    while remaining > 0:
        batch_size = min(10, remaining)
        start_num = batch_num * 10 + 1
        is_dir = _is_direct(perspective)
        already_planned = ""
        
        if all_chapters:
            summary_lines = []
            for c in all_chapters:
                ch_num = c.get('chapter_number')
                ch_title = c.get('title', f"Turn {ch_num}" if is_dir else f"Chapter {ch_num}")
                summary_lines.append(f"  {ch_num}: {ch_title} - {c.get('summary', '')}")
            
            summaries = "\n".join(summary_lines)
            already_planned = f"\nALREADY PLANNED:\n{summaries}\n\nContinue from step {start_num}. Do NOT repeat earlier steps.\n"

        perspective_label = _perspective_label(perspective)
        title_line = f' titled "{title}"' if title else ''
        nsfw_rule = "\n- Content may be explicit, mature, and uncensored" if nsfw else ""
        persona_block = f"\nNarrator personality:\n{personality}\n" if personality else ""

        if is_dir:
            json_example = f"""[
  {{
    "chapter_number": {start_num},
    "summary": "Detailed outline of what you will talk about.",
    "visual_description": "A vivid scene description for image generation."
  }},
  {{
    "chapter_number": {start_num + 1},
    "summary": "Outline of the next turn in the conversation.",
    "visual_description": "A vivid scene description."
  }}
]"""
            prompt = [{
                "role": "system",
                "content": (
                    f"You are responding to a prompt in multiple turns. Plan exactly {batch_size} turns "
                    f"(turns {start_num}-{start_num + batch_size - 1}) "
                    f"for a {genre} conversation{title_line}.\n"
                    f"{'Topic: ' + description if description else ''}\n"
                    f"{persona_block}"
                    f"{already_planned}\n"
                    f"Output ONLY a valid JSON array containing EXACTLY {batch_size} objects matching this structure:\n"
                    f"{json_example}\n"
                    f"{nsfw_rule}\n"
                    "Output valid JSON only, no markdown, no commentary."
                ),
            }]
        else:
            json_example = f"""[
  {{
    "chapter_number": {start_num},
    "title": "Example Title",
    "summary": "Detailed outline of the events.",
    "visual_description": "A vivid scene description for image generation.",
    "characters": "Amina, {user}"
  }},
  {{
    "chapter_number": {start_num + 1},
    "title": "Example Title 2",
    "summary": "Outline of the next events.",
    "visual_description": "A vivid scene description for image generation.",
    "characters": "Amina, {user}"
  }}
]"""
            prompt = [{
                "role": "system",
                "content": (
                    f"You are a creative story planner. Generate exactly {batch_size} chapter outlines "
                    f"(chapters {start_num}-{start_num + batch_size - 1}) "
                    f"for a {genre} story{title_line} written in {perspective_label}.\n"
                    f"{'Story premise: ' + description if description else ''}\n"
                    f"{persona_block}"
                    f"{already_planned}\n"
                    f"Output ONLY a valid JSON array containing EXACTLY {batch_size} objects matching this structure:\n"
                    f"{json_example}\n"
                    f"{nsfw_rule}\n"
                    "Output valid JSON only, no markdown, no commentary."
                ),
            }]
            
        raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
        batch = _parse_chapter_plan(raw, batch_size, start_number=start_num, is_direct=is_dir)
        all_chapters.extend(batch)
        remaining -= batch_size
        batch_num += 1

    return all_chapters


def _parse_chapter_plan(raw: str, expected_count: int, start_number: int = 1, is_direct: bool = False) -> list:
    """Extract JSON array of chapter dicts, with robust auto-padding if the LLM is lazy."""
    raw = strip_llm_thinking(raw).strip()
    
    chapters = []
    
    # Attempt 1: Try to find a standard JSON array
    match = re.search(r'\[.*\]', raw, re.DOTALL)
    if match:
        try:
            chapters = json.loads(match.group(0))
        except json.JSONDecodeError as e:
            log.warning("Found array brackets but JSON decode failed: %s", e)
            
    # Attempt 2: If array parsing failed, try finding a single JSON object
    if not chapters:
        single_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if single_match:
            try:
                obj = json.loads(single_match.group(0))
                # Handle case where LLM wraps the array in a parent dict: {"chapters": [...]}
                found_list = False
                for key, val in obj.items():
                    if isinstance(val, list):
                        chapters = val
                        found_list = True
                        break
                
                # If it's just a single bare object, wrap it in a list
                if not found_list:
                    chapters = [obj]
            except json.JSONDecodeError:
                pass

    # Attempt 3: If we STILL have no chapters, the LLM probably refused the prompt or hallucinated
    if not chapters or not isinstance(chapters, list):
        log.warning("CRITICAL: Could not parse JSON from LLM. Raw output was:\n%s", raw[:800])
        return _fallback_chapters(expected_count, start_number, is_direct)
        
    # Normalize the extracted chapters
    result = []
    for i, ch in enumerate(chapters[:expected_count]):
        title_default = f"Turn {start_number + i}" if is_direct else f"Chapter {start_number + i}"
        result.append({
            "chapter_number": ch.get("chapter_number", start_number + i),
            "title": ch.get("title", title_default),
            "summary": ch.get("summary", "Continued conversation..."),
            "visual_description": ch.get("visual_description", ""),
            "characters": ch.get("characters", ""),
        })
        
    # If the LLM output 1 turn but we asked for 5, automatically pad the remaining 4!
    if len(result) < expected_count:
        missing = expected_count - len(result)
        log.warning("LLM only generated %d steps. Padding %d missing steps.", len(result), missing)
        result.extend(_fallback_chapters(missing, start_number + len(result), is_direct))
        
    return result


def _fallback_chapters(count: int, start: int = 1, is_direct: bool = False) -> list:
    """Generate placeholder chapters/turns when LLM output parsing fails or stops early."""
    return [
        {
            "chapter_number": start + i,
            "title": f"Turn {start + i}" if is_direct else f"Chapter {start + i}",
            "summary": "Continued conversation..." if is_direct else "A new chapter unfolds...",
            "visual_description": "A focused view of Amina speaking." if is_direct else "A dramatic scene",
            "characters": "Amina, User" if is_direct else "",
        }
        for i in range(count)
    ]
    
# ---------------------------------------------------------------------------
# Voice dynamics for narration
# ---------------------------------------------------------------------------
_DEFAULT_VOICE_STYLE = "A skilled narrator voice with clear diction and emotional depth."

# ---------------------------------------------------------------------------
# Story generation (the main execution loop)
# ---------------------------------------------------------------------------

def _concatenate_wavs(wav_paths: list[Path], output_path: Path):
    """Merges multiple WAV files into a single continuous file."""
    params = None
    data = []
    for w in wav_paths:
        try:
            with wave.open(str(w), 'rb') as wf:
                if params is None:
                    params = wf.getparams()
                data.append(wf.readframes(wf.getnframes()))
        except Exception as e:
            log.error(f"Failed to read {w} for concatenation: {e}")
    
    if data and params:
        try:
            with wave.open(str(output_path), 'wb') as out_wf:
                out_wf.setparams(params)
                for d in data:
                    out_wf.writeframes(d)
            log.warning(f"Successfully appended {len(data)} chapters into full_story.wav")
        except Exception as e:
            log.error(f"Failed to write concatenated wav: {e}")


async def _generate_character_references(plan: dict, user: str,
                                          story_seed: int) -> dict:
    """Pre-generate a portrait reference image for each named character.

    Returns {char_name: absolute_path_str} for characters that got a reference.
    Called before the chapter loop when use_ipadapter=True so every chapter
    illustration can use IPAdapter for visual consistency.
    """
    from src.tools.comfyui.comfy_image import generate_image_studio
    from src.utils.user_paths import get_user_images_dir

    char_visuals: dict = plan.get("character_visuals", {})
    if not char_visuals:
        return {}

    refs: dict = {}
    for char_name, char_desc in char_visuals.items():
        portrait_prompt = (
            f"portrait of {char_desc}, face and upper body, "
            "clean simple background, detailed illustration, character reference"
        )
        try:
            result = await generate_image_studio(
                portrait_prompt, workflow_name="normal", user=user, seed=story_seed
            )
            if result and not result.get("error"):
                url = result.get("url", "")
                filename = url.rsplit("/", 1)[-1]
                if filename:
                    file_path = get_user_images_dir(user) / filename
                    if file_path.exists():
                        refs[char_name] = str(file_path)
                        log.info("Character reference generated: %s → %s", char_name, filename)
        except Exception as e:
            log.warning("Failed to generate reference for '%s': %s", char_name, e)

    return refs


async def _plan_character_visuals(brain, title: str, genre: str, chapters: list,
                                   description: str = "", personality: str = "") -> dict:
    """Ask the LLM for a stable visual description per named character.

    Returns a dict mapping character name → 1-2 sentence visual description,
    which is used by _build_character_context to anchor image prompts across chapters.
    """
    all_names: set[str] = set()
    _generic = {"user", "narrator", "everyone", "all", "people", "crowd"}
    for ch in chapters:
        chars = ch.get("characters", "")
        if chars:
            for c in chars.split(","):
                name = c.strip()
                if name and name.lower() not in _generic:
                    all_names.add(name)

    if not all_names:
        return {}

    names_str = ", ".join(sorted(all_names))
    title_line = f' for "{title}"' if title else ""
    premise_block = f"Story premise: {description}\n" if description else ""

    prompt = [{
        "role": "system",
        "content": (
            f"You are a visual character designer{title_line}.\n"
            f"{premise_block}"
            f"Characters appearing in this {genre} story: {names_str}\n\n"
            "For each named character write a concise visual description (1-2 sentences) "
            "suitable as a stable image-generation prompt across all chapters. "
            "Focus on: apparent gender, hair color and style, clothing style, notable physical traits.\n\n"
            "Output ONLY a valid JSON object mapping character name to visual description:\n"
            '{"Alice": "young woman with auburn hair in a ponytail, green dress, determined expression"}\n\n'
            "Include ONLY the characters listed above. No commentary, no markdown."
        ),
    }]

    try:
        raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=512)
        raw = strip_llm_thinking(raw).strip()
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(raw[start:end])
            if isinstance(data, dict):
                return data
    except Exception as e:
        log.warning("Character visual extraction failed: %s", e)
    return {}


def _build_character_context(plan: dict) -> str:
    """Build a consistent character context string for image generation.

    Collects unique character names from all chapters so the image model
    maintains visual consistency across a story's illustrations.
    Returns an empty string when no characters are found.
    """
    char_names: set[str] = set()
    for ch in plan.get("chapters", []):
        chars = ch.get("characters", "")
        if chars:
            for name in chars.split(","):
                name = name.strip()
                if name and name.lower() not in ("", "user", "narrator"):
                    char_names.add(name)

    # Optional: plan-level explicit visual descriptions per character
    char_visuals: dict = plan.get("character_visuals", {})

    if not char_names and not char_visuals:
        return ""

    parts: list[str] = []
    for name in sorted(char_names):
        if name in char_visuals:
            parts.append(f"{name} ({char_visuals[name]})")
        else:
            parts.append(name)

    return f"featuring {', '.join(parts)}" if parts else ""


async def generate_story(plan: dict, deps: dict, user: str, broadcast_fn=None):
    """Generate a full story from a finalized plan.

    V2 pipeline: text generation is sequential (brain lock), image generation
    and TTS run concurrently in background tasks so the main loop moves to the
    next chapter immediately after text is ready.  The UI receives chapter_ready
    with image_url=None and later receives image_ready / audio_ready as each
    background task completes.
    """
    brain = deps.get('brain')
    if not brain:
        log.error("Cannot generate story: brain not available")
        return

    chapters = plan.get("chapters", [])
    if not chapters:
        log.error("Cannot generate story: no chapters in plan")
        return

    # Set up cancellation event for this user
    cancel = asyncio.Event()
    _cancel_events[user] = cancel

    title = plan.get("title", "") or "Untitled Story"
    genre = plan.get("genre", "fiction")
    perspective = plan.get("perspective", "third")
    nsfw = plan.get("nsfw", False)
    personality = plan.get("personality", "")
    safe_name = _sanitize_name(title)

    # V11: Extension mode — append new chapters to an existing story
    extend_folder = plan.get("extend_folder")
    _original_created = None
    chapter_offset = 0
    _existing_prior_chapters: list[dict] = []

    if extend_folder:
        safe_folder = Path(extend_folder).name
        story_dir = _get_user_stories_dir(user) / safe_folder
        story_dir.mkdir(parents=True, exist_ok=True)
        existing_meta_path = story_dir / "story_meta.json"
        try:
            existing_meta = json.loads(existing_meta_path.read_text(encoding="utf-8"))
            generated_chapters: list[dict] = list(existing_meta.get("chapters", []))
            _original_created = existing_meta.get("created")
            chapter_offset = len(generated_chapters)
            _existing_prior_chapters = [
                {
                    "chapter_number": ch.get("chapter_number", idx + 1),
                    "title": ch.get("title", f"Chapter {idx + 1}"),
                    "summary": (ch.get("text") or "")[:200],
                }
                for idx, ch in enumerate(generated_chapters)
            ]
            previous_text = ""
            if chapter_offset > 0:
                last_txt = story_dir / f"chapter_{chapter_offset:02d}.txt"
                try:
                    previous_text = last_txt.read_text(encoding="utf-8")
                except OSError:
                    pass
        except (json.JSONDecodeError, OSError):
            generated_chapters = []
            previous_text = ""
    else:
        story_dir = _get_user_stories_dir(user) / safe_name
        story_dir.mkdir(parents=True, exist_ok=True)
        generated_chapters = []
        previous_text = ""

    plan_path = story_dir / "story_plan.json"
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    total = chapter_offset + len(chapters)
    audio_tasks: list[asyncio.Task] = []
    image_tasks: list[asyncio.Task] = []
    prev_image_task = None  # V6: chained for img2img — each chapter awaits the previous
    _meta_lock = asyncio.Lock()  # guards concurrent saves from image/audio background tasks
    # V12: accumulate actual generated text snippets so each chapter gets a recap of what
    # was really written (not just the plan outlines, which may diverge from the narrative).
    _actual_summaries: list[dict] = list(_existing_prior_chapters)

    # Pre-build character context once so all image tasks use the same string
    char_ctx = _build_character_context(plan)
    # Fixed seed for the whole story — biases diffusion toward consistent character appearance
    story_seed = random.randint(1, 10_000_000_000)
    char_refs: dict = {}  # populated below after nested functions are defined (V5 IPAdapter)

    async def _broadcast(payload):
        if broadcast_fn:
            try:
                await broadcast_fn(payload, user)
            except Exception as e:
                log.debug("Story broadcast failed: %s", e)

    async def _save_current_meta():
        """Save story metadata incrementally; protected by _meta_lock."""
        async with _meta_lock:
            meta = {
                "title": title, "genre": genre, "perspective": perspective,
                "total_chapters": total, "chapters": generated_chapters,
                "created": _original_created or time.time(),
                "full_story_audio": (
                    f"/api/story/audio/{user}/{safe_name}/full_story.wav"
                    if audio_tasks else None
                ),
            }
            meta_path = story_dir / "story_meta.json"
            meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    async def _do_image(c_num: int, chapter: dict, meta_ref: dict,
                        prev_task=None) -> "Path | None":
        """Generate image for one chapter in background; broadcasts image_ready when done.

        V6: if prev_task is given, awaits it to get the previous chapter's image file path,
        then uses it as an img2img init image for visual continuity (when no IPAdapter refs).
        Returns the generated image file path for chaining to the next chapter.
        """
        if cancel.is_set():
            return None

        # V6: get previous chapter's image path for img2img continuity
        prev_image_path = None
        if prev_task is not None:
            try:
                prev_image_path = await prev_task
            except Exception as e:
                log.debug("Previous chapter image task failed: %s", e)

        try:
            from src.tools.comfyui.comfy_image import generate_image_studio
            from src.utils.user_paths import get_user_images_dir
            visual = chapter.get("visual_description", chapter.get("title", ""))
            prompt_parts = [p for p in [char_ctx, visual,
                                        f"{genre} style, cinematic lighting, detailed illustration"] if p]
            image_prompt = ", ".join(prompt_parts)

            # V5: use IPAdapter (manga workflow) when character references are available
            ref_path = None
            init_path = None
            workflow = "normal"
            if char_refs:
                # Prefer the first character from this chapter that has a reference
                chapter_chars = [c.strip() for c in chapter.get("characters", "").split(",") if c.strip()]
                for char in chapter_chars:
                    if char in char_refs:
                        ref_path = char_refs[char]
                        break
                # Fall back to any available reference
                if ref_path is None:
                    ref_path = next(iter(char_refs.values()))
                workflow = "manga"
            elif prev_image_path and plan.get("use_img2img") and c_num > 1:
                # V6: use previous chapter's image as init for visual continuity
                init_path = str(prev_image_path)
                workflow = "img2img"

            result = await generate_image_studio(
                image_prompt, workflow_name=workflow, user=user,
                input_image_path=ref_path or init_path, seed=story_seed,
            )
            if result and not result.get("error"):
                image_url = result.get("url")
                if image_url:
                    meta_ref["image_url"] = image_url
                    await _save_current_meta()
                    await _broadcast({"type": "image_ready", "chapter": c_num, "image_url": image_url})
                    # Return file path so the next chapter can use it for img2img
                    filename = image_url.rsplit("/", 1)[-1]
                    file_path = get_user_images_dir(user) / filename
                    if file_path.exists():
                        return file_path
        except Exception as e:
            log.warning("Chapter %d image generation failed: %s", c_num, e)
        return None

    async def _do_audio(c_num: int, c_text: str, meta_ref: dict):
        """Synthesize TTS for one chapter in background; broadcasts audio_ready when done."""
        tts_mgr = deps.get('omnivoice_manager')
        if not (tts_mgr and tts_mgr.running):
            return None
        try:
            import requests
            url = tts_mgr.get_url()

            def fetch_bytes():
                resp = requests.post(f"{url}/generate", json={"text": c_text}, timeout=1200)
                resp.raise_for_status()
                return resp.content

            wav_data = await asyncio.to_thread(fetch_bytes)

            if wav_data and len(wav_data) > 44 and wav_data[:4] == b'RIFF':
                audio_filename = f"chapter_{c_num:02d}.wav"
                audio_path = story_dir / audio_filename
                audio_path.write_bytes(wav_data)
                n_url = f"/api/story/audio/{user}/{safe_name}/{audio_filename}"
                meta_ref["narration_url"] = n_url
                await _save_current_meta()
                await _broadcast({"type": "audio_ready", "chapter": c_num, "narration_url": n_url})
                return audio_path
            elif wav_data:
                log.warning(
                    "Chapter %d TTS returned invalid data (%d bytes, header=%r) — skipping narration",
                    c_num, len(wav_data), wav_data[:4] if wav_data else b'',
                )
        except Exception as e:
            log.error("Chapter %d narration failed: %s", c_num, e, exc_info=True)
        return None

    # V5: Pre-generate character portrait reference images for IPAdapter consistency.
    # Placed here (after nested function defs) so _broadcast is available.
    if plan.get("use_ipadapter") and deps.get('image_gen') is not None:
        await _broadcast({"type": "story_progress", "story": title,
                          "status": "generating_refs", "current": 0, "total": total})
        char_refs = await _generate_character_references(plan, user, story_seed)
        if char_refs:
            log.info("IPAdapter character references ready: %s", list(char_refs.keys()))
        else:
            log.info("No character references generated — falling back to text-only prompts")

    await _broadcast({"type": "story_progress", "story": title, "status": "starting", "current": 0, "total": total})

    for i, chapter in enumerate(chapters):
        chapter_num = chapter_offset + i + 1

        # Check for cancellation between chapters
        if cancel.is_set():
            log.warning("Story '%s' cancelled at chapter %d/%d", title, chapter_num, total)
            await _broadcast({"type": "story_progress", "story": title, "status": "cancelled",
                               "current": chapter_num - 1, "total": total})
            break

        # Re-check brain health each chapter (may have been corrupted by CUDA error)
        brain = deps.get('brain')
        if not brain:
            log.error("Story '%s' aborted at chapter %d/%d: brain no longer available",
                      title, chapter_num, total)
            await _broadcast({"type": "story_progress", "story": title, "status": "error",
                               "current": chapter_num, "total": total, "error": "Brain unavailable"})
            break

        await _broadcast({
            "type": "story_progress", "story": title, "status": "generating",
            "current": chapter_num, "total": total, "phase": "text",
            "chapter_title": chapter.get("title", f"Chapter {chapter_num}"),
            "percent": max(3, round((chapter_num - 1) / total * 100)),
        })

        # 1. Text Generation (sequential — brain holds GPU lock)
        # V12: pass actual generated text snippets so recap reflects what was truly written
        try:
            chapter_text = await _generate_chapter_text(
                brain, plan, chapter, chapter_num, total, previous_text, perspective,
                nsfw=nsfw, personality=personality, user=user,
                prior_chapters=_actual_summaries,
            )
        except RuntimeError as e:
            log.error("Story '%s' aborted at chapter %d/%d: %s", title, chapter_num, total, e)
            await _broadcast({"type": "story_progress", "story": title, "status": "error",
                               "current": chapter_num, "total": total, "error": str(e)})
            break

        text_path = story_dir / f"chapter_{chapter_num:02d}.txt"
        text_path.write_text(chapter_text, encoding="utf-8")

        # 2. Register chapter metadata (image_url filled in asynchronously)
        ch_meta: dict = {
            "chapter_number": chapter_num,
            "title": chapter.get("title", ""),
            "text": chapter_text,
            "image_url": None,
            "narration_url": None,
        }
        generated_chapters.append(ch_meta)
        await _save_current_meta()

        # 3. Broadcast chapter_ready immediately — UI starts reading while image/audio generate
        await _broadcast({
            "type": "chapter_ready", "story": title, "chapter": chapter_num, "total": total,
            "chapter_title": chapter.get("title", f"Chapter {chapter_num}"),
            "text": chapter_text, "image_url": None, "narration_url": None,
        })

        # 4. Fire image generation in background (overlaps with next chapter's text gen)
        if deps.get('image_gen') is not None:
            img_task = asyncio.create_task(
                _do_image(chapter_num, chapter, ch_meta, prev_image_task)
            )
            image_tasks.append(img_task)
            prev_image_task = img_task  # V6: chain so next chapter waits for this one

        # 5. Fire TTS in background
        if deps.get('omnivoice_manager'):
            aud_task = asyncio.create_task(_do_audio(chapter_num, chapter_text, ch_meta))
            audio_tasks.append(aud_task)

        previous_text = chapter_text
        # V13: LLM-generated chapter summary for the 'story so far' recap block.
        # Skip the last chapter (its summary is never used in any recap) and
        # direct-mode stories (which have no recap block).
        ch_summary = chapter_text[:300]
        if not _is_direct(perspective) and i < len(chapters) - 1:
            ch_summary = await _summarize_chapter(
                brain, chapter.get("title", f"Chapter {chapter_num}"), chapter_text
            )
        _actual_summaries.append({
            "chapter_number": chapter_num,
            "title": chapter.get("title", f"Chapter {chapter_num}"),
            "summary": ch_summary,
        })

    # Wait for all background image + audio tasks to finish
    all_bg_tasks = image_tasks + audio_tasks
    if all_bg_tasks:
        await _broadcast({"type": "story_progress", "status": "finalizing_audio",
                           "current": total, "total": total})
        completed = await asyncio.gather(*all_bg_tasks, return_exceptions=True)

        # Merge chapter WAV files into full_story.wav
        completed_wavs = [r for r in completed if isinstance(r, Path)]
        if completed_wavs:
            completed_wavs.sort(key=lambda x: str(x))
            _concatenate_wavs(completed_wavs, story_dir / "full_story.wav")

        await _save_current_meta()

    if not cancel.is_set():
        await _broadcast({"type": "story_progress", "story": title, "status": "complete",
                           "current": total, "total": total})

    # Clean up cancel event
    _cancel_events.pop(user, None)


async def _summarize_chapter(brain, title: str, text: str) -> str:
    """Generate a 1-2 sentence LLM summary of a chapter for the 'story so far' recap.

    Falls back to first 300 chars of text if the brain call fails.
    """
    prompt = [{
        "role": "system",
        "content": (
            "You are a story editor. Write a 1-2 sentence summary of the key events "
            "in this chapter. Be specific: name characters and what they did or experienced. "
            "Output ONLY the summary sentences, no labels, headers, or commentary."
        ),
    }, {
        "role": "user",
        "content": f"Chapter: {title}\n\n{text[:2000]}",
    }]
    try:
        summary = await brain.chat_text(prompt, inject_persona=False, max_tokens=80)
        return strip_llm_thinking(summary).strip()
    except Exception:
        return text[:300]


async def _generate_chapter_text(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective,
                                 nsfw=False, personality="", user="User",
                                 prior_chapters=None):
    """Generate the narrative text for a single chapter or conversational turn.

    previous_text is the FULL text of the preceding step so the narrator
    can continue seamlessly from where it left off.
    prior_chapters is the list of already-planned (not yet generated) chapter
    outlines for chapters before this one — used to build a "Previously:" recap
    for chapter 3+ so the LLM maintains continuity across the full story.
    """
    perspective_label = _perspective_label(perspective)
    title = plan.get("title", "Untitled")
    genre = plan.get("genre", "fiction")

    is_dir = _is_direct(perspective)
    prev_label = "PREVIOUS RESPONSE" if is_dir else "PREVIOUS CHAPTER"

    context_block = ""
    if previous_text:
        # Include up to ~2000 chars of the previous ending for continuity
        tail = previous_text[-2000:] if len(previous_text) > 2000 else previous_text
        context_block = (
            f"\n--- {prev_label} TEXT (continue directly from where this left off) ---\n"
            f"{tail}\n"
            f"--- END OF {prev_label} ---\n"
        )

    # For chapter 3+, include a lightweight recap of earlier chapters (plan summaries only).
    # Chapter 2 already has the full tail of chapter 1 above; earlier chapters need a recap.
    previously_block = ""
    if not is_dir and prior_chapters and chapter_num >= 3:
        earlier = prior_chapters[:-1]  # all except the immediately previous one (which is in context_block)
        if earlier:
            recap_lines = [
                f"  Ch{c.get('chapter_number', i+1)}: {c.get('title', '')} — {c.get('summary', '')}"
                for i, c in enumerate(earlier)
            ]
            previously_block = (
                "\n--- STORY SO FAR (chapters before the previous one) ---\n"
                + "\n".join(recap_lines)
                + "\n--- END STORY SO FAR ---\n"
            )

    nsfw_rule = (
        "This story is NSFW and uncensored. Write mature, explicit content as the story requires. "
        "Do not censor or fade to black.\n"
    ) if nsfw else ""

    persona_block = f"\nYour personality:\n{personality}\n" if personality else ""

    if is_dir:
        # --- THE CHAT MIMICRY ARCHITECTURE ---
        summary_target = chapter.get('summary', '')
        fake_user_msg = "Please continue."

        # 1. Generate the "Fake User" response to bridge the turns naturally
        if previous_text:
            bridge_prompt = [{
                "role": "system",
                "content": (
                    "You are the listener in a conversation. "
                    "Write a VERY short, natural reply (under 20 words) urging the speaker to continue. "
                    f"The speaker's next intended topic is: {summary_target}\n"
                    "Formulate your reply as a natural reaction to their last message that leads into this next topic. "
                    "Do NOT use third-person descriptions."
                )
            }, {
                "role": "user",
                "content": f"The speaker's last message:\n{previous_text[-800:]}"
            }]
            try:
                fake_user_msg = await brain.chat_text(bridge_prompt, inject_persona=False, max_tokens=50)
                fake_user_msg = strip_llm_thinking(fake_user_msg).strip().strip('"\'')
            except Exception as e:
                log.warning("Failed to generate simulated user response: %s", e)
                fake_user_msg = f"Go on. Tell me more about {summary_target}."
        elif chapter_num == 1:
            fake_user_msg = f"Amina, let's talk about {summary_target}."

        # 2. Build the actual chat history for Amina to respond to
        prompt = []
        sys_msg = (
            "CRITICAL REQUIREMENT: Your response MUST be exceptionally long and detailed (absolute minimum 600 words). "
            "To achieve this length, be thorough in your descriptions.\n\n"
            f"You are Amina, engaging in a continuous, direct conversation with {user}.\n"
            f"YOUR STRICT TOPIC FOR THIS RESPONSE: {summary_target}\n\n"
            "RULE: Output ONLY your direct spoken words and internal thoughts. Speak entirely in the first-person ('I'). "
            "You are FORBIDDEN from using third-person narration. Do NOT describe the scene or physical actions as an outside observer.\n"
            f"{persona_block}\n"
            f"{nsfw_rule}\n"      
        )
        prompt.append({"role": "system", "content": sys_msg})
        
        # Inject the previous response so the LLM knows what it just said
        if previous_text:
            # Pass more of the tail to ensure it doesn't repeat itself on long generations
            tail = previous_text[-2500:] if len(previous_text) > 2500 else previous_text
            prompt.append({"role": "assistant", "content": tail})
            
        # Inject the fake user response to trigger the next turn naturally
        prompt.append({"role": "user", "content": fake_user_msg})

    else:
        # Standard story mode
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
                f"{previously_block}"
                f"{context_block}\n"
                "IMPORTANT: Write a LONG, detailed chapter — at least 800 words, ideally 1200-1500 words.\n"
                "Continue EXACTLY from where the previous chapter left off. Do not recap or repeat.\n"
                "Include vivid descriptions, dialogue, and emotional depth.\n"
                "End with a natural transition or hook for the next chapter.\n"
                "Output the story text only — no metadata, no chapter headers, no commentary."
            ),
        }]
    
    text = await brain.chat_text(prompt, inject_persona=False, max_tokens=2048)
    text = strip_llm_thinking(text).strip()
    return text

# ---------------------------------------------------------------------------
# Chapter replanning (edit single chapter via LLM)
# ---------------------------------------------------------------------------

async def replan_chapter(brain, chapter: dict, feedback: str,
                         story_context: str = "") -> dict:
    """Re-plan a single chapter/turn based on user feedback."""
    
    # Check if we have characters to determine if it's direct mode or story mode
    has_chars = "characters" in chapter and chapter["characters"]
    
    prompt = [{
        "role": "system",
        "content": (
            "You are a planner. Revise this outline step based on the user's feedback.\n\n"
            f"Context: {story_context}\n\n"
            f"Current plan:\n"
            f"  Title/Topic: {chapter.get('title', '')}\n"
            f"  Summary: {chapter.get('summary', '')}\n"
            f"  Visual: {chapter.get('visual_description', '')}\n"
            + (f"  Characters: {chapter.get('characters', '')}\n\n" if has_chars else "\n") +
            f"User feedback: {feedback}\n\n"
            "Output ONLY a JSON object with keys: title, summary, visual_description" 
            + (", characters.\n" if has_chars else ".\n") +
            "Keep chapter_number unchanged. Output valid JSON only."
        ),
    }]
    raw = await brain.chat_text(prompt, inject_persona=False, max_tokens=512)
    raw = strip_llm_thinking(raw)
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        try:
            updated = json.loads(match.group(0))
            result = {
                "chapter_number": chapter.get("chapter_number", 1),
                "title": updated.get("title", chapter.get("title", "")),
                "summary": updated.get("summary", chapter.get("summary", "")),
                "visual_description": updated.get("visual_description", chapter.get("visual_description", "")),
            }
            if has_chars:
                result["characters"] = updated.get("characters", chapter.get("characters", ""))
            return result
        except (json.JSONDecodeError, TypeError):
            pass
    return chapter  # Return unchanged on failure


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
    user_dir = _get_user_stories_dir(user)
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


def delete_story(user: str, story_folder: str) -> bool:
    """Delete a story folder entirely. Returns True on success, False if not found or unsafe."""
    import shutil
    safe_folder = Path(story_folder).name
    user_dir = _get_user_stories_dir(user)
    story_path = (user_dir / safe_folder).resolve()
    if not str(story_path).startswith(str(user_dir.resolve())):
        return False
    if not story_path.is_dir():
        return False
    shutil.rmtree(story_path)
    return True


def export_story_zip(user: str, story_folder: str) -> bytes | None:
    """Build a zip archive of a story: chapter text, images, and metadata.

    Returns zip bytes on success, None if story not found or path-unsafe.
    Images are pulled from the user's generated_images directory using the
    image_url paths stored in story_meta.json.
    """
    import io
    import zipfile

    safe_folder = Path(story_folder).name
    user_dir = _get_user_stories_dir(user)
    story_path = (user_dir / safe_folder).resolve()
    if not str(story_path).startswith(str(user_dir.resolve())):
        return None
    if not story_path.is_dir():
        return None

    from src.utils.user_paths import get_user_images_dir
    images_dir = get_user_images_dir(user)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(story_path.iterdir()):
            if f.suffix in (".txt", ".json") and f.is_file():
                zf.write(f, f.name)

        meta_path = story_path / "story_meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                for ch in meta.get("chapters", []):
                    image_url = ch.get("image_url")
                    if image_url:
                        filename = image_url.rsplit("/", 1)[-1]
                        img_path = images_dir / filename
                        if img_path.exists():
                            zf.write(img_path, f"images/{filename}")
            except (json.JSONDecodeError, OSError):
                pass

    return buf.getvalue()


def export_story_epub(user: str, story_folder: str) -> bytes | None:
    """Build an EPUB 3 archive of a story (chapter text + images).

    Returns EPUB bytes on success, None if story not found or path-unsafe.
    The mimetype entry is stored uncompressed per the EPUB spec.
    """
    import io
    import zipfile
    from html import escape as html_escape
    import datetime

    safe_folder = Path(story_folder).name
    user_dir = _get_user_stories_dir(user)
    story_path = (user_dir / safe_folder).resolve()
    if not str(story_path).startswith(str(user_dir.resolve())):
        return None
    if not story_path.is_dir():
        return None

    meta_path = story_path / "story_meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    from src.utils.user_paths import get_user_images_dir
    images_dir = get_user_images_dir(user)

    title = meta.get("title", story_folder)
    genre_raw = meta.get("genre", [])
    genre = ", ".join(genre_raw) if isinstance(genre_raw, list) else str(genre_raw)
    chapters = meta.get("chapters", [])

    # Collect chapter content: (number, title, text, image_filename_or_None)
    chapter_data = []
    for ch in chapters:
        c_num = ch.get("chapter_number", 0)
        c_title = ch.get("title", f"Chapter {c_num}")
        txt_path = story_path / f"chapter_{c_num:02d}.txt"
        c_text = txt_path.read_text(encoding="utf-8") if txt_path.exists() else ""
        image_url = ch.get("image_url")
        c_image = None
        if image_url:
            fn = image_url.rsplit("/", 1)[-1]
            if (images_dir / fn).exists():
                c_image = fn
        chapter_data.append((c_num, c_title, c_text, c_image))

    ts = meta.get("created")
    date_str = (
        datetime.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")
        if ts else
        datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    css = (
        "body{font-family:Georgia,'Times New Roman',serif;font-size:1.1em;"
        "line-height:1.8;margin:2em;color:#222;}"
        "h1{font-size:1.6em;text-align:center;margin-bottom:1em;}"
        "h2{font-size:1.3em;margin-top:2em;}"
        "img{max-width:100%;height:auto;display:block;margin:1.5em auto;}"
        "p{margin:0.8em 0;text-indent:1.5em;}"
    )

    manifest_items = ['<item id="css" href="style.css" media-type="text/css"/>']
    spine_items = []

    # Cover page
    cover_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<!DOCTYPE html>'
        '<html xmlns="http://www.w3.org/1999/xhtml">'
        f'<head><meta charset="UTF-8"/><title>{html_escape(title)}</title>'
        '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
        f'<body><h1>{html_escape(title)}</h1>'
        f'<p style="text-align:center;color:#666;">{html_escape(genre)}</p>'
        '<p style="text-align:center;color:#888;">A story generated by Amina</p>'
        '</body></html>'
    )
    manifest_items.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')
    spine_items.append('<itemref idref="cover"/>')

    chapter_xhtmls = []
    image_entries = []  # (id, epub_path, media_type, disk_path)

    for c_num, c_title, c_text, c_image in chapter_data:
        ch_id = f"ch{c_num:02d}"
        ch_file = f"chapter_{c_num:02d}.xhtml"

        img_tag = ""
        if c_image:
            img_id = f"img{c_num:02d}"
            ext = Path(c_image).suffix.lower()
            mt = "image/png" if ext == ".png" else "image/jpeg"
            epub_img_path = f"images/{c_image}"
            image_entries.append((img_id, epub_img_path, mt, images_dir / c_image))
            img_tag = f'<img src="{html_escape(epub_img_path)}" alt="Chapter {c_num} illustration"/>'

        paragraphs = [
            f"<p>{html_escape(p.strip())}</p>"
            for p in c_text.split("\n\n") if p.strip()
        ] or ["<p></p>"]

        xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<!DOCTYPE html>'
            '<html xmlns="http://www.w3.org/1999/xhtml">'
            f'<head><meta charset="UTF-8"/><title>{html_escape(c_title)}</title>'
            '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
            f'<body><h2>{html_escape(c_title)}</h2>'
            f'{img_tag}{"".join(paragraphs)}</body></html>'
        )
        chapter_xhtmls.append((ch_file, xhtml))
        manifest_items.append(f'<item id="{ch_id}" href="{ch_file}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'<itemref idref="{ch_id}"/>')

    for img_id, epub_path, mt, _ in image_entries:
        manifest_items.append(f'<item id="{img_id}" href="{epub_path}" media-type="{mt}"/>')

    opf = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="bookid" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:title>{html_escape(title)}</dc:title>'
        '<dc:language>en</dc:language>'
        f'<dc:identifier id="bookid">{html_escape(safe_folder)}</dc:identifier>'
        f'<dc:date>{date_str}</dc:date>'
        f'<dc:subject>{html_escape(genre)}</dc:subject>'
        f'<meta property="dcterms:modified">{date_str}</meta>'
        '</metadata>'
        f'<manifest>{"".join(manifest_items)}</manifest>'
        f'<spine>{"".join(spine_items)}</spine>'
        '</package>'
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles>'
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        '</rootfiles>'
        '</container>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # mimetype must be first and uncompressed per EPUB spec
        mime_info = zipfile.ZipInfo("mimetype")
        mime_info.compress_type = zipfile.ZIP_STORED
        zf.writestr(mime_info, "application/epub+zip")

        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/style.css", css)
        zf.writestr("OEBPS/cover.xhtml", cover_xhtml)

        for ch_file, xhtml in chapter_xhtmls:
            zf.writestr(f"OEBPS/{ch_file}", xhtml)

        for _, epub_path, _, disk_path in image_entries:
            if disk_path.exists():
                zf.write(disk_path, f"OEBPS/{epub_path}")

    return buf.getvalue()


def get_story_chapter_audio(user: str, story_folder: str, filename: str) -> Path | None:
    """Get the path to a chapter audio file, with path traversal protection."""
    safe_folder = Path(story_folder).name
    safe_file = Path(filename).name
    user_dir = _get_user_stories_dir(user)
    audio_path = (user_dir / safe_folder / safe_file).resolve()
    if not str(audio_path).startswith(str(user_dir.resolve())):
        return None
    if not audio_path.exists():
        return None
    return audio_path
