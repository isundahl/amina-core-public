# Amina Core — Setup Guide

This guide walks you through setting up Amina from scratch on a Windows machine with an NVIDIA GPU.

---

## Prerequisites

- **Python 3.13** — [python.org/downloads](https://www.python.org/downloads/)
- **Git** — [git-scm.com](https://git-scm.com/)
- **NVIDIA GPU** — 8+ GB VRAM. RTX 3090/4090/5090 tested. sm_120 (Blackwell) supported.
- **CUDA Toolkit 12.8+** — [developer.nvidia.com/cuda-downloads](https://developer.nvidia.com/cuda-downloads)
  - For RTX 5090 (CUDA 13.x driver): install the 12.8 toolkit alongside your driver — ctranslate2 requires it.
- **Python 3.12** — also needed for the OmniVoice TTS venv (separate from the main Python 3.13 venv)
- **7-Zip** — [7-zip.org](https://www.7-zip.org/) (optional — for user data encryption)
- **ffmpeg** — must be on `PATH` ([ffmpeg.org](https://ffmpeg.org/))

---

## Step 1 — Clone and Create the Virtual Environment

```bash
git clone https://github.com/yourusername/amina-core.git
cd amina-core

python -m venv venv
venv\Scripts\activate
```

---

## Step 2 — Install PyTorch (Manual, CUDA-Specific)

PyTorch must be installed manually because the nightly cu130 build is required for RTX 5090. For older GPUs, use the appropriate stable build.

**RTX 5090 (sm_120, requires nightly cu130):**
```bash
pip install --pre torch torchvision torchaudio --index-url https://download.pytorch.org/whl/nightly/cu130
```

**RTX 3090 / 4090 (stable cu121):**
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

---

## Step 3 — Install llama-cpp-python (Manual, CUDA Build)

The standard PyPI build does not include GPU support. Install the CUDA-enabled wheel:

**Standard CUDA (sm_89 / RTX 4090 and earlier):**
```bash
pip install llama-cpp-python --no-cache-dir \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu121
```

**RTX 5090 (sm_120 / Blackwell):** You'll need to build from source using the JamePeng fork which supports sm_120:
```bash
# Set CUDA architecture flag, then build
set CMAKE_ARGS=-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=120
pip install git+https://github.com/jamepark/llama-cpp-python.git --no-cache-dir
```

---

## Step 4 — Install Remaining Dependencies

```bash
pip install -r src/requirements.txt
```

> **Note:** `torch`, `torchvision`, `torchaudio`, and `llama-cpp-python` are excluded from `src/requirements.txt` because they require manual version selection (see Steps 2–3).

---

## Step 5 — Configure Environment Variables

```bash
copy .env.example .env
```

Edit `.env` with your values. Required fields:

| Variable | Description |
|----------|-------------|
| `AMINA_DEFAULT_USER` | Must match a key in `user_registry.json` (default: `admin`) |
| `AMINA_MUSIC_DIR` | Path to your music library root |

**Optional service flags** — set to `false` to disable a microservice entirely (skips startup and hides its UI):

| Variable | Default | Controls |
|----------|---------|----------|
| `ENABLE_TTS` | `true` | OmniVoice voice synthesis |
| `ENABLE_MUSIC` | `true` | Music player + playlist studio |
| `ENABLE_IMAGE_GEN` | `true` | Image generation (ComfyUI) |
| `ENABLE_VIDEO_GEN` | `true` | Video generation (ComfyUI LTX) |
| `ENABLE_VISION` | `true` | Screen/camera visual analysis |
| `ENABLE_STORY` | `true` | Story mode (needs TTS + image gen) |
| `ENABLE_PERSONAPLEX` | `true` | Voice-to-voice (needs separate heavy venv) |
| `ENABLE_SCHEDULER` | `true` | Autonomous wake + Telegram messaging |
| `ENABLE_EMAIL` | `true` | Email tool |
| `ENABLE_DESKTOP_AGENT` | `true` | Computer control via desktop agent |

**Optional credential fields** — only needed when the corresponding service is enabled:

| Variable | Tool |
|----------|------|
| `EMAIL_ACCOUNT` / `EMAIL_PASSWORD` | Email drafting and replies |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` / `TELEGRAM_ALLOWED_IDS` | Autonomous Telegram messaging |
| `HUE_BRIDGE_IP` / `HUE_USERNAME` | Philips Hue lighting |
| `BRAVE_API_KEY` | Web search (Brave Search API) |
| `OMNIVOICE_HOST` / `OMNIVOICE_PORT` | OmniVoice TTS microservice address |

> **Minimal install (core only):** Set all `ENABLE_*` to `false` except the ones you want. The core — web UI, chat, memory, settings — runs without any microservices.

---

## Step 6 — Set Up User Registry

`user_registry.json` defines who can log in. Each entry looks like:

```json
{
  "Admin": {
    "pin": "1234",
    "privileged": true,
    "settings": {}
  },
  "Default": {
    "pin": "",
    "privileged": false,
    "settings": {}
  }
}
```

The user whose name matches `AMINA_DEFAULT_USER` in `.env` is auto-logged-in on startup. Privileged users can manage other users via the Settings > Users tab.

---

## Step 7 — Download GGUF Models

Place model files in the `models/` directory.

**Brain (LLM) — pick one:**

| Model | VRAM | Format | Notes |
|-------|------|--------|-------|
| Qwen3.5-27B Q5_K_M | ~18 GB | chatml | Recommended default |
| OpenAI-20B-NEO-Uncensored2 Q5_1 | ~14 GB | harmony | Ian's preferred |
| Gemma-4-26B Q5_K_S | ~18 GB | gemma | Good vision support |

**Vision (mmproj) — optional, same family as brain:**

Place the `*-mmproj-*.gguf` file alongside the brain model. The code auto-detects it by matching the model stem.

**Model sources:**
- [huggingface.co/bartowski](https://huggingface.co/bartowski) — broad GGUF collection
- [huggingface.co/unsloth](https://huggingface.co/unsloth) — optimized quants

---

## Step 8 — Set Up OmniVoice TTS (Optional but Recommended)

OmniVoice runs in a **separate Python 3.12 virtual environment** (`models/OmniVoice/omni_env/`) as a FastAPI microservice on port 8998.

```bash
# Create the venv inside the OmniVoice directory
cd models/OmniVoice
python -m venv omni_env
omni_env\Scripts\activate

# Install PyTorch (cu128 for RTX 3090/4090; cu130 nightly for RTX 5090)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128

# Install OmniVoice and server dependencies
pip install omnivoice fastapi uvicorn soundfile accelerate

# Test the server starts (model downloads from HuggingFace on first run — ~1 GB)
python -m uvicorn fast_api:app --port 8998
# Should print: "Amina TTS Engine Online and Warmed Up."
```

**Voice cloning:** Place your reference WAV (10–30 seconds of clear speech) at `models/OmniVoice/amina_trimmed_reference.wav` and update the `transcript` field in `models/OmniVoice/voices_config.json` with the exact text spoken in that clip.

**Speech rate:** The `speech_rate` field in `voices_config.json` controls playback speed (default `1.15` — 15% faster than the model's natural pace). Adjust as needed.

The main service auto-starts the OmniVoice server as a subprocess on startup (managed by `src/tools/omnivoice_manager.py`). If it fails to start, TTS is disabled and Amina responds via text only.

---

## Step 9 — Run

```bash
# Windows — recommended (handles venv activation + UTF-8 encoding)
.\run.bat

# Or manually
venv\Scripts\activate
set PYTHONUTF8=1
python src\main_service.py
```

Open **http://localhost:8000** in your browser. The web UI lets you chat, manage settings, browse memory, and control tools.

---

## Step 10 — First Login

1. Open http://localhost:8000
2. You'll be prompted for a PIN. Use the PIN from `user_registry.json`.
3. If `AMINA_DEFAULT_USER` matches a user with an empty PIN, they're auto-logged in.

---

## Troubleshooting

**CUDA not detected:**
```bash
venv\Scripts\python -c "import torch; print(torch.cuda.is_available(), torch.version.cuda)"
```
Should print `True` and your CUDA version.

**ctranslate2 DLL error (RTX 5090 / CUDA 13.x):**
The STT engine (faster-whisper) uses ctranslate2 which bundles an older cublas DLL. Amina auto-patches this at startup via `src/utils/cuda_compat.py`. If you see a DLL load error, verify CUDA 12.8 toolkit is installed alongside your driver.

**llama-cpp-python crashes on first inference:**
Usually a CUDA architecture mismatch. Rebuild with the correct `DCMAKE_CUDA_ARCHITECTURES` for your GPU (sm_89 = RTX 4090, sm_120 = RTX 5090).

**OmniVoice server not starting:**
Check that `models/OmniVoice/omni_env/Scripts/python.exe` exists and that the OmniVoice package is installed in that venv. On first run, the model downloads from HuggingFace (~1 GB) — ensure internet access and HuggingFace reachability. The startup log will show the exact error.

**Brain model not loading:**
Verify the model file is in `models/` and matches a supported format (chatml, harmony, gemma). The format is auto-detected from the filename; if detection fails, set it explicitly in Settings > Model.

---

## Docker (Experimental)

A Docker Compose skeleton is included (`docker-compose.yml`) for containerised deployment. This is experimental — the primary supported path is the native Windows setup above.

```bash
# Build with RTX 5090 architecture
docker compose build --build-arg CUDA_ARCH=120

# Start
docker compose up
```

The compose file defines two services: `amina` (main service, port 8000) and `amina-tts` (OmniVoice TTS microservice, port 8998). Both require NVIDIA GPU passthrough (`nvidia-docker2` or Docker Desktop with WSL2 GPU support).

---

## Per-Service Requirements

For Docker Compose or partial installs, per-service requirement files are in `requirements/`:

```
requirements/core.txt        # FastAPI server + brain
requirements/stt.txt         # faster-whisper + VAD
requirements/tts.txt         # OmniVoice client (HTTP to port 8998)
requirements/vision.txt      # llama-cpp-python vision
requirements/music.txt       # yt-dlp + pygame
requirements/search.txt      # Brave API client
requirements/atmosphere.txt  # Philips Hue
requirements/all.txt         # All of the above
```
