# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.
(DONE) — wake prompt shows all high-importance (≥4) profile facts + 2 recent journal entries. These are already in place from Phase 7.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.
(DONE) — journal search results now show "Apr 25, 2026" format instead of raw "2026-04-25".

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 
(DONE) — importance field now stored on every new journal entry (1-5, LLM-rated). Semantic search multiplies score by importance_boost: importance=5 → +30%, importance=1 → -30%.

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 
(DONE) — _prune_low_signal_entries() added (Phase 8). Runs once per 7 days at session end. Only targets entries >30 days old with importance≤2 (or heuristically short/empty). Archives originals to journal_archive.json FIRST before any modification. LLM-condenses groups of up to 5 entries. Skips journals with <15 entries. 

