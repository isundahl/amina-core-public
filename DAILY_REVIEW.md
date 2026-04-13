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
