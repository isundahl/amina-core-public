import json
import os
import time
import re
import sys
import asyncio
import subprocess

# 1. PATH SETUP (To find src.brain)
current_script = os.path.abspath(__file__)
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(current_script)))
sys.path.append(root_dir)

from src.brain.llm_client import AsyncLlamaCPP

# === CONFIG ===
LIBRARY_PATH = r"C:\Users\Ian\Music"
INDEX_PATH = os.path.join(LIBRARY_PATH, "library_index.json")

# MATCH YOUR MAIN SERVICE CONFIG
MODEL_PATH = r"C:\Users\Ian\Desktop\amina-core\data\Huihui-Qwen3-4B-Instruct-2507-abliterated.Q8_0.gguf"

# LOCATE FFPROBE
FFPROBE_PATH = os.path.join(root_dir, "ffprobe.exe")
if not os.path.exists(FFPROBE_PATH): FFPROBE_PATH = "ffprobe"

print(f"🎓 AMINA SCHOLAR: Librarian Service (V7 - Direct Brain)")
print(f"Target: {LIBRARY_PATH}")
print(f"Model: {os.path.basename(MODEL_PATH)}")

processed_session = set()

def get_audio_metadata(filepath):
    """Uses ffprobe to read internal ID3 tags (Artist/Title)."""
    try:
        cmd = [
            FFPROBE_PATH, "-v", "quiet", "-print_format", "json", 
            "-show_format", "-show_streams", filepath
        ]
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', startupinfo=startupinfo)
        data = json.loads(result.stdout)
        
        tags = data.get('format', {}).get('tags', {})
        artist = tags.get('artist', '') or tags.get('ARTIST', '')
        title = tags.get('title', '') or tags.get('TITLE', '')
        return artist.strip(), title.strip()
    except Exception:
        return "", ""

def clean_filename(text):
    clean = re.sub(r'[<>:"/\\|?*]', '', text)
    return clean.strip().strip('.')

def is_file_clean(filename, description):
    if filename in processed_session: return True
    # If description has the "4 Pillars" format, it's clean.
    # We look for commas to imply it has multiple tags.
    if not description or len(description) < 10 or "," not in description: return False
    
    if "Unknown" in filename or "Artist Name" in filename: return False
    return True

async def analyze_track(brain, filename, current_title, id3_artist, id3_title):
    # THE SPOTIFY-SWAG PROMPT
    system = """You are a music database tagger. Output JSON ONLY.
    Schema:
    {
      "artist": "string",
      "title": "string",
      "tags": "string"
    }"""
    
    user = f"""
    Analyze this file: '{filename}'
    Metadata: {id3_artist} - {id3_title}
    
    TASK:
    1. Identify best Artist & Title (Fix typos/formatting).
    2. TAGS: Generate a comma-separated list of keywords for these 4 categories:
       - GENRE (e.g. House, Pop, Rock)
       - MOOD (e.g. Chill, Hype, Dark, Happy)
       - ERA (e.g. 2010s, 90s, 2020s)
       - ENERGY (Low, Mid, High)
       
    EXAMPLE TAGS: "Electro House, Energetic, 2010s, High Energy"
    """
    
    response = await brain.chat_text([
        {"role": "system", "content": system},
        {"role": "user", "content": user}
    ])
    return response

async def run_scholar():
    # 1. INIT BRAIN
    print("🧠 Initializing Llama Engine (Scholar Mode)...")
    brain = AsyncLlamaCPP(
        model_path=MODEL_PATH,
        chat_format="chatml",
        n_ctx=4096,      # Lower context is fine for tagging
        n_gpu_layers=-1, # Use that 5090 power
        temperature=0.1, # Strict output
        verbose=False
    )
    print("✅ Brain Loaded.")

    while True:
        # Load Index
        if not os.path.exists(INDEX_PATH):
            await asyncio.sleep(2)
            continue

        try:
            with open(INDEX_PATH, 'r') as f: 
                library = json.load(f)
                if isinstance(library, dict): library = list(library.values())
        except:
            await asyncio.sleep(2)
            continue
            
        student_idx = -1
        
        # FIND CANDIDATE (First file missing strict tags)
        for i, entry in enumerate(library):
            fname = entry.get('filename', '')
            desc = entry.get('description', '')
            
            # Check if it needs processing
            if is_file_clean(fname, desc):
                continue
            
            student_idx = i
            break
        
        if student_idx == -1:
            print("✅ Library Fully Indexed & Tagged. Sleeping (1 min)...")
            await asyncio.sleep(60)
            continue
            
        student = library[student_idx]
        old_path = student['path']
        fname = student['filename']
        
        processed_session.add(fname)
        
        print(f"\n🎧 Processing: '{fname}'...")
        
        # A. Get Truth
        real_artist, real_title = get_audio_metadata(old_path)
        
        # B. Ask Brain
        raw_response = await analyze_track(brain, fname, student['title'], real_artist, real_title)
        
        try:
            # Sanitize JSON (Brain sometimes adds markdown)
            clean_json = raw_response.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_json)
            
            artist = data.get('artist', 'Unknown').strip()
            title = data.get('title', 'Unknown').strip()
            tags = data.get('tags', '').strip()
            
            # Fallbacks
            if (artist == "Unknown" or artist == "Artist Name") and real_artist: artist = real_artist
            if (title == "Unknown" or title == "Title Name") and real_title: title = real_title

            # C. Rename File (Hygiene)
            new_name = fname # Default to no change
            if artist != "Unknown" and title != "Unknown":
                # Check if it's a YouTube ID style
                vid_id = ""
                match_id = re.match(r'^([a-zA-Z0-9_-]{11})\s*-', fname)
                if match_id: vid_id = match_id.group(1)
                
                if vid_id: new_name = f"{vid_id} - {artist} - {title}.mp3"
                else: new_name = f"{artist} - {title}.mp3"
                
                new_name = clean_filename(new_name)
                
                if new_name != fname:
                    new_path = os.path.join(LIBRARY_PATH, new_name)
                    if not os.path.exists(new_path):
                        try:
                            os.rename(old_path, new_path)
                            print(f"   ✨ Renamed: {new_name}")
                            student['filename'] = new_name
                            student['path'] = new_path
                            student['title'] = title
                            processed_session.add(new_name)
                        except Exception as e:
                            print(f"   ❌ Rename Failed: {e}")

            # D. Update Tags (Intelligence)
            if tags:
                student['description'] = tags
                print(f"   📝 Tags: {tags}")
                
            library[student_idx] = student
            with open(INDEX_PATH, 'w') as f: json.dump(library, f, indent=2)

        except json.JSONDecodeError:
            print(f"   ❌ JSON Fail: {raw_response}")
            
        await asyncio.sleep(0.1)

if __name__ == "__main__":
    asyncio.run(run_scholar())