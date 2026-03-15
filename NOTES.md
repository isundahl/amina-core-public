# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Brain swap CUDA OOM error (DONE) — Root cause: `del deps['brain']` relied on Python GC to free CUDA memory, which is non-deterministic. The Llama object's VRAM wasn't released before the new model tried to allocate. Fix: all 3 brain unload sites (swap_brain_model, transition_to_background, service_manager PersonaPlex) now call `model.close()` explicitly to free CUDA memory before deleting the reference. Swap delay increased from 1s to 3s for VRAM to settle. Please test: login, then swap to Magidonia via /memory settings.