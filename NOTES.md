# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Very confused about your note from last session: "Added 64K VRAM estimate: "≈ 50+ GB (may exceed card capacity)""

64k context for most implementations is only about 5-6 GB of memory. Qwen 3.6 for example uses Grouped Query Attention reducing the standard size by 8 times, I think you are using very dated information. You likely have to add this argument to take use of that "--logits_all False". But for every model we are currently using, a 64k context window should only amount to 5-6GB and easily fit for all our current models if we aren't running anything else (Qwen 3.6 27B Q5_K_M is 19 GB). (DONE — corrected all estimates in workspace.html: 64K ≈ 6GB KV cache, 32K ≈ 3GB, 16K ≈ 1-2GB; all fit in RTX 5090) 

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

