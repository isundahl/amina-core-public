# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I'm worried about this fix you made, I don't like it because "thank you" is something I could say? Don't put any phrases in that I might reasonably say in a conversation. I don't want to be limited like that. (DONE — stripped filter down to only nonsensical patterns: "foreign", filler sounds like "hmm"/"um"/"uh", dot patterns, and repetitive sentences. Removed "thank you", "hello", "hi", "bye", "okay", "you", "i", etc. Short text threshold lowered from <=2 to <=1 char.)

**Fix:** New `is_hallucinated_text()` function with three-layer detection:
- **Known patterns:** Curated set of ~25 common Whisper phantoms ("you", "thank you", "foreign", "mm-hm", etc.)
- **Dot/punctuation patterns:** Regex catches ". . . . . ." and similar
- **Repetitive sentences:** `_has_repetitive_sentences()` detects when 60%+ of sentences are identical (Whisper loop artifacts)

Questions you had for me:

- For the Gemma 4 E4B: What's the exact filename of the model? Is there a separate mmproj/clip file? I need to check if our existing Gemma3ChatHandler works or if we need a new one.

mmproj-Gemma-4-E4B-Uncensored-f16.gguf and Gemma-4-E4B-Uncensored-Q5_K_M.gguf. Hopefully they'd be picked up by our standard logic. And it uses the Gemma4ChatHandler I believe. Which we use for our other gemma 4 models. (DONE — verified all 8 detection functions pass: chat format→"gemma", params→n_ctx=16384, agentic→True, mmproj found via direct candidate match, vision handler→Gemma3ChatHandler, vision params→Gemma 4 tuned. No code changes needed.)


- For the thinking/latency: Would you be willing to try a non-thinking Qwen 3.5 variant (instruct-tuned)? Or should we prioritize switching to Gemma 4 E4B for vision?

I think we should support any model that fits. But I'll try finding an instruct tuned 9B or below Qwen 3.5 variant. I feel like that might just be an option you put in the sys prompt or an argument. (NOTED — for llama.cpp, thinking mode is controlled via either (a) system prompt instruction like "Reason step by step in <think> blocks" which we already have as the thinking_mode setting, or (b) the /no_think special token some models support. For Qwen 3.5 specifically, both the 27B and any smaller variants use the same chat format, so a 9B variant should work drop-in. Our existing thinking_mode toggle in settings already controls this.)


- For the sched001 media creation flow: The current architecture dispatches tool tags in the background (fire-and-forget). For option B to work properly (create media → wait → send via Telegram), we'd need a two-phase wake handler. Is this a priority, or is the current single-pass approach acceptable for now?

Can you do it as soon as you have time. Most of our media logic has the wait built in. It waits to gather the media while it's being made so we can move it into our folder. (DONE — V9 two-phase wake handler implemented. Phase 1: brain cycle sends text to Telegram immediately. Phase 2: _post_wake_media_delivery() polls for new files via _snapshot_user_media + _wait_for_new_media (up to 180s), then sends them via Telegram as follow-up attachments. 4 new tests.)