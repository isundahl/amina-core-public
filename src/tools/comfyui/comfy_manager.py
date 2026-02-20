import json
import urllib.request
import urllib.error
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
COMFY_SERVER = "127.0.0.1:8188"
CLIENT_ID = str(uuid.uuid4())
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

# PATHS
COMFY_ROOT = os.path.join(CURRENT_DIR, "ComfyUI_windows_portable")
COMFY_OUTPUT_AUDIO_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "output", "audio")
COMFY_OUTPUT_ROOT = os.path.join(COMFY_ROOT, "ComfyUI", "output")
LORA_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "models", "loras")
MUSIC_LIB_ROOT = r"C:\Users\Ian\Music"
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
    logger.info(f"🎹 Interceptor recieved: '{user_text}'")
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

async def compose_and_play(full_context_str: str, deps: dict, source: str = "voice", locked_assets: dict = None, force_menu: bool = False):
    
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
        You are an expert Music Producer.
        
        ### OUTPUT REQUIREMENTS:
        1. **STYLE**: 
           - Must be a comma-separated string optimized for audio generation models (e.g., MusicGen).
           - Structure: [Main Genre], [Sub-Genre], [BPM] bpm, [Mood/Atmosphere], [Specific Instruments], [Production Keywords].
           - *Production Keywords to use:* "high fidelity, studio master, clear mix, wide stereo, 4k audio".
        2. **LYRICS**: Write between 1 and 8 lines of lyrics seperated with up to 4 structure tags [Verse], [Chorus], [Bridge].
                       Or just write instrumental or none for no lyrics. 
        3. **DURATION**: Maximum is 120 and 120 is the default.
        
        ### FORMAT:
        TITLE: <Title>
        ARTIST: <Artist>
        STYLE: <Genre/Vibe first, then detailed instrumentation>
        LYRICS_START:
        [Verse]
        ...
        [Chorus]
        ...
        LYRICS_END
        DURATION:
        HYPE: <Short Intro>
        """},
        {"role": "user", "content": full_context_str}
    ]

    try:
        raw_text = await deps['brain'].chat_text(producer_prompt)
        logger.info(f"🎹 RAW PRODUCER RESPONSE: \n{raw_text}") # Add this line
        plan = parse_block_response(raw_text)
        
        title = plan.get("title", "Untitled")
        artist = plan.get("artist", "Amina")
        style = plan.get("style", "")
        lyrics = plan.get("lyrics", "instrumental")
        hype = plan.get("hype_intro", f"Cooking up {title}.")
        duration = min(int(plan.get("duration", 125)), 125)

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
                duration=float(duration), 
                filename_override=f"{artist} - {title}",
                ref_audio_path=ref_path,
                lora_filename=lora_file,
                lora_strength=0.75
            ))
            
            # 2. Prepare Short Hype (Max 1 sentence)
            final_hype = hype
            if final_hype and "." in final_hype:
                final_hype = final_hype.split('.')[0] + "."
            

            # 3. Speak (While job runs in background)
            if final_hype:
                await deps['router'].dispatch(final_hype, mode=source)
            
            # 4. Wait for the result
            file_path = await generation_task
            
            if file_path:
                _apply_fade_out(file_path, duration)
                await deps['router'].dispatch(f"Track ready. Playing '{title}'.", mode=source)
                track_name = os.path.basename(file_path)
                url = await asyncio.to_thread(deps['music'].play, f"local:Amina Generations/{track_name}", source)
                
                if url:
                    # Send the "Show Player & Download" signal to the browser
                    from src.interface.server import broadcast_event
                    await broadcast_event({"type": "play_url", "url": url})
                # ==============================================
            else:
                await deps['router'].dispatch("Studio error.", mode=source)


        # Launch background task and return immediately
        asyncio.create_task(_production_task())
        return

    except Exception as e:
        logger.error(f"Producer failed: {e}")
        return "Failed to start producer."
        
def parse_block_response(text):
    plan = {
        "title": "Untitled", "artist": "Amina", "style": "",
        "reference_song": None, "reference_artist": None, "lora": None,
        "duration": 120, "hype_intro": None, "lyrics": None
    }
    
    try:
        # --- NEW: Aggressive Cleaner ---
        # Strips Markdown (*, _, ") to prevent Audio Model confusion
        def clean(val):
            if not val: return ""
            # Remove * (bold/italic), _ (underscore), and surrounding quotes
            val = val.replace("*", "").replace("_", " ").strip()
            return val.strip('"')

        # 1. Parse Metadata
        title_match = re.search(r"TITLE[:\s\*]+(.*)", text, re.IGNORECASE)
        if title_match: plan["title"] = clean(title_match.group(1))
        
        artist_match = re.search(r"ARTIST[:\s\*]+(.*)", text, re.IGNORECASE)
        if artist_match: plan["artist"] = clean(artist_match.group(1))
        
        dur_match = re.search(r"DURATION:\s*(\d+)", text, re.IGNORECASE)
        if dur_match: plan["duration"] = int(dur_match.group(1))
        
        # 2. Parse Style (The Top Box in ComfyUI)
        style_match = re.search(r"STYLE[:\s\*]+(.*)", text, re.IGNORECASE)
        if style_match: 
            plan["style"] = clean(style_match.group(1))
            plan["hype_intro"] = clean(style_match.group(1))
        
        hype_match = re.search(r"HYPE:\s*(.*)", text, re.IGNORECASE)
        if hype_match: plan["hype_intro"] = clean(hype_match.group(1))
        
        # 3. Parse Lyrics (The Bottom Box in ComfyUI)
        # We look for the explicit block tags the LLM generates
        if "LYRICS_START" in text:
            parts = text.split("LYRICS_START")
            if len(parts) > 1:
                # Everything after START
                lyrics_raw = parts[1]
                # Stop at END tag if present
                if "LYRICS_END" in lyrics_raw: 
                    lyrics_raw = lyrics_raw.split("LYRICS_END")[0]
                
                # Clean up but PRESERVE newlines for structure (Verse/Chorus)
                clean_lyrics = lyrics_raw.replace("*", "").strip()
                # Remove leading colon if the LLM did "LYRICS_START: [Verse]"
                if clean_lyrics.startswith(":"): clean_lyrics = clean_lyrics[1:].strip()
                
                plan["lyrics"] = clean_lyrics
            
    except Exception as e:
        logger.error(f"Block Parse Error: {e}")
    return plan

def _apply_fade_out(file_path, target_duration):
    fade_duration = 5 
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

def _run_comfy_job(prompt_text, duration, lyrics, filename_override, ref_audio_path=None, lora_filename=None, lora_strength=0.75):
    # Ensure lora_filename is just the basename if the workflow expects that
    if lora_filename:
        lora_filename = os.path.basename(lora_filename)

    # --- NEW: SANITIZE AUDIO ---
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
            if src_model and src_clip:
                for nid, node in workflow.items():
                    if nid == lora_id: continue
                    n_inputs = node.get("inputs", {})
                    for key, val in n_inputs.items():
                        if isinstance(val, list) and len(val) == 2 and val[0] == lora_id:
                            if val[1] == 0: n_inputs[key] = src_model
                            elif val[1] == 1: n_inputs[key] = src_clip
                del workflow[lora_id]

    # 2. Populate Nodes
    for node_id, node in workflow.items():
        inputs, class_type = node.get("inputs", {}), node.get("class_type", "")
        
        if "TextEncodeAceStepAudio" in class_type:
            inputs["tags"] = prompt_text
            inputs["lyrics"] = lyrics if lyrics else ""
            
        if "seed" in inputs: 
            if isinstance(inputs["seed"], list):
                source_id = inputs["seed"][0]
                if source_id in workflow: workflow[source_id]["inputs"]["value"] = seed
            else: inputs["seed"] = seed

        if "EmptyAceStep" in class_type and "seconds" in inputs:
             inputs["seconds"] = duration

        if real_ref_path and not ref_injected:
            if any(x in class_type.lower() for x in ["load", "read", "input"]):
                if "audio" in inputs or "file" in inputs or "path" in inputs:
                     inputs["audio"] = real_ref_path 
                     ref_injected = True
        
        if lora_filename:
            if "LoraLoader" in class_type:
                inputs["lora_name"] = lora_filename
                inputs["strength_model"] = lora_strength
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
        except Exception: pass
        time.sleep(1.0)

    if found_file:
        safe_name = "".join([c for c in filename_override if c.isalnum() or c in (' ', '-', '_', '&', ',', '.')]).strip()
        new_filename = f"{safe_name}.mp3"
        dest_path = os.path.join(AMINA_AUDIO_DIR, new_filename)
        try:
            shutil.move(found_file, dest_path)
            # Clean up temp wav
            if real_ref_path and real_ref_path != ref_audio_path and os.path.exists(real_ref_path):
                try: os.remove(real_ref_path)
                except Exception: pass
            return dest_path
        except Exception as e:
            logger.error(f"Failed to move generated file: {e}")
            return None
        
    return None
    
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