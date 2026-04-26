# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE — llama-server now logs to data/llama-server.log instead of DEVNULL. Status endpoint now reports proc_dead + exit_code if the process dies early. UI shows crash message immediately rather than waiting out the full timeout. Timeout extended from 120s → 180s for large model loads. Load progress (elapsed seconds) shown during wait.)

(DONE — Workspace nav now shows only "Menu". Clicking it fires POST /api/brain/reload in the background then navigates to /. The brain reload runs as an asyncio task so the UI doesn't block waiting for the 30s+ model load.)


For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

