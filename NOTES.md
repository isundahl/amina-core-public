# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- The orchestrator fast-path for `[MEDIA_SHARE]` falls back to the full orchestrator LLM if the regex doesn't match. The orchestrator LLM path was already tested via the `media_share` entry in TOOL_REGISTRY and the `elif tool_name == "media_share"` handler in orchestrator.py — no new code needed there.
- `pub00001 Phase 5` (Docker Compose skeleton) and story mode V2 remain open — deferred to future sessions.

1. **pub00001 Phase 5**: Docker Compose skeleton using the per-service requirements files (DONE)
2. **Story mode improvements** (ticket 196e6813): Resume V2 work (async chapter pipelining, character consistency) (DONE)