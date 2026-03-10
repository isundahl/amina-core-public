# Review - 2026-03-10 (Twenty-Second Review)

## Changes Made

### 1. Brain Model Switching (Ticket 50818b10)

**Feature:** Added a brain model selector to the /memory settings page. Users can now choose which GGUF model Amina loads on login.

**Implementation:**
- `src/interface/server.py`: Added brain model registry — `list_brain_models()` scans `models/` for GGUF files, automatically excludes vision/mmproj models (by pattern matching `-VL-`, `.mmproj-`), returns filename + size_gb + chat_format. `get_brain_model_path(user)` reads the user's `brain_model` setting and returns a `(path, chat_format)` tuple, with fallback to the default model if the selected one is missing from disk. New `GET /api/brain/models` endpoint for the UI. `brain_model` added to `_DEFAULT_SETTINGS` (default: `maginum-cydoms-24b.gguf`).
- `src/main_service.py` (`transition_to_active`): Replaced hardcoded model path with `get_brain_model_path(user)` call. Now passes the model-specific `chat_format` to `AsyncLlamaCPP()`. Logs which model is being loaded.
- `src/interface/static/memory.html`: Added "Brain Model" dropdown to the Settings section. Populated via `/api/brain/models` on page load, showing model name + size in GB. Selection saved via existing settings PUT API. Hint text: "Changes take effect on next login / re-auth."

**Models detected:**
| Model | Size |
|---|---|
| maginum-cydoms-24b (current default) | 16.7 GB |
| Magidonia-24B-v4.3 | 16.7 GB |
| Qwen3.5-35B-A3B | 28.8 GB |
| mag-mell-12b | 10.0 GB |
| Huihui-Qwen3-4B | 4.2 GB |

### 2. DAILY_REVIEW.md Trimmed (NOTES.md — file too long)

Ian asked whether to delete old reviews. Trimmed from 69 reviews (313KB) to the 5 most recent (this file). Old reviews are preserved in git history.

### 3. PersonaPlex Ticket Closed (d4ac3b13)

Marked PersonaPlex voice-to-voice ticket as done — Ian confirmed audio functional in V11, all 12 versions delivered.

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **50818b10** (Brain switching mechanism) — **DONE**. Model selector on settings page, dynamic loading in transition_to_active, fallback logic. 7 new tests.
- **d4ac3b13** (Voice to Voice / PersonaPlex) — **DONE**. Closed — all V1-V12 delivered, Ian confirmed functional.
- **b4e2f901** (Multi-user Phase 3) — Still in-progress, no changes this session.

## Test Results
- **536 passed, 0 failed, 3 deselected (live tests)**
- 7 new tests: brain models endpoint (list + auth), brain_model setting persistence, get_brain_model_path (default/custom/fallback), memory.html brain selector element

## Watch Items
- **Test brain switching** — Open /memory, select a different model, re-auth (logout/login), verify new model loads. The Qwen3.5-35B-A3B model is 28.8GB and may be tight on VRAM alongside TTS.
- **Chat format compatibility** — All models default to "chatml" format. If a model uses a different format, add it to `_MODEL_CHAT_FORMATS` in server.py.
- **Brain-not-loaded mystery** — Still monitoring with enhanced diagnostics from last review.

## Suggested Next Steps
1. **Test brain switching** — Select Huihui-Qwen3-4B (small, fast) and verify Amina works. Then try Qwen3.5-35B-A3B (large, agentic) for workspace mode.
2. **DJ intros for library songs** (ticket 7f2a8c15) — Creative slider for intro generation
3. **Workspace V2** (ticket 18b771f6) — Agentic workflow planning (now enabled by brain switching to agentic models)
4. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation
5. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency (needs Ian's input)

---

# Review - 2026-03-10 (Twenty-First Review)

## Changes Made

### 1. Playlist Concat File Validation (NOTES.md — library tracks missing from Full Mix)

**Problem:** Ian reported that 2 out of 10 library tracks were missing from the final playlist Full Mix despite logs showing successful copy. The DJ intro TTS was present but the songs were not. Root cause could not be definitively identified (copy succeeded per logs), but the code had insufficient validation and no error capture.

**Fixes:**
- `src/tools/playlist_manager.py` (`_concatenate_tracks`): Added pre-concat validation that checks each file exists and is non-empty before passing to ffmpeg. Missing/empty files are logged and skipped instead of causing silent failures. Changed ffmpeg stderr from `DEVNULL` to `PIPE` so errors are captured and logged. Changed from `check=True` (exception on failure) to returncode checking (graceful failure with error message).
- `src/tools/playlist_manager.py` (`generate_playlist_from_plan`): Library track copy now validates source file size before copy, verifies destination file exists with matching size after copy, and logs byte count for each successful copy. Empty source files are warned and skipped.

### 2. TTS CPU Fallback After PersonaPlex Stop (NOTES.md — "device disk is invalid")

**Problem:** After stopping PersonaPlex, brain reloads successfully but TTS fails with "device disk is invalid" because `device_map="auto"` triggers accelerate's disk offloading when GPU VRAM is insufficient (brain already consumed it). The safetensors library doesn't support the "disk" device, causing a crash.

**Fixes:**
- `src/outputs/tts_engine.py`: Added GPU-first-then-CPU fallback. Tries `device_map="auto"` (GPU) first. If that fails (any exception), falls back to `device_map="cpu"` with `float32` dtype. Only raises if both fail. Logs which path was taken.
- `src/brain/service_manager.py`: Added `await asyncio.sleep(3)` delay between brain load and TTS reload to let VRAM settle. Added `torch.cuda.synchronize()` before TTS load attempt.

### 3. Brain Not Loaded Diagnostic (NOTES.md — brain loads but then says "not loaded")

**Problem:** Logs show brain loaded successfully, but the next chat request says "Brain not loaded." Could not reproduce or fully root-cause this (no code path deletes deps['brain'] between the load and the check). Added diagnostic logging so if it recurs we can identify the exact state.

**Fix:**
- `src/main_service.py` (`execute_brain_cycle`): Enhanced the "Brain not loaded" error log to include service state, whether 'brain' key is in deps dict, and the type of the brain value. This will distinguish between missing key vs None value vs unexpected type.

## Issues Found (Not Fixed)

### Brain Not Loaded After PersonaPlex Stop
The exact cause of why `deps['brain']` is missing after a successful `transition_to_active()` remains unknown. All code paths were traced — the brain IS set in deps during transition_to_active, and no code removes it between that point and the brain check in execute_brain_cycle (which is all synchronous, no yield points). The enhanced logging should help diagnose this if it recurs. Possible theories: (1) GIL-related race with TTS thread, (2) garbage collection side effect, (3) one-time transient issue.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md bugs** — Both reported bugs addressed with fixes and diagnostic improvements
- **b4e2f901** (Multi-user Phase 3) — Still in-progress, no changes this session

## Test Results
- **529 passed, 0 failed, 3 deselected (live tests)**
- 5 new tests: 3 concat validation (skip missing files, skip empty files, all missing), 1 ffmpeg failure updated (returncode check), 1 TTS CPU fallback

## Watch Items
- **Brain-not-loaded mystery** — Monitor logs after PersonaPlex stop for the new diagnostic info
- **TTS on CPU performance** — CPU fallback will have higher latency (~2-3x). Monitor if this is acceptable or if VRAM management needs improvement
- **Playlist concat** — With the new validation logging, if library tracks go missing again we'll see exactly which file failed and why

## Suggested Next Steps
1. **Test PersonaPlex stop/reload** — Verify TTS falls back to CPU and brain chat works
2. **Test playlist with library songs** — Verify the new validation logging and concat works
3. **Brain switching** (ticket 50818b10) — Model selector on settings page (would also help with PP reload since you could choose a smaller brain model)
4. **DJ intros for library songs** (ticket 7f2a8c15) — Creative slider for intro generation
5. **Workspace V2** (ticket 18b771f6) — Agentic workflow planning

---

# Review - 2026-03-09 (Twentieth Review)

## Changes Made

### 1. Dynamic Tool Tags in System Prompt (NOTES.md — tool-happy behavior)

**Root cause:** The chat system prompt (`CHAT_SYSTEM_PROMPT`) was a static string that always listed ALL 11 tool tags regardless of which services were actually loaded. The LLM saw tags like `[WATCH]`, `[IMAGE]`, `[COMPOSER]` even when vision/image gen/composer weren't active, leading it to output tool tags on simple greetings (e.g. `Hello, Ian. [WATCH]`).

Additionally, the examples section had 5 tagged examples vs 5 non-tagged examples (50/50), biasing the LLM toward emitting tags.

**Fixes:**
- `src/main_service.py`: Replaced static `CHAT_SYSTEM_PROMPT` string with `_build_chat_system_prompt(active_deps, user)` function. New `TOOL_DEFS` list maps each tag to its required dep keys. The function only includes tool tags for services that are actually loaded (e.g. `[MUSIC]` only appears when `deps['music']` exists, `[IMAGE]` only when `deps['image_gen']` exists). `[ATMOSPHERE]`, `[SEARCH]`, `[SCHEDULE]`, `[EMAIL]` are always available (no deps required).
- Rebalanced examples: 7 non-tagged examples listed FIRST (greetings, questions, jokes, AI chat), followed by tagged examples only for loaded tools. This shifts the bias toward NOT tagging.
- Strengthened rules: Rule 1 now explicitly says "Most responses need NO tag" and lists specific non-tag scenarios. Rule 2 says "ONLY when user EXPLICITLY asks."
- `PLAYLIST MODES` section is now conditional — only appears when `[PLAYLIST]` is in the available tools.

### 2. Autonomous Tool Use Setting (NOTES.md — free_use checkbox)

**Root cause:** Ian wanted a way to toggle whether Amina can call tools autonomously vs. only chatting.

**Fixes:**
- `src/interface/server.py`: Added per-user settings system (`data/settings_{user}.json`). New `_load_user_settings()` / `_save_user_settings()` functions. New API endpoints: `GET /api/settings/{user}` (read), `PUT /api/settings/{user}` (write). Only accepts known setting keys (currently just `free_use_tools`). Same auth pattern as personality endpoints.
- `src/main_service.py`: `_build_chat_system_prompt()` checks user's `free_use_tools` setting — when disabled, the entire tool dispatch section is omitted from the prompt. Additionally, the tag detection section (`execute_brain_cycle`) also checks the setting and skips ALL tag detection + intent forcing when disabled.
- `src/interface/static/memory.html`: Added "Settings" section between personality prompt and profile facts. Contains an "Autonomous Tool Use" toggle switch with description. Uses `loadSettings()` / `saveSetting()` JS functions to GET/PUT via the API.

### 3. New Ticket Created

Created ticket `7f2a8c15` — "DJ intros for library songs + creativity slider" from Ian's NOTES.md feedback about wanting DJ intros for library songs in playlists, with a creativity slider.

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md feedback** — Tool-happy behavior fixed (dynamic prompt + settings toggle). DJ intros request captured as new ticket 7f2a8c15.

## Test Results
- **525 passed, 0 failed, 3 deselected (live tests)**
- 7 new tests: 3 in TestChatSystemPrompt (dynamic prompt omits unavailable, includes loaded, no tools when disabled), 4 in test_memory_api.py (settings default, set/get, unknown keys, auth required)

## Watch Items
- **Test the setting** — Open /memory page, toggle "Autonomous Tool Use" off, verify Amina only chats with no tool tags
- **Verify dynamic prompt** — Check logs for reduced context size when fewer services are loaded
- **Multi-user Phase 3** — Per-user tool isolation still pending (ticket b4e2f901)
- **Brain switching** — Model selector on settings page (ticket 50818b10)
- **DJ intros for library songs** — New ticket 7f2a8c15 from Ian's feedback

## Suggested Next Steps
1. **Test autonomous tools toggle** — Log in, toggle off, verify no tool tags in LLM output
2. **DJ intros for library songs** (ticket 7f2a8c15) — Creative slider for intro generation
3. **Brain switching** (ticket 50818b10) — Model selector on memory/settings page
4. **Workspace V2** (ticket 18b771f6) — Agentic workflow planning
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

<!-- Reviews prior to 2026-03-09 were trimmed on 2026-03-10 to reduce file size (was 69 reviews / 313KB). Full history preserved in git. -->
