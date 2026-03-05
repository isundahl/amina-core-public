# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I didn't get a chance to run the image model yet. Can you set up a new version of the "vision mode" for me please? I want it to be based on persona plex.. Selecting this mode would unload the regular brain + TTS + STT and then load persona plex. Then it would unload it when you are done. (DONE — V1 integration built, see below for venv setup)

I am trying to download the requirements to run persona plex now under the models folder. Gemini said I had to do this:

# 1. Clone the PersonaPlex repository
git clone https://github.com/NVIDIA/personaplex.git
cd personaplex

# 2. Create and activate a fresh Python virtual environment
python -m venv venv
source venv/bin/activate  # On Windows, use: venv\Scripts\activate

winget install Rustlang.Rustup

#Install Python 3.11 or 3.12 from python.org.

#Delete your broken virtual environment:

rmdir /s /q C:\Users\Ian\Desktop\amina-core\venv


#Recreate it using the stable Python version:

py -3.12 -m venv venv

# Activate and install:

venv\Scripts\activate

# 3. Install the core Moshi engine and dependencies

pip install -e moshi/

But I don't want to uninstall my python, I'll have to set up a seperate new virtual environment. I am at that step. I installed the repo and rust though.

---

## PersonaPlex Integration Status (Claude Code, 2026-03-04)

**V1 framework is built!** Here's what's done and what you need to do:

### What's Built:
- **Voice mode toggle** on the Vision page (/vision) — click "Voice" in the mode bar
- **PersonaPlex subprocess manager** (src/tools/personaplex_manager.py) — launches PersonaPlex as a separate process
- **WebSocket proxy** at /ws/personaplex — forwards audio/text between browser and PersonaPlex
- **VRAM management** — launching PersonaPlex automatically unloads brain + TTS first (~16GB VRAM needed for 7B model)
- **Voice selector** with all 18 voices (NATF0-3, NATM0-3, VARF0-4, VARM0-4)
- **Persona prompt** customization (text prompt for PersonaPlex's behavior)

### What You Need to Do (Venv Setup):

PersonaPlex **cannot** share Amina's venv — hard dependency conflicts (torch <2.5, numpy <2.2, safetensors <0.5). Here's the setup for a separate venv:

```bash
cd C:\Users\Ian\Desktop\amina-core\models\personaplex

# Create a separate venv using Python 3.12 (you already have it)
py -3.12 -m venv venv

# Activate it
venv\Scripts\activate

# Install PyTorch with CUDA (cu130 for RTX 5090)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130

# Install PersonaPlex moshi package
pip install -e moshi/

# Set your HuggingFace token (you need to accept the model license first)
# Go to: https://huggingface.co/nvidia/personaplex-7b-v1 and click "Agree"
# Then set: set HF_TOKEN=your_token_here (or add to .env)
```

After setup, the Voice mode on the Vision page will work:
1. Go to /vision
2. Click "Voice" in the mode bar
3. Click "Launch PersonaPlex" (this will unload the brain and start PersonaPlex)
4. Wait for it to load (~1 min first time, downloads model from HuggingFace)
5. Click "Start Talking" — full duplex voice conversation!
6. When done, click "Stop PersonaPlex" to free VRAM and reload brain

### Known Limitations (V1):
- **Audio playback not working yet** — PersonaPlex sends Opus audio but browsers can't decode raw Opus frames without a container. Text responses display fine. V2 will add a WASM Opus decoder.
- **Single session** — PersonaPlex has an internal lock, only one conversation at a time
- **No Amina personality** — PersonaPlex is a separate model, not Amina. It uses its own voices and prompts.

### Dependency Conflict Details:
| Package | PersonaPlex Needs | Amina Has | Conflict |
|---|---|---|---|
| torch | <2.5 | 2.11.0+cu130 | Yes (RTX 5090 needs nightly) |
| numpy | <2.2 | 2.3.2 | Yes |
| safetensors | <0.5 | 0.7.0 | Yes |
| huggingface-hub | <0.25 | 0.36.2 | Yes |
| einops | ==0.7 | 0.8.2 | Yes |

This is why we use a subprocess with a separate venv instead of in-process loading.