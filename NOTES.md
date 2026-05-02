# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Autonomous Telegram wakes — no tool access**: Amina still can't search/compose/generate during autonomous messages (slim system prompt, no tool tags). Ian's NOTES.md asked for this — needs new pre-search + media-share step in the wake prompt builder. Complex, left for next session.

I thought we already had a method for media access via the telegram bot. I was just saying I haven't seen it done yet. (DONE — `_build_wake_prompt` now lists recent media files and instructs the model to use `[MEDIA_SHARE] filename=<name> media_type=<photo|audio>`. A fast-path parser in the orchestrator extracts these inline args without a second LLM call.)

2. **pub00001 Phase 5**: Docker Compose skeleton using the per-service requirements files
3. **Story mode improvements** (ticket 196e6813): Resume V2 work (async chapter pipelining, character consistency)