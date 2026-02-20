# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

I tried vision mode and it failed to load our model: (DONE — see below)

**Claude Code (2026-02-19):** Root cause identified and fixed. The vision model requires TWO GGUF files: the main LLM weights (qwen3-uncensored-vision-8b.gguf — you have this) and a separate mmproj (multimodal projector) file (~752MB). The old code was trying to use the main model as both, which fails. Fixed vision.py to use Qwen25VLChatHandler and auto-search for mmproj files.

**ACTION NEEDED:** Download the mmproj file. Best match: https://huggingface.co/prithivMLmods/Qwen3-VL-8B-Instruct-abliterated-v2-GGUF — grab the Q8_0 mmproj file (~752MB) and save it as: `models\qwen3-uncensored-vision-8b-mmproj.gguf`

---

Transition to background mode was successful, but after I logged in again, the brain failed to load: (DONE — see below)

**Claude Code (2026-02-19):** Root cause: GPU VRAM not freed after `del deps['brain']`. Python's GC doesn't always reclaim GPU memory immediately. Fixed in two places: (1) `transition_to_background()` now runs `gc.collect()` + `torch.cuda.empty_cache()` + `torch.cuda.synchronize()` after deleting brain. (2) `transition_to_active()` now has retry logic (3 attempts with VRAM cleanup between each) in case memory isn't freed on first try. Please test again by going to background and re-authenticating.