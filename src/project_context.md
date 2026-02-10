# Project: Amina Core (Async/Hybrid)

## Project Overview
"Amina" is a local, multi-modal AI assistant.
* **Goal:** A "Jarvis-like" system with real-time voice interruption, visual feedback (Cards), and tool execution.
* **Architecture:** Fully Asynchronous. A main event loop handles the "Brain Cycle," while background tasks handle Heartbeats (Scheduler/Email) and File I/O.
* **Personality:** Feminine, authoritative, efficient (Cortana-inspired).

## Tech Stack
* **Language:** Python 3.10+ (Asyncio heavy)
* **Server:** FastAPI + Uvicorn (Port 8000)
* **Inference (Brain):** Ollama (llama.cpp) running `amina` model (Port 11434).
* **Speech-to-Text (Ears):** `faster-whisper` with `webrtcvad` for Voice Activity Detection.
* **Text-to-Speech (Voice):** Local Qwen3-TTS (1.7B).
  * **Engine:** `Qwen3TTSModel` (Inference Wrapper).
  * **Hardware:** RTX 5090 (CUDA).
  * **Config:** `bfloat16` precision, `attn_implementation="eager"` (Flash Attention disabled on Windows).
  * **Voice Profiles:** JSON-based (Instruction + Seed) stored in `voices/`.
* **Music Engine:** `yt-dlp` (Downloader) + `ffmpeg` (Converter) + `duckduckgo-search` (Discovery).

## Critical Implementation Notes (Do Not Change)
1. **TTS Import Path:** The Qwen3 model wrapper must be imported from `src.qwen_tts.inference.qwen3_tts_model`.
2. **Path Patching:** The `sys.path` must explicitly include `src` before importing Qwen to resolve internal relative imports.
3. **Audio Handling:** Output is raw `numpy` arrays. Do not attempt `.cpu()` conversion on the final output tensor.

## File Structure
amina-core/
├── voices/                # Saved Voice Profiles (JSON: name, instruct, seed)
├── data/                  # Persistent storage (recent.json, profile.json, journal.json)
├── src/
│   ├── qwen_tts/          # OFFICIAL Engine Code (Local Copy)
│   ├── brain/             # Logic & Decision Making
│   │   └── llm_client.py  # AsyncOllamaClient
│   ├── inputs/            # Sensors
│   │   └── microphone.py  # VAD + Faster-Whisper loop
│   ├── outputs/           # Actuators
│   │   ├── tts_engine.py  # Qwen3 Wrapper (Handles Seeding & Queuing)
│   │   └── router.py      # OutputRouter
│   ├── interface/         # User Interaction
│   │   └── server.py      # FastAPI app
│   └── main_service.py    # The Orchestrator