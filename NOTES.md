# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Is there any fix for this?

### Gemma-4 Ortenzya 31B OOM fix — FIXED, n_ctx raised to 16384 (DONE)

You're right to question it — the model IS capable of 256k context natively (`n_ctx_train = 262144`). The "128k context" you see elsewhere comes from models using proper **sliding window attention (SWA)** caching, which only needs `window_size` KV slots per SWA layer instead of the full context. Here's the actual breakdown for Gemma 4 31B:

**Real architecture (from GGUF metadata):**
- 60 layers: 50 SWA (`sliding_window=1024`) + 10 global (every 6th layer)
- SWA layers: 16 KV heads × head_dim 256 = 4096 dims per token
- Global layers: 4 KV heads × head_dim 512 = 2048 dims per token
- Weights: 20.16 GiB (Q5_K_M)

**Why KV is large right now:** llama.cpp currently uses `full-size SWA cache` — it allocates `n_ctx` cells for ALL layers (SWA and global), not just `window_size=1024` for SWA layers. This is a known limitation (see PR #13194). When llama.cpp fixes this, SWA layers would only need 1024×4096×2 = 8 MB each instead of 16384×4096×2 = 128 MB each, and 128k+ context would easily fit.

**Current KV at n_ctx=16384 (fp16):**
- SWA: 50 × 16384 × 8192 bytes = 12.5 GiB
- Global: 10 × 16384 × 4096 bytes = 1.25 GiB
- Total: 13.75 GiB + 20.16 GiB weights = **33.9 GiB → OOM on 32 GiB**

**Fix applied (Q8_0 KV cache, `type_k=8, type_v=8`):** Q8_0 halves bytes-per-element, so:
- Total KV at 16k: ~7.2 GiB + 20.16 GiB = **~27.4 GiB → fits with 4.6 GiB headroom** ✓
- Both `gemma-4-31b` and `gemma-4-ortenzya` patterns updated to `n_ctx=16384, type_k=8, type_v=8`
- `AsyncLlamaCPP` now accepts `type_k`/`type_v` and passes them through to llama.cpp