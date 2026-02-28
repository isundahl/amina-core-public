# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

My response to your information below:

I cloned the repository and installed it. I saved it under amina-core\models\nano-qwen3tts-vllm\. I wasn't able to get a successful test yet. I'm keeping the below information for you just as reference:

Multi-User: I like the approach, I'd like to start the phases. One limiter I'll add on is to keep in mind that this architecture is focused on 3 primary users, you don't have to suppport more than 3 concurrently depending on if that helps optimization. Me (Ian) and Maia are the main users, amina core should be prioritized towards being customized to those two users. And a third "default" user. In the future I'll try to design more tickets that optimze our setup to be personal to me and Maia, but keep that in mind in the architecture. Amina is like a third family member who only talks to us and one unknown who she keeps our information private from. But to me and Maia, she is like a family member. That's the ultimate goal, a very capable AI that has a lot of personality and is like a third family member. 

---

### nano-qwen3tts-vllm Implementation Plan (Claude Code, 2026-02-27)

Researched the swap. Good news — the library directly supports our exact setup:
- **Model**: `Qwen3-TTS-12Hz-0.6B-CustomVoice` (same as ours)
- **Speaker**: "Vivian" (built-in, same as ours)
- **Dependencies**: `qwen-tts`, `transformers`, `torch` (all already installed)
- **Install**: `pip install -e .` from git clone (not on PyPI yet)
- **API**: `Qwen3TTSInterface.from_pretrained()` → `generate_custom_voice(text, language, speaker)` → codec chunks → decode to WAV

**Potential blockers:**
1. Flash Attention on Windows + RTX 5090 (sm_120) has known issues. Library says "recommended" not required — we can use `enforce_eager=True` to skip CUDA graphs if needed.
2. The library uses its own model loading (not our existing `qwen_tts` package). We'd need to change `tts_engine.py` to use the new interface.
3. Streaming: returns codec chunk generators (can stream), but we'd need to adapt our `generate_audio_bytes()` to use the new decode API.

**Next steps** (when Ian confirms):
1. `git clone` the repo and `pip install -e .`
2. Quick test: generate one sentence with Vivian, verify quality matches
3. If it works, swap `tts_engine.py` to use `Qwen3TTSInterface` instead of `qwen_tts`
4. If Flash Attention fails, fall back to `enforce_eager=True`

Estimated change: ~50 lines in `tts_engine.py`. The rest of the system stays the same since TTS is already abstracted. **I want to do a test install first before modifying code** — shall I go ahead and install it, or do you want to do that manually?

---

Can we put in your instructions / claude md to not access any of the user data. Like specifically the memories. Make we should make a seperate subfolder for that or just put in an instruction not to read that in. (DONE — Added "User Data Privacy" section to CLAUDE.md with explicit list of files not to read: journal_*.json, profile_*.json, recent_*.json, personality_*.txt. Only data/tickets.json remains read/write accessible.)