# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The TTFT updates for the brain are perfect right now. The responses are almost instanteanous so I think we can save the context window adjustments for the future. I like the idea of having a massive context window. The biggest latency issue for us right now is the TTS. We need to continue exploring options to fix that. I guess the vLLM support still doesn't exist? But hopefully it comes around soon. I'm not sure if any of the TTS open models are close to Qwen 3, but we should keep an eye on other options. I want a cutting edge top performing english model with emotion and nuance. If you think anything would work better, I can download it.

I am going to add another ticket, but I want the ability to support multiple users at the same time. Meaning more than one user can be logged in or logged out. I think the microservices and brain would all have to be guarded with a lock and then if it's currently being used, you'd just wait. And you'd only use the context and history of your own profile.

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