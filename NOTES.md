# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Puffin Handler / Qwen3.5-27B Vision (DONE)

You were right — Qwen3.5-27B IS natively multimodal (early-fusion ViT + LLM). I was wrong to call it text-only. The mmproj file is exactly what gives it vision. I've fixed:

1. **puffin_handler.py**: Now uses Qwen3.5-27B-HauhauCS-Aggressive + its mmproj (not the 8B VL model).
2. **find_brain_mmproj() in server.py**: Was FAILING to find mmproj files for Qwen3.5 models because the quant suffix (Q5_K_M) didn't match the mmproj filename (which uses the base name without quant). Added quant-stripped matching. This likely also affected "brain" vision mode.
3. **_find_mmproj() in vision.py**: Same quant-stripped pattern fix.

The original hallucination (puffin → golden retriever) may have been caused by a known llama.cpp batch size bug with Qwen3.5 vision (GitHub issue #19929 — token padding issue). Please test: `python scripts/puffin_handler.py`. If it still hallucinates, the JamePeng llama-cpp-python wheel may need updating to include the fix.


Also, get to these tickets if you have time after:

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB. We should just make a commonized function before every new tool load that checks how much VRAM we have available and if we don't have enough recommends reducing the brain model, getting rid off TTS, etc. until we do. (DONE — centralized check_vram_available() and check_vram_for_service() in main_service.py with per-service VRAM budgets. GET /api/service/vram endpoint for frontend. Suggests what to unload when VRAM is low. Next step: wire into service startup paths to auto-prompt users.)

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.
