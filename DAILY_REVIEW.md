# Review - 2026-04-15 (One Hundred and Twenty-Fifth Review)

## Changes Made

### 1. GPU inference lock — prevents vision+brain CUDA crash (`src/tools/vision_watcher.py`, `src/main_service.py`)

**Issue:** Ian's logs showed repeated `ERROR:Amina.VisionWatcher:Vision analysis failed: Llama.eval(decode): Fatal Decode Error at Pos 0, Batch size 95: llama_decode failed (code -1)`. Root cause: the brain model and vision model are separate Llama instances on the same GPU with no synchronization. When the vision watcher's 4-second timer fires while the brain is mid-stream, both call `llama_decode()` concurrently, corrupting CUDA graph state.

**Fix:** Added `_gpu_inference_lock` (asyncio.Lock) shared between brain and vision:
- Brain streaming acquires the lock before `stream_chat()` and releases in `finally` block
- Vision `_analyze_frame()` checks if lock is held — if busy, silently skips that analysis cycle instead of crashing
- Non-blocking pattern: vision never waits for brain, just skips. Brain never waits for vision.

### 2. Lowered PROACTIVE_STEPS 8→3 (`src/tools/vision_watcher.py`)

**Issue:** Ian requested: "Let's try like 3 or 4? But we again have to make sure she's not too heavily pushed to make a comment."

**Fix:** Changed `PROACTIVE_STEPS = 8` to `PROACTIVE_STEPS = 3`. At 4-second intervals in active mode, this means Amina considers commenting after ~12 seconds of silent observation (was ~32 seconds). The balanced prompt remains unchanged — brain can still respond `[SILENT]` to stay quiet.

### 3. Dynamic vision history context (`src/tools/vision_watcher.py`)

**Issue:** Ian requested a more dynamic vision context instead of "just plopping in the last 5 visual analyses." Wanted: current screen + history of differences, preserving the session narrative.

**Fix:**
- `MAX_VISION_HISTORY` increased from 5 → 10 to preserve longer session narrative
- New `_build_vision_context()` method produces structured context:
  - Header: source type and mode
  - Active window title
  - "CURRENT: [full latest description]" — the most recent analysis in full
  - "Earlier observations: [abbreviated]" — previous entries truncated to 200 chars each, in reverse chronological order
- Both `_watch_loop` and `capture_fresh_context` use this new builder
- Brain sees the full current state plus a compressed history, instead of N raw dumps

### 4. Microphone noise gate hardening (`src/inputs/microphone.py`)

**Issue:** Ian reported "the microphone was hallucinating" — phantom transcriptions like "You", "I", "Mm-hm", "For more information visit www.fema.gov" from background noise. The noise fragments were low-energy but passed the old noise gate (threshold 500) and minimum speech duration (200ms).

**Fix:**
- Noise gate threshold: 500 → 1500 (rejects low-energy ambient hum, keyboard clicks, breathing)
- Minimum speech duration: 200ms → 400ms (rejects short clicks/pops that the VAD briefly classifies as speech)
- TitaNet speaker verification IS working (confirmed in Ian's logs: "TitaNet loaded on cuda:0", "Speaker gate active for: Ian") but the fragments were so low-energy they triggered the VAD without being substantial enough for speaker verification to reject them

### 5. CosyVoice + Vision log spam gated behind DEBUG (`src/tools/cosyvoice_manager.py`, `src/tools/vision_watcher.py`)

**Issue:** Ian reported "hide a lot of these logs behind our debug flag, specifically the vision outputs and the cosy voice ones. It spams during vision mode."

**Fix:**
- CosyVoice subprocess output: routine synthesis logs demoted from INFO to DEBUG. Errors and warnings remain at INFO.
- Vision watcher: full description logged at DEBUG, abbreviated 120-char summary at INFO. Raw vision response already at DEBUG.
- Use `--debug` flag to see full output when needed.

### 6. Regression tests (10 new, 1 updated)

**GPU inference lock (3 new):**
- `test_analyze_frame_skips_when_gpu_busy` — verifies vision skips when brain has lock
- `test_analyze_frame_runs_when_gpu_free` — verifies vision runs normally when free
- `test_gpu_inference_lock_is_asyncio_lock` — type safety check

**Dynamic vision context (5 new):**
- `test_build_vision_context_empty` — empty history returns empty string
- `test_build_vision_context_single_entry` — single entry shows as CURRENT
- `test_build_vision_context_multiple_entries` — multiple entries: CURRENT + abbreviated history
- `test_build_vision_context_preserves_window_title` — window title in context
- `test_max_vision_history_is_10` — verifies new MAX_VISION_HISTORY value

**Mic noise threshold (2 new):**
- `test_noise_gate_threshold_increased` — verifies 1500 threshold in source
- `test_min_speech_ms_increased` — verifies 400ms min speech duration

**Updated:**
- `test_proactive_steps_constant` — updated assertion from 8 to 3

## Issues Found (Not Fixed)

- **`find_slot: non-consecutive token position` spam** — These messages come from llama.cpp's C++ backend writing directly to stdout, not through Python logging. Cannot be suppressed from Python. They appear when the Qwen3.5 vision model processes multi-modal inputs. Harmless but noisy. Would require rebuilding llama-cpp-python with modified logging or piping stdout.
- **FastAPI `on_event` deprecation warning** — `@app.on_event("startup")` in main_service.py line 1731. FastAPI recommends using lifespan event handlers instead. Low priority cosmetic fix.
- **sched001 V7.1** — Autonomous daily check-in with Telegram media still pending.

## Dependency Status

- No dependency changes this session
- Safe upgrades still available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff

## Tickets Addressed

- No ticket status changes — all work was from NOTES.md direct feedback

## Test Results

**1346 passed, 0 failed, 2 deselected** (10 new tests, 1 updated)

## Watch Items

- **Mic noise threshold verification** — Ian should test vision mode with desktop mic. If legitimate speech is now being rejected (threshold too high), lower from 1500 to ~1000.
- **GPU inference lock impact** — The vision watcher will skip analysis cycles when brain is streaming. In heavy conversation, vision context may update less frequently. If this is a problem, could add a post-stream "catch-up" analysis.
- **PROACTIVE_STEPS = 3 tuning** — ~12 seconds between potential unprompted comments in active mode. If too frequent, increase to 4-5.
- **Dynamic vision context quality** — The abbreviated history (200 chars) may lose important details from longer descriptions. Monitor brain response quality.
- **sched001 V7.1** — Autonomous daily check-in with Telegram media (high priority per NOTES.md)

## Suggested Next Steps

1. **Test vision mode** — Desktop mic with these noise threshold changes. Verify phantom inputs are gone while real speech still works.
2. **sched001 V7.1** — Implement autonomous daily check-in with Telegram media sharing
3. **Multi-persona mode** — Ticket 1705ee92, substantial feature but Ian wants it
4. **Safe dependency upgrades** — aiofiles, fastapi, uvicorn when time permits

---

# Review - 2026-04-14 Night (One Hundred and Twenty-Fourth Review)

## Changes Made

### 1. Fixed vision VRAM crash — removed CPU fallback (`src/tools/vision.py`)

**Issue:** Ian reported that running vision with the Gemma 4 26B model crashed because VRAM was saturated (only 0.5GB free). The system fell back to loading the vision model on CPU, which caused a fatal CUDA graph crash: `CUDA error: operation not permitted when stream is capturing`. The crash was caused by the CPU-computed vision tensors desyncing with the GPU text generation pipeline.

**Fix:** Removed the CPU fallback path entirely. When VRAM is insufficient (`< 6.5GB free`), `_load_vision_model()` now refuses to load and returns `None` with a warning message explaining the user should free VRAM or use a smaller brain model. This prevents the cascading failure chain: VRAM exhaustion → CPU fallback → KV cache desync → CUDA graph capture crash.

### 2. Vision console flooding fix (`src/tools/vision.py`, `src/main_service.py`)

**Issue:** Ian reported "these layer logs are flooding the console." The vision model was loaded with `verbose=True`, causing llama.cpp to print hundreds of lines of tensor metadata (kv pairs, layer types, tokenizer info) every time the vision model loaded.

**Fix:**
- Set `verbose=False` on the vision model Llama instantiation (was `verbose=True` in both GPU and CPU paths — now only GPU path remains, with `verbose=False`)
- Added `--debug` CLI flag to main_service.py for when verbose output is desired: `python src\main_service.py --debug` enables DEBUG-level logging
- Silenced noisy third-party loggers: NeMo, numexpr, nv_one_logger (these were also cluttering startup output)

### 3. Combined STT+vision processing (`src/main_service.py`, `src/tools/vision_watcher.py`)

**Issue:** Ian requested: "if she gets a STT prompt, we take an image at the same time and process them both together." Previously, when the user spoke, the brain only saw the last periodic vision analysis (which could be up to 30 seconds old in passive mode or 4 seconds old in active mode).

**Fix:** Added `capture_fresh_context()` method to VisionWatcher. When the user speaks while the watcher is active, main_service.py now:
1. Calls `watcher.reset_silent_steps()` to reset the proactive speech counter
2. Calls `watcher.capture_fresh_context(deps)` which takes a new screenshot, runs vision analysis, and updates memory context immediately
3. Then proceeds to execute the brain cycle with both the user's text AND the fresh visual context

This ensures the brain always sees the current screen state alongside the user's spoken input, not a stale analysis from the last periodic cycle.

### 4. Proactive speech after 8 silent observations (`src/tools/vision_watcher.py`, `src/main_service.py`)

**Issue:** Ian requested: "reduce that decision whether to talk unprompted with the vision data from 3 steps to like 8 or 10. Make it not weighted either way."

**Fix:**
- Added `_silent_steps` counter to VisionWatcher — increments each time a new vision analysis is performed with no user speech
- After `PROACTIVE_STEPS = 8` silent analysis cycles, injects a balanced proactive prompt into the INPUT_QUEUE: "Based on the LIVE SCREEN CONTEXT, decide: do you have something brief and useful to say, or would you rather continue watching silently? If you have nothing relevant, just reply with exactly: [SILENT]"
- When the brain responds with `[SILENT]`, `execute_brain_cycle` suppresses all output (no TTS, no chat, no memory archival)
- Counter resets when user speaks OR when proactive prompt is injected (prevents spam)
- `MAX_VISION_HISTORY` increased from 3 → 5 for richer accumulated context

The prompt is deliberately neutral ("not weighted either way" per Ian) — it doesn't pressure the brain to speak or to stay silent.

### 5. Regression tests (13 new, 1 updated)

**Vision watcher tests (6 new):**
- `test_silent_steps_initialized_to_zero`
- `test_reset_silent_steps`
- `test_proactive_steps_constant`
- `test_stop_clears_silent_steps`
- `test_max_vision_history_increased`
- `test_capture_fresh_context_updates_memory`
- `test_capture_fresh_context_resets_counter`
- `test_capture_fresh_context_no_vision_model`

**Display/main_service tests (5 new):**
- `test_silent_response_suppressed`
- `test_combined_stt_vision_capture`
- `test_vision_verbose_false`
- `test_vision_no_cpu_fallback`

**Vision model tests (2 new, 1 updated):**
- `test_load_vision_model_refuses_on_low_vram` (new — replaces CPU fallback test)
- `test_load_vision_model_gpu_success` (new)
- `test_vision_refuses_on_low_vram` (updated from `test_vision_falls_back_to_cpu`)

## Issues Found (Not Fixed)

- **Quantize mmproj BF16 → Q8_0** — Gemini recommended quantizing the Gemma mmproj from BF16 to Q8_0 to reduce VRAM footprint. This would let vision fit alongside the brain model. This is a model-level change Ian would need to do with llama-quantize.
- **Qwen 3.5 9B vision hallucination** — Ian noted it "correctly identified the screen but made up a story about us doing acceptance testing." This is a model behavior issue. The "Respond in English only" fix from the previous review was for language, not hallucination. May need more restrictive prompts or a different model for vision.
- **TitaNet not loading?** — Ian noticed "I don't think titanet was enabled." Looking at the error log, TitaNet DID load (`TitaNet loaded on cuda:0`, `Speaker gate active for: Ian`), so it should be working. Ian may have experienced the speaker gate rejecting utterances (score threshold too high for phone mic vs enrolled desktop voice profile). Worth investigating.
- **Linux migration** — Ian is considering switching from Windows to Ubuntu. This would help with TTS latency (vLLM native support), CUDA performance, and general AI tooling. No code changes needed — the codebase is cross-platform compatible with minor path adjustments.

## Dependency Status

- No dependency changes this session
- Safe upgrades still available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff

## Tickets Addressed

- No ticket status changes — work was from NOTES.md direct feedback
- **sched001 V7.1** — Still pending (autonomous daily check-in with Telegram media)

## Test Results

**1336 passed, 0 failed, 2 deselected** (13 new tests, 1 updated)

## Watch Items

- **Vision VRAM fix verification** — Ian should test vision with a model that leaves enough VRAM (e.g., Qwen 3.5 9B brain + Qwen3-VL-4B vision, or use a quantized mmproj)
- **Proactive speech tuning** — 8 steps × 4 sec = ~32 seconds between potential unprompted comments. Ian may want to adjust PROACTIVE_STEPS up or down.
- **Combined STT+vision latency** — The fresh capture adds vision inference time to the STT-to-response path. If latency is noticeable, could be made optional or async.
- **TitaNet phone threshold** — Speaker verification enrolled from desktop mic may not match phone mic characteristics well. Threshold (0.4) may need lowering for phone use.
- **Console output with --debug** — Ian can now run `python src\main_service.py --debug` for verbose output when debugging
- **sched001 V7.1** — Autonomous daily wake-up with Telegram media (high priority per NOTES.md)

## Suggested Next Steps

1. **Test vision with sufficient VRAM** — Use Qwen 3.5 9B brain + dedicated VL model, or quantize Gemma mmproj to Q8
2. **Try the --debug flag** — `python src\main_service.py --debug` for verbose output
3. **sched001 V7.1** — Implement autonomous daily check-in with Telegram media sharing
4. **Linux migration planning** — If Ian proceeds, main changes: path separators (mostly handled), CUDA toolkit paths, conda env paths, run.bat → run.sh
5. **TitaNet phone testing** — Test speaker verification from phone mic, may need to lower threshold

---

# Review - 2026-04-14 Evening (One Hundred and Twenty-Third Review)

## Changes Made

### 1. Web voice sentence-level TTS streaming (`src/main_service.py`)

**Issue:** Web voice (phone/browser mic) TTS had ~10-30s latency — the entire LLM response was accumulated into `web_voice_buffer` and synthesized as one batch after all tokens finished streaming. The local voice path already had per-sentence streaming for ~1-2s latency to first audio. This was identified as "Option 1" in the previous review's TTS speed research.

**Fix:** Replaced `web_voice_buffer` batch approach with an async queue + consumer pattern:
- An `asyncio.Queue` is created when `source == "web_voice"`
- A consumer task reads sentences from the queue sequentially, synthesizes each via `generate_audio_bytes()` in a thread, and sends the WAV chunk to the browser via `push_audio_chunk()`
- Each completed sentence is `put_nowait()` into the queue immediately during token streaming (same trigger point as the voice path — `.!?` detection)
- The consumer processes sentences in FIFO order, preserving correct playback sequence
- After streaming completes, a `None` sentinel signals the consumer to finish, and we `await` it before sending `stream_end`
- Early return paths (brain not loaded, brain lock) also clean up the consumer task

The browser already has sequential audio playback via `_audioQueue` with `onended` callbacks, so multiple WAV chunks play in order without any client-side changes.

**Expected improvement:** First audio plays after ~1-2s (first sentence synthesis) instead of waiting 10-30s for the full response. Total synthesis time is roughly the same (CosyVoice overhead per-sentence vs batch is minimal), but perceived latency drops dramatically.

### 2. Regression tests (3 new in `tests/test_display_clean.py`)

- `test_web_voice_uses_sentence_queue` — verifies `_wv_queue` is present and `web_voice_buffer` is removed
- `test_web_voice_consumer_sends_in_order` — verifies sequential `await _wv_queue.get()` loop with sentinel pattern
- `test_web_voice_consumer_awaited_before_stream_end` — verifies consumer finishes before `stream_end` is broadcast

## Issues Found (Not Fixed)

- **sched001 V7.1** — Autonomous daily wake-up with Telegram media is the next high-priority ticket per NOTES.md. V7 fixed the dual-module identity bug. V7.1 needs: auto-send images/songs via Telegram, daily midday check-in.

## Dependency Status

- No dependency changes this session
- Safe upgrades still available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff

## Tickets Addressed

- No ticket status changes — work was on the TTS latency improvement identified in last review's research (directly responds to Ian's NOTES.md question about real-time speech)

## Test Results

**1323 passed, 0 failed, 2 deselected** (3 new tests)

## Watch Items

- **Web voice streaming verification** — Ian should test phone mic to confirm per-sentence audio is noticeably faster
- **CosyVoice + vLLM via WSL2** — Next tier of TTS speed improvement if per-sentence streaming isn't enough
- **Pocket TTS** — CPU-only alternative worth evaluating (frees GPU entirely)
- **sched001 V7.1** — Autonomous daily check-in with Telegram media (high priority per NOTES.md)

## Suggested Next Steps

1. **Test web voice streaming** — Use phone mic to verify the latency improvement is noticeable
2. **sched001 V7.1** — Autonomous daily check-in with Telegram media sharing
3. **Multi-persona mode** — Ticket 1705ee92, substantial feature but Ian wants it
4. **CosyVoice + vLLM WSL2 setup** — If Ian wants to invest in near-real-time TTS

---

# Review - 2026-04-14 (One Hundred and Twenty-Second Review)

## Changes Made

### 1. Fixed Gemma `role='system'` warning (`src/brain/llm_client.py`)

**Issue:** llama-cpp-python logged `'role='system'' messages are not allowed on Google's Gemma models.` every time a system-role message was sent to a Gemma brain. The warning was harmless (the library silently folded it into user turn) but indicated suboptimal message construction.

**Fix:** Added `_fold_system_into_user()` method to `AsyncLlamaCPP` that converts system-role messages into user-message prefixes when `chat_format == "gemma"`. Applied at three entry points:
1. `_inject_system_prompt()` — automatically folds after injecting persona (covers `stream_chat` and `chat_text` with `inject_persona=True`)
2. `stream_chat()` with `inject_persona=False` — folds if caller passes system messages directly
3. `chat_text()` with `inject_persona=False` — same (covers `vision.py:process_request()` which builds `[{"role": "system", ...}]` messages)

The method handles: system before user (merge into user), system before assistant (insert as synthetic user message), and system-only messages (convert to user). Non-Gemma models are unaffected.

### 2. Regression tests (5 new in `tests/test_display_clean.py`)

- `test_fold_system_into_user_basic` — system + user → single merged user message
- `test_fold_system_into_user_no_user_message` — system-only → user message
- `test_fold_system_preserves_non_system_messages` — user/assistant messages pass through unchanged
- `test_inject_system_prompt_gemma_no_system_role` — verifies full inject pipeline produces no system roles for Gemma
- `test_inject_system_prompt_chatml_keeps_system_role` — verifies chatml format is unaffected

## TTS Speed Research (Response to Ian's NOTES.md Question)

Ian asked: "What do you think is our best option for getting closer to real time speech?"

### Current situation
CosyVoice 3.0 synthesis itself is fast (~150ms inference), but end-to-end latency for a typical response (~443 chars) is **~27 seconds** because we synthesize the entire response as one batch after streaming completes. The bottleneck isn't inference speed — it's the **batch architecture**.

### Options ranked by effort vs. payoff

**Option 1: Sentence-level streaming with CosyVoice (LOW effort, MEDIUM payoff)**
We already do sentence-level batching for the `voice` (local mic) path. The `web_voice` path accumulates the entire response into `web_voice_buffer` before one big synthesis call. Switching web_voice to sentence-level synthesis (same pattern as voice path) would reduce perceived latency from 27s to ~3-5s (first sentence synthesized while remaining tokens still streaming). This is a 1-2 hour change in main_service.py.

**Option 2: CosyVoice + vLLM streaming (MEDIUM effort, HIGH payoff)**
CosyVoice 2/3 officially supports vLLM 0.11+ for streaming synthesis. vLLM accelerates the LLM component and enables streaming — first audio packets in ~150ms. However:
- vLLM has **no native Windows support** — requires WSL2 or Docker
- vLLM 0.17+ supports RTX 5090 (SM120) with FP8 optimizations
- Requires separate environment: vllm==0.11+, torch 2.7+, transformers 4.51+
- ~2-3 day effort to set up WSL2 vLLM server + modify tts_engine.py to use streaming endpoint
- 20-30% performance penalty on WSL2 vs bare-metal Linux

**Option 3: Switch to Kyutai Pocket TTS (MEDIUM effort, MEDIUM payoff)**
Released January 2026. 100M parameters, runs on **CPU only** at 6x real-time speed. Zero-shot voice cloning from 20s of audio. Elo score 2016 (slightly below Chatterbox Turbo). Advantages: frees GPU entirely for brain model, pip-installable, no CUDA/vLLM complexity. Disadvantages: quality slightly below CosyVoice 3, CPU-only means competing with other CPU tasks.

**Option 4: Switch to Dia2 by Nari Labs (HIGH effort, HIGH payoff)**
1.6B parameter model with native streaming architecture — begins synthesizing from first tokens. ~40 tokens/sec on consumer GPUs. Multi-speaker support. Requires ~10GB VRAM (competing with brain model). Apache 2.0 license. Would need significant integration work.

**Option 5: Voxtral (HIGH effort, UNKNOWN payoff)**
Mistral's TTS offering. Less community adoption than other options. Would need evaluation.

### My recommendation
**Start with Option 1** (sentence-level web_voice streaming) — it's a quick win that dramatically reduces perceived latency. Then evaluate **Option 2** (CosyVoice + vLLM via WSL2) or **Option 3** (Pocket TTS for CPU offloading) based on whether you want to invest in WSL2 infrastructure or keep things simple.

## Issues Found (Not Fixed)

- **sched001 V7.1** — Autonomous daily wake-up with Telegram media is the next high-priority ticket. V7 fixed the dual-module identity bug. V7.1 needs: auto-send images/songs via Telegram, daily midday check-in where Amina audits context and decides what to schedule.

## Dependency Status

- No dependency changes this session
- Safe upgrades still available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff

## Tickets Addressed

- No ticket status changes this session — work was on NOTES.md items (Gemma warning fix + TTS research)

## Test Results

**1320 passed, 0 failed, 2 deselected** (5 new tests)

## Watch Items

- **TTS sentence-level streaming** — Quick win for web_voice latency (Option 1 above)
- **CosyVoice + vLLM via WSL2** — Best long-term path for real-time TTS
- **Pocket TTS** — Interesting CPU-only alternative worth evaluating
- **sched001 V7.1** — Autonomous daily wake-up with Telegram media (high priority)
- **Gemma system role fix verification** — Test with Gemma brain to confirm no more warnings

## Suggested Next Steps

1. **Implement TTS sentence-level streaming for web_voice** — Quick 1-2 hour change for dramatic latency reduction
2. **sched001 V7.1** — Autonomous daily check-in with Telegram media sharing
3. **Evaluate Pocket TTS** — pip install and benchmark voice quality vs CosyVoice
4. **CosyVoice + vLLM WSL2 setup** — If Ian wants to invest in the infrastructure

---

# Review - 2026-04-13 Night (One Hundred and Twenty-First Review)

## Changes Made

### 1. Per-model context window — Gemma 16384 (`src/interface/server.py`, `src/main_service.py`)

**Issue:** Ian reported Gemma 4 26B was using 31.5/31.8GB VRAM (99%) at 32768 context. That's too tight for a 16GB model.

**Fix:** Extended `_PARAMS_PATTERNS` to include `n_ctx` alongside temperature/repeat_penalty. Gemma models now load with `n_ctx=16384` (half the default 32768). Both `transition_to_active()` and `swap_brain_model()` now read `n_ctx` from the model params dict, with 32768 as the default for non-Gemma models. This halves the KV cache VRAM usage for Gemma, leaving headroom for vision model + TTS.

### 2. Channel token stripping — 4-layer defense (`src/brain/llm_client.py`, `src/main_service.py`, `src/interface/server.py`)

**Issue:** Gemma 4 was outputting `<|channel>thought\n<channel|>` tokens (harmony format artifacts from fine-tuning data). These were visible in the web chat and TTS output because the existing stripping only handled the standard `<|channel|>` variant (with pipes on both sides).

**Fix:** Added stripping for the non-standard variant `<|channel>...<channel|>` at all 4 layers:
1. `strip_llm_thinking()` — handles `<|channel>.*<channel|>` blocks and orphans
2. Streaming path — new `in_channel_block` flag suppresses tokens between `<|channel>` and `<channel|>` from WebSocket
3. TTS sentence chunks — regex strips the variant tokens before speech synthesis
4. `_clean_display_text()` — strips variant tokens before web display

### 3. Vision prompts — English language requirement (`src/tools/vision.py`, `src/tools/vision_watcher.py`)

**Issue:** Gemma 4 26B vision analysis output was in Korean instead of English. The vision prompts had no language specification.

**Fix:** Added "Respond in English only." to all 3 vision analysis prompts:
- `vision_watcher.py` `_analyze_frame()` prompt
- `vision.py` `analyze()` prompt
- `vision.py` `process_request()` technical prompt

### 4. Vision watcher model-specific params (`src/tools/vision_watcher.py`)

**Issue:** `vision_watcher.py` was using hardcoded inference params (temp=0.7, repeat_penalty=1.1) optimized for Qwen3-VL, regardless of which vision model was loaded. This meant Gemma 4 was running at temp=0.7 instead of its optimal 0.3.

**Fix:** Now imports and uses `get_vision_params()` from `vision.py` to get model-specific params (temperature, repeat_penalty, top_p, max_tokens) based on the loaded model.

### 5. Vision debug logging reduction (`src/tools/vision_watcher.py`, `src/tools/vision.py`, `src/interface/static/vision.html`)

**Issue:** Ian reported "the debug output for the vision is flooding the console."

**Fix:**
- `RAW VISION RESPONSE` log entries in both `vision_watcher.py` and `vision.py` reduced from INFO to DEBUG (no longer visible at default log level)
- `vision.html` console.log statements gated behind `_VISION_DEBUG` flag (default `false`). Errors and warnings remain always-on. Toggle with `_VISION_DEBUG = true` in the script block for debugging.

### 6. Regression tests (5 new)

- `test_strip_llm_thinking_nonstandard_channel_tokens` — verifies `<|channel>thought<channel|>` is stripped
- `test_clean_display_text_nonstandard_channel_tokens` — verifies `_clean_display_text()` strips variant tokens
- `test_gemma_model_params_include_n_ctx` — verifies Gemma gets n_ctx=16384
- `test_non_gemma_model_params_no_n_ctx` — verifies non-Gemma models don't get n_ctx override
- `test_vision_prompts_require_english` — verifies English language requirement in vision prompts

## Issues Found (Not Fixed)

- **Qwen 9B panic loop** — Ian's Qwen3.5-9B model went into an infinite thinking/decision loop (repeated "I'll pick this... wait let me reconsider..." for hundreds of tokens). This is a model behavior issue, not a code bug. The `repeat_penalty` (1.05 for Qwen) isn't strong enough to prevent deliberation loops in the thinking block. A possible fix would be to add a max_tokens limit for thinking blocks or increase repeat_penalty for smaller Qwen models, but this risks impacting quality. Leaving as a watch item.

- **CosyVoice latency** — Ian notes CosyVoice is too slow (~27s for 443 chars). Mentions possibly transitioning to vLLM for native CosyVoice support. This is a major architectural change — leaving as a watch item.

- **Gemma vision `role='system'` warning** — llama-cpp-python logs `'role='system'' messages are not allowed on Google's Gemma models.` This is harmless (the system message is silently folded into the user turn) but could be suppressed by detecting gemma format and not sending a system role message. Low priority.

## Dependency Status

- No dependency changes this session
- Safe upgrades available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff (same as previous review)

## Tickets Addressed

- No ticket status changes — all work was from NOTES.md feedback
- **sched001 V7.1** still pending — autonomous daily wake-up with Telegram media

## Test Results

**1315 passed, 0 failed, 2 deselected** (5 new tests)

## Watch Items

- **Gemma 4 26B VRAM with n_ctx=16384** — Verify this setting gives comfortable headroom. If still too tight, consider n_ctx=8192.
- **Qwen 9B thinking loop** — May need model-specific max_tokens for thinking blocks
- **CosyVoice vLLM migration** — Ian exploring vLLM for faster TTS inference
- **sched001 V7.1** — Autonomous scheduling with Telegram media (high priority per Ian)
- **Gemma system role warning** — Could optimize by skipping system role for gemma format models

## Suggested Next Steps

1. **Test Gemma 4 with n_ctx=16384** — Verify VRAM usage is reasonable and quality isn't degraded
2. **sched001 V7.1** — Implement autonomous daily wake-up: midday audit, Telegram messaging with optional media
3. **CosyVoice latency investigation** — Benchmark vLLM vs current subprocess approach
4. **Safe dependency upgrades** — aiofiles, fastapi, uvicorn when time permits

---

# Review - 2026-04-13 Evening (One Hundred and Twentieth Review)

## Changes Made

### 1. Added comprehensive debug logging to vision page microphone (`src/interface/static/vision.html`)

**Issue:** Ian reported microphone and TTS not working on vision page. Push-to-talk button did nothing, always-on mode didn't work. Microphone showed as generic "Microphone 1".

**Root cause:** Silent error catching throughout the microphone initialization and recording flow prevented visibility into what was failing. Multiple `catch (e) { return; }` and `catch () { /* ignore */ }` patterns swallowed all errors with no feedback.

**Fix:** Added comprehensive console logging to all error paths:
- `initMic()`: Logs microphone access success/failure with device label and error details
- `startRecording()`: Logs when recording starts, or error details when it fails (was silently returning)
- `stopRecording()`: Logs when recording stops
- `connectWs()`: Logs WebSocket connection, close (with code/reason), and error events
- `ws.onmessage`: Logs audio blob reception with size, logs parse failures
- `checkRequiredServices()`: Logs warnings when STT/TTS not running, confirms when services are active
- `enableRequiredServices()`: Logs each service start attempt

**Additional improvements:**
- Microphone button title now shows actual device name from `stream.getAudioTracks()[0].label` (not just opacity change)
- `startRecording()` error now adds a system message to transcript instead of silent failure
- WebSocket error handler now logs event details instead of generic "Error"

**Impact:** Ian can now open browser console (F12) and see exactly where the flow breaks when microphone doesn't work. Most likely causes:
1. STT/TTS services not enabled (banner shown but Ian might have missed it)
2. Browser denied microphone permission
3. WebSocket not connecting (session token issue)
4. MediaRecorder initialization failing (codec support issue)

All of these will now be visible in console logs.

## Issues Found (Not Fixed)

- **Autonomous scheduling V7.1** — Ian wants Amina to have a daily midday wake-up period where she audits the day and decides whether to schedule tasks, send Telegram messages, images, or songs. This is tracked in sched001 ticket as next priority after microphone debugging.

## Dependency Status

Safe upgrades available (80+ packages):
- **Safe to upgrade**: aiofiles (24.1.0→25.1.0), fastapi (0.135.1→0.135.3), uvicorn (0.41.0→0.44.0), yt-dlp (2026.3.13→2026.3.17), anthropic (0.89.0→0.94.0), rich (14.3.3→15.0.0), pytest (8.3.3→9.0.3), ruff (0.6.7→0.15.10)
- **DO NOT upgrade** (per CLAUDE.md): torch (nightly builds), transformers (pinned 4.57.6), numpy (<2.4 for numba)

No upgrades performed this session (focused on bug fix).

## Tickets Addressed

- No ticket status changes — work was from NOTES.md bug report
- **Next priority**: sched001 V7.1 (autonomous daily wake-up with Telegram media)

## Test Results

**1310 passed, 2 deselected, 0 failed** (no changes to test suite, HTML-only changes)

## Watch Items

- **Vision page microphone fix verification** — Ian needs to test with browser console open (F12) and report what error messages appear
- **Autonomous scheduling V7.1** — High priority per Ian's NOTES.md
- **Harmony model breakage** — Still awaiting Ian's logs showing specific symptoms

## Suggested Next Steps

1. **Test microphone fix** — Ian should open vision page with F12 console open, try push-to-talk and always-on modes, share console output if still broken
2. **sched001 V7.1** — Implement autonomous daily wake-up: midday audit, Telegram messaging with optional media (images/songs)
3. **Safe dependency upgrades** — Consider upgrading aiofiles, fastapi, uvicorn, yt-dlp, pytest when time permits
4. **Investigate harmony model breakage** — If Ian can provide logs showing the specific degenerate behavior

---

# Review - 2026-04-13 (One Hundred and Nineteenth Review)

## Changes Made

### 1. Fixed vision page completely broken on desktop (`src/interface/static/vision.html`, `src/interface/server.py`)

**Root cause:** Ian reported "start vision or screenshot mode on desktop and nothing happens." Three cascading bugs:

**Bug 1 (Critical) — Missing `_authHeaders()` in vision.html:**
The `startScreenshotMode()` and `stopScreenshotMode()` functions both called `_authHeaders()`, which was never defined in vision.html. Every other page (index.html, settings.html, image_studio.html, etc.) defines this function locally. When the page loaded, `startScreenshotMode()` was called at line 979, the `_authHeaders()` reference threw a `ReferenceError`, the `try/catch` silently caught it, and the `POST /api/vision/screenshot` request was never sent. The VisionWatcher never started.

**Fix:** Added `_authHeaders()` function definition returning `{"x-session-token": stored.token}`.

**Bug 2 (Critical) — VisionSystem (GGUF model) never auto-loaded:**
Even with Bug 1 fixed, `deps['vision']` was `None` during screenshot mode. The VisionSystem (which loads the GGUF vision model) was only created when the user explicitly said "start vision" via the service manager. The `/api/vision/screenshot` endpoint started the VisionWatcher, which captured screenshots fine, but `_analyze_frame()` silently returned empty strings because there was no vision model loaded.

**Fix:** Added auto-load logic to the `/api/vision/screenshot` endpoint. When `action == "start"` and `deps['vision']` is None, the endpoint now automatically creates a VisionSystem using the user's vision_mode setting (brain mmproj or dedicated caption model). If loading fails, it returns a warning but still starts the watcher (degraded mode).

**Bug 3 (Medium) — No feedback about missing vision model:**
The `/api/vision/screenshot` endpoint returned `{"ok": True}` even when there was no vision model loaded, giving the user no indication that analysis couldn't work.

**Fix:** Now handled by Bug 2's auto-load — if auto-load fails, a `"warning"` field is included in the response.

### 2. Added regression tests (`tests/test_vision.py`)

- `test_vision_html_has_auth_headers` — verifies `_authHeaders()` exists in vision.html
- `test_screenshot_endpoint_auto_loads_vision` — verifies POST /api/vision/screenshot auto-loads VisionSystem when deps['vision'] is None

## Issues Found (Not Fixed)

- **Harmony model breakage** — Still awaiting Ian's logs showing specific symptoms. Previous review noted this as a watch item.
- **Autonomous scheduling V7.1** — Ian wants Amina to have a daily midday wake-up period where she audits the day and decides whether to schedule tasks, send Telegram messages, images, or songs. This is tracked in sched001 ticket.

## Dependency Status

- No dependency changes this session

## Tickets Addressed

- No ticket status changes — all work was from NOTES.md bug report

## Test Results

**1310 passed, 0 failed, 2 deselected** (2 new tests)

## Watch Items

- **Vision page live testing** — The 3-bug fix should resolve the "nothing happens" issue. Ian needs to test with a model that has an mmproj available.
- **VisionSystem camera init** — When auto-loading VisionSystem for screenshot-only mode, it still tries to open `cv2.VideoCapture(0)` which fails silently. This is harmless but wastes a few ms. A future optimization would be a `camera=False` parameter on VisionSystem.
- **Harmony model breakage** — Still needs investigation with logs.
- **sched001 V7.1** — Ian's autonomous scheduling feature request (daily wake-up, Telegram media sharing).

## Suggested Next Steps

1. Test the vision fix live — navigate to /vision page after login and verify screenshots are captured and analyzed
2. Investigate harmony model breakage if Ian can provide logs
3. Continue sched001 V7.1 (autonomous daily check-in with Telegram media)
4. Consider VisionSystem `camera=False` optimization for screenshot-only mode

---

# Review - 2026-04-12 Night (One Hundred and Eighteenth Review)

## Changes Made

### 1. Fixed Gemma 4 26B degenerate output bug (`src/interface/server.py`, `src/brain/llm_client.py`)

**Root cause:** Gemma 4 models were assigned `"chatml"` chat format, but Google Gemma uses a different format (`<start_of_turn>user\n...<end_of_turn>`). When receiving chatml tokens (`<|im_start|>`), the model echoed them as text, then degenerated into repetition loops.

**Fix:**
- Added pattern-based chat format inference (`_infer_chat_format()`) — any model with "gemma" in its name auto-detects to `"gemma"` format. No more brittle per-filename entries.
- Added `_FORMAT_PATTERNS` and `_PARAMS_PATTERNS` lists for pattern-based config (temperature 0.8, repeat_penalty 1.1 for Gemma)
- Added `_is_agentic()` with `_AGENTIC_PATTERNS` for pattern-based agentic model detection
- Removed stale `gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf` entries (model was renamed/re-quantized)
- All three lookup functions (`list_brain_models`, `get_brain_model_path`, `get_model_params`) now use pattern matching as fallback
- Added chatml token stripping (`<|im_start|>/<|im_end|>`) to `strip_llm_thinking()` as defense-in-depth

### 2. Fixed Vision page screenshot mode (`src/interface/static/vision.html`, `src/interface/server.py`)

**Issue:** Ian reported "only cameras show up" — the Screenshot/Camera mode toggle buttons existed but were separate from the camera dropdown. Screenshot mode didn't actually start the server-side vision watcher.

**Fix:**
- Unified into a single dropdown: "Screenshot (Server)" appears as first option, followed by detected cameras
- Screenshot mode now starts the server-side VisionWatcher via new `POST /api/vision/screenshot` endpoint
- Screenshot mode starts automatically when page loads; stops on page exit
- Removed old mode-toggle buttons and associated CSS
- Camera detection failure no longer prevents screenshot mode from working

### 3. Fixed mmproj linking for new models (`src/interface/server.py`)

**Issue:** Ian updated many models recently. The quant suffix regex didn't handle dot-separated patterns (e.g., `model.q5_k_s.gguf`).

**Fix:**
- Extended quant suffix regex to handle `.q5_k_s` (dot-separated) in addition to `-Q5_K_S`/`_Q5_K_S`
- Added 2 new mmproj candidate patterns: `{model_base}-mmproj.f16.gguf` and `{model_base}-mmproj-BF16.gguf`
- Verified all 5 brain models find their mmproj files correctly

### 4. Updated tests (`tests/test_memory_api.py`, `tests/test_display_clean.py`)

- `test_gemma4_model_infers_gemma_format` — tests pattern-based format inference (replaces stale filename test)
- Updated chatml token stripping test to verify `strip_llm_thinking()` handles both `<think>` tags and chatml tokens

## Issues Found (Not Fixed)

- **Default user login crash** — Discovered during testing that Default user cannot log in due to __init__ deferred loading bug. Will fix in next session.

## Dependency Status

- No dependency changes this session

## Tickets Addressed

- No ticket status changes — work was based on model testing and Ian's feedback

## Test Results

**1308 passed, 0 failed, 2 deselected** (1 new test, 1 updated)

## Watch Items

- **Gemma 4 vision testing** — Now that mmproj linking is fixed, Ian should test Gemma 4 with vision
- **Pattern-based config scalability** — As more models are added, pattern lists will need maintenance. Consider moving to external config file.
- **Default user login bug** — Critical for multi-user support

## Suggested Next Steps

1. Fix Default user login crash (deferred __init__ loading)
2. Test Gemma 4 with vision using newly-linked mmproj
3. Consider externalizing model config patterns to JSON file
4. Add test coverage for Default user login flow
