# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) — Claude Code findings & fixes (2026-03-01, 3rd review):
1. **CRITICAL BUG FIXED**: vision_watcher.py line 166 was calling `self.vision_model` but VisionWatcher has no `vision_model` attribute. Fixed to `vision_system.vision_model`. This caused an AttributeError caught as "Vision analysis failed" on every watcher cycle.
2. **n_ctx too small**: Increased from 4096 to 8192. Gemma 3 VL image tokens can be 256-1024+, plus template tokens. At n_ctx=4096, the combined image+text tokens were exceeding capacity → "Invalid input batch" error.
3. **n_batch increased**: 1024 to 2048. The text chunk before the image token needs to fit in a single eval batch.
4. **flash_attn=True added**: Gemma 3 requires non-causal attention for image chunks (confirmed in mtmd_cpp.py). Without flash_attn, the decode can fail.
5. **VRAM threshold**: Increased from 6GB to 7GB to account for larger KV cache with n_ctx=8192.
6. **Diagnostic script created**: `python scripts/test_vision_model.py` — tries 5 configurations (GPU+flash, GPU no flash, smaller batch, original settings, CPU). Run this to find the working config.
**NEXT STEP FOR IAN**: Run `python scripts/test_vision_model.py` to test which configuration works. If Config 1 (GPU+flash_attn, n_ctx=8192) works, vision should now work in Amina too.


I ran the test_vision_model.py, here are the results:

============================================================
ALL CONFIGURATIONS FAILED
The Gemma 3 4B VL model cannot produce output with any tested config.
Consider:
  1. Upgrading llama-cpp-python (JamePeng fork) to latest
  2. Trying a different vision model
  3. Checking GPU driver version
============================================================

(DONE) I tried upgrading the llama-cpp-python several times, never worked and I have tried several different gemma models. We cannot figure out how to implement the gemma vl. I ended up just going back to the Qwen 3 VL 4B Max model, it works now and it requires ~6.5 GB of memory from profiling. Is there a redundancy with screen_watcher.py and vision_watcher.py. Can you merge the two, it looks like vision_watcher is just legacy code, but harvest anything needed from there to put into vision_watcher.py and delete the references of it.

We should have only two seperate calls to the vision model, one for screenshots and one for camera.

Claude Code (2026-03-02): Done. Deleted screen_watcher.py (was legacy — not imported anywhere, used HuggingFace transformers + flash_attention_2 which don't work on Windows). Harvested the active window tracking (pygetwindow) into vision_watcher.py — screen source now includes active window title in the brain context and triggers re-analysis on window switches. Vision calls are: (1) VisionSystem.analyze() for direct camera queries via orchestrator, (2) VisionWatcher._analyze_frame() for continuous monitoring (screen or camera). Vision model path confirmed as Qwen3-VL-4B, VRAM threshold 6.5GB.