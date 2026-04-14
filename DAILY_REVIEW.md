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
