# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Recency tiers, similarity grouping, single-combine guard** — DONE (2026-04-28 154th review). Applied Ian's NOTES feedback: +15% boost <30d, -10% penalty 6m+; prune now only groups entries with shared tags or word overlap; max 3 per group; entries with _condensed=True are never re-combined.

**Retrieval count** — DONE (2026-04-29 155th review). Changed `retrieval_limit=3` to `journal_min=3` / `journal_max=20`. Journal search now returns up to 20 relevant entries (was capped at 3). Short-query fallback uses journal_min=3 most recent entries. Profile facts are still all included (sorted by importance). If you want token-based budgeting or a configurable limit in settings, say the word.

**Tool usage journaling** — DONE (2026-04-29 155th review). All tool `add_turn()` calls in orchestrator.py now use the actual user_input (what Ian asked) instead of "Action: tool_name". Added `source="tool"` to distinguish tool events from conversation turns. Added missing `add_turn` hook for the music tool. Tool events (image generation prompt, music action, search results, etc.) now appear in recent history and will be captured when the journal is written.