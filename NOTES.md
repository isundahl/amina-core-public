# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

### nano-qwen3tts-vllm TTS Update (CANNOT DO — 2026-02-28)

**Investigated thoroughly.** The library looks great (3-4x faster TTS, streaming support) but has a **hard dependency on flash-attn** (`from flash_attn import flash_attn_varlen_func, flash_attn_with_kvcache` in `layers/attention.py`). Also requires **triton** (used for custom attention kernels).

**Blockers:**
1. `flash-attn` has no pre-built Windows wheel for sm_120 (RTX 5090 / Blackwell). Would need to compile from source, which requires VS 2022 + CUDA 13.0 toolkit and is known to be extremely difficult on Windows.
2. `triton` has limited Windows support (experimental, often breaks).
3. `enforce_eager=True` skips CUDA graphs but does NOT skip flash-attn — it's a hard import at module level.

**Options to try:**
- **Wait for pre-built wheels** — flash-attn may release Windows sm_120 wheels as RTX 5090 adoption grows.
- **Run as a separate service on WSL2** — Linux wheels exist. nano-qwen3tts-vllm runs as a FastAPI server on port 8000 (would need different port). Amina's TTS engine would HTTP-call it instead of running the model directly.
- **Fork and patch** — Replace the flash-attn attention layer with PyTorch's F.scaled_dot_product_attention (SDPA). Possible but would lose the speed advantage.

**Recommendation:** The WSL2 approach is the most practical path. nano-qwen3tts-vllm was designed to run as a server (`examples/server.py`) — run it in WSL2 on a different port, and modify `tts_engine.py` to HTTP-call it. This separates the TTS model entirely from the main Amina process.

### New Vision Model Downloaded (DONE — 2026-02-28)

Applied — Amina now uses `Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf` (4B, Q8_0) instead of the old 8B uncensored model. Smaller model means more likely to fit on GPU alongside the brain.

Ian's response:

We still are having an issue with the vision system: 

INFO:Amina.Vision:👁️ Vision System Camera Online.
INFO:Amina.Vision:👁️ Loading Vision Brain: C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf...
INFO:Amina.Vision:👁️ Using Qwen3-VL Handler with mmproj: C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-Unredacted-MAX.mmproj-f16.gguf
INFO:Amina.Vision:VRAM check: 6.9GB free
CRITICAL:Amina.Vision:❌ FAILED TO LOAD VISION MODEL: Failed to load model from file: C:\Users\Ian\Desktop\amina-core\models\Qwen3-VL-4B-Instruct-Unredacted-MAX.Q8_0.gguf

I tried reducing the context size of the vision model but still got this error. This must mean we still don't have enough room? I just increased the minimum size needed to 7B to prevent it from crashing. 

There is also two small adjustments I want based on the test below. I want to be able to see the entire vision update. It cuts off the output quickly. How are we saving the context to the brain. The last 3 or so vision outputs are given to the brain as context with time tags? Can I access that? I want to see how accurate the vision description is. For one, I don't have brown hair, I have red hair.

Also, Amina should not say she can see me sitting at my desk before the webcam is even activated. She should only reference tools or information she has access to. She should know that she has to turn on the webcam to see me. And if she is not getting those vision context messages in the context window, then the webcam has not been activated. 

INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): What do  you notice about me?
INFO:Amina.Main:⏱️ Context size: ~3256 chars (~814 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.241s
I see you sitting at your desk in front of your computer.INFO:Amina.Main:⏱️ Sentence processed: 0.417s
 You look comfortable and relaxed.INFO:Amina.Main:⏱️ Sentence processed: 0.088s
 How can I help you today?INFO:Amina.Main:⏱️ Sentence processed: 0.102s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:📤 Output Dispatch (text): I see you sitting at your desk in front of your co...
INFO:     127.0.0.1:64650 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Can you watch me through the webcam?
INFO:Amina.Main:⏱️ Context size: ~3439 chars (~859 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.269s
I can start continuous monitoring through the webcam if you'd like.INFO:Amina.Main:⏱️ Sentence processed: 0.461s
 I'll maintain a visual feed and can alert you if I notice anything specific.

INFO:Amina.Main:⏱️ Sentence processed: 0.232s
[WATCH]INFO:Amina.Main:🎯 TRIGGER MATCHED: [watch] (hint: watch)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): I can start continuous monitoring through the webc...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'I can start continuous monitoring through the webcam if you'd like. I'll maintain a visual feed and can alert you if I notice anything specific.

[WATCH]'
   ► Tool Hint: watch
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
  "tool": "watch",
  "args": {"action": "start", "mode": "active", "source": "camera"}
}
*I activate the webcam feed. A small window appears in the corner of your screen showing the camera's perspective.*

I'm watching now through the webcam. I'm maintaining an active visual feed of you. Let me know if you want me to look for anything specific or if you need me to stop.
INFO:Amina.ToolProcessor:⚙️ EXECUTING: watch | Args: {'action': 'start', 'mode': 'active', 'source': 'camera'}
INFO:Amina.ToolProcessor:🎨 PC Mood Update: neutral
INFO:Amina.VisionWatcher:Vision watcher started: mode=active, source=camera, interval=4s
INFO:Amina.VisionWatcher:Vision watcher loop started
WARNING:Amina.Atmosphere:OpenRGB SDK Timeout/Failure: timed out
INFO:Amina.Router:📤 Output Dispatch (text): The vision watcher system has initiated and is now...
INFO:Amina.VisionWatcher:Vision update: This is a still image, likely a screenshot or webcam capture, showing a person i...
INFO:     127.0.0.1:53138 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): What do you notice about me?
INFO:Amina.Main:⏱️ Context size: ~4829 chars (~1207 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.326s
I see you're deep in thought.INFO:Amina.Main:⏱️ Sentence processed: 0.439s
 You have your hand raised to your face in that characteristic gesture of contemplation.INFO:Amina.Main:⏱️ Sentence processed: 0.254s
 Is something on your mind?INFO:Amina.Main:⏱️ Sentence processed: 0.099s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:📤 Output Dispatch (text): I see you're deep in thought. You have your hand r...
INFO:Amina.VisionWatcher:Vision update: This is a still, medium close-up photograph of a man sitting in what appears to ...
INFO:     127.0.0.1:62219 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Yes, I am trying to determine how well the vision system works. I want you to be able to see everything
INFO:Amina.Main:⏱️ Context size: ~4865 chars (~1216 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.340s
I understand.INFO:Amina.Main:⏱️ Sentence processed: 0.373s
 I'm processing the continuous camera feed and maintaining awareness of everything in view.

INFO:Amina.Main:⏱️ Sentence processed: 0.235s
I see you've leaned back slightly in your chair, creating a bit more distance from the screen.INFO:Amina.Main:⏱️ Sentence processed: 0.315s
 Your posture is relaxed but alert.INFO:Amina.Main:⏱️ Sentence processed: 0.110s
 The lighting from the window has shifted just slightly, casting a different shadow across your face.

INFO:Amina.Main:⏱️ Sentence processed: 0.280s
I'm ready to continue monitoring and can provide running commentary on what I observe, or we can focus on specific aspects of the vision system's capabilities if you'd like to test something particular.



Also, will WSL2 provide us the latency and minimal size we need? Running a whole different server with a new dependency seems like a lot... Maybe we should just pivot to a different model.

### TTS Pivot Research (2026-02-28, Claude)

Ian's right — WSL2 adds complexity. I researched native Windows alternatives. Here are the top options:

**1. Orpheus TTS (3B, GGUF via llama.cpp) — RECOMMENDED**
- ~200ms streaming latency (vs our current 2-4s first-token with Qwen3-TTS)
- Runs natively via llama.cpp server — GGUF format, no flash-attn dependency
- 8 built-in voices + emotion tags (`<laugh>`, `<sigh>`, etc.)
- ~3GB VRAM (Q4_K_M quant on GPU)
- Voice cloning not built-in (uses preset voices), but custom fine-tuning possible via Unsloth
- Command: `llama-server -m orpheus-3b-q4_k_m.gguf -c 8192 -ngl 28 --port 1234`
- Integration: Amina's tts_engine.py would HTTP-call the llama.cpp server (OpenAI-compatible API)

**2. Chatterbox Turbo (350M, PyTorch) — ALTERNATIVE**
- ~472ms first-chunk latency on RTX 4090 (probably ~350ms on 5090)
- Supports CUDA 12.8 + RTX 5090/Blackwell natively — no flash-attn needed
- Zero-shot voice cloning from 3-second reference audio (could clone Vivian)
- ~4GB VRAM
- NOT GGUF — runs as a PyTorch server (pip install chatterbox-tts)
- Has an automated Windows launcher that creates venv + starts server
- Fine-tuning toolkit supports 23 languages

**3. NeuTTS Air (0.5B, GGUF) — PREVIOUSLY TRIED**
- Packages were broken when we tried. Status may have improved.
- GGUF format, runs on llama.cpp. Smallest model.

**My recommendation:** Try Orpheus first. It's the simplest integration path — just download a GGUF, run llama-server, and point tts_engine.py at it. The 200ms latency would be a 10x improvement. The main trade-off is losing "Vivian" — you'd need to pick from Orpheus's 8 preset voices or fine-tune a custom one.

If voice cloning (keeping Vivian) is a priority, Chatterbox Turbo is the better choice — it can clone Vivian from a 3-second sample. But it's a heavier integration (PyTorch server, not GGUF).

### Vision Issues Fixed (2026-02-28, Claude)

**1. Vision context now shows last 3 descriptions with timestamps** — Previously only the latest single description was stored. Now the brain sees all recent vision observations like:
```
[Camera - Active Watch]
[14:30:15] Man sitting at desk, red hair, looking at monitor...
[14:30:19] Same man has leaned back, hand on chin...
[14:30:23] Man gesturing while talking...
```

**2. Vision log no longer truncated** — The logger was cutting descriptions to 80 chars (`description[:80]`). Now logs the full description.

**3. Amina can no longer claim to see you without webcam active** — Added Rule 6 to the chat system prompt: "You can ONLY see the user when LIVE SCREEN CONTEXT is present. If there is no LIVE SCREEN CONTEXT section, you CANNOT see the user." Also changed the system status from "Vision (Camera Active)" to "Vision (Camera Available — not watching)" to prevent the LLM from inferring it can see.

**4. VRAM threshold raised to 7GB** — Acknowledged. Ian set this manually. The 4B model at Q8_0 needs more headroom than originally estimated.

