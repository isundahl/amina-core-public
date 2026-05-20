# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

**Why KV is large right now:** llama.cpp currently uses `full-size SWA cache` — it allocates `n_ctx` cells for ALL layers (SWA and global), not just `window_size=1024` for SWA layers. This is a known limitation (see PR #13194). When llama.cpp fixes this, SWA layers would only need 1024×4096×2 = 8 MB each instead of 16384×4096×2 = 128 MB each, and 128k+ context would easily fit.

Can we keep a watch item on this then? (DONE — added to Watch Items in DAILY_REVIEW.md)

Looks like our 31B model is corrupted now: [...log omitted...]

I think the changes we made broke it. Perhaps we should just switch back to the original setup. (DONE — reverted gemma-4-31b and gemma-4-ortenzya to n_ctx=8192, removed type_k/type_v=8. The access violation was likely OOM: 31706 MiB already in VRAM before swap, then adding 20GB model + 7GB Q8_0 KV at 16k exceeded 32GB. The model file itself is not corrupted — it's a CUDA memory issue from the code change.)

I've also noticed that Gemma E4B has trouble understanding the context of the conversation. (Documented in DAILY_REVIEW.md Watch Items — likely a model behavior issue rather than a code bug. The context structure appears correct from the logs.)

Also Gemma E4B responded to an earlier question like this:

Everything has its use, much like trying to nail down a perfect volleyball spike. [NO TAG]

It put that [NO TAG] at the end. Maybe we should have our json parser strip out any of those short tags in square brackets like that. (DONE — added catch-all regex in _clean_display_text(), TTS sentence buffer, remainder buffer, and clean_reply. Strips any [2+ UPPERCASE WORDS] not followed by ( to preserve markdown links.)