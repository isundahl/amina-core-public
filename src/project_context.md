# Project: Amina Core (Async/Hybrid)

## Project Overview
"Amina" is a local, multi-modal AI assistant.
* **Goal:** A "Jarvis-like" system with real-time voice interruption, visual feedback (Cards), and tool execution.
* **Architecture:** Fully Asynchronous. A main event loop handles the "Brain Cycle," while background tasks handle Heartbeats (Scheduler/Email) and File I/O.
* **Personality:** Feminine, authoritative, efficient

## Tech Stack
* **Language:** Python 3.10+ (Asyncio heavy)
* **Server:** FastAPI + Uvicorn (Port 8000)
* **Inference (Brain):** Ollama (llama.cpp) running `amina` model (Port 11434).
* **Speech-to-Text (Ears):** `faster-whisper` with `webrtcvad` for Voice Activity Detection.
* **Text-to-Speech (Voice):** Coqui TTS (`xtts_v2`) or local fallback.
* **Networking:** `aiohttp` for non-blocking API calls.
* **Testing:** `pytest` + `pytest-asyncio` for unit and integration testing.

## File Structure
amina-core/
├── data/                  # Persistent storage (recent.json, profile.json, journal.json, schedule.json)
├── src/
│   ├── brain/             # Logic & Decision Making
│   │   └── llm_client.py  # AsyncOllamaClient (JSON mode enabled)
│   ├── inputs/            # Sensors
│   │   └── microphone.py  # VAD + Faster-Whisper loop
│   ├── outputs/           # Actuators
│   │   ├── tts_engine.py  # TTS Wrapper
│   │   └── router.py      # OutputRouter (Dispatches to Voice, Text, or Email)
│   ├── tools/             # Capabilities
│   │   ├── scheduler.py   # AsyncScheduler (Threaded I/O)
│   │   ├── email_interface.py # IMAP/SMTP handler
│   │   └── web_search.py  # Web search tool
│   ├── memory/            # Persistence
│   │   └── memory_manager.py # AsyncMemoryManager (Tri-Store: Profile, Journal, Recent)
│   ├── interface/         # User Interaction
│   │   ├── server.py      # FastAPI app & WebSocket handler
│   │   └── state.py       # Global runtime state
│   └── main_service.py    # The Orchestrator (Event Loop, Fast Pass Logic)
├── tests/                 # Test Suite
│   ├── conftest.py        # Mocks (Brain, Mic)
│   ├── test_integration.py
│   ├── test_memory.py
│   └── test_scheduler.py
├── requirements.txt
└── .env