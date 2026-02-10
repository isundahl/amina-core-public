import os
import sys
import shutil
import subprocess

print("--- 1. SETTING UP ENVIRONMENT ---")

# A. DEFINE PATHS
# We look for the 'venv/Scripts' folder where you pasted node.exe
# Structure: amina-core/scripts/debug_dl.py -> ../venv/Scripts
current_dir = os.path.dirname(os.path.abspath(__file__))
venv_scripts = os.path.join(os.path.dirname(current_dir), "venv", "Scripts")

# B. INJECT INTO PATH (BEFORE importing yt-dlp)
# We force this folder to the VERY FRONT of the system path
os.environ["PATH"] = venv_scripts + os.pathsep + os.environ["PATH"]
print(f"🔍 Added to PATH: {venv_scripts}")

# C. VERIFY NODE IS RUNNABLE
# We ask the system: "If I type 'node', what runs?"
node_path = shutil.which("node")
print(f"🔍 System found Node at: {node_path}")

if node_path:
    try:
        # We actually run it to make sure it's not a ghost
        version = subprocess.check_output([node_path, "-v"], text=True).strip()
        print(f"✅ Node is ALIVE and RESPONDING. Version: {version}")
    except Exception as e:
        print(f"❌ Node was found but CRASHED: {e}")
        sys.exit(1)
else:
    print("❌ CRITICAL: Python cannot find node.exe. Is it definitely in 'amina-core/venv/Scripts'?")
    sys.exit(1)

print("\n--- 2. IMPORTING DOWNLOADER (NOW WITH NODE) ---")
import yt_dlp  # <--- WE IMPORT THIS ONLY AFTER THE PATH IS FIXED

URL = "https://www.youtube.com/watch?v=ukgluvJpL4U" 
SAVE_PATH = "test_download.mp3"

if os.path.exists(SAVE_PATH):
    os.remove(SAVE_PATH)

opts = {
    'format': 'bestaudio/best',
    'verbose': True,
    'quiet': False,
    'outtmpl': 'test_download.%(ext)s',
    'postprocessors': [{'key': 'FFmpegExtractAudio','preferredcodec': 'mp3','preferredquality': '192'}],
    'nocheckcertificate': True,
    'no_warnings': False,
}

try:
    print(f"🚀 Starting Download: {URL}")
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([URL])
        
    print("\n--- CHECKING FILE SYSTEM ---")
    if os.path.exists(SAVE_PATH) and os.path.getsize(SAVE_PATH) > 1000:
        print(f"✅ SUCCESS! File exists. Size: {os.path.getsize(SAVE_PATH)} bytes")
    else:
        print("❌ FAILURE! File missing.")

except Exception as e:
    print(f"\n💥 CRITICAL ERROR: {e}")