# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

I just tested some voice prompts, I believe the voice authentication worked. I got this message: "INFO:Amina.SpeakerID:Speaker gate active for: Ian". But only after the first prompt. Is it active for all microphone prompts or just the first one. And yes, the memory page should only be active once a user logs in. For then the memory page can be edited. Currently it can access any memory. Looks like it works fine for that. And yes, the background service ticket should be started soon.

**Claude Code response (2026-02-19):**
- **Speaker verification is active for ALL prompts**, not just the first one. The "Speaker gate active for: Ian" message only appears once — it's the activation log from `set_active_user()` in speaker_id.py:60. After that, every audio chunk in `microphone.py:61-65` runs through `speaker_verifier.verify()` before Whisper transcription. Rejected utterances log at DEBUG level ("Speaker rejected (score=X.XXX)") so you won't see them at INFO. If you want to confirm rejections, temporarily change the log level to DEBUG.
- **Memory page auth gating**: (DONE) Added login check to all `/api/memory/*` endpoints and the memory.html page. Before login, the page shows a "Memory Locked" message. After login, it works as before.
- **Background service**: (DONE) Implemented full state machine in main_service.py. Amina starts in BACKGROUND (server alive, brain NOT loaded). Auth → ACTIVE. 1hr idle → back to BACKGROUND. Say "go to background" for manual transition. New `/api/service/state` endpoint. Needs live testing.
