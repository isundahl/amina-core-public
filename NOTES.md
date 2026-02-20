# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

(DONE) Vision model still failing after mmproj download — investigated 2026-02-20. Root cause: llama-cpp-python 0.3.16 (from PyPI, Aug 2025) doesn't support the 'qwen3vl' architecture. The model GGUF and mmproj files are fine. The fix requires upgrading to JamePeng's fork of llama-cpp-python which has Qwen3-VL support + cu130 wheels. Steps:
1. Go to https://github.com/JamePeng/llama-cpp-python/releases
2. Download a cu130 Windows wheel for Python 3.13 (cp313)
3. Install: pip install --upgrade --force-reinstall <path-to-wheel>
4. Verify: python -c "from llama_cpp.llama_chat_format import Qwen3VLChatHandler; print('OK')"
Updated vision.py to try Qwen3VLChatHandler first with Qwen25VL fallback.