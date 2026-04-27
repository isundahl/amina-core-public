# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

### 4. Context Size selector (`src/interface/static/workspace.html`)
- Added a dropdown (8K / 16K / 32K) to the config card with estimated VRAM cost shown as metadata.
- Model selection auto-suggests the recommended ctx size based on model name (qwen3.6/gemma4 → 16K).
- Value persisted to localStorage and restored on page load.
- `launchSession()` now passes `ctx_size` to the API.

### 5. Reduce qwen3.6 default ctx (`src/interface/routes/workspace.py`)
- `_CTX_DEFAULTS`: `qwen3.6` changed from `32768` → `16384`. 32K was causing VRAM exhaustion per Ian's report.

I confused you with my note. 32k actually wasn't enough, that was the problem. So we need 64k as an option. Get rid of the 8k option and up it to 64k. And make sure output tokens matches as well. But put the default for Qwen3.6 back to 32k. (DONE)

I would also like to add like a "requirements.txt" so Pi / agent knows what libraries it has access to. Maybe there should be like a planning or negotiation step where I generate a requirements.txt and set up a custom venv prior to running in the sandbox? For Amina-core we'd just add the requirements.txt in the context?

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

