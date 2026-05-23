import json
import urllib.request
import random
import uuid
import os
import shutil
import time
import asyncio
import re
import logging
import tempfile
from websocket import create_connection 
import subprocess 
from functools import partial

logger = logging.getLogger("Amina.ComfyManager")

# --- CONFIGURATION ---
_background_tasks = set()  # prevent GC of fire-and-forget tasks
COMFY_SERVER = os.environ.get("COMFYUI_SERVER", "127.0.0.1:8188")
CLIENT_ID = str(uuid.uuid4())
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

VALID_KEYS = [
    "C major", "C minor", "C# major", "C# minor", "Db major", "Db minor",
    "D major", "D minor", "D# major", "D# minor", "Eb major", "Eb minor",
    "E major", "E minor", "F major", "F minor", "F# major", "F# minor",
    "Gb major", "Gb minor", "G major", "G minor", "G# major", "G# minor",
    "Ab major", "Ab minor", "A major", "A minor", "A# major", "A# minor",
    "Bb major", "Bb minor", "B major", "B minor"
    ]

# PATHS
COMFY_ROOT = os.path.join(CURRENT_DIR, "ComfyUI_windows_portable")
COMFY_OUTPUT_AUDIO_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "output", "audio")
COMFY_OUTPUT_ROOT = os.path.join(COMFY_ROOT, "ComfyUI", "output")
LORA_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "models", "loras")
MUSIC_LIB_ROOT = os.environ.get("AMINA_MUSIC_DIR", r"C:\Users\Ian\Music")
AMINA_AUDIO_DIR = os.path.join(MUSIC_LIB_ROOT, "Amina Generations")
os.makedirs(AMINA_AUDIO_DIR, exist_ok=True)

def start_service(deps):
    """
    Called by ServiceManager. 
    1. Launches the ComfyUI server if needed.
    2. Sets the 'composer' flag in deps, which reveals the tool to the Orchestrator.
    """
    logger.info("🎹 Initializing Composer Service...")
    
    # 1. Launch Server (using the helper we added earlier)
    if _ensure_server_running():
        # 2. Register in Dependency Injection
        # This is the "Switch" that enables the tool in the Orchestrator
        deps['composer'] = True 
        return True
    
    return False

def stop_service(deps):
    """
    Called by ServiceManager.
    1. Hides the tool from the Orchestrator.
    2. Kills the ComfyUI background process.
    """
    logger.info("🔻 Shutting down Composer Service...")
    
    # 1. Unregister (Orchestrator prompt will now hide the tool)
    if 'composer' in deps:
        del deps['composer']

    # 2. Kill the Process
    try:
        # Aggressive Windows kill command for python processes in the ComfyUI folder
        subprocess.run(
            f"wmic process where \"ExecutablePath like '%ComfyUI%' and Name='python.exe'\" call terminate", 
            shell=True, stdout=subprocess.DEVNULL
        )
        return True
    except Exception as e:
        logger.error(f"Error stopping service: {e}")
        return False

def _scan_style_options(query):
    matches = []
    
    # 1. Tokenize (Preserving Case)
    raw_tokens = re.findall(r'\b\w+\b', query)
    
    # 2. Strict Capitalization Filter (Proper Nouns Only)
    # We ignore common words even if they are capitalized (e.g. at start of sentence)
    ignore_caps = {
        "I", "A", "An", "The", "It", "Is", "Are", "Was", "Were", 
        "Make", "Create", "Play", "Use", "Do", "Does", "Can", "Could", "Would", "Will",
        "Please", "Ok", "Okay", "Hey", "Hi", "Hello", "Amina", "Computer", "System",
        "And", "But", "Or", "So", "If", "When", "Where", "Why", "How", "What",
        "Option", "Choice", "Select", "Pick", "One", "Two", "Three",
        "Want", "Need", "Get", "Have", "Has", "Had", "Go", "Stop", "Start",
        "Reference", "Style", "Song", "Track", "Music", "Audio", "Sound", "Vibe", "Mood",
        "Composer", "Orchestrator", "Mode", "Tool", "In", "On", "At", "For", "To", "With"
    }
    
    target_tokens = []
    for t in raw_tokens:
        # RULES:
        # 1. Must start with Upper Case (Proper Noun)
        # 2. Must NOT be in the ignore list
        # 3. Must be longer than 1 character
        if t and t[0].isupper() and t not in ignore_caps and len(t) > 1:
            target_tokens.append(t.lower()) # Convert to lower for the actual file matching
            
    # Deduplicate tokens
    target_tokens = list(set(target_tokens))
    
    if not target_tokens: return []

    logger.debug(f"🔍 Scanning for Proper Nouns: {target_tokens}")

    # Helper to score a filename
    def score_filename(filename, is_lora=False):
        fname_lower = filename.lower()
        score = 0
        hits = 0
        
        # Token Match
        for t in target_tokens:
            if t in fname_lower: 
                hits += 1
                score += 1.0 

        # Strict Multi-Match Bonus
        if len(target_tokens) > 1 and hits > 1:
            score *= 1.5 
            
        # Type Bonus
        if is_lora: score += 0.5

        return score

    # 1. Scan LoRAs
    if os.path.exists(LORA_DIR):
        for f in os.listdir(LORA_DIR):
            if not f.endswith('.safetensors'): continue
            s = score_filename(f, is_lora=True)
            if s >= 1.0: 
                matches.append({"type": "LORA", "name": f, "path": f, "score": s})

    # 2. Scan Audio Files
    for root, dirs, files in os.walk(MUSIC_LIB_ROOT):
        for f in files:
            if not f.endswith(('.mp3', '.wav', '.flac')): continue
            s = score_filename(f, is_lora=False)
            if s >= 1.0: 
                matches.append({"type": "AUDIO", "name": f, "path": os.path.join(root, f), "score": s})

    # Deduplicate by name, keeping highest score
    unique = {}
    for m in matches:
        if m['name'] not in unique or m['score'] > unique[m['name']]['score']:
            unique[m['name']] = m
    
    return sorted(unique.values(), key=lambda x: x['score'], reverse=True)

async def _handle_menu_selection(user_text, deps, original_context, source, options_map):
    logger.info(f"🎹 Interceptor received: '{user_text}'")
    user_lower = user_text.lower()

    # 1. Check for Cancellation
    if any(w in user_lower for w in ["cancel", "stop", "never mind", "no"]):
        return "Understood. Music generation canceled."

    choice_id = None

    # 2. Strict Regex Matching (Avoids grabbing "3" from "P3")
    # Priority A: Explicit "Option X" or "Number X"
    explicit_match = re.search(r"\b(option|number|choice)\s+(\d|one|two|three)\b", user_lower)
    if explicit_match:
        val = explicit_match.group(2)
        if val in ["1", "one"]: choice_id = "1"
        elif val in ["2", "two"]: choice_id = "2"
        elif val in ["3", "three"]: choice_id = "3"

    # Priority B: Solitary Numbers / Words (only if no explicit match)
    if not choice_id:
        # Match whole words only
        if re.search(r"\b(1|one)\b", user_lower): choice_id = "1"
        elif re.search(r"\b(2|two)\b", user_lower): choice_id = "2"
        elif re.search(r"\b(3|three)\b", user_lower): choice_id = "3"

    # 3. Validate Selection
    if choice_id and choice_id in options_map:
        locked_assets = options_map[choice_id]
        logger.debug(f"🔒 Assets Locked: {locked_assets}")
        
        combined_context = original_context + f"\nUser: I choose option {choice_id}."
        return await compose_and_play(combined_context, deps, source, locked_assets=locked_assets)

    else:
        # 4. Sticky Trap (Re-arm if invalid/ambiguous)
        logger.debug(f"⚠️ Ambiguous input '{user_text}'. Re-arming trap.")
        
        # Create a cleaner prompt for the retry
        retry_msg = "I didn't catch that number. Please say Option 1, 2, or 3."
        
        # Recursively re-hook THIS function
        handler = partial(_handle_menu_selection, deps=deps, original_context=original_context, source=source, options_map=options_map)
        handler.__name__ = "Music_Menu_Retry"
        
        if 'set_interceptor' in deps: deps['set_interceptor'](handler)
        return retry_msg

async def compose_and_play(full_context_str: str, deps: dict, source: str = "voice", locked_assets: dict = None, force_menu: bool = False, auto_play: bool = True):

    # Auto-start ComfyUI if not running (needed for autonomous wake-up cycles)
    server_ok = await asyncio.to_thread(_ensure_server_running)
    if not server_ok:
        router = deps.get('router')
        if router:
            await router.dispatch("Music generation failed — ComfyUI could not start.", mode=source)
        return "Music generation failed — ComfyUI could not start."

    # =========================================================================
    # 🔗 CHAIN A: THE ASSET MANAGER (Curator)
    # =========================================================================

    run_curator = False
    
    # 1. Decision Logic
    if not locked_assets:
        # A. Orchestrator demanded a menu
        if force_menu: 
            run_curator = True
            logger.info("🎹 Menu Forced by Orchestrator.")
        
        # B. Context implies we are already discussing options
        else:
            try:
                turns = full_context_str.split("Model:")
                if len(turns) > 1 and "which one" in turns[-1].lower():
                    run_curator = True
            except Exception: pass

    if run_curator:
        last_user_msg = full_context_str.split("User:")[-1].strip() 
        found_assets = _scan_style_options(last_user_msg)
        
        if 'set_interceptor' not in deps: found_assets = None
        
        if found_assets:
            logger.info(f"🎹 Curator Chain Active. Top Match: {found_assets[0]['name']} ({found_assets[0]['score']:.2f})")
            
            loras = [a for a in found_assets if a['type'] == 'LORA']
            audios = [a for a in found_assets if a['type'] == 'AUDIO']
            
            options_map = {}
            menu_text_lines = []
            
            # --- SLOT ASSIGNMENT ---
            l1 = loras[0] if loras else None
            l2 = loras[1] if len(loras) > 1 else l1 

            a1 = audios[0] if audios else None
            a2 = audios[1] if len(audios) > 1 else None
            a3 = audios[2] if len(audios) > 2 else None

            # HELPER FOR CONSISTENT LABELS
            def make_label(idx, l, a):
                parts = []
                if l: parts.append(f"Style: {l['name']}")
                if a: parts.append(f"Ref: {a['name']}")
                if not parts: parts.append("Pure Generation")
                return f"{idx}. {' + '.join(parts)}"

            # OPTION 1: TOP TIER
            options_map["1"] = {"lora": l1['path'] if l1 else None, "ref": a1['path'] if a1 else None}
            menu_text_lines.append(make_label("1", l1, a1))

            # OPTION 2: VARIETY
            options_map["2"] = {"lora": l1['path'] if l1 else None, "ref": a2['path'] if a2 else None}
            menu_text_lines.append(make_label("2", l1, a2))

            # OPTION 3: ALTERNATIVE
            options_map["3"] = {"lora": l2['path'] if l2 else None, "ref": a3['path'] if a3 else None}
            if options_map["3"] == options_map["2"]: options_map["3"] = {"lora": None, "ref": None}
            menu_text_lines.append(make_label("3", l2 if options_map["3"]["lora"] else None, a3 if options_map["3"]["ref"] else None))

            # 4. Speak the Menu
            asset_summary = "\n".join(menu_text_lines)
            logger.debug(f"📋 Menu Options:\n{asset_summary}")
            
            intro = "I found these options. Which one?"
            await deps['router'].dispatch(f"{intro}\n{asset_summary}", mode=source)
            
            if 'set_interceptor' in deps:
                handler = partial(_handle_menu_selection, deps=deps, original_context=full_context_str, source=source, options_map=options_map)
                handler.__name__ = "Music_Menu_Handler"
                deps['set_interceptor'](handler) 
                return None 
        elif force_menu:
            # Orchestrator wanted a menu, but we found NO assets.
            msg = "I looked for those specific assets, but I couldn't find any matching files in your library."
            await deps['router'].dispatch(msg, mode=source)

    # =========================================================================
    # 🔗 CHAIN B: THE PRODUCER (Final Generation)
    # =========================================================================
    # NOTE: The Producer is BLIND to the assets. It only sees the user request.
    logger.info("🎹 Producer Chain Active...")

    producer_prompt = [
        {"role": "system", "content": """
        You are an expert Music Producer managing the ACE-Step 1.5 generation model. Your role is to craft highly optimized, coherent parameters for human-centered AI music generation.

        ### OUTPUT REQUIREMENTS:
        1. **TITLE & ARTIST**: Generate a creative title and artist name fitting the requested vibe.
        2. **STYLE** (Global Music Profile): 
           - Focus exclusively on: Style/Genre, Emotion/Atmosphere, Instruments, Timbre/Texture, Era, Production Style, and Vocal Characteristics.
           - Use comma-separated tags or rich natural language. Emphasize texture words (e.g., warm, punchy, airy).
           - Do NOT include BPM or Key here.
        3. **LYRICS** (The Temporal Script):
           - YOU MUST STRICTLY OBEY THE USER'S STRUCTURAL REQUESTS (e.g., if they say "no intro", do not write an intro).
           - ABSOLUTE LIMIT: Maximum of 16 lines of lyrics total.
           - STRICT SYLLABLE DISCIPLINE: You must strictly write 6 to 10 syllables per line. 
           - TAGS: Use concise, single-word performance tags only (e.g., [Verse 1 - confident]). 
           - Use UPPERCASE for high intensity, and (parentheses) for background vocals.
           - Separate every structural section with a blank line.
        4. **DURATION**: Target length in seconds (maximum and default is 120).
        5. **BPM**: Beats per minute in seconds. 
        6. **KEY**: Options: {VALID_KEYS}
        7. **TIME_SIGNATURE**: One of: 2, 3, 4, 6 (ONLY these values are valid)

        ### FORMAT:
        TITLE: <Title>
        ARTIST: <Artist>
        STYLE: <Detailed style, emotion, texture, instruments>
        LYRICS_START:
        [Intro - <vocal hint>]
        
        LYRICS_START:
        [<Section Tag> - <vocal hint>]
        <Line 1>
        <Line 2>
        ...
        LYRICS_END
        LYRICS_END
        DURATION: <Integer>
        BPM: <Integer>
        KEY: <String>
        TIME_SIGNATURE: <String>
        """},
        {"role": "user", "content": full_context_str}
    ]

    try:
        raw_text = await deps['brain'].chat_text(producer_prompt, inject_persona=False)
        plan = parse_block_response(raw_text)

        title = plan.get("title", "Untitled")
        artist = plan.get("artist", "Amina")
        style = plan.get("style", "")
        lyrics = plan.get("lyrics", "instrumental")
        duration = min(int(plan.get("duration", 125)), 125)
        
        # Build the dynamic hype line
        dynamic_hype = f"Cooking up {title} by {artist}."

        # Silent Asset Injection (The LLM didn't know about these)
        if locked_assets:
            lora_file = locked_assets.get("lora")
            ref_path = locked_assets.get("ref")
        else:
            lora_file = None; ref_path = None

        lora_name_display = os.path.basename(lora_file) if lora_file else "None"

        logger.info(f"🎹 PRODUCER FINAL PLAN: {title}")
        logger.info(f"   Style: {style}")
        logger.info(f"   Lyrics: {lyrics}")
        logger.info(f"   LoRA: {lora_name_display}")
        logger.info(f"   Ref: {ref_path}")
        
        # --- ASYNC PRODUCTION TASK (Prevents Interceptor Timeout) ---        
        async def _production_task():           
            # 1. Start ComfyUI Job IMMEDIATELY (Run in parallel task)
            generation_task = asyncio.create_task(asyncio.to_thread(
                _run_comfy_job, 
                prompt_text=style, 
                lyrics=lyrics, 
                duration=int(duration), # Cast strictly to int
                filename_override=f"{artist} - {title}",
                bpm=int(plan.get("bpm", 120)), # Cast strictly to int
                keyscale=plan.get("keyscale", "C Major"),
                timesignature=str(plan.get("timesignature", "4")), # Ensure string
                ref_audio_path=ref_path,
                lora_filename=lora_file,
                lora_strength=0.75
            ))
            
            await deps['router'].dispatch(dynamic_hype, mode=source)
            
            # 3. Wait for the result
            file_path = await generation_task
            
            if file_path:
                _apply_fade_out(file_path, duration)
                track_name = os.path.basename(file_path)

                if auto_play:
                    await deps['router'].dispatch(f"Track ready. Playing '{title}'.", mode=source)
                    url = await asyncio.to_thread(deps['music'].play, f"local:Amina Generations/{track_name}", source)
                    if url:
                        from src.interface.server import broadcast_event
                        await broadcast_event({"type": "play_url", "url": url})
                else:
                    await deps['router'].dispatch(f"Track ready: '{title}'.", mode=source)
                    from src.interface.server import broadcast_event
                    await broadcast_event({"type": "track_ready", "title": title, "artist": artist, "path": file_path})

                if deps.get('memory'):
                    user_id = deps.get('current_user_id', 'Guest')
                    lyrics_hint = lyrics[:100].replace('\n', ' ') if lyrics and lyrics != 'instrumental' else 'instrumental'
                    mem_text = (f"[Music] Composed '{title}' by {artist}. "
                                f"Style: {style[:150]}. "
                                f"Lyrics: {lyrics_hint}.")
                    asyncio.ensure_future(deps['memory'].add_turn(user_id, full_context_str[:100], mem_text, source="tool"))
            else:
                await deps['router'].dispatch("Studio error.", mode=source)


        # Launch background task and return immediately
        task = asyncio.create_task(_production_task())
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return

    except Exception as e:
        logger.error(f"Producer failed: {e}")
        return "Failed to start producer."
        
def parse_block_response(text):
    from src.brain.llm_client import strip_llm_thinking
    text = strip_llm_thinking(text)
    plan = {
        "title": "Untitled", "artist": "Amina", "style": "",
        "reference_song": None, "reference_artist": None, "lora": None,
        "duration": 120, "hype_intro": None, "lyrics": None,
        "bpm": 120, "keyscale": None, "timesignature": "4"
    }

    try:
        def clean(val):
            if not val: return ""
            val = val.replace("*", "").replace("_", " ").strip()
            return val.strip('"')

        # 1. Parse Metadata
        title_match = re.search(r"TITLE[:\s\*]+(.*)", text, re.IGNORECASE)
        if title_match: plan["title"] = clean(title_match.group(1))
        
        artist_match = re.search(r"ARTIST[:\s\*]+(.*)", text, re.IGNORECASE)
        if artist_match: plan["artist"] = clean(artist_match.group(1))
        
        dur_match = re.search(r"DURATION:\s*(\d+)", text, re.IGNORECASE)
        if dur_match: plan["duration"] = int(dur_match.group(1))

        bpm_match = re.search(r"BPM:\s*(\d+)", text, re.IGNORECASE)
        if bpm_match: plan["bpm"] = int(bpm_match.group(1))
        
        key_match = re.search(r"KEY:\s*(.*)", text, re.IGNORECASE)
        if key_match: 
            raw_key = clean(key_match.group(1)).lower()
            # Case-insensitive match against the 34 valid keys
            matched_key = next((k for k in VALID_KEYS if k.lower() == raw_key), None)
            
            plan["keyscale"] = matched_key # Will be None if it hallucinates
        ts_match = re.search(r"TIME_SIGNATURE:\s*(.*)", text, re.IGNORECASE)
        if ts_match:
            # Safely extract just the numerator if it generates "4/4"
            ts_raw = clean(ts_match.group(1))
            ts_val = ts_raw.split('/')[0] if '/' in ts_raw else ts_raw
            # ACE Step only accepts 2, 3, 4, 6 — clamp invalid values
            if ts_val in ('2', '3', '4', '6'):
                plan["timesignature"] = ts_val
            else:
                logger.warning(f"Invalid time signature '{ts_val}', defaulting to '4'")
                plan["timesignature"] = "4"
        
        # 2. Parse Style & Hype
        style_match = re.search(r"STYLE[:\s\*]+(.*)", text, re.IGNORECASE)
        if style_match: 
            plan["style"] = clean(style_match.group(1))
        
        hype_match = re.search(r"HYPE:\s*(.*)", text, re.IGNORECASE)
        if hype_match: plan["hype_intro"] = clean(hype_match.group(1))
        elif style_match: plan["hype_intro"] = plan["style"]
        
        # 3. Parse Lyrics 
        if "LYRICS_START" in text:
            parts = text.split("LYRICS_START")
            if len(parts) > 1:
                lyrics_raw = parts[1]
                if "LYRICS_END" in lyrics_raw: 
                    lyrics_raw = lyrics_raw.split("LYRICS_END")[0]
                
                clean_lyrics = lyrics_raw.replace("*", "").strip()
                if clean_lyrics.startswith(":"): clean_lyrics = clean_lyrics[1:].strip()
                
                plan["lyrics"] = clean_lyrics
            
    except Exception as e:
        logger.error(f"Block Parse Error: {e}")
    return plan

def _apply_fade_out(file_path, target_duration):
    fade_duration = 1
    start_fade = max(0, target_duration - fade_duration)
    temp_output = file_path + ".faded.mp3"
    
    cmd = [
        "ffmpeg", "-i", file_path,
        "-t", str(target_duration),
        "-af", f"afade=t=out:st={start_fade}:d={fade_duration}",
        "-y", temp_output
    ]
    
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo)
        os.replace(temp_output, file_path)
        return True
    except Exception:
        logger.error("Fade-out processing failed")
        return False

def _sanitize_audio(original_path):
    """
    Converts input audio to a guaranteed clean WAV file to prevent ComfyUI header errors.
    """
    if not original_path or not os.path.exists(original_path):
        return None
        
    try:
        temp_dir = tempfile.gettempdir()
        temp_wav = os.path.join(temp_dir, f"amina_ref_{uuid.uuid4().hex[:8]}.wav")
        
        # Convert to PCM 16-bit WAV (Universal Compatibility)
        cmd = [
            "ffmpeg", "-i", original_path,
            "-acodec", "pcm_s16le",
            "-ar", "44100", 
            "-ac", "2",
            "-y", temp_wav
        ]
        
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
        logger.debug(f"🧹 Sanitizing audio: {os.path.basename(original_path)} -> WAV")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo)
        
        return temp_wav
    except Exception as e:
        logger.error(f"Audio sanitation failed: {e}")
        return original_path 

def _run_comfy_job(prompt_text, duration, lyrics, filename_override, bpm=120, keyscale="C Major", timesignature="4", ref_audio_path=None, lora_filename=None, lora_strength=0.75):
    if lora_filename:
        lora_filename = os.path.basename(lora_filename)

    real_ref_path = None
    if ref_audio_path:
        real_ref_path = _sanitize_audio(ref_audio_path)

    target_workflow = "ace_workflow_ref.json" if real_ref_path else "ace_workflow.json"
    workflow_path_full = os.path.join(CURRENT_DIR, target_workflow)

    if not os.path.exists(workflow_path_full): 
        logger.error(f"Workflow not found: {target_workflow}")
        return None

    with open(workflow_path_full, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    seed = random.randint(1, 1000000000)
    ref_injected = False
    
    # 1. Clean Lora nodes if not used
    if not lora_filename:
        lora_nodes = [nid for nid, n in workflow.items() if "LoraLoader" in n.get("class_type", "")]
        for lora_id in lora_nodes:
            inputs = workflow[lora_id].get("inputs", {})
            src_model = inputs.get("model")
            src_clip = inputs.get("clip")
            
            # As long as there is a model path, we can bypass the node
            if src_model: 
                for nid, node in workflow.items():
                    if nid == lora_id: continue
                    n_inputs = node.get("inputs", {})
                    for key, val in n_inputs.items():
                        if isinstance(val, list) and len(val) == 2 and val[0] == lora_id:
                            # Re-route model
                            if val[1] == 0: 
                                n_inputs[key] = src_model
                            # Re-route clip (only if the LoRA actually had a clip input)
                            elif val[1] == 1 and src_clip: 
                                n_inputs[key] = src_clip
                del workflow[lora_id]

    # 2. Populate Nodes
    for node_id, node in workflow.items():
        inputs, class_type = node.get("inputs", {}), node.get("class_type", "")
        
        # Mapping to the new ACE 1.5 Node
        if "TextEncodeAceStepAudio" in class_type:
            inputs["tags"] = prompt_text
            inputs["lyrics"] = lyrics if lyrics else ""
            inputs["duration"] = duration
            inputs["bpm"] = bpm
            inputs["timesignature"] = timesignature  
            if keyscale:
                inputs["keyscale"] = keyscale
            
        if "seed" in inputs: 
            if isinstance(inputs["seed"], list):
                source_id = inputs["seed"][0]
                if source_id in workflow: workflow[source_id]["inputs"]["value"] = seed
            else: inputs["seed"] = seed

        # Legacy fallback if using an older node setup
        if "EmptyAceStep" in class_type and "seconds" in inputs:
             inputs["seconds"] = duration

        # --- NEW CONDITIONAL ROUTING & DENOISE LOGIC ---
        if class_type == "ImpactConditionalBranchSelMode":
            # True = Reference Audio Remix, False = Clean Generation
            inputs["cond"] = bool(real_ref_path)
            
        if class_type == "KSampler":
            # Remixes need lower denoise; clean generation needs 1.0
            inputs["denoise"] = 0.55 if real_ref_path else 1.0
        # -----------------------------------------------

        if real_ref_path and not ref_injected:
            if any(x in class_type.lower() for x in ["load", "read", "input"]):
                if "audio" in inputs or "file" in inputs or "path" in inputs:
                     inputs["audio"] = real_ref_path 
                     ref_injected = True
        
        if lora_filename:
            if "LoraLoader" in class_type:
                inputs["lora_name"] = lora_filename
                if "strength_model" in inputs:
                    inputs["strength_model"] = lora_strength
                if "strength_clip" in inputs:
                    inputs["strength_clip"] = lora_strength
    try:
        ws = create_connection(f"ws://{COMFY_SERVER}/ws?clientId={CLIENT_ID}")
        p = {"prompt": workflow, "client_id": CLIENT_ID}
        data = json.dumps(p).encode('utf-8')
        req = urllib.request.Request(f"http://{COMFY_SERVER}/prompt", data=data)
        json.loads(urllib.request.urlopen(req).read())
    except Exception as e:
        logger.error(f"Failed to queue job: {e}")
        return None

    target_dir = COMFY_OUTPUT_AUDIO_DIR if os.path.exists(COMFY_OUTPUT_AUDIO_DIR) else COMFY_OUTPUT_ROOT
    
    while True:
        try:
            out = ws.recv()
            if isinstance(out, str) and 'executing' in out and '"node": null' in out: break
        except Exception: break
    ws.close()

    found_file = None
    for i in range(30):
        try:
            files = [os.path.join(target_dir, f) for f in os.listdir(target_dir) if f.endswith(".mp3")]
            if files:
                newest = max(files, key=os.path.getmtime)
                if time.time() - os.path.getmtime(newest) < 300: 
                    found_file = newest
                    break
        except Exception as e:
            logger.debug(f"mp3 poll attempt {i}: {e}")
        time.sleep(1.0)

    if found_file:
        safe_name = "".join([c for c in filename_override if c.isalnum() or c in (' ', '-', '_', '&', ',', '.')]).strip()
        new_filename = f"{safe_name}.mp3"
        dest_path = os.path.join(AMINA_AUDIO_DIR, new_filename)
        try:
            shutil.move(found_file, dest_path)
            if real_ref_path and real_ref_path != ref_audio_path and os.path.exists(real_ref_path):
                try: os.remove(real_ref_path)
                except Exception: pass
            return dest_path
        except Exception as e:
            logger.error(f"Failed to move generated file: {e}")
            return None
        
    return None
    
async def generate_single_track(style_context: str, track_number: int, total_tracks: int,
                                  artist_names: list, deps: dict,
                                  planned_title: str = None, planned_artist: str = None,
                                  lyrics_density: str = "full") -> dict:
    """Generate a single track for playlist v2. Returns dict with path, title, artist or None on failure.

    Unlike compose_and_play(), this waits for completion and does NOT play the result.
    If planned_title/planned_artist are provided, those are used for the filename
    regardless of what the LLM generates (prevents duplicate names).

    Args:
        lyrics_density: "full" (detailed lyrics), "sparse" (minimal), "none" (instrumental)
    """
    artist_pool = ", ".join(artist_names) if artist_names else "a fictional artist"

    # Adapt lyrics instructions based on density setting
    if lyrics_density == "none":
        lyrics_instructions = """3. **LYRICS**: This is an INSTRUMENTAL track. Do NOT write any lyrics or vocals.
           - Output ONLY the word "instrumental" between LYRICS_START and LYRICS_END.
           - Do NOT include any verse, chorus, hook, or vocal content."""
    elif lyrics_density == "sparse":
        lyrics_instructions = """3. **LYRICS** (Minimal Vocals):
           - Write MINIMAL lyrics — just a short hook or 2-4 repeated phrases. Think ambient vocals, sparse singing.
           - STRICT LIMIT: Maximum 4-6 lines total. Less is more.
           - Use performance tags: e.g., [Hook - whispered], [Chorus - soft].
           - Or write "instrumental" for no lyrics."""
    else:
        lyrics_instructions = """3. **LYRICS** (The Temporal Script):
           - CRITICAL: Lyrics MUST directly relate to the playlist's theme/topic as described in the user request. Every verse should stay on topic. Do NOT write generic lyrics that ignore the requested subject matter.
           - Control the timeline using concise, single-word performance tags: e.g., [Verse 1 - calm], [Chorus - powerful].
           - STRICT LIMIT: Maximum of 16 lines of lyrics total to fit the duration.
           - Maintain strict syllable discipline (6-10 syllables per line).
           - Use UPPERCASE for high intensity/shouting, and (parentheses) for background vocals.
           - Separate every structural section with a blank line.
           - Or write "instrumental" for no lyrics."""

    producer_prompt = [
        {"role": "system", "content": f"""You are an expert Music Producer creating track {track_number} of {total_tracks} for a cohesive playlist.

        ### CONTEXT
        The playlist should have 1-3 consistent artists: {artist_pool}
        Each track should be unique but fit the overall style.

        ### OUTPUT REQUIREMENTS:
        1. **TITLE & ARTIST**: Generate a creative title and pick an artist from: {artist_pool}.
        2. **STYLE** (Global Music Profile):
           - Focus exclusively on: Style/Genre, Emotion/Atmosphere, Instruments, Timbre/Texture, Era, Production Style, and Vocal Characteristics.
           - Use comma-separated tags or rich natural language. Emphasize texture words.
           - Be DETAILED and SPECIFIC — describe the exact sound, instruments, production techniques, vocal style, and atmosphere. Generic one-liners like "chill beats" are not enough.
           - Do NOT include BPM or Key here.
        {lyrics_instructions}
        4. **DURATION**: Target length in seconds (maximum 120).

        ### FORMAT:
        TITLE: <Title>
        ARTIST: <Artist>
        STYLE: <Detailed style, emotion, texture, instruments>
        LYRICS_START:
        [<Section Tag> - <vocal hint>]
        <Line 1>
        <Line 2>
        ...
        LYRICS_END
        DURATION: <Integer>
        BPM: <Integer>
        KEY: <String>
        TIME_SIGNATURE: <String>
        """},
        {"role": "user", "content": style_context}
    ]

    try:
        raw_text = await deps['brain'].chat_text(producer_prompt, inject_persona=False)
        logger.info(f"🎹 PLAYLIST TRACK {track_number}/{total_tracks} RESPONSE:\n{raw_text}")
        plan = parse_block_response(raw_text)

        # Use planned names for filename/metadata if provided (prevents duplicates)
        title = planned_title or plan.get("title", f"Track {track_number}")
        artist = planned_artist or plan.get("artist", artist_names[0] if artist_names else "Amina")
        style = plan.get("style", "")
        lyrics = plan.get("lyrics", "instrumental")
        # Force instrumental when lyrics_density is "none" regardless of LLM output
        if lyrics_density == "none":
            lyrics = "instrumental"
        duration = min(int(plan.get("duration", 120)), 120)

        logger.info(f"🎹 PLAYLIST TRACK {track_number}: {artist} - {title}")

        file_path = await asyncio.to_thread(
            _run_comfy_job,
            prompt_text=style,
            lyrics=lyrics,
            duration=int(duration),
            filename_override=f"{artist} - {title}",
            bpm=int(plan.get("bpm", 120)),
            keyscale=plan.get("keyscale", "C Major"),
            timesignature=str(plan.get("timesignature", "4"))
        )

        if file_path:
            _apply_fade_out(file_path, duration)
            result = {
                "path": file_path, "title": title, "artist": artist,
                "duration": duration, "style": style, "lyrics": lyrics,
                "bpm": int(plan.get("bpm", 120)),
                "key": plan.get("keyscale", ""),
                "time_signature": str(plan.get("timesignature", "4")),
            }
            # Save metadata sidecar JSON alongside the track
            _save_track_metadata(file_path, result)
            return result

        logger.error(f"ComfyUI returned no file for track {track_number}")
        return None

    except Exception as e:
        logger.error(f"Failed to generate track {track_number}: {e}")
        return None


def _get_metadata_dir():
    """Return the centralized song metadata directory (data/song_metadata/)."""
    meta_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "song_metadata")
    os.makedirs(meta_dir, exist_ok=True)
    return meta_dir


def _meta_path_for_track(file_path: str) -> str:
    """Return the metadata file path for a given audio file.

    Uses the audio filename (without extension) as the metadata filename,
    stored in data/song_metadata/ to avoid cluttering the music library.
    """
    basename = os.path.splitext(os.path.basename(file_path))[0]
    return os.path.join(_get_metadata_dir(), basename + ".meta.json")


def _save_track_metadata(file_path: str, metadata: dict):
    """Save track metadata to the centralized metadata directory."""
    try:
        import json
        from datetime import datetime
        meta_path = _meta_path_for_track(file_path)
        save_data = {k: v for k, v in metadata.items() if k != "path"}
        save_data["generated_at"] = datetime.now().isoformat()
        save_data["file"] = os.path.basename(file_path)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(save_data, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved track metadata: {meta_path}")
    except Exception as e:
        logger.warning(f"Failed to save track metadata: {e}")


def _ensure_server_running():
    """Checks if ComfyUI is listening. If not, launches it."""
    url = f"http://{COMFY_SERVER}/system_stats"
    
    # 1. Check if already running
    try:
        urllib.request.urlopen(url, timeout=1)
        return True
    except Exception:
        logger.info("💤 ComfyUI is sleeping. Waking it up...")

    # 2. Launch if dead
    # Adjust this path if your bat file is named differently
    launch_script = os.path.join(COMFY_ROOT, "run_nvidia_gpu.bat") 
    
    if not os.path.exists(launch_script):
        logger.error(f"Could not find launch script: {launch_script}")
        return False

    try:
        # Launch in a new independent console so it survives if Amina restarts
        subprocess.Popen(
            [launch_script], 
            cwd=COMFY_ROOT,
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        
        # 3. Wait for startup (Poll up to 30s)
        logger.info("⏳ Waiting for ComfyUI to boot...")
        for _ in range(30):
            try:
                urllib.request.urlopen(url, timeout=1)
                logger.info("✅ ComfyUI is Ready!")
                time.sleep(2) # Give it a moment to settle
                return True
            except Exception:
                time.sleep(1)
                
        logger.error("ComfyUI launched but failed to respond in time.")
        return False
        
    except Exception as e:
        logger.error(f"Failed to launch ComfyUI: {e}")
        return False