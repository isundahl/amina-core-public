# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I tried to use the workspace, but I'm no longer able to open the workspace html page via my computer. I press on workspace from the main menu and it appears to flash for a 1/10 of a second then immiedately goes back to the main menu: (DONE — fixed localStorage key mismatch + WebSocket cookie→query param bug)

INFO:     127.0.0.1:55675 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET /workspace HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:55675 - "GET /api/service/state HTTP/1.1" 200 OK

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

2. **Memory importance scoring** — weight high-signal entries (e.g., birthdays, significant events) higher in retrieval

That sounds good, make sure that weight is viewable and editable on our memory page though. (DONE — added 1-5 star importance scores to all profile facts; stars are clickable on the memory page, show on every fact card, appear in Add/Edit forms; facts sorted by importance desc; context builder prioritizes high-importance facts)

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 
