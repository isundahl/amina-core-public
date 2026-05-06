# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Omnivoice integration DONE (2026-05-06)**: CosyVoice replaced by OmniVoice. Server on port 8998, omni_env Python, voices_config.json with amina default + 107 ears_dataset speakers. See commit bbaa779.
  - **amina_trimmed_reference.wav transcript**: voices_config.json uses the standard ears_dataset sentence as the transcript placeholder. If the actual audio says something different, update `custom_voices.amina.transcript` in models/OmniVoice/voices_config.json.

These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)