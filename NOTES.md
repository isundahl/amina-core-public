# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Recency tiers, similarity grouping, single-combine guard** — DONE (2026-04-28 154th review). Applied Ian's NOTES feedback: +15% boost <30d, -10% penalty 6m+; prune now only groups entries with shared tags or word overlap; max 3 per group; entries with _condensed=True are never re-combined.

**Retrieval count**: currently `retrieval_limit = 3` — top 3 entries above a 0.2 similarity threshold. Not 8-25. Say the word if you want it raised to 5-8 or made configurable in settings.

**Tool usage journaling**: NOT yet wired. The journal only captures conversation turns right now. Workspace sessions, ComfyUI image gen, music studio usage — none of these auto-journal unless Ian talks about them. Next step: add a `journal_tool_event(tool_name, summary)` method and hook it into each tool's completion path. Should I tackle this next session?