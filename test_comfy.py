import json
import urllib.request
import urllib.error
import random
import uuid
import os
import shutil
import time
import asyncio
import logging
from websocket import create_connection 

logger = logging.getLogger("Amina.MediaManager")

# --- CONFIGURATION ---
COMFY_SERVER = "127.0.0.1:8188"
CLIENT_ID = str(uuid.uuid4())
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
WORKFLOW_PATH = os.path.join(CURRENT_DIR, "ace_workflow.json")

# PATHS
COMFY_ROOT = os.path.join(CURRENT_DIR, "ComfyUI_windows_portable")
COMFY_OUTPUT_AUDIO_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "output", "audio")
COMFY_OUTPUT_ROOT = os.path.join(COMFY_ROOT, "ComfyUI", "output")

# FOLDER STRUCTURE
MUSIC_LIB_ROOT = r"C:\Users\Ian\Music"
AMINA_AUDIO_DIR = os.path.join(MUSIC_LIB_ROOT, "Amina Generations")
os.makedirs(AMINA_AUDIO_DIR, exist_ok=True)

# --- THE PRODUCER AGENT ---
async def compose_and_play(full_context_str: str, deps: dict, source: str = "voice"):
    """
    Receives FULL CONTEXT to fuel the creative expansion.
    """
    
    # 1. ACKNOWLEDGE (FIXED: Generic confirmation only, no echoing)
    asyncio.create_task(deps['router'].dispatch("Spinning up the studio...", mode=source))
    
    # 2. THE BRAINSTORM
    producer_prompt = [
        {"role": "system", "content": """
        You are an expert Music Producer. 
        Your goal is to take the user's idea and expand it into a rich, detailed audio prompt.

        ### CREATIVE GUIDELINES:
        1. **THE SEED:** Start with the user's specific request (genre, topic, specific instruments). This is your foundation.
        2. **THE ATMOSPHERE (Expand Here):** If the user gave a simple prompt (e.g., "sad song"), YOU must paint the rest of the picture. Describe the room tone, the specific reverb textures, the background ambience (rain, city noise, vinyl crackle), and the emotional color.
        3. **FIDELITY:** Respect the era/vibe. If they ask for "vintage", describe tape saturation and mono recording. If they ask for "modern", describe wide stereo imaging and crisp mastering.
        4. **LYRICS:** - If the user provided lyrics, use them exactly.
           - If they requested a topic, write 8-12 lines of creative, rhythmic lyrics (Verse/Chorus structure).
           - If they asked for instrumental, set lyrics to null.
        5. **DURATION:** Choose a duration (10s - 240s) appropriate for the genre.

        INPUT CONTEXT:
        User's raw request and Amina's intended response.

        OUTPUT JSON ONLY:
        {
          "title": "Creative Song Title",
          "style": "The detailed, expanded audio prompt string.",
          "lyrics": "Lyrics string" OR null,
          "duration": Integer (seconds),
          "hype_intro": "A short, natural sentence announcing the track to the user."
        }
        """},
        {"role": "user", "content": full_context_str}
    ]
    
    try:
        raw_json = await deps['brain'].chat_text(producer_prompt)
        plan = json.loads(sanitize_json(raw_json))
    except Exception as e:
        logger.error(f"Producer Brain Failed: {e}")
        plan = {
            "title": f"Track_{int(time.time())}", 
            "style": "High fidelity audio generation", 
            "lyrics": None, 
            "duration": 140,
            "hype_intro": "Generating your track now."
        }

    # 3. PARALLEL EXECUTION
    title = plan.get("title", "Untitled")
    style = plan.get("style", "")
    lyrics = plan.get("lyrics")
    duration = int(plan.get("duration", 140))
    hype = plan.get("hype_intro", f"Cooking up {title}.")
    
    # --- TYPE SAFETY ---
    if isinstance(lyrics, list): lyrics = "\n".join(lyrics)
    if isinstance(style, list): style = ", ".join(style)

    # VISIBILITY
    print(f"\n[UME] 🎹 FINAL PROMPT ({duration}s):\n{style}\n")
    print(f"[UME] 🎤 LYRICS:\n{lyrics if lyrics else '(Instrumental)'}\n")
    
    # A. Speak
    asyncio.create_task(deps['router'].dispatch(f"{hype}", mode=source))
    
    # B. Work
    file_path = await asyncio.to_thread(
        _run_comfy_job, 
        prompt_text=style, 
        lyrics=lyrics, 
        duration=float(duration), 
        filename_override=title
    )
    
    # 4. PLAY
    if file_path:
        filename = os.path.basename(file_path)
        relative_path = os.path.join("Amina Generations", filename)
        
        await deps['router'].dispatch(f"Render complete. Playing '{title}'.", mode=source)
        await asyncio.to_thread(deps['music'].play, f"local:{relative_path}")
        return f"Created {filename}"
    else:
        await deps['router'].dispatch("Studio error. The render failed.", mode=source)
        return "Failed"

# --- INTERNAL WORKER ---
def _run_comfy_job(prompt_text, duration, lyrics, filename_override):
    if not os.path.exists(WORKFLOW_PATH): return None
    
    with open(WORKFLOW_PATH, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    seed = random.randint(1, 1000000000)
    
    # Safety
    if isinstance(lyrics, list): lyrics = "\n".join(lyrics)
    if isinstance(prompt_text, list): prompt_text = ", ".join(prompt_text)
    
    prompt_injected = False
    for node_id, node in workflow.items():
        inputs = node.get("inputs", {})
        class_type = node.get("class_type", "")
        
        if "TextEncodeAceStepAudio" in class_type:
            if "tags" in inputs: inputs["tags"] = prompt_text; prompt_injected = True
            if "lyrics" in inputs: inputs["lyrics"] = lyrics if lyrics else ""

        if not prompt_injected and ("prompt" in inputs or "text" in inputs):
             if "prompt" in inputs: inputs["prompt"] = prompt_text
             elif "text" in inputs: inputs["text"] = prompt_text
        
        if "seed" in inputs: inputs["seed"] = seed
        if "EmptyAceStep" in class_type and "seconds" in inputs:
             if not isinstance(inputs["seconds"], list): inputs["seconds"] = duration

    try:
        ws = create_connection(f"ws://{COMFY_SERVER}/ws?clientId={CLIENT_ID}")
        p = {"prompt": workflow, "client_id": CLIENT_ID}
        data = json.dumps(p).encode('utf-8')
        req = urllib.request.Request(f"http://{COMFY_SERVER}/prompt", data=data)
        json.loads(urllib.request.urlopen(req).read())
    except: return None

    # Wait
    target_dir = COMFY_OUTPUT_AUDIO_DIR if os.path.exists(COMFY_OUTPUT_AUDIO_DIR) else COMFY_OUTPUT_ROOT
    while True:
        try:
            out = ws.recv()
            if isinstance(out, str) and 'executing' in out and '"node": null' in out: break
        except: break
    ws.close()

    # Scan (Buffer for generation)
    found_file = None
    # Buffer = (Duration * 1.5) + 30s overhead
    scan_buffer = int(duration * 1.5) + 30
    
    for _ in range(10):
        try:
            files = [os.path.join(target_dir, f) for f in os.listdir(target_dir) if f.endswith(".mp3")]
            if files:
                newest = max(files, key=os.path.getmtime)
                if time.time() - os.path.getmtime(newest) < scan_buffer: 
                    found_file = newest
                    break
        except: pass
        time.sleep(1.0)

    if found_file:
        safe_name = "".join([c for c in filename_override if c.isalnum() or c in (' ', '-', '_')]).strip()
        new_filename = f"{safe_name}.mp3"
        dest_path = os.path.join(AMINA_AUDIO_DIR, new_filename)
        try:
            shutil.move(found_file, dest_path)
            return dest_path
        except: return None
    return None

def sanitize_json(raw_str):
    try:
        start = raw_str.find('{'); end = raw_str.rfind('}')
        if start != -1 and end != -1: return raw_str[start:end+1]
        return raw_str
    except: return raw_str