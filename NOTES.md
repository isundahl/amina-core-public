# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Our vision model was still failing to load even with 8 GB of VRAM. I asked Gemini for help and she said the failure is happening in my core engine. (DONE - 2026-03-01)

**Claude Code response:** Switched to Gemma 3 4B VL as requested. Here's what was done:

1. **Default model changed** to `Gemma-3-4B-VL-it-Gemini-Pro-Heretic-Uncensored-Thinking_Q6_k.gguf` + matching mmproj. The `Gemma3ChatHandler` is available in your llama-cpp-python 0.3.27 (JamePeng fork) and accepts `clip_model_path`.

2. **Auto-detection** added — `_select_chat_handler()` picks the right handler (Gemma3 vs Qwen3VL vs Qwen25VL) based on the model filename. If you ever want to swap models, just change `VISION_MODEL_PATH` and `VISION_MMPROJ_PATH` at the top of vision.py.

3. **GPU-with-CPU-fallback** — The model now tries GPU first (`n_gpu_layers=-1`). If GPU load crashes (like the "invalid vector subscript" error), it automatically retries with `n_gpu_layers=0` (CPU). Previously it would just give up.

4. **Live GPU test** added — Run `AMINA_LIVE_TESTS=1 pytest tests/test_vision.py::test_vision_model_loads_on_gpu -s` to verify the Gemma model loads on GPU. This test runs with `verbose=True` so you can see the full llama.cpp debug output.

5. **9 new unit tests** (non-live) for mmproj search, handler selection, VRAM check, missing file handling, and GPU-to-CPU fallback.

**About the "invalid vector subscript" error:** This is a C++ level crash inside llama.cpp when the GGUF tensor layout doesn't match what the CUDA kernel expects. It happens when the compiled llama.cpp binary doesn't support the model's architecture on GPU, even though the model identifier is recognized. Gemma 3 has better GPU support in recent llama.cpp builds, so this should work. If it still fails on GPU, the new fallback will catch it and load on CPU automatically.

**To test:** Restart Amina and check the logs. You should see either "Vision Model Loaded Successfully (GPU)" or "GPU load failed: ... -- falling back to CPU" followed by "Vision Model Loaded Successfully (CPU fallback)".

