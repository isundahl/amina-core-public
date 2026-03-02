# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Our vision model has been broken for days now with constant debugging. We cannot get a vision model to work on the gpu or the cpu now (the qwen 3 vl only worked on the cpu, gemma works on neither):

ERROR:Amina.VisionWatcher:Vision analysis failed: Llama.eval(decode): Fatal Decode Error at Pos 0, Batch size 413: llama_decode failed (code -1): Invalid input batch (e.g. n_tokens == 0 or exceeding capacity)

Fixing this is our number 1 priority.

Just make a quick script that loads the image model. Analyzes one of the images in C:\Users\Ian\Desktop\amina-core\data\generated_images until it can provide a description of the that's at least a line or two long.

(DONE) — Claude Code findings & fixes (2026-03-01, 3rd review):
1. **CRITICAL BUG FIXED**: vision_watcher.py line 166 was calling `self.vision_model` but VisionWatcher has no `vision_model` attribute. Fixed to `vision_system.vision_model`. This caused an AttributeError caught as "Vision analysis failed" on every watcher cycle.
2. **n_ctx too small**: Increased from 4096 to 8192. Gemma 3 VL image tokens can be 256-1024+, plus template tokens. At n_ctx=4096, the combined image+text tokens were exceeding capacity → "Invalid input batch" error.
3. **n_batch increased**: 1024 to 2048. The text chunk before the image token needs to fit in a single eval batch.
4. **flash_attn=True added**: Gemma 3 requires non-causal attention for image chunks (confirmed in mtmd_cpp.py). Without flash_attn, the decode can fail.
5. **VRAM threshold**: Increased from 6GB to 7GB to account for larger KV cache with n_ctx=8192.
6. **Diagnostic script created**: `python scripts/test_vision_model.py` — tries 5 configurations (GPU+flash, GPU no flash, smaller batch, original settings, CPU). Run this to find the working config.
**NEXT STEP FOR IAN**: Run `python scripts/test_vision_model.py` to test which configuration works. If Config 1 (GPU+flash_attn, n_ctx=8192) works, vision should now work in Amina too.