# Amina Core

> **Local, Multi-Modal, Asynchronous AI Assistant**

Amina is a "Jarvis-class" voice assistant designed for low-latency, fully local interaction on gaming/workstation hardware. She operates on a continuous async event loop — listening, reasoning, and managing tools in parallel without blocking.

---

## Architecture

Amina replaces the standard request-response cycle with a continuous **event loop**:

- **Brain (llama-cpp-python):** Runs GGUF models locally. Produces inline tags (`[MUSIC]`, `[SEARCH]`, `[SCHEDULE]`, ...) for tool dispatch. Supports vision via multimodal mmproj files.
- **Ears (faster-whisper + Silero VAD):** Non-blocking microphone listener. Hardware VAD detects speech endpoints with ~10ms precision.
- **Voice (OmniVoice):** Separate TTS microservice (port 8998). Zero-shot voice cloning from a reference WAV. ~150ms first-audio latency.
- **Output Router:** Dispatches to TTS (voice), WebSocket (UI cards), or SMTP (email reply) based on context.
- **Memory (Tri-Store):** Short-term ring buffer → Episodic journal (semantic search) → Semantic profile (self-correcting facts).

### Tool Tags

The LLM emits structured inline tags that trigger background tools while Amina speaks immediately:

| Tag | Tool |
|-----|------|
| `[MUSIC]` | yt-dlp music player |
| `[SEARCH]` | Brave Search API |
| `[SCHEDULE]` | Async scheduler (also autonomous wake scheduling) |
| `[COMPOSER]` | ACE-Step music composer |
| `[IMAGE]` | ComfyUI image generation |
| `[ATMOSPHERE]` | Philips Hue lighting control |
| `[EMAIL]` | IMAP/SMTP email draft + send |

---

## Hardware Requirements

- **GPU:** NVIDIA RTX 3090 or newer (8+ GB VRAM). RTX 5090 / Blackwell (sm_120) fully supported.
- **CUDA:** 12.8+ toolkit required for STT (ctranslate2). CUDA 13.x driver OK with 12.8 toolkit installed alongside.
- **RAM:** 32 GB+ recommended (models stay loaded).
- **OS:** Windows 10/11. Linux should work but is untested.

---

## Features

- **Fast-Pass Latency:** Spoken reply fires immediately; tools run concurrently in the background.
- **Multi-User:** Per-user sessions, memory, and microservice ownership (Ian, Maia, and a default user tested simultaneously).
- **Autonomous Messaging:** Amina schedules her own wake-ups and sends Telegram messages when she has something to say.
- **Story Mode:** Interactive illustrated stories — LLM plots chapters, ComfyUI generates per-chapter images asynchronously.
- **Vision:** Proactive camera observation with periodic voice commentary (optional, VRAM-shared).
- **Privacy First:** 100% local. Nothing leaves the machine except optional Email/Search/Telegram.

---

## Setup

See **[SETUP.md](SETUP.md)** for the full step-by-step installation guide.

**Quick summary:**
1. Python 3.13 venv + `pip install -r src/requirements.txt`
2. Install `torch` nightly cu130 manually (RTX 5090) or cu121+ for older GPUs
3. Install `llama-cpp-python` (JamePeng fork) with CUDA support
4. Set up CosyVoice in a separate conda env (Python 3.11)
5. Copy `.env.example` → `.env` and fill in your values
6. Drop GGUF models into `models/`
7. `.\run.bat`

---

## Configuration

Copy `.env.example` to `.env` and edit:

```ini
AMINA_DEFAULT_USER=admin          # must match a key in user_registry.json
AMINA_MUSIC_DIR=C:\Users\You\Music

EMAIL_ACCOUNT=you@gmail.com
EMAIL_PASSWORD=app_password       # Google App Password

TELEGRAM_BOT_TOKEN=...            # optional — for autonomous messaging
TELEGRAM_CHAT_ID=...
TELEGRAM_ALLOWED_IDS=123456789

HUE_BRIDGE_IP=192.168.1.x         # optional — Philips Hue lighting
HUE_USERNAME=your_hue_api_username

BRAVE_API_KEY=...                  # optional — web search
```

---

## Running

```bash
# Windows — starts venv, sets PYTHONUTF8=1, launches service
.\run.bat

# Or manually:
venv\Scripts\activate
python src\main_service.py

# Web UI (after server starts):
# http://localhost:8000
```

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.13 (asyncio) |
| Server | FastAPI + Uvicorn (port 8000) |
| LLM inference | llama-cpp-python with local GGUF models |
| Vision | llama-cpp-python multimodal (mmproj) |
| Speech-to-Text | faster-whisper + Silero VAD |
| Text-to-Speech | OmniVoice microservice (port 8998) |
| Music gen | ACE-Step via ComfyUI |
| Image gen | ComfyUI (NovaAnimeXL / SDXL) |
| Lighting | Philips Hue REST API |
| Messaging | python-telegram-bot |

---

## Project Layout

```
src/
  brain/          LLM client, orchestrator, service manager, hw monitor
  inputs/         Microphone (Silero VAD + faster-whisper)
  outputs/        TTS engine (CosyVoice client), output router
  interface/      FastAPI server, WebSocket hub, static web UI
  memory/         Tri-Store memory manager
  tools/          Scheduler, music, email, search, vision, atmosphere, ComfyUI
  main_service.py Entry point / async event loop

models/           GGUF model files (brain + vision)
data/             User profiles, memory stores, scheduler tickets
scripts/          Utilities, fine-tune scripts
tests/            pytest test suite (~1430 tests)
requirements/     Per-service requirements files (for Docker Compose)
```

---

## Creating a Public Fork

To publish amina-core as a separate public repo (different from your private repo):

```bash
# 1. Create a new repo on GitHub (e.g. amina-core-public), then:
git remote add public https://github.com/your-username/amina-core-public.git

# 2. Audit for personal data before first push (the pub00001 ticket tracks this):
#    - No hardcoded usernames / absolute personal paths
#    - .env not committed (already in .gitignore)
#    - user_registry.json excluded or replaced with a template

# 3. Push to the public remote:
git push public main
```

**Keeping the repos in sync:**
```bash
# After each private commit, push clean changes to public:
git push public main
```

**Letting users pull only one module (e.g. the chat interface):**

Option A — `git sparse-checkout` (simplest, standard Git):
```bash
git clone --filter=blob:none --sparse https://github.com/your-username/amina-core-public.git
cd amina-core-public
git sparse-checkout set src/interface src/memory   # pull only chat + memory
```

Option B — `git subtree split` (creates a standalone branch per module):
```bash
# One-time: create a branch containing only the interface module
git subtree split --prefix=src/interface -b module-chat
git push public module-chat:main   # push to a separate amina-chat repo
```

Option C — Docker Compose services (cleanest for end users):
Each service in `docker-compose.yml` is already an independent container. Users who only want the chat interface can run:
```bash
docker compose up amina-core   # core chat/brain only, no ComfyUI/music/etc.
```
Feature flags in `.env` (`ENABLE_MUSIC=false`, `ENABLE_IMAGE_GEN=false`, etc.) let users disable any optional module without touching the code.
