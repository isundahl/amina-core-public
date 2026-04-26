# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I left the memory notes from last session so you can continue where you left off. But first, the workspace didn't work again... This time I was able to get to the splash page, so success there. But once I tried to launch pi, it failed with this error on the webpage:

✗ llama-server timed out — check logs

The logs are unclear though, it looks like it never even attempted to launch the llama-server because I don't see any errors:

(DONE — llama-server now logs to data/llama-server.log instead of DEVNULL. Status endpoint now reports proc_dead + exit_code if the process dies early. UI shows crash message immediately rather than waiting out the full timeout. Timeout extended from 120s → 180s for large model loads. Load progress (elapsed seconds) shown during wait.)

INFO:     127.0.0.1:49280 - "GET /api/workspace/status HTTP/1.1" 200 OK
INFO:src.interface.routes.workspace:workspace: launching llama-server model=Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf ctx=32768
...
INFO:     127.0.0.1:49280 - "GET /api/workspace/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:49280 - "GET /api/workspace/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:49280 - "GET /api/workspace/status HTTP/1.1" 200 OK
INFO:Amina.Main:⏰ Idle timeout reached (1837s). Transitioning to background.
INFO:Amina.Router:Output Dispatch (text): No activity detected. Going to background mode....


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


- **Memory page UI** (DONE — new /memory page with Profile Facts tab + Journal tab. Menu has a Memory card. Settings nav has a Memory link. Journal API added at /api/journal/{user}.)

Can we add a new subpage for the memory UI, the profile and journal on a seperate "Memory" subpage. 
