# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still have an issue with the vision system. (DONE — see below)

**Claude Code answer (2026-02-28):** Gemini was wrong. The model architecture IS supported — JamePeng's fork 0.3.26 has Qwen3VLChatHandler and sm_120 CUDA support. The real issue is **VRAM exhaustion**: TTS (~3.8GB) + Brain 24B with 32K context (~28GB) = all 32GB consumed, leaving 0GB for the 8B vision model (~7GB). The error message from llama.cpp is misleading — it says "Failed to load model from file" when it's actually an OOM.

**Fix applied:** Added dynamic VRAM check in `src/tools/vision.py` — before loading, it queries `torch.cuda.mem_get_info()`. If <7GB free, it loads the vision model on CPU instead of GPU. CPU inference is slower (~10-30s per analysis vs 2-5s on GPU) but functional. No model swap or dependency changes needed.

**If you want GPU vision speed later**, the options are: (1) reduce brain n_ctx from 32768 to 16384 (frees several GB), (2) swap to a smaller vision model (4B instead of 8B), or (3) the nano-qwen3tts-vllm swap might use less VRAM than current TTS, freeing room.

Can you also continue working on the multi-user 3 legged story? (DONE — Phase 2 implemented, see below)

**Claude Code update (2026-02-28):** Multi-user Phase 2 is complete. Changes:
- `execute_brain_cycle()` now accepts a `user` parameter — each request carries user identity from API/WebSocket through the entire pipeline
- Per-cycle memory context switch: `switch_user()` called before each brain cycle when user changes
- Per-cycle personality injection: each user gets their own personality_*.txt loaded per cycle
- WebSocket events (tokens, audio, cards) are now scoped to the requesting user
- Orchestrator memory archives use the actual requesting user instead of "System"
- Brain mutex (asyncio.Lock) already serializes concurrent access — if Ian and Maia overlap, requests queue correctly
- INPUT_QUEUE now carries 3-tuples: (text, source, user) from all input paths (API, WebSocket, mic)

**What works now:** Ian and Maia can log in via web UI simultaneously. Each sees only their own chat/audio. Memory contexts switch per-request. Personalities are per-user.

**Phase 3 (future):** Per-user tool isolation — e.g., separate music player queues, per-user atmosphere settings.