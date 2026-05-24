import json
import logging
import asyncio
import re

# Direct import for PC lighting control
from src.tools.atmosphere import manager as atmosphere
import src.tools.comfyui.comfy_manager as comfy_manager

logger = logging.getLogger("Amina.ToolProcessor")

# GC protection for fire-and-forget asyncio tasks (prevents silent cancellation)
_background_tasks: set = set()


def _fire_and_forget(coro) -> asyncio.Task:
    """Create a GC-protected fire-and-forget task."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


def _resolve_media_file(filename: str, user: str, media_type: str) -> str | None:
    """Resolve a bare filename to an absolute path for [MEDIA_SHARE].

    Searches the user's images directory (for photos), videos directory (for video),
    or the Amina Generations folder (for audio). Returns None if not found.
    """
    import os
    from pathlib import Path
    try:
        if media_type in ("audio", "song", "music"):
            music_root = Path(os.environ.get("AMINA_MUSIC_DIR", os.path.join(os.path.expanduser("~"), "Music"))) / "Amina Generations"
            if music_root.exists():
                for mp3 in music_root.rglob(filename):
                    if mp3.is_file():
                        return str(mp3)
        elif media_type in ("video", "clip", "mp4"):
            try:
                from src.utils.user_paths import get_user_videos_dir
                vid_dir = Path(get_user_videos_dir(user))
                candidate = vid_dir / filename
                if candidate.exists() and candidate.is_file():
                    return str(candidate)
            except Exception:
                pass
        else:
            try:
                from src.utils.user_paths import get_user_images_dir
                img_dir = Path(get_user_images_dir(user))
                candidate = img_dir / filename
                if candidate.exists() and candidate.is_file():
                    return str(candidate)
            except Exception:
                pass
    except Exception as e:
        logger.warning(f"_resolve_media_file failed: {e}")
    return None


# === 1. BASE INSTRUCTIONS ===
BASE_SYSTEM_PROMPT = """
Analyze the user input and the AI's reply. Use the context to determine what tool to use, if any.

### RESPONSE FORMAT
You must output VALID JSON ONLY. No preamble. No markdown.
Structure: {
  "tool": "name",
  "args": {key: value},
  "mood": "string"
}
# Valid moods: "neutral", "happy", "sad", "angry", "annoyed", "curious", "smug", "thinking", "affectionate", "excited".

### AVAILABLE TOOLS
"""

# === 2. DYNAMIC TOOL TEMPLATES ===
# Each tool has a 'check' (dependency key) and a 'prompt' (instructions).
# If 'check' is None, it is considered always available.
TOOL_REGISTRY = {
    "schedule": {
        "check": "scheduler",
        "prompt": """- "schedule": Use for reminders, calendar, wake-ups, text messages, or time-specific tasks.
   args: "action" ("add" or "cancel"), "time" (relative or specific), "subject" (what to do),
         "task_type" ("reminder", "wake", "text"), "repeat" ("once", "daily", "hourly").
   - "reminder" = speak it aloud (default). "wake" = wake Amina from sleep at that time.
     "text" = send a Telegram message. "cancel" action removes matching tasks.
   Examples:
     {"tool": "schedule", "args": {"time": "tomorrow 9am", "subject": "Dentist"}}
     {"tool": "schedule", "args": {"time": "6am", "subject": "Good morning check-in", "task_type": "wake", "repeat": "daily"}}
     {"tool": "schedule", "args": {"time": "noon", "subject": "Take your meds!", "task_type": "text"}}
     {"tool": "schedule", "args": {"action": "cancel", "subject": "Dentist"}}"""
    },
    "email": {
        "check": "email",
        "prompt": """- "email": Use to read inbox or draft messages.
   args: "action" ("read" or "send"), "recipient", "subject", "body"."""
    },
    "search": {
        "check": "web",
        "prompt": """- "search": Use liberally whenever current or live data would improve the answer.
   This includes: stock prices, market data, financial news, company updates, weather,
   news headlines, sports scores, product prices, exchange rates, recent events,
   or any fact that may have changed since the model's training cutoff.
   When in doubt, search — stale data is worse than a search call.
   args: "query" (concise search term).
   IMPORTANT: Do NOT search for explicit, adult, or uncensored content."""
    },
    "music": {
        "check": "music",
        "prompt": """- "music": Control audio playback.
   args: "action" (play/radio/shuffle/stop/next), "song", "description".
   Example: {"tool": "music", "args": {"action": "play", "song": "Strobe"}}"""
    },
"composer": {
        "check": "composer",
        "prompt": """- "composer": Generate a SINGLE new song. NEVER use for multiple songs or albums.
   If the user asks for more than one song, an album, or a playlist, use "playlist" with action "generate" instead.
   args: "prompt" (style description), "use_menu" (boolean).
   RULE: Set "use_menu": true if the user references a specific Artist, Song, or "Like [Song]".
   RULE: Set "use_menu": false for generic requests like "make a beat"."""
    },
    "playlist": {
        "check": "playlist",
        "prompt": """- "playlist": Create, list, play, delete, or GENERATE playlists. Use this for ANY multi-song request.
   args: "action" (create/list/play/delete/generate), "name" (playlist name), "description" (style/mood), "count" (number of songs, 5-15, default 5).
   IMPORTANT — choosing the right action:
   - "create": Search the user's EXISTING music library and build a playlist from songs already downloaded. Use when the user wants songs from their collection.
   - "generate": Compose BRAND NEW AI-generated songs using the composer. Use when the user says "generate", "compose", "make new songs", "create original", or wants songs that don't exist yet. Requires composer service to be running.
   - If the user's intent is ambiguous (e.g., "make me a playlist"), prefer "create" if they seem to want known songs, or "generate" if they want original/new music.
   Example: {"tool": "playlist", "args": {"action": "create", "name": "", "description": "upbeat EDM bangers"}}
   Example: {"tool": "playlist", "args": {"action": "generate", "description": "lo-fi hip hop chill beats", "count": 8}}
   Example: {"tool": "playlist", "args": {"action": "play", "name": "AllTimeBangers"}}"""
    },
    "vision": {
        "check": "vision",
        "prompt": """- "vision": Look at the webcam.
   args: "query" (e.g., "What am I holding?")."""
    },
    "watch": {
        "check": "vision_watcher",
        "prompt": """- "watch": Start or stop continuous vision monitoring (screen or camera).
   args: "action" (start/stop/mode), "mode" ("passive" for 30s intervals, "active" for 4s intervals), "source" ("screen" or "camera").
   Use "active" mode when user wants you to watch them play games or needs frequent visual updates.
   Use "passive" mode for casual background awareness.
   Example: {"tool": "watch", "args": {"action": "start", "mode": "active", "source": "screen"}}
   Example: {"tool": "watch", "args": {"action": "stop"}}"""
    },
    "generate": {
        "check": "composer",
        "prompt": """- "generate": Generate a SINGLE new song WITHOUT playing it. The track is saved and a 'track_ready' event is broadcast.
   Use this when the user wants to create/compose a song but NOT immediately play it (e.g., "make me a song but don't play it", "generate a track for later").
   For normal "compose and play" requests, use "composer" instead.
   args: "prompt" (style description), "use_menu" (boolean, same rules as composer).
   Example: {"tool": "generate", "args": {"prompt": "chill lo-fi beat", "use_menu": false}}"""
    },
    "image": {
        "check": "image_gen",
        "prompt": """- "image": Generate an image from a text description.
   args: "prompt" (detailed visual description of the image to create).
   Example: {"tool": "image", "args": {"prompt": "A sunset over a mountain lake with pine trees"}}"""
    },
    "video": {
        "check": "video_gen",
        "prompt": """- "video": Generate a short video (up to 9 seconds) from a text description.
   args: "prompt" (detailed visual scene description), "style" (optional: "distilled" for fast or "dev" for quality).
   Example: {"tool": "video", "args": {"prompt": "A dog running through a field of flowers at sunset"}}"""
    },
    "atmosphere": {
        "check": None, # Always available via imports
        "prompt": """- "atmosphere": Control room lighting.
   args: "description" (e.g. "Sunset", "Forest")."""
    },
    "security": {
        "check": "service_manager",
        "prompt": """- "security": Update user login/access codes.
   args: "target_user", "new_codes" (List)."""
    },
    "desktop_agent": {
        "check": "desktop_agent",
        "prompt": """- "desktop_agent": Autonomous screen-based agent that takes control of the desktop.
   Captures screenshots, reasons about the UI, and executes mouse/keyboard actions.
   args: "goal" (what to accomplish), "max_steps" (optional, default 25).
   Example: {"tool": "desktop_agent", "args": {"goal": "Open Chrome and search for weather"}}"""
    },
    "media_share": {
        "check": "telegram_bot",
        "prompt": """- "media_share": Share a recent image or song with the current user via Telegram.
   Used for autonomous wake-ups when Amina wants to share something she generated earlier.
   args: "filename" (the file name from the recent media list), "media_type" ("photo" or "audio"),
         "caption" (optional short caption).
   Example: {"tool": "media_share", "args": {"filename": "sunset_forest.png", "media_type": "photo", "caption": "Thought you might like this one."}}"""
    }
}

# === 3. THE REJECTION/OFFLINE TEMPLATE ===
# This is appended if a tool is missing.
OFFLINE_TEMPLATE = """- "{name}" (STATUS: OFFLINE): 
   The {name} service is currently NOT running.
   If the user intent clearly requires this tool, you MUST output:
   {{"tool": "system_error", "args": {{"msg": "The {name} system is offline. Please say 'Launch {name}' to enable it."}}}}
"""

FALLBACK_PROMPT = """
- "none": Use for general conversation or if NO tool matches.
   Example: {"tool": "none", "args": {}}
"""

def build_dynamic_prompt(deps: dict) -> str:
    """Constructs the system prompt based on currently active services."""
    prompt = BASE_SYSTEM_PROMPT
    
    for name, config in TOOL_REGISTRY.items():
        key = config['check']
        
        # Check if the required dependency is in the 'deps' dictionary
        if key is None or key in deps:
            prompt += f"\n{config['prompt']}\n"
        else:
            # Inject the OFFLINE instruction
            prompt += f"\n{OFFLINE_TEMPLATE.format(name=name)}\n"
            
    prompt += FALLBACK_PROMPT
    return prompt

def sanitize_json(raw_str: str) -> str:
    """Aggressively cleans LLM output to extract valid JSON.

    When the LLM outputs multiple JSON objects (e.g. a "none" followed by the
    real tool call), this prefers actionable tools over "none" rejections.
    Falls back to the last valid JSON if no actionable tool is found.
    """
    try:
        clean = raw_str.replace('\n', ' ')
        clean = re.sub(r'```json|```', '', clean).strip()
        # Strip chat template tokens that sometimes leak through
        clean = re.sub(r'<\|im_start\|>.*?(?=\{|$)', '', clean)
        clean = re.sub(r'<\|im_end\|>', '', clean)

        # Find all top-level JSON objects by matching balanced braces
        candidates = []
        depth = 0
        start = None
        for i, ch in enumerate(clean):
            if ch == '{':
                if depth == 0:
                    start = i
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0 and start is not None:
                    candidates.append(clean[start:i+1])
                    start = None

        if not candidates:
            return raw_str

        # Parse all valid candidates
        valid = []
        for candidate in candidates:
            candidate = re.sub(r',\s*([}\]])', r'\1', candidate)
            try:
                parsed = json.loads(candidate)
                valid.append((candidate, parsed))
            except json.JSONDecodeError:
                continue

        if not valid:
            # Fallback: return last candidate even if not perfectly valid
            return re.sub(r',\s*([}\]])', r'\1', candidates[-1])

        # When multiple valid JSONs exist, prefer actionable tools over "none"
        if len(valid) > 1:
            actionable = [
                (s, p) for s, p in valid
                if p.get("tool") and p["tool"] != "none"
            ]
            if actionable:
                return actionable[-1][0]

        # Single candidate or all are "none" — return last valid
        return valid[-1][0]
    except Exception:
        return raw_str

async def background_tool_processor(user_input: str, raw_reply: str, source: str, deps: dict, tool_hint: str = None, user: str = None):
    # Resolve user identity
    if user is None:
        user = deps.get("current_user_id", "System")

    # Fast path: if this is a [SCHEDULE] wake trigger, extract the time directly from
    # the main LLM output instead of running a second LLM call. Models (especially Gemma)
    # frequently output unquoted-key JSON that fails to parse, causing the wake schedule to
    # fall through to the 10h fallback. Parsing directly from the [SCHEDULE] line is far
    # more reliable and cheaper (no second LLM call).
    if tool_hint == "schedule":
        schedule_match = re.search(
            r'\[SCHEDULE\]\s*task_type\s*=\s*["\']?wake["\']?\s*time\s*=\s*["\']([^"\']+)["\']',
            raw_reply, re.IGNORECASE
        )
        if schedule_match:
            import datetime as _dt
            from dateutil import parser as _dp
            time_str = schedule_match.group(1).strip()
            try:
                parsed = _dp.parse(time_str)
                if parsed.tzinfo is None:
                    parsed = parsed.astimezone()
                now_utc = _dt.datetime.now(_dt.timezone.utc)
                parsed_utc = parsed.astimezone(_dt.timezone.utc)
                # Accept future times within 72 hours (max schedule hint is 48h; 24h buffer
                # for model jitter — the model sometimes schedules up to 63h when given a
                # "24-48h" hint, so 50h was too tight and caused fallback to 10h auto-wake).
                if now_utc < parsed_utc < now_utc + _dt.timedelta(hours=72):
                    scheduler = deps.get('scheduler')
                    if scheduler:
                        await scheduler.add_task(
                            subject="Regular autonomous wake-up",
                            time_str=parsed_utc.isoformat().replace("+00:00", "Z"),
                            task_type="wake",
                            payload={"user": user},
                            repeat="once",
                        )
                        logger.info(f"[SCHEDULE] fast-path: wake scheduled at {parsed_utc}")
                        return
                else:
                    logger.warning(f"[SCHEDULE] fast-path: parsed time out of range ({parsed_utc}), falling back")
            except Exception as e:
                logger.warning(f"[SCHEDULE] fast-path parse failed for '{time_str}': {e}")

    # Fast path: [MEDIA_SHARE] — extract filename/media_type directly from model output
    # avoiding a second LLM call. Pattern: [MEDIA_SHARE] filename=<name> media_type=<type>
    if tool_hint == "media_share":
        ms_match = re.search(
            r'\[MEDIA_SHARE\]\s*filename\s*=\s*["\']?([^\s"\']+)["\']?'
            r'(?:\s+media_type\s*=\s*["\']?(\w+)["\']?)?'
            r'(?:\s+caption\s*=\s*["\']([^"\']*)["\'])?',
            raw_reply, re.IGNORECASE
        )
        if ms_match:
            filename = ms_match.group(1).strip()
            media_type = (ms_match.group(2) or "photo").strip().lower()
            caption = (ms_match.group(3) or "").strip()
            telegram_bot = deps.get('telegram_bot')
            if telegram_bot and getattr(telegram_bot, 'available', False):
                resolved = _resolve_media_file(filename, user, media_type)
                if resolved:
                    result = await telegram_bot.send_media_to_user(
                        user, resolved, media_type=media_type, caption=caption
                    )
                    logger.info(f"[MEDIA_SHARE] fast-path: sent {filename} to {user}: {result}")
                    return
                else:
                    logger.warning(f"[MEDIA_SHARE] fast-path: could not resolve '{filename}' — falling back to orchestrator")
            else:
                logger.warning("[MEDIA_SHARE] fast-path: Telegram not available")
                return

    # 1. GENERATE DYNAMIC PROMPT
    # We build the prompt fresh every time to catch hot-reloaded services
    dynamic_system_prompt = build_dynamic_prompt(deps)

    logger.info(f"Orchestrator Engaged.\n   > Trigger Reply: '{raw_reply}'\n   > Tool Hint: {tool_hint or 'auto'}")
    # Strip ALL tool tags from the reply before passing to planner
    clean_reply_for_planner = re.sub(
        r'(?i)\[\s*(music|tool|atmosphere|search|schedule|media_share|vision|lighting|composer|generate|playlist|image|watch|email)\s*\]',
        '', raw_reply
    ).strip()

    # If we have a tool_hint, constrain the orchestrator to that tool or "none"
    hint_instruction = ""
    if tool_hint:
        hint_instruction = f"\nIMPORTANT: You MUST use '{tool_hint}' as the tool. Do NOT substitute a different tool. Only output \"none\" if the user's message truly has nothing to do with {tool_hint}."

    planner_messages = [
        {"role": "system", "content": dynamic_system_prompt + hint_instruction},
        {"role": "user", "content": f"User: {user_input}\nAmina: {clean_reply_for_planner}"}
    ]

    # 2. GENERATE & SANITIZE
    raw_str = await deps['brain'].chat_text(planner_messages, inject_persona=False)
    logger.info(f"RAW TOOL OUTPUT:\n{raw_str}")
    clean_str = sanitize_json(raw_str)
    
    try:
        plan = json.loads(clean_str)
    except json.JSONDecodeError as e:
        logger.error(f"JSON Error: {e}")
        return

    tool_name = plan.get("tool", "none")
    tool_args = plan.get("args", {})
    current_mood = plan.get("mood", "neutral")
    
    if tool_name == "none":
        logger.info("Rejection Path taken.")
        return

    # 3. EXECUTE TOOLS
    logger.info(f"EXECUTING: {tool_name} | Args: {tool_args}")
    tool_result = None 

    # --- MOOD LIGHTING ---
    if current_mood:
        logger.info(f"PC Mood Update: {current_mood}")
        _fire_and_forget(asyncio.to_thread(atmosphere.update_pc_emotion, current_mood))
        # Broadcast mood to web clients (for vision orb, etc.)
        try:
            from src.interface.server import broadcast_event
            _fire_and_forget(broadcast_event({"type": "mood_update", "mood": current_mood}))
        except Exception:
            pass

    # --- ERROR HANDLING (OFFLINE TOOLS) ---
    if tool_name == "system_error":
        # The prompt logic caught an offline tool request
        tool_result = tool_args.get("msg", "That service is currently offline.")

    # --- TOOL SWITCH ---
    elif tool_name == "music":
        await deps['music'].process_request(args=tool_args, brain=deps['brain'], web=deps['web'], router=deps['router'], source=source, raw_input=user_input, requesting_user=user)
        action = tool_args.get('action', 'play')
        query = tool_args.get('query', tool_args.get('song', ''))
        music_summary = f"[Music] {action}" + (f": {query}" if query else "")
        _fire_and_forget(deps['memory'].add_turn(user, user_input, music_summary, source="tool"))
        
    elif tool_name == "security":
        target = tool_args.get("target_user")
        codes = tool_args.get("new_codes")
        requester = deps.get("current_user_id", "Guest") 
        if deps.get('service_manager'):
            success = await deps['service_manager'].update_access_codes(requester, target, codes)
            tool_result = "Security update successful." if success else "Security update failed."
        else:
            tool_result = "Service Manager not active."
    
    elif tool_name == "search":
        query = (tool_args.get('query') or '').strip()
        if not query:
            tool_result = "Search failed: no query was provided."
        else:
            tool_result = await deps['web'].search(query)
        
    elif tool_name == "composer":
        # Extract the menu flag from the LLM's plan
        force_menu = tool_args.get("use_menu", False)

        full_context = f"User Request: {user_input}\nAmina's Intent: {clean_reply_for_planner}"

        # Pass the flag to the manager
        result = await comfy_manager.compose_and_play(full_context, deps, source, force_menu=force_menu)
        tool_result = result

    elif tool_name == "generate":
        # Generate-only mode: compose but do NOT play
        force_menu = tool_args.get("use_menu", False)
        full_context = f"User Request: {user_input}\nAmina's Intent: {clean_reply_for_planner}"
        result = await comfy_manager.compose_and_play(full_context, deps, source, force_menu=force_menu, auto_play=False)
        tool_result = result
        
    elif tool_name == "schedule":
        action = tool_args.get('action', 'add')
        if action == 'cancel':
            cancel_all = tool_args.get('subject', '').lower() in ('all', 'everything', '')
            tool_result = await deps['scheduler'].cancel_task(
                subject_or_id=tool_args.get('subject'),
                cancel_all=cancel_all
            )
        else:
            task_type = tool_args.get('task_type', 'reminder')
            time_str = tool_args.get('time')
            # Cap autonomous wake times at 72h — prevents the orchestrator fallback from
            # accepting far-future times that the fast-path would reject. If the LLM
            # returns a wake time beyond 72h, clamp to 48h (midpoint of the 24-48h hint).
            if task_type == 'wake' and time_str:
                import datetime as _dt
                from dateutil import parser as _dp
                try:
                    _parsed = _dp.parse(time_str)
                    if _parsed.tzinfo is None:
                        _parsed = _parsed.astimezone()
                    _now_utc = _dt.datetime.now(_dt.timezone.utc)
                    _parsed_utc = _parsed.astimezone(_dt.timezone.utc)
                    if _parsed_utc > _now_utc + _dt.timedelta(hours=72):
                        _capped = _now_utc + _dt.timedelta(hours=48)
                        logger.warning(
                            f"[SCHEDULE] orchestrator: wake time {_parsed_utc} exceeds 72h cap, "
                            f"clamping to 48h ({_capped})"
                        )
                        time_str = _capped.isoformat().replace("+00:00", "Z")
                except Exception as _e:
                    logger.warning(f"[SCHEDULE] orchestrator: could not validate wake time '{time_str}': {_e}")
            tool_result = await deps['scheduler'].add_task(
                subject=tool_args.get('subject'),
                time_str=time_str,
                task_type=task_type,
                payload=tool_args.get('payload', {}),
                repeat=tool_args.get('repeat', 'once'),
            )

    elif tool_name == "media_share":
        telegram_bot = deps.get('telegram_bot')
        if telegram_bot and getattr(telegram_bot, 'available', False):
            filename = tool_args.get('filename', '') or ''
            media_type = tool_args.get('media_type', 'photo')
            caption = tool_args.get('caption', '') or ''
            if not filename:
                tool_result = "No filename provided for media share."
            else:
                resolved = _resolve_media_file(filename, user, media_type)
                if resolved:
                    tool_result = await telegram_bot.send_media_to_user(
                        user, resolved, media_type=media_type, caption=caption
                    )
                else:
                    tool_result = f"Could not find media file: {filename}"
        else:
            tool_result = "Telegram is not available — cannot share media."

    elif tool_name == "atmosphere":
        description = tool_args.get("description", "neutral")
        await atmosphere.generate_room_scene(description, deps['brain'], user=user)

    elif tool_name == "playlist":
        if 'playlist' in deps:
            tool_result = await deps['playlist'].process_request(
                args=tool_args, brain=deps['brain'], router=deps['router'],
                source=source, music_player=deps['music'], deps=deps, user=user
            )
        else:
            tool_result = "Playlist system is not available."

    elif tool_name == "watch":
        watcher = deps.get('vision_watcher')
        if watcher:
            action = tool_args.get('action', 'start')
            if action == 'start':
                mode = tool_args.get('mode', 'passive')
                vision_source = tool_args.get('source', 'screen')
                await watcher.start(deps, mode=mode, source=vision_source)
                tool_result = f"Vision watcher started in {mode} mode, watching {vision_source}."
            elif action == 'stop':
                await watcher.stop()
                tool_result = "Vision watcher stopped."
            elif action == 'mode':
                new_mode = tool_args.get('mode', 'passive')
                await watcher.set_mode(new_mode)
                tool_result = f"Vision watcher switched to {new_mode} mode."
            else:
                tool_result = f"Unknown watch action: {action}"
        else:
            tool_result = "Vision watcher is not available."

    elif tool_name == "image":
        import src.tools.comfyui.comfy_image as comfy_image
        prompt_text = tool_args.get('prompt', '')
        if prompt_text:
            # Fire-and-forget (same pattern as composer — announces + broadcasts)
            _fire_and_forget(comfy_image.generate_image(prompt_text, deps, source, user=user))
            _fire_and_forget(deps['memory'].add_turn(user, user_input, f"[Image] Generating: {prompt_text}", source="tool"))
            return
        else:
            tool_result = "No image prompt provided."

    elif tool_name == "video":
        import src.tools.comfyui.comfy_ltx as comfy_ltx
        prompt_text = tool_args.get('prompt', '')
        if prompt_text:
            use_distilled = tool_args.get('style', 'distilled') != 'dev'
            _fire_and_forget(comfy_ltx.generate_video(
                prompt_text, deps, source, user=user, use_distilled=use_distilled
            ))
            _fire_and_forget(deps['memory'].add_turn(user, user_input, f"[Video] Generating: {prompt_text}", source="tool"))
            return
        else:
            tool_result = "No video prompt provided."

    elif tool_name == "desktop_agent":
        from src.tools.desktop_agent import start_desktop_agent, is_agent_active
        if is_agent_active():
            tool_result = "Desktop agent is already running."
        else:
            goal = tool_args.get("goal", "")
            max_steps = int(tool_args.get("max_steps", 25))
            if goal:
                _fire_and_forget(start_desktop_agent(goal, deps, user, max_steps))
                _fire_and_forget(deps['memory'].add_turn(
                    user, user_input, f"[Desktop Agent] Goal: {goal}", source="tool"
                ))
                return  # Fire-and-forget
            else:
                tool_result = "No goal provided for desktop agent."

    elif tool_name == "vision":
        # Double check existence just in case prompt was stale (race condition)
        if 'vision' in deps:
            tool_result = await deps['vision'].analyze(tool_args.get('query'))
        else:
            tool_result = "Error: Vision system went offline unexpectedly."

    # 4. SUMMARIZE
    if tool_result:
        # LOGGING ONLY FOR COMPOSER (Avoid double-talk)
        if tool_name == "composer":
            _fire_and_forget(deps['memory'].add_turn(user, user_input, tool_result, source="tool"))
            return

        # For everything else, generate a verbal summary
        summary_messages = [
            {"role": "system", "content": "You are Amina. Summarize this data for the user in 1 sentence. If it is an error, state it clearly."},
            {"role": "user", "content": f"Data: {tool_result}"}
        ]
        # max_tokens=256: keeps summaries to 1-2 sentences — prevents long summaries
        # from inflating recent_history and causing context-length loops in models like Magidonia
        final_summary = await deps['brain'].chat_text(summary_messages, inject_persona=False, max_tokens=256)

        await deps['router'].dispatch(final_summary, mode=source)
        await deps['memory'].add_turn(user, user_input, final_summary, source="tool")