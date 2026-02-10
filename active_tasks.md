# Active Tasks & Roadmap

## 🟢 Current Focus: Vision & Multimodal Expansion
- [x] **Music Tool:** Implement Hybrid Player (Local + YouTube Fallback).
- [x] **Audio Engine:** Implement "Audio Ducking" (Volume auto-fades during speech).
- [x] **Verification:** Achieve 100% Pass Rate on Unit Tests.
- [x] **Vision:** Integrate vision for screen/webcam analysis.
- [x] **Vision Tool:** Created `src/tools/vision.py` for image capture (uses Ollama).

## 🟡 Backlog (Upcoming)
- [ ] **Smart Home:** Connect `homeassistant_api.py`.
- [ ] **Vector Database:** Migrate Journal search to ChromaDB for semantic recall.
- [ ] **Music Improvements:** Add Queueing system ("Play X next").

## 🟣 Completed / Polish
- [x] Refactor `email_interface.py` (IMAP/SMTP).
- [x] Refactor `memory_manager.py` (Tri-Store).
- [x] Create `scheduler.py` (Async).
- [x] Build `router.py` (Multi-modal output).
- [x] Implement `src/tools/web_search.py` (Threaded DDGS).
- [x] Implement `src/inputs/microphone.py` (Whisper).

## 🔴 Known Issues
- First YouTube search may take ~2s due to Cold Boot of `yt-dlp`.
- TTS speaker config mismatch: CLAUDE.md says "vivian", tts_engine.py uses "serena" — verify intended speaker.