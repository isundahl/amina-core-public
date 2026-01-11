# Active Tasks & Roadmap

## 🟢 Current Focus: Ears & Logic
- [x] Refactor `email_bridge.py` into `src/tools/email_interface.py`.
- [x] Refactor `memory_manager.py` (Tri-Store: Profile, Journal, Recent).
- [x] Create `scheduler.py` (Async implementation).
- [x] Build `router.py` for multi-modal output (Voice/Text/Email).
- [x] Implement Unit & Integration Tests (`tests/`).
- [ ] **NEXT:** Implement `src/inputs/microphone.py` (Real-time Whisper + VAD).
- [ ] **NEXT:** Implement `src/tools/web_search.py` (Currently a stub).
- [ ] **NEXT:** Run `pytest` and verify system stability.

## 🟡 Backlog (Upcoming)
- [ ] **Vision:** Integrate Gemma-2-27b-Vision for image analysis.
- [ ] **Smart Home:** Connect to Home Assistant API.
- [ ] **Vector Database:** Migrate Journal search to ChromaDB for semantic recall.

## 🔴 Known Issues / Bugs
- `main_service.py`: Ensure `web_search.py` class exists (currently imported but not defined in context).
- `tts_engine.py`: Needs to be non-blocking (async/threaded) to allow interruption.