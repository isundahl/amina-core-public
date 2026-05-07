# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Vision personality stuck** (Ian issue #1): When personality is updated in settings, the brain cycle reloads `_load_personality(user)` fresh each turn — so it should pick up changes. Most likely cause: heavy recent context history from prior turns overwhelms the new system prompt. Fix would be clearing short-term memory on personality change. Needs live testing to confirm root cause.

Yeah, that is probably it, make sure that there is no personality be added anywhere else though then from our personality.txt. We should just allow for multiple personalities or "characters". So when you make a new personality, you can choose to overwrite the old one, which one delete the recent_history. Or you can create a new "character" which would seperate memory systems for each character. That personality would have a brand new journal and recent history. Profile memory can stay consistent for all of them. The personalities + memories should be able to be public or private per user (default user doesn't have this functionality). Then as a V2 you can use those memory systems in the story mode as well to have multiple personalities.

→ Tracked in ticket 1705ee92 (multiple character mode, low priority backlog per Ian).

This ticket I want you to do before multiple character mode. Leave multiple character mode in the backlog, but I want you to make this feature to give us the ability to switch between personalities and their respective memories now. (DONE — character switching implemented 2026-05-07: per-character journal+recent, shared profile, Settings > Characters UI)

These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)