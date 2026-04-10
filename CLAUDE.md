# Amina Core

> Local, multi-modal, asynchronous AI assistant ("Jarvis-class")

## Tech Stack
- **Language:** Python 3.13 (Asyncio-heavy)
- **Server:** FastAPI + Uvicorn (Port 8000)
- **Inference (Brain):** llama-cpp-python with local GGUF models (models/), also Ollama (Port 11434)
- **Brain Model:** Configurable per-user via /settings (global default: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf, harmony format; Default user: Qwen3.5-27B, chatml)
- **Vision Model:** Configurable, default Qwen3-VL-4B-Instruct-MAX. Auto-detects handler: Gemma 3/4, Qwen3.5, Magidonia/Mistral, Qwen3-VL, fallback Qwen2.5-VL
- **Speech-to-Text:** faster-whisper with Silero VAD
- **Text-to-Speech:** CosyVoice 3.0 subprocess microservice (Port 8999, ~150ms latency, zero-shot voice cloning)
- **GPU:** NVIDIA RTX 5090 (sm_120 / Blackwell)
- **PyTorch:** Nightly 2.11+cu130 (required for RTX 5090 CUDA support)
- **Music:** yt-dlp + ffmpeg + pygame
- **OS:** Windows 11

## Key Directories
- `.claude/commands/` - Claude Code custom commands
- `data/` - User profiles, memory stores
- `models/` - GGUF model files (brain + vision)
- `scripts/` - Debug/test utilities, old kokoro scripts
- `src/brain/` - LLM client, orchestrator, service manager, hw monitor
- `src/inputs/` - microphone.py (Silero VAD + faster-whisper)
- `src/outputs/` - tts_engine.py (CosyVoice HTTP client), router.py
- `src/interface/` - FastAPI server, static web UI, state management
- `src/memory/` - memory_manager.py (Tri-Store: short-term, episodic, semantic)
- `src/tools/` - scheduler, music, email, web search, vision, atmosphere, comfyui
- `src/main_service.py` - The orchestrator / entry point
- `tests/` - Test suite
- `venv/` - Python 3.13 virtual environment

## Architecture
- Non-blocking event loop: main_service.py runs an async brain cycle, never blocks
- Tag-based tool dispatch: LLM outputs inline tags ([MUSIC], [COMPOSER], etc.); reply spoken immediately while tool runs in background
- Tri-Store Memory: Short-term (RAM ring buffer), Episodic (journal summaries), Semantic (profile facts)
- Output Router: Dispatches to TTS (voice), WebSocket (UI cards), or Email based on context

## TTS Configuration (IMPORTANT)
- Model: CosyVoice 3.0 (Fun-CosyVoice3-0.5B-2512) — runs in separate conda env (amina_voice, Python 3.11, torch 2.10+cu128)
- Architecture: Subprocess microservice on port 8999; src/outputs/tts_engine.py is HTTP client wrapper
- Server: scripts/cosyvoice_server.py, lifecycle managed by src/tools/cosyvoice_manager.py
- Voice: Zero-shot cloning from amina_reference.wav (custom female voice)
- Output: 22050 Hz PCM WAV
- Latency: ~150ms (significant improvement over previous Qwen3-TTS 2-4s first-token)
- Previous system (Qwen3-TTS): replaced, qwen-tts package can be uninstalled

## Dependency Warnings
- transformers PINNED (currently 4.57.6) - do NOT upgrade freely (qwen-tts/nemo dep chain)
- torch, torchvision, torchaudio must all be nightly cu130 for RTX 5090
- numpy must be less than 2.4 (numba compatibility)
- requirements.txt: src/requirements.txt organized by module/microservice (updated 2026-04-10)

## Testing (MANDATORY)
Every session that modifies code MUST end by running the test suite:
```
python -m pytest tests/ -m "not live" -v --tb=short
```
- If tests fail because of YOUR changes, fix them before committing
- If tests fail due to a pre-existing issue, document it in your commit message
- Include the final pass/fail summary in your commit message or review report
- NEVER commit code that breaks previously-passing tests
- Live tests (camera, YouTube, LLM) are skipped by default. Only run with AMINA_LIVE_TESTS=1
- Obsolete tests (covering removed or changed functionality) SHOULD be updated or deleted — a test that no longer reflects reality is worse than no test. Intentional removal is encouraged; accidental breakage is not.

## Git Workflow
- Claude Code commits directly to main (no side branches)
- Only commit if ALL tests pass
- If tests fail and can't be fixed, revert changes and document in DAILY_REVIEW.md
- Commit messages include test results: `auto: description [25 passed, 0 failed]`
- To undo a bad commit: `git revert <hash>` or `git reset --hard <hash>`
- To see recent auto commits: `git log --oneline --author="Claude" -10`

## Environment
- Virtual environment: `venv\Scripts\activate.bat` (Windows) or use `venv\Scripts\python.exe` directly
- All commands below assume the venv is active or use the venv python explicitly

## Common Commands
- .\run.bat to start Amina
- pip list --outdated to check for updates
- python -c "import torch; print(torch.cuda.is_available())" to verify CUDA
- python -m pytest tests/ -m "not live" -v --tb=short to run test suite
- python -m pytest tests/test_smoke.py -v to run quick acceptance test

## Things NOT to Touch
- .env contains email credentials and API keys
- data/*.json are live user memory/profile data — EXCEPT data/tickets.json (read/write OK)
- user_registry.json is auth/security config
- Do not upgrade transformers, torch, or numpy without checking compatibility notes above

## User Data Privacy (IMPORTANT)
- **Do NOT read** user memory files: `data/users/{user}/journal.json`, `data/users/{user}/profile.json`, `data/users/{user}/recent*.json`, `data/users/{user}/personality.txt`
- These files contain private user memories, profile facts, conversation history, and personality prompts
- You may reference these files by path in code (e.g., fixing bugs in memory_manager.py) but NEVER open/read their contents
- `data/tickets.json` is the ONLY data file you should read/write directly
- `data/security.json` and `data/profiles/*.npy` are system config, not user data — read OK if needed for debugging

## Task Board
- Users submit tickets via http://localhost:8000/tickets
- Tickets stored in data/tickets.json
- Claude Code should read tickets at the start of every review session
- Valid statuses: open, in-progress, done, rejected
- When completing a ticket, set status to "done" and add a "claude_note" explaining what was done
- High priority tickets take precedence over routine review work

## Communication with Ian
Two channels for Ian to leave you guidance:
1. **NOTES.md** (project root) — general guidance, warnings, answers to DAILY_REVIEW.md questions. Read this every session. Mark items "(DONE)" when addressed.
2. **user_note field on tickets** — Ian/Maia's replies to your `claude_note` questions on specific tickets. Check these before continuing work on a ticket.