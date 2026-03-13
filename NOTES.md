# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

In the thinking steps, I can see our model though the music player was active despite this being the first chat (it was not).

*Selection:* "Good evening, Ian. I trust you're ready to make some noise tonight." (Slightly cheeky given the music system is active, but maybe too specific).

The brain swap still doesn't work for the same reason: (DONE — Removed state guard entirely. swap_brain_model() now auto-transitions to ACTIVE from ANY non-ACTIVE state. No more "Cannot swap" errors.)

"Swap failed: Brain swap failed: Cannot swap brain while in background state (need ACTIVE)" It was active.

Okay, so the issue with the workspace mode is clearly the "agent" has no knowledge of the previous work. We need to read that previous work into the context so that it can incrementally improve on it's own work. It's rewriting the file from scratch every single time. And I disagree with the model not being primed for agentic coding. Qwen 3.5 is specifically marketed as a model that is used for agentic workflows and many people use it that way. We just haven't been able to yet. We need to increase the input context and the output size for the agentic workflow.
Here is an example:
"""I have to admit I am quite impressed. My hardware is an Nvidia Geforce RTX 3060 with 12 GB VRAM so it's quite limited. I have been "model-hopping" to see what works best for me.
I mainly did my tests with Kilo Code but sometimes I tried Roo Code as well
Originally I used a customized Qwen 2.5 Coder for tools calls, It was relatively fast but usually would fail doing tool calls.

Then I tested multiple Unsloth quantizations on Qwen 3 Coder. 1-bit quants would work also relatively fast but usually failed doing tool calls as well. However I've been using UD-TQ1_0 for code completion with Continue and has been quite good, better than what I experienced compared to smaller Qwen2.5 Coder models. 2-bit quants worked a little bit better (it would still fail sometimes), however it started feeling really slow and kinda unstable.

Then, similarly to my original tests with Qwen 2.5, tried this version of Qwen3, also optimized for tools (14b), my experience was significantly better but still a bit slow, I should probably have gone with 8b instead. I noticed that, these general Qwen versions that are not optimized for coding worked better for me, probably because they were smaller and would fit better, so instead of trying Qwen3-8b, I went with Qwen3.5-9b, and this is where I got really surprised.

Finally had the agent working for more than an hour, doing kind of significant work and capable of going on by itself without getting stuck.

I know every setup is different, but if you are running on consumer hardware with limited VRAM, I think this represents amazing progress.

TL;DR: Qwen 3.5 (9B) with 12 VRAM actually works very well for agentic calls. Unsloth-Qwen3 Coder 30B UD-TQ1_0 is good for code completion"""

So this user is impressed with 3.5 9B on their rtx 3060, but we can't get agentic coding to work on the 35B model at all. I ended up switching to the 27B Q5_K_M Qwen 3.5 as a default, so now we freed up even more vram with that default. I think the context window is our main issue. If we are doing agentic steps, the model should be working on the previous code and making improvements recursively, but it isn't because we must not be inputting that. We have to utilize the context window and tools available and we need to increase the maximum output tokens again for the agentic mode. If it's creating a ski resort video game for example, it needs room to write.

Here is another post:

"""
Qwen3.5-27B-IQ3_M, 5070ti 16GB, 32k context: ~50t/sDiscussion (self.LocalLLaMA)

submitted 15 hours ago * by ailee43

I wanted to share this one with the community, as i was surprised I got it working, and that its as performant as it is. IQ3 is generally really really bad on any model... but ive found that not to be the case on Qwen3.5 since the 27B is just so capable.

My starting point was this: https://github.com/willbnu/Qwen-3.5-16G-Vram-Local but I wasnt able to fully reproduce the results seen until i configured as below.

Benchmark comparison - Baseline (ctx-checkpoints=8, Q3_K_S): prompt ≈ 185.8 t/s, gen ≈ 48.3 t/s — qwen-guide/benchmark_port8004_20260311_233216.json

ctx-checkpoints=0 (same model): prompt ≈ 478.3 t/s, gen ≈ 48.7 t/s — qwen-guide/benchmark_port8004_20260312_000246.json

Hauhau IQ3_M locked profile (port 8004): prompt ≈ 462.7 t/s, gen ≈ 48.4 t/s — qwen-guide/benchmark_port8004_20260312_003521.json

Final locked profile parameters - Model: Qwen3.5-27B-Uncensored-HauhauCS-Aggressive-IQ3_M.gguf - Context: 32,768 - GPU layers: 99 (all 65 layers on GPU) - KV cache types: K=iq4_nl, V=iq4_nl - Batch / UBatch: 1024 / 512 - Threads: 6 - ctx-checkpoints: 0 - Reasoning budget: 0 - Parallel: 1 - Flash attention: on - Launcher script: scripts/start_quality_locked.sh - Port: 8004
"""

We need to increase the context to 32k minimum to get that agentic memory so it can work across steps. We've got double the capabilities of a 5070 TI. (DONE — Context increased to 32768, workspace max output doubled to 8192, HTML context threshold raised to 24000 chars)

Also, let's just go ahead and make the switch to cosy voice next time you get the chance, just make sure TTS is loadable and deloadable and that you delete qwen 3 TTS. I think that'll free up some VRAM. We should have a default option that deloads whisper/parakeet and tts when starting our sandbox. You can keep them, but the default check mark is when you launch workspace you deload those to maximise our compute and vram. (DONE — CosyVoice microservice built. TTS now runs as HTTP client to CosyVoice subprocess on port 8999. Qwen3-TTS replaced in tts_engine.py. TTS is loadable/deloadable. Workspace preflight has "Deload voice & mic" checkbox, checked by default. qwen-tts package can be uninstalled once you confirm CosyVoice works.)