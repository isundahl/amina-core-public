import os
import json
import re
import yt_dlp

# CONFIG
LIBRARY_PATH = r"C:\Users\Ian\Music"
INDEX_PATH = os.path.join(LIBRARY_PATH, "library_index.json")

print(f"🧹 AMINA LIBRARY JANITOR (V3 - Crash Proof)")
print(f"Scanning: {LIBRARY_PATH}")

def get_yt_metadata(vid_id):
    try:
        # Use Android client for fast metadata fetching
        opts = {'quiet': True, 'no_warnings': True, 'extractor_args': {'youtube': {'player_client': ['android']}}}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(vid_id, download=False)
            return info.get('title'), info.get('uploader') or info.get('artist')
    except: return None, None

def clean_text(text):
    if not text: return ""
    # Remove marketing junk
    garbage = [r'\(official video\)', r'\(official audio\)', r'\(lyrics\)', r'\[official video\]', r'official video', r'lyric video']
    for g in garbage: text = re.sub(g, '', text, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', text).strip()

def run_cleanup():
    if not os.path.exists(LIBRARY_PATH): return

    files_on_disk = [f for f in os.listdir(LIBRARY_PATH) if f.endswith(".mp3")]
    new_library_list = []
    
    print(f"🔍 Found {len(files_on_disk)} files. Cleaning...")

    for f in files_on_disk:
        current_path = os.path.join(LIBRARY_PATH, f)
        final_filename = f
        display_title = f.rsplit('.', 1)[0]
        
        # PATTERN 1: Just an ID (e.g. kDo2SiW3JHU.mp3)
        match_id = re.match(r'^([a-zA-Z0-9_-]{11})\.mp3$', f)
        
        # PATTERN 2: Already Renamed but maybe messy (e.g. kDo2SiW3JHU - Song.mp3)
        match_renamed = re.match(r'^([a-zA-Z0-9_-]{11})\s+-\s+(.*)\.mp3$', f)
        
        vid_id = None
        existing_map = {}
        if os.path.exists(INDEX_PATH):
            try:
                with open(INDEX_PATH, 'r') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        for e in data: existing_map[e['filename']] = e
            except: pass
        if match_id:
            vid_id = match_id.group(1)
            print(f"⚡ Processing ID: {vid_id}")
        elif match_renamed:
            # Optional: You can force it to re-check "messy" names if you want
            # vid_id = match_renamed.group(1) 
            pass

        if vid_id:
            # 1. LOAD EXISTING DATA TO PRESERVE TAGS
            title, artist = get_yt_metadata(vid_id)
            if title:
                c_title = clean_text(title)
                c_artist = clean_text(artist)
                
                # Construct: ID - Artist - Title (Avoid duplication)
                clean_name = c_title
                if c_artist and c_artist.lower() not in c_title.lower():
                    clean_name = f"{c_artist} - {c_title}"
                
                # Windows Safe Name
                clean_name = re.sub(r'[<>:"/\\|?*]', '', clean_name).strip()
                new_name = f"{vid_id} - {clean_name}.mp3"
                
                if new_name != f:
                    try:
                        os.rename(current_path, os.path.join(LIBRARY_PATH, new_name))
                        print(f"  ✅ Renamed: {new_name}")
                        final_filename = new_name
                        current_path = os.path.join(LIBRARY_PATH, new_name)
                        display_title = clean_name
                    except Exception as e:
                        print(f"  ❌ Rename Error: {e}")

        # 2. BUILD ENTRY (PRESERVING METADATA)
        existing_entry = existing_map.get(final_filename, {})
        saved_desc = existing_entry.get('description', "")
        
        entry = {
            "filename": final_filename,
            "path": current_path,
            "title": display_title.replace('_', ' ').title(),
            "description": saved_desc, 
            "size": os.path.getsize(current_path)
        }
        new_library_list.append(entry)

    # WRITE FRESH INDEX (List Format)
    with open(INDEX_PATH, 'w') as f:
        json.dump(new_library_list, f, indent=2)
    print("💾 Index Rebuilt.")

if __name__ == "__main__":
    run_cleanup()