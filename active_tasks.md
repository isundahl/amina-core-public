# Active Tasks & Roadmap

## 🟢 Current Focus: System Verification & Polish
- [x] Refactor `email_interface.py` (IMAP/SMTP).
- [x] Refactor `memory_manager.py` (Tri-Store: Profile, Journal, Recent).
- [x] Create `scheduler.py` (Async implementation).
- [x] Build `router.py` for multi-modal output.
- [x] Implement `src/tools/web_search.py` (Threaded DDGS).
- [x] Implement `src/inputs/microphone.py` (Whisper Large-v3-Turbo).
- [x] **VERIFICATION:** Achieve 100% Pass Rate on Unit Tests (12/12).
- [ ] **NEXT:** Live "Voice-to-Action" Test (Run `main_service.py` and speak commands).
- [ ] **NEXT:** Fine-tune Voice Latency (Optimize VAD thresholds if needed).

## 🟡 Backlog (Upcoming)
- [ ] **Vision:** Integrate `Gemma-2-Vision` (or similar) for screen analysis.
- [ ] **Smart Home:** Connect `homeassistant_api.py`.
- [ ] **Vector Database:** Migrate Journal search to ChromaDB for semantic recall.

## 🔴 Known Issues / Bugs
- `webrtcvad` and `dateparser` emit DeprecationWarnings (External libraries). Safe to ignore.