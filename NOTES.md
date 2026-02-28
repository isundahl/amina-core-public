# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

### Vision VRAM Issue (DONE — 2026-02-28)

**Root cause of 0.0GB report:** The previous VRAM check used `torch.cuda.mem_get_info()` which can report inaccurate free memory on Windows when llama-cpp-python allocates VRAM outside PyTorch's allocator. Your brain model (24B Q5_K_M) at 16K context uses ~20-23GB (model weights ~16-17GB + KV cache ~4-6GB), plus TTS (~1.5-2GB) = ~22-25GB of 32GB. So there genuinely may only be ~7-10GB free, but `torch.cuda.mem_get_info` was reporting 0.0GB incorrectly.

**Fixes applied:**
1. **Switched to your new 4B model** — `Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf` + matching mmproj. Only needs ~5GB VRAM (vs ~7GB for the old 8B model), so it should fit on GPU with the brain loaded.
2. **VRAM detection now uses nvidia-smi first** (driver-level, most reliable on Windows), with PyTorch `mem_get_info` as fallback. Threshold lowered from 7GB to 5GB for the smaller model.
3. You'll now see a log line like `VRAM check: X.YGB free` so you can verify the reported value.

### Atmosphere UnicodeEncodeError (DONE — 2026-02-28)

**Root cause:** The emoji characters (⚠️, ❌, 🚀) in atmosphere.py log messages can't be encoded by Windows' cp1252 codec when written to stderr. When OpenRGB times out, the exception handler logs with emoji → logger crashes → the error handler tries to print a traceback that ALSO contains emoji → cascading UnicodeEncodeError.

**Fix:** Removed emoji from all log messages in `_send_pc()` and `_ensure_openrgb_running()`. These are the specific methods that run in background threads where the crash happens. Other files still use emoji in logs but only crash if they run in threads that write to cp1252 stderr — we can strip more if needed.

### nano-qwen3tts-vllm TTS Update (CANNOT DO — 2026-02-28)

**Investigated thoroughly.** The library looks great (3-4x faster TTS, streaming support) but has a **hard dependency on flash-attn** (`from flash_attn import flash_attn_varlen_func, flash_attn_with_kvcache` in `layers/attention.py`). Also requires **triton** (used for custom attention kernels).

**Blockers:**
1. `flash-attn` has no pre-built Windows wheel for sm_120 (RTX 5090 / Blackwell). Would need to compile from source, which requires VS 2022 + CUDA 13.0 toolkit and is known to be extremely difficult on Windows.
2. `triton` has limited Windows support (experimental, often breaks).
3. `enforce_eager=True` skips CUDA graphs but does NOT skip flash-attn — it's a hard import at module level.

**Options to try:**
- **Wait for pre-built wheels** — flash-attn may release Windows sm_120 wheels as RTX 5090 adoption grows.
- **Run as a separate service on WSL2** — Linux wheels exist. nano-qwen3tts-vllm runs as a FastAPI server on port 8000 (would need different port). Amina's TTS engine would HTTP-call it instead of running the model directly.
- **Fork and patch** — Replace the flash-attn attention layer with PyTorch's F.scaled_dot_product_attention (SDPA). Possible but would lose the speed advantage.

**Recommendation:** The WSL2 approach is the most practical path. nano-qwen3tts-vllm was designed to run as a server (`examples/server.py`) — run it in WSL2 on a different port, and modify `tts_engine.py` to HTTP-call it. This separates the TTS model entirely from the main Amina process.

### New Vision Model Downloaded (DONE — 2026-02-28)

Applied — Amina now uses `Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf` (4B, Q8_0) instead of the old 8B uncensored model. Smaller model means more likely to fit on GPU alongside the brain.
