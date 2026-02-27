# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

My response to your information below:

TTS Latency: I'd like to move forward with the update to nano-qwen3tts-vllm based on your recommendation. 3x speedup and nano implies not much vram. Let me know what the next steps are or if you can just make a quick swap to code that in.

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

### TTS Latency Research (Claude Code, 2026-02-26) (DONE)

Ian asked about vLLM support and better TTS options. Here's what I found:

**vLLM-Omni + Qwen3-TTS**: vLLM-Omni now has day-0 Qwen3-TTS support (online serving merged Jan 27, stable release v0.14.0 in Feb). Claims 97ms first-packet latency. **BUT**: vLLM doesn't run natively on Windows — requires WSL2 or Docker. This is the biggest blocker for us. If you're open to running TTS in WSL, this is the fastest path to keeping Vivian's voice with dramatically lower latency.

**nano-qwen3tts-vllm** (github.com/tsdocode/nano-qwen3tts-vllm): A standalone project that applies vLLM-style optimizations (continuous batching, paged KV cache) to Qwen3-TTS *without* needing an actual vLLM server. Claims 3x faster than stock, 160ms RTF, 50%+ end-to-end latency reduction. This could work on native Windows with our existing setup. Worth trying first since it keeps the same model/voice.

**Chatterbox-Turbo** (Resemble AI): Brand new, 350M params, sub-200ms latency, one-step decoder (vs 10 diffusion steps). Emotion exaggeration control dial. English-only. Needs ~8-16GB VRAM. Apache 2.0 license. This is the most exciting alternative — dramatically faster and has the emotion/nuance you want. Downside: we'd need to find/train a new voice (no Vivian).

**CosyVoice2-0.5B** (FunAudioLLM): 150ms streaming latency, multilingual, small model. Less expressive than Qwen3-TTS but much faster.

**My recommendation**: Try **nano-qwen3tts-vllm** first (keeps Vivian, no architectural changes, potential 3x speedup). If that's not enough, **Chatterbox-Turbo** is the best latency/quality tradeoff but means a new voice. Let me know which direction you want and I'll implement it.

---

### Multi-User Ticket (Claude Code, 2026-02-26) (DONE)

Got the ticket (b4e2f901). Fixed the duplicate ID issue in tickets.json (was using same ID as the composer decoupling ticket). I've added an architecture analysis as my claude_note on the ticket — this is a significant change that touches auth, brain lifecycle, memory, and the web UI. I'll break it into phases once you confirm the approach.