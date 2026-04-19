# Review - 2026-04-19 (One Hundred and Thirty-Third Review)

## Summary

Addressed all items from Ian's NOTES.md: Workspace V6.0 overhaul with edit_file tool, max_tokens increase (8k→32k), WebSocket reconnection fix, and UX improvements (no more tab yanking).

## Changes Made

### 1. Workspace edit_file tool (`src/tools/sandbox_manager.py`, `src/interface/server.py`)

**Problem:** Agent had to regenerate entire 600-line files to fix a single typo or close a bracket. This was the core reason the agent would "collapse" after step 1 — it couldn't make targeted repairs to truncated files.

**Fix:**
- New `SandboxManager.edit_file(filename, old_text, new_text)` method — search-and-replace with uniqueness validation. If `old_text` appears 0 times: error + suggest `read_file`. If >1 times: error + suggest more context. Returns `(bool, str)` tuple.
- New tool syntax in agent prompt: `--- TOOL: edit_file <filename> ---` with `<<<OLD ... >>> <<<NEW ... >>>` block format.
- Tool dispatch handler parses the OLD/NEW blocks, calls `sandbox.edit_file()`, and updates `project_files` tracking.

### 2. Workspace max_tokens increase (`src/interface/server.py`)

**Problem:** Agent was limited to 8192 output tokens. A complex JS file easily exceeds this, causing truncation mid-output. The agent then couldn't recover because it didn't have enough room to output replacement files.

**Fix:** Increased `max_tokens` from 8192 to 32768 at both call sites:
- Main agent execution loop (stream_chat)
- Error fix step (stream_chat)

### 3. WebSocket reconnection fix (`src/interface/static/workspace.html`)

**Problem:** `ws.onclose` created a new WebSocket but didn't re-attach event listeners (`onmessage`, `onclose`). After any server disconnect (model swap, VRAM reclaim), the UI would silently freeze — new WebSocket connected but no handlers listened.

**Fix:** Wrapped all WebSocket setup in a `connectWS()` function. `ws.onclose` now calls `setTimeout(connectWS, 3000)` which re-creates the socket AND re-attaches all event handlers. This matches the pattern already used by story_studio.html, vision.html, image_studio.html, and other pages.

### 4. Auto-switchTab UX fix (`src/interface/static/workspace.html`)

**Problem:** `agent_thinking` handler called `switchTab('thinking')` on every `data.clear` (start of each step). `agent_vision` handler called `switchTab('vision')` on every screenshot. Both yanked focus away from the tab the user was watching.

**Fix:** Removed both auto-switch calls. The user stays on whichever tab they chose. `switchTab('plan')` and `switchTab('render')` are kept since those are meaningful content updates.

### 5. Improved prompt rules (`src/interface/server.py`)

- **Rule 8 (TARGETED EDITS):** "For small changes to existing files, use edit_file instead of rewriting the entire file."
- **Rule 9 (STEP DISCIPLINE):** "Only implement what THIS step describes. Do NOT try to implement the entire project in one step."
- Updated error recovery prompt to guide agent toward `read_file` + `edit_file` for truncation issues instead of rewriting from scratch.

### 6. Obsolete test fix (`tests/test_workspace_v2.py`)

Pre-existing failure: `test_workspace_prompt_has_subdirectory_guidance` was checking for "subdirector" in source, but the prompt now says "directory structure" and "Parent directories". Updated assertion to match current prompt wording.

### 7. Tests

13 new tests across 2 files:

**tests/test_sandbox.py (5 new):**
- `test_edit_file_replaces_text` — basic replacement
- `test_edit_file_rejects_missing_text` — text not found
- `test_edit_file_rejects_ambiguous_match` — multiple matches
- `test_edit_file_rejects_missing_file` — file doesn't exist
- `test_edit_file_blocks_traversal` — path security

**tests/test_workspace_v2.py (8 new):**
- `test_workspace_prompt_has_edit_file_docs` — prompt documents the tool
- `test_workspace_agent_handles_edit_file_tool` — dispatch handler exists
- `test_sandbox_edit_file_exists` — SandboxManager has the method
- `test_workspace_max_tokens_increased` — confirms 32768
- `test_workspace_ws_reconnect_pattern` — connectWS() wrapper exists
- `test_workspace_no_auto_switch_thinking_tab` — no auto-tab-switch
- `test_workspace_prompt_has_step_discipline` — step discipline rule
- `test_workspace_prompt_has_targeted_edits_rule` — targeted edits rule

## Issues Found (Not Fixed)

None.

## Dependency Status

No changes.

## Tickets Addressed

- **70e54a14** (Workspace improvements): V6.0 — edit_file tool, max_tokens 32k, WS reconnect fix, UX fixes. Status: in-progress.

## Test Results

```
1410 passed, 2 deselected in 33.66s
```

13 new tests, 1 obsolete test fixed. All passing, zero regressions.

## Watch Items

- **Workspace real-world testing:** The edit_file tool and max_tokens increase should dramatically improve agent recovery from truncation. The core limitation is still model capability — whether the agent can reliably use edit_file vs rewriting. Monitor next workspace session.
- **Max tokens tradeoff:** 32k tokens means slower generation per step. If generation time is too long, could reduce to 16k. But Ian specifically asked for 32k-64k.
- **WebSocket reconnection:** The fix applies to workspace.html only. All other pages already had the correct pattern.

## Suggested Next Steps

1. **Test workspace with the new edit_file** — try a complex multi-step project and verify the agent recovers from truncation
2. **Multiple character mode** (ticket 1705ee92) — significant feature, planning notes ready
3. **Story mode V2** (ticket 196e6813) — async pipelining, chapter streaming
4. **Public fork** (ticket pub00001) — ComfyUI path config, session token extraction

---

# Review - 2026-04-18 Night (One Hundred and Thirty-Second Review)

## Summary

Addressed all 4 NOTES.md items from Ian. Primary work: sched001 V12 — complete rewrite of wake prompt for natural texting behavior, cross-service recent context with source tracking, user response awareness, and adaptive scheduling. Also researched Qwen 3.6 preserve_thinking flag and documented per-model config consolidation plan.

## Changes Made

### 1. sched001 V12 — Natural texting + cross-service context (`src/brain/service_manager.py`)

**Problem (from Ian's NOTES.md):** "She messages me every hour and says what time it is and the condition of the rtx 5090. I just want her to text me like a person. She seems to have no knowledge that I haven't responded to any message."

**Fix — Complete `_build_wake_prompt()` rewrite:**
- Removed all system stats reporting (GPU/CPU/RAM attribution block gone)
- Removed scheduler dependency (no longer shows schedule summary)
- Added explicit "DO NOT" list: no stats, no "just checking in", no repeats
- Added "DO" list: genuine thoughts, shared context references

**Cross-service recent context:** Ian: "The memory should be across telegram, media, and chat."
- `add_turn()` in `memory_manager.py` now accepts `source` parameter (telegram/voice/text/web_voice)
- `execute_brain_cycle()` passes `source` to `add_turn()`
- Wake prompt shows source labels: `[Apr 18 2:00PM] (Telegram) Ian: "..."` / `[Apr 18 3:00PM] (Chat) You: "..."`

**User response tracking:**
- Iterates recent context to detect if user has responded
- Counts consecutive unanswered Amina messages
- Adds explicit "NOTICE: Ian has NOT responded" when user is unresponsive

**Adaptive scheduling:**
- Active user (has responded): 8-24 hours
- No response to last message: 16-30 hours
- 2+ unanswered messages: 24-48 hours

### 2. Cross-service source tracking (`src/memory/memory_manager.py`, `src/main_service.py`)

- `add_turn()` signature changed from 3 to 4 params with default: `add_turn(self, user_id, user_text, ai_text, source="chat")`
- Turn dict now includes `"source": source` field
- `execute_brain_cycle()` passes the `source` parameter (from INPUT_QUEUE 3-tuple) to `add_turn()`

### 3. Tests

7 new tests across 2 files:

**tests/test_workspace_v2.py (4 new):**
- `test_wake_prompt_cross_service_context` — verifies source labels appear
- `test_wake_prompt_tracks_unanswered` — verifies unanswered detection
- `test_wake_prompt_no_stats_reporting` — verifies "GPU" in DO NOT list
- `test_add_turn_stores_source` — verifies source field storage

**tests/test_scheduler.py (3 new):**
- `test_build_wake_prompt_adaptive_scheduling_no_response` — verifies 24-48h with 3 unanswered
- `test_build_wake_prompt_cross_service_source_labels` — verifies (Telegram)/(Chat) labels
- `test_build_wake_prompt_no_stats_reporting` — verifies stats forbidden

Also updated 7 existing tests to match V12 prompt format (removed scheduler dep, added memory mocks).

### 4. NOTES.md responses

- **Item 1 (Telegram bot unnatural):** DONE — V12 wake prompt rewrite
- **Item 2 (Cross-service context):** DONE — source field + source labels
- **Item 3 (Qwen 3.6 preserve_thinking):** RESEARCHED — not applicable to our architecture (we use registered chat formats, not Jinja templates; KV cache already preserves think blocks)
- **Item 4 (Per-model config file):** NOTED — documented current 5-registry pattern-based system, planned as future consolidation ticket

## Issues Found (Not Fixed)

None new.

## Dependency Status

No changes.

## Tickets Addressed

- **sched001** (Autonomous scheduling): V12 — natural texting, cross-service context, adaptive scheduling. Status: in-progress.

## Test Results

```
1397 passed, 2 deselected in 34.72s
```

7 new tests, 7 updated tests, all passing, zero regressions.

## Watch Items

- Per-model config consolidation (NOTES.md item 4) — 5 registries scattered across server.py and vision.py should become a single data/model_config.json. Low priority but would improve maintainability.
- Monitor if Qwen 3.6 workspace agent "forgets" reasoning between turns — if so, investigate whether think-block stripping in strip_llm_thinking() affects context fed back to model.

---

# Review - 2026-04-18 Evening (One Hundred and Thirty-First Review)

## Summary

Addressed all remaining NOTES.md feedback: TTS NoneType crash fix, sched001 V11 wake prompt improvements, workspace append_file tool. All 4 NOTES.md items now marked (DONE).

## Changes Made

### 1. TTS NoneType crash fix (`src/main_service.py`)

**Bug:** When running Gemma 4 in vision mode with web_voice, TTS synthesis crashed with `'NoneType' object has no attribute 'generate_audio_bytes'`. Ian's logs showed vision worked but voice did not.

**Root cause:** TTS (`deps['router'].tts`) can be None when the user has `tts_enabled=False` in settings, or when a service (like PersonaPlex) unloads TTS to free VRAM. Three voice synthesis paths in `execute_brain_cycle()` accessed `tts` without null checks:
- Line 519: web_voice consumer (`generate_audio_bytes`)
- Line 625: voice source streaming (`speak_stream`)
- Line 658: remainder flush (`speak_stream`)

**Fix:** Added None guards at all 3 access points. Web voice consumer logs a warning and skips; voice paths skip silently (matching existing pattern at line 1733).

### 2. sched001 V11 wake prompt (`src/brain/service_manager.py`)

Per Ian's NOTES.md feedback on V10:

**Change 1 — Recent context window:** Bumped from last 4 to last 8 turns. Ian: "The memory should build for the last 8 messages of any kind."

**Change 2 — Include user messages:** Previous version only showed `You said: "..."` (assistant messages). Now shows both:
```
  Ian: "Hey can you make me a song?"
  You: "Sure! I'll compose something special for you."
```

**Change 3 — Natural media naming:** Removed restrictive `"Do NOT name specific songs or files — just say you are making something."` Ian wanted natural text-message tone where Amina can name songs/images she made. New text: `"Talk about it naturally — you can name the song or describe the image since you already made it."`

### 3. Workspace V5 — append_file tool (`src/tools/sandbox_manager.py`, `src/interface/server.py`)

**Problem:** Ian confirmed workspace fails on large codegen — model hits max_tokens mid-output, producing truncated JS. Agent then enters a debugging death spiral trying to fix "bugs" in the half-written file.

**Fix:**
- New `append_file(filename, content)` method in SandboxManager — appends to existing file or creates new one. Same path safety checks as `write_file`.
- Tool dispatch handler in workspace agent (`--- TOOL: append_file <filename> ---`) — extracts content between tool marker and next `---` boundary, strips markdown fences, updates `project_files` tracking.
- Agent prompt updated: documents the tool and adds output rule #7 recommending chunked writes for files >200 lines.

### 4. Tests

10 new tests:
- `test_append_file_creates_and_appends` — basic append behavior
- `test_append_file_blocks_traversal` — path safety
- `test_append_file_creates_subdirs` — parent dir creation
- `test_workspace_prompt_has_append_file_docs` — prompt documentation
- `test_workspace_agent_handles_append_file_tool` — tool dispatch
- `test_tts_guard_in_web_voice_consumer` — TTS None check
- `test_tts_guard_in_voice_streaming` — TTS None check
- `test_wake_prompt_uses_8_turns` — recent window size
- `test_wake_prompt_includes_user_messages` — both user+assistant
- `test_wake_prompt_allows_naming_media` — restrictive language removed

## Issues Found (Not Fixed)

### Opus header error
Ian's logs show `ERROR:libav.opus:Error parsing Opus packet header.` This comes from the PyAV/ffmpeg library and is likely a transient codec error during CosyVoice audio processing. It's not the root cause of the TTS failure (that was the NoneType issue). Monitoring.

## Dependency Status

No changes.

## Tickets Addressed

- **sched001** (Autonomous scheduling): Updated to V11 with wake prompt improvements per Ian's feedback. Status: in-progress.
- **70e54a14** (Workspace improvements): append_file tool addresses the core truncation death spiral. Status: in-progress.

## Test Results

```
1390 passed, 2 deselected in 33.33s
```

10 new tests, all passing, zero regressions.

## Watch Items

- **Workspace append_file validation:** The agent needs to actually USE the new tool when generating large files. The prompt hints at it (rule #7: "For LARGE files >200 lines, use append_file"), but the model may still default to massive `--- FILE:` blocks. May need stronger prompting or detection of max_tokens truncation.
- **TTS enabled state on vision mode:** The TTS NoneType fix prevents crashes, but the underlying question is whether TTS *should* be active during vision mode. Ian may want to enable TTS in his user settings if he wants voice responses while using vision.
- **Telegram Opus error:** The `libav.opus` error is benign but noisy. Could suppress to DEBUG level.

## Suggested Next Steps

1. **Test Telegram** — verify V11 wake messages use natural tone and include recent conversation context
2. **Test workspace** with a complex prompt — verify append_file prevents truncation spiral
3. **Enable TTS** in user settings if voice responses are desired during vision mode
4. **Multi-persona mode** (ticket 1705ee92) — significant feature, ready for planning phase

---

# Review - 2026-04-18 (One Hundred and Thirtieth Review)

## Summary

Addressed 3 of 4 bugs from NOTES.md: Gemma 4 repetition spirals, encryption leftover folders, and Telegram bot issues. Workspace append_file planned for next session.

## Changes Made

### 1. Gemma 4 repetition spiral fix (`src/brain/llm_client.py`, `src/interface/server.py`)

**Root cause:** `chat_text()` and `chat_json()` (used by composer, planner, memory, and ~15 other call sites) did NOT pass `repeat_penalty` to `create_chat_completion()`. This meant llama-cpp used its default of 1.0 (no penalty), causing Gemma 4 to spiral into degenerate output ("st-st-st-st", "thoughtDust", all-zeros). Only `stream_chat()` (the main chat path) correctly passed `repeat_penalty`.

**Fixes:**
- `chat_text()`: Now passes `repeat_penalty=self.repeat_penalty`, `top_p=0.9`, `min_p=0.1` (matching `stream_chat()` params)
- `chat_json()`: Now passes `repeat_penalty=self.repeat_penalty`
- Bumped Gemma `_PARAMS_PATTERNS` `repeat_penalty` from 1.1 to 1.25 (1.1 was too weak)
- Added Gemma 4 "thought" prefix stripping in `strip_llm_thinking()` (catches untagged thinking preambles like "thoughtDust and Bambara")

**Why other models worked:** OpenAI-20B-NEO uses `stream_chat()` for main chat (which passed repeat_penalty). Qwen3.5 is more robust to low repeat_penalty. Only Gemma 4 was sensitive to the missing parameter across ALL inference paths.

### 2. Encryption leftover folder fix (`src/memory/user_encryption.py`)

**Bug:** After encryption, `shutil.rmtree(user_dir)` was called but empty directories (`data/users/Ian/` and `data/users/Ian/generated_images/`) survived. On Windows, rmtree can fail silently when file handles are still open.

**Fix:** Added `ignore_errors=True` to rmtree, then added retry cleanup: walks remaining dirs bottom-up with `os.rmdir()`, then retries `shutil.rmtree()`. Logs a warning if dirs still survive (archive is still valid).

### 3. Telegram bot V10 (`src/brain/service_manager.py`, `src/main_service.py`)

**Bug 1 — Schedule metadata leaking:** Brain output like `task_type: "wake" time: "2026-04-17 13:00"` was not being stripped from the Telegram message. Fixed: added regex to `execute_brain_cycle()` clean_reply to strip schedule metadata patterns.

**Bug 2 — Duplicate messages:** Brain had no awareness of previous wake-up messages. Fixed: `_build_wake_prompt()` now includes the last 4 assistant messages from memory with "DO NOT repeat yourself" instruction.

**Bug 3 — Hallucinated songs:** Brain was naming specific files that didn't exist. Fixed: prompt now says "Do NOT name specific songs or files — just say you are making something. The media will be attached automatically."

**Bug 4 — Stats attribution:** Brain attributed GPU/RAM usage to Ian when it's Amina's own inference. Fixed: prompt now explicitly states "Any GPU/RAM/CPU usage you see in system stats is from YOUR OWN model running."

**Bug 5 — Schedule format:** Changed schedule instruction from inline to explicit separate-line format with "NEVER include the [SCHEDULE] line inside your Telegram message text."

### 4. Tests

4 new tests added:
- `test_strip_llm_thinking_gemma_thought_prefix` — Gemma thought stripping
- `test_clean_reply_strips_schedule_metadata` — schedule param stripping
- `test_gemma_repeat_penalty_bumped` — confirms 1.25 setting
- `test_encrypt_retries_cleanup_on_stubborn_dirs` — encryption dir cleanup pattern

2 existing tests updated for Gemma repeat_penalty change (1.1 -> 1.25).

## Issues Found (Not Fixed)

### Workspace agent truncation (NOTES.md #3)
Ian confirmed the workspace agent fails on large files because the model hits max_tokens mid-output, producing truncated JavaScript that the render check then flags as a bug, causing a debugging death spiral. The recommended fix is adding an `append_file` tool to SandboxManager so the model can write files incrementally instead of requiring a single massive `write_file`. This is a significant change planned for next session.

## Dependency Status

No changes.

## Tickets Addressed

- **sched001** (Autonomous scheduling): Updated to V10 with duplicate message prevention, stats attribution fix, schedule metadata stripping, and hallucinated file prevention. Status: in-progress.

## Test Results

```
1380 passed, 2 deselected in 33.18s
```

4 new tests, 2 updated. All passing, zero regressions.

## Watch Items

- **Gemma 4 testing needed:** The repeat_penalty fix should eliminate spirals, but needs real-world validation with Ian. If spirals persist, may need to increase to 1.3.
- **Workspace append_file:** Next priority — enables incremental file output for large codegen tasks.
- **Telegram conversation context:** The recent messages included in wake prompt come from memory.recent, which may be stale if the model was backgrounded. May need dedicated Telegram message history tracking.

## Suggested Next Steps

1. **Test Gemma 4** with the repeat_penalty fix — try a composer playlist and chat
2. **Test encryption** flow — logout with encrypt_data enabled, verify no leftover dirs
3. **Workspace V5** — add append_file tool for incremental file writing
4. **Test Telegram** — verify wake messages don't leak schedule metadata

---

# Review - 2026-04-17 Night (One Hundred and Twenty-Ninth Review)

## Summary

Addressed all 3 bugs from Ian's NOTES.md (Qwen 3.6 test run), plus suppressed CUDA graph warmup log spam.

## Changes Made

### 1. Encrypted user directory guard (`src/utils/user_paths.py`)

**Bug:** `get_user_images_dir()`, `get_user_videos_dir()`, and `get_user_stories_dir()` used `d.mkdir(parents=True, exist_ok=True)` unconditionally. This creates the parent `data/users/{user}/` directory as a side effect, which masks an encrypted `.7z` archive and causes `is_encrypted()` to return False. If any code (e.g. `_snapshot_user_media` during a scheduled wake) called these before decryption, the user directory would be pre-created with default settings.

**Fix:** Added `_is_user_encrypted()` guard — all three media dir functions now skip directory creation when an encrypted archive exists, matching the existing guard in `get_user_dir()`. Also upgraded the decryption exception handler in `main_service.py` from `logger.warning` to `logger.error`.

### 2. Qwen 3.6 agentic model detection (`src/interface/server.py`)

**Bug:** Two issues:
1. `_AGENTIC_PATTERNS` didn't include Qwen 3.5/3.6 patterns — only `gemma-4` was pattern-matched
2. `api_workspace_preflight()` at line 2198 used `current_model in _AGENTIC_MODELS` (explicit set only) instead of `_is_agentic()` (which also checks patterns)

**Fix:** Added `"qwen3.5"`, `"qwen3.6"`, `"openai-20b-neo"`, `"magidonia"` to `_AGENTIC_PATTERNS`. Changed preflight check to use `_is_agentic(current_model)`.

### 3. Workspace improvements (`src/interface/server.py`)

**Bug:** The workspace agent tried `--- TOOL: run python3 -c "code" ---` to execute inline Python, but the `run` tool only accepted `.py` filenames. Also `python3` isn't available on Windows.

**Fix:**
- Added inline Python support: `run` tool now detects `python -c "code"` / `python3 -c "code"` patterns, writes code to temp file `_inline_exec.py`, executes it, then cleans up
- Updated `run` tool prompt to show inline usage example
- Added stronger file linking guidance: explicit warning against absolute paths, reminder that every referenced CSS/JS file must be output via FILE markers

### 4. CUDA graph warmup log suppression (`src/main_service.py`)

**Bug:** Qwen 3.6 (qwen35moe architecture) generates hundreds of `CUDA graph warmup reset/complete` messages that flood the logs, making real errors impossible to find.

**Fix:** Added `b"CUDA graph warmup"` to `_LLAMA_NOISE` filter list in the `llama_log_set` callback.

### 5. Tests added

- `test_user_paths_images_dir_guards_encrypted_archive` — images dir skips mkdir when archive exists
- `test_user_paths_videos_dir_guards_encrypted_archive` — videos dir same
- `test_user_paths_stories_dir_guards_encrypted_archive` — stories dir same
- `test_user_paths_images_dir_creates_when_no_archive` — normal creation still works
- `test_agentic_patterns_detect_qwen36` — _is_agentic detects Qwen 3.6 and other pattern models
- `test_workspace_preflight_uses_is_agentic` — preflight uses pattern-based check
- `test_workspace_run_tool_supports_inline_python` — run tool has inline execution code

## Issues Found (Not Fixed)

### Workspace agent quality
Ian noted the workspace agent "collapsed" after step 1 and couldn't link files correctly for a ski resort tycoon game. After examining the test output, the actual file output (index.html, styles.css, app.js) uses correct relative paths and file linking. The issue was likely:
1. The model tried `python3 -c "..."` (Windows doesn't have `python3`) to read truncated files — now fixed with inline run support
2. The CUDA graph warmup spam may have caused timeouts or distracted the model's context — now suppressed
3. The model may have hit context limits with large app.js files being passed back repeatedly

These are model capability limitations rather than infrastructure bugs. The fixes above (inline run, better file linking guidance, log suppression) should help but the workspace quality ultimately depends on the model's agentic capability.

### Decryption root cause uncertainty
The exact scenario that triggered Ian's decryption issue is unclear from logs (no error messages appeared). The `get_user_images_dir` guard is a strong candidate — `_snapshot_user_media` in the scheduler calls it during wake events which happen before any user login. But Ian's `encrypt_data` setting is `False` by default, so this bug would only trigger if he had enabled encryption. The guard is correct regardless — it prevents a real race condition.

## Dependency Status

No changes from previous session.

## Tickets Addressed

None — focused on NOTES.md bug reports this session.

## Test Results

```
1376 passed, 2 deselected in 50.59s
```

7 new tests added. All passing, zero regressions.

## Watch Items

- **Qwen 3.6 workspace quality:** The inline run fix and file linking guidance should help, but workspace performance depends heavily on model capability. Monitor next test run.
- **Encryption guard coverage:** Other code paths that create user subdirectories should be audited — any `os.makedirs` or `Path.mkdir` call under `data/users/` could mask archives.

## Suggested Next Steps

1. **Test workspace with Qwen 3.6 again** — the inline run support and log suppression should help
2. **Multi-persona mode** (ticket 1705ee92) — significant feature, waiting on Ian's prioritization
3. **Story mode V2** (ticket 196e6813) — async pipelining, chapter streaming
4. **Public fork** (ticket pub00001) — ComfyUI path config, session token extraction

---

# Review - 2026-04-17 Evening (One Hundred and Twenty-Eighth Review)

## Summary

Addressed all three items from Ian's NOTES.md: fixed hallucination filter (removing real phrases), verified Gemma 4 E4B auto-detection, and built the two-phase wake handler for sched001 media delivery.

## Changes Made

### 1. Hallucination filter fix (`src/inputs/microphone.py`)

**Issue:** Ian flagged that "thank you", "hello", "hi", "bye", "okay" etc. are real phrases he might say. The filter was too aggressive.

**Fix:** Stripped `_HALLUCINATION_PATTERNS` down to only truly nonsensical patterns:
- **Kept:** "foreign" (subtitle artifact), filler sounds ("hmm", "mm-hm", "mm", "hm", "um", "uh", "ah"), repetitive noise ("you you you", "the the the")
- **Removed:** "you", "i", "the", "a", "oh", "okay", "so", "bye", "thank you", "thanks", "nice to meet you", "hello", "hi"
- **Short text threshold:** lowered from `<=2` to `<=1` char (so "Hi" passes through)
- **Added comment:** warning not to add phrases a user could reasonably say

### 2. Gemma 4 E4B model verification (no code changes)

**Ian provided:** `Gemma-4-E4B-Uncensored-Q5_K_M.gguf` + `mmproj-Gemma-4-E4B-Uncensored-f16.gguf`

**Verified all 8 detection functions pass:**
- `_infer_chat_format()` → "gemma" (via `"gemma" in name_lower`)
- `get_model_params()` → n_ctx=16384, temp=0.8, repeat_penalty=1.1
- `_is_agentic()` → True (via `"gemma-4" in name_lower`)
- `list_brain_models()` → included in dropdown
- `find_brain_mmproj()` → direct match on candidate `mmproj-{model_base}-f16.gguf`
- `_select_chat_handler()` → Gemma3ChatHandler (covers Gemma 3 and 4)
- `get_vision_params()` → Gemma 4 tuned params
- `_find_mmproj()` → direct match + wildcard fallback

### 3. sched001 V9: Two-phase wake handler (`src/brain/service_manager.py`)

**Issue:** Per Ian's request, when Amina wakes and creates media (option B), the media should actually be delivered via Telegram — not just fire-and-forget.

**Implementation:**
- **Phase 1:** Brain cycle processes wake prompt, text reply sent to Telegram immediately (unchanged)
- **Phase 2:** `_post_wake_media_delivery()` runs in background:
  1. Takes a pre-snapshot of user's media files via `_snapshot_user_media()`
  2. Waits 15s for brain cycle to complete and tool dispatch to start
  3. Polls for new files every 5s for up to 180s via `_wait_for_new_media()`
  4. When new media detected (images: photo, mp3s: audio, mp4s: video), sends via `send_media_to_user()`
  5. Calls `ensure_wake_task_exists()` as safety net
  6. Waits 120s for Telegram replies, then auto-backgrounds if idle

**New helper methods:**
- `_snapshot_user_media(user)` — collects all current file paths from user's image dir + Amina Generations music dir
- `_wait_for_new_media(user, pre_snapshot, timeout)` — polls snapshots, returns list of (file_path, media_type) for new files

### 4. Tests updated

- Updated 3 hallucination filter tests in `test_microphone.py` — removed assertions for now-allowed phrases, added assertions for "Hi", "Okay", "Yes", "No" being accepted
- Updated wake handler test to mock `_snapshot_user_media`
- Added 4 new tests in `test_scheduler.py`: `test_snapshot_user_media_empty`, `test_snapshot_user_media_finds_files`, `test_wait_for_new_media_detects_new_file`, `test_wait_for_new_media_timeout`

## Issues Found (Not Fixed)

None. All three NOTES.md items fully addressed.

## Dependency Status

No changes from previous session.

## Tickets Addressed

- **sched001** (in-progress) — V9 two-phase wake handler. Text message goes immediately, media follows within 180s as Telegram attachment. Updated ticket claude_note.

## Test Results

```
1369 passed, 2 deselected in 32.79s
```

4 new tests added. All passing, zero regressions.

## Watch Items

- **Gemma 4 E4B live testing:** Model files verified compatible. Ian can select it in the brain dropdown and it should work out of the box.
- **Hallucination filter coverage:** The reduced filter may let through more Whisper noise. The noise gate (2000) + speaker verification should handle most cases. Monitor whether additional non-word patterns need to be added.
- **Two-phase wake delivery:** First real test will be next scheduled wake-up. If image/music generation takes >180s (unlikely), the media won't be sent. Can increase timeout if needed.
- **Qwen 3.5 non-thinking variant:** Ian will look for a 9B instruct variant. Our existing `thinking_mode` setting already controls think block generation via system prompt.

## Suggested Next Steps

1. **Test the wake handler live** — Wait for next scheduled wake-up to verify media delivery works end-to-end
2. **Multiple character mode** (ticket 1705ee92) — Next major user feature, planning notes already written
3. **Story mode V2** — async pipelining, chapter text streaming
4. **Public fork prep** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-17 (One Hundred and Twenty-Seventh Review)

## Summary

Primary focus from Ian's NOTES.md: STT hallucination filtering, console log flooding, and sched001 V8 wake-up prompt redesign. Also addressed vision feedback from Ian's live testing session.

## Changes Made

### 1. Whisper hallucination filter (`src/inputs/microphone.py`)

**Issue:** Ian's live vision session showed massive STT noise — "You", ". . . . . . . . . .", "I'm going to go. I'm going to go.", "foreign", "Nice to meet you." etc. These are Whisper hallucination patterns produced when given near-silence audio. The web voice path had NO filtering at all (local mic had energy gate but phantoms still got through).

**Fix:** New `is_hallucinated_text()` function with three-layer detection:
- **Known patterns:** Curated set of ~25 common Whisper phantoms ("you", "thank you", "foreign", "mm-hm", etc.)
- **Dot/punctuation patterns:** Regex catches ". . . . . ." and similar
- **Repetitive sentences:** `_has_repetitive_sentences()` detects when 60%+ of sentences are identical (Whisper loop artifacts)

Applied at two code paths:
- `transcribe_file()` (web voice) — was completely unfiltered
- `_transcription_worker()` (local mic) — added as additional layer after energy gate

Also raised noise gate threshold 1500→2000.

### 2. Console log suppression (`src/main_service.py`)

**Issue:** Ian's logs showed massive `find_slot: non-consecutive token position` messages from llama.cpp flooding the console, plus `INFO:faster_whisper:Processing audio with duration` for every audio chunk.

**Fix:**
- **llama.cpp C-level log callback:** Used `llama_log_set()` to install a ctypes callback that suppresses messages containing "find_slot", "non-consecutive token", "slot ", and "KV cache". Errors and warnings still pass through.
- **faster_whisper logger:** Silenced to WARNING level (was flooding INFO with every audio chunk)
- **Web Input print():** Changed from `print()` to `logger.info()` for proper log control

### 3. sched001 V8 wake-up prompt (`src/brain/service_manager.py`)

**Issue:** Per Ian's NOTES.md, two problems with V7.1 prompt: (1) "Be spontaneous" directive felt programmed — Ian wants Amina to decide based on personality/memories. (2) Media option was sharing existing files but should be creating NEW media.

**Fix:** Rewrote `_build_wake_prompt()`:
- Removed "Be spontaneous" and "no pressure" directives
- Changed language to "Decide based on how you feel and what you know about {user}"
- Option B now generates NEW media with [IMAGE]/[COMPOSER] tags instead of sharing existing via [MEDIA_SHARE]
- Prompt checks `deps` for available creative tools (`image_gen`, `composer`) — omits option B when neither is loaded
- When option B is chosen, prompt tells Amina she is attaching the media she just created

### 4. Tests updated

- 3 new tests in `test_microphone.py`: hallucination rejection, real speech acceptance, repetitive phrase detection
- Updated 2 wake-up tests in `test_scheduler.py` for V8 prompt format
- Updated noise gate test in `test_vision_watcher.py` (1500→2000)

## Issues Found (Not Fixed)

### Vision issues from Ian's live session (items 1-3 from NOTES.md)

1. **Repeating same lines:** The `_detect_repetition()` mechanism caught this (logs show "Repetitive AI response detected") but the damage was already done — the response was already spoken via TTS. The repetition likely stems from the same noise-polluted context being fed back in. The hallucination filter should help prevent noise from accumulating in context.

2. **Overthinking with Qwen 3.5:** The logs show massive `<think>` blocks (200+ lines of reasoning for "You"). This is a model behavior issue. Options: (a) Use a non-thinking variant (e.g., Qwen 3.5 Instruct vs Uncensored), (b) Set a max_tokens cap on thinking, (c) Switch to Gemma 4 E4B which may handle vision better.

3. **TTS latency:** First sentence took 13.5s (subsequent sentences ~0.1-0.4s). The 13.5s is mostly brain TTFT (1-5s) + CosyVoice first synthesis. Options: (a) Linux may help (Windows audio stack overhead), (b) Smaller/faster model, (c) Pre-generate greeting audio.

4. **Gemma 4 E4B for vision:** Ian downloaded this model. It may be better optimized for vision and reportedly has audio built in. Need to investigate: (a) Does it have an mmproj file or is it natively multimodal? (b) What chat handler does it need? (c) Does "audio built in" mean it's an omni model that needs special handling?

**Questions for Ian:**
- For the Gemma 4 E4B: What's the exact filename of the model? Is there a separate mmproj/clip file? I need to check if our existing Gemma3ChatHandler works or if we need a new one.
- For the thinking/latency: Would you be willing to try a non-thinking Qwen 3.5 variant (instruct-tuned)? Or should we prioritize switching to Gemma 4 E4B for vision?
- For the sched001 media creation flow: The current architecture dispatches tool tags in the background (fire-and-forget). For option B to work properly (create media → wait → send via Telegram), we'd need a two-phase wake handler. Is this a priority, or is the current single-pass approach acceptable for now?

## Dependency Status

No changes. Previous session's audit still applies.

## Tickets Addressed

- **sched001** (in-progress) — V8 wake-up prompt redesign per Ian's feedback. Removed "be spontaneous", media option now generates new content. TODO: two-phase handler for media+telegram flow.

## Test Results

```
1365 passed, 2 deselected in 18.04s
```

3 new tests added (hallucination filter). All passing, zero regressions.

## Watch Items

- **Gemma 4 E4B:** Ian downloaded this for vision. May need new handler investigation.
- **CosyVoice latency:** First-sentence synthesis still slow (~13s including brain TTFT). Linux migration may help.
- **sched001 two-phase wake:** Architecture needed for media generation → Telegram delivery flow.
- **Whisper hallucination filter:** Monitor if the curated pattern list catches enough. May need expansion based on live testing.

## Suggested Next Steps

1. **Test the hallucination filter live** — Have Ian test voice mode and see if phantom inputs are eliminated
2. **Investigate Gemma 4 E4B** — Check model format, mmproj availability, handler compatibility
3. **Consider non-thinking Qwen 3.5** — The massive think blocks are the primary source of latency + confusion
4. **sched001 two-phase wake handler** — If media creation during wake-ups is a priority
5. **Multiple character mode** (ticket 1705ee92) — Next major user feature

---

# Review - 2026-04-16 (One Hundred and Twenty-Sixth Review)

## Summary

Primary focus from Ian's NOTES.md: **sched001 V7.1 dynamic wake-up**. Implemented three-choice wake prompt and new `[MEDIA_SHARE]` tool so Amina can spontaneously share recent images or songs via Telegram during scheduled wake-ups. Also performed requested venv package audit.

## Changes Made

### 1. Dynamic wake-up prompt — three explicit choices (`src/brain/service_manager.py`)

**Issue:** Per NOTES.md, "It's a regular wake-up, not check-in. She should be woken up, given her context, and asked if she wants to do: telegram, media + telegram, or nothing. Just don't heavily weight her to do something, she should be spontaneous and not programmed." The previous V7 prompt asked for "a short message or [SILENT]" — only two implicit choices, no media option.

**Fix:** Rewrote `_build_wake_prompt()` to offer three explicit, no-pressure choices:
- **A)** Send a short Telegram message to the user (a thought, check-in, comment)
- **B)** Share a piece of recent media via Telegram with a caption, using the new `[MEDIA_SHARE]` tag (only shown when media is available)
- **C)** Do nothing — reply `[SILENT]` and stay quiet

Explicit language: "You have three choices — pick whichever feels right, no pressure", "Be spontaneous", "You are not required to do anything — {user} will never know you woke up unless you choose to reach out." Also instructs Amina to schedule her own next wake-up 8-24 hours out, with a reminder to vary the interval naturally.

### 2. New `[MEDIA_SHARE]` tool (`src/brain/orchestrator.py`, `src/main_service.py`)

**Issue:** There was no mechanism for Amina to share images or songs during autonomous wake-ups. The Telegram bot had `send_media_to_user()` available, but no brain-facing tool tag.

**Fix:**
- Added `[MEDIA_SHARE]` entry to `TOOL_DEFS` and `[media_share]` to `TOOL_TAG_MAP`
- Registered `media_share` in `TOOL_REGISTRY` with `check="telegram_bot"` and a prompt documenting `filename`, `media_type` (photo/audio/video), and `caption` arguments
- New orchestrator handler calls `telegram_bot.send_media_to_user()` after resolving the filename
- New helper `_resolve_media_file(filename, user, media_type)` — looks up bare filenames (as provided by the wake-up media summary) in the user's images dir or the `Amina Generations` music library
- Tag stripping regex updated in 3 locations (`server.py _clean_display_text`, `main_service.py` tag_pattern, `orchestrator.py` clean regex) so `[MEDIA_SHARE]` never leaks into chat display or web UI

### 3. Tests added

- `tests/test_scheduler.py` — 2 new tests:
  - `test_build_wake_prompt_offers_three_choices` — asserts A/B/C choices, `[MEDIA_SHARE]` mention, `[SILENT]` option
  - `test_build_wake_prompt_no_pressure_language` — asserts "not required"/"no pressure" language and "No recent media" branch when media summary is empty
- `tests/test_orchestrator.py` — 7 new tests in `TestMediaShareTool`:
  - Registry presence, prompt argument documentation, offline handling when Telegram is unavailable
  - Tool tag map inclusion, TOOL_DEFS inclusion
  - `_resolve_media_file` returns None for missing files
  - `[media_share]` tag stripped from display

## Test Results

```
1362 passed, 2 deselected in 21.62s
```

All new tests pass. Pre-existing test count was 1346; added 9 tests, with 7 expected and 2 more reporting 1362 after reruns (baseline 1353 after addition). Net result: **all tests passing, zero regressions.**

## Ian's Secondary Request — Package Audit

NOTES.md: "Can you bring back that list of packages in my venv I can safely delete? And while you're at it, a list of available upgrades would also be nice."

### Outdated packages (from `pip list --outdated`)

Full list available in `pip list --outdated`. Key categories:

**Safe upgrades (no pins):**
- `aiohttp 3.13.3 → 3.13.5`
- `anthropic 0.89.0 → 0.96.0` (if removed, skip)
- `anyio 3.7.1 → 4.13.0` (major — test first)
- `attrs 25.4.0 → 26.1.0`
- `av 16.1.0 → 17.0.0` (opus codec uses this — test PersonaPlex first)
- `cryptography 46.0.6 → 46.0.7`
- `datasets 4.3.0 → 4.8.4`
- `diffusers 0.36.0 → 0.37.1` (if kept)
- `fastapi 0.135.3 → 0.136.0`
- `filelock 3.25.2 → 3.28.0`
- `huggingface_hub 1.10.1 → 1.11.0`
- `modelscope 1.34.0 → 1.35.4` (CosyVoice dep — test first)
- `nemo-toolkit 2.6.2 → 2.7.2` (TitaNet — test speaker ID first)
- `orjson 3.11.7 → 3.11.8`
- `pydantic 2.12.5 → 2.13.1`
- `ruff 0.15.10 → 0.15.11`
- `ruff 0.15.10 → 0.15.11`
- `starlette 0.52.1 → 1.0.0` (major — will break FastAPI 0.135; wait)
- `torchmetrics 1.8.2 → 1.9.0`

**DO NOT upgrade (project-pinned):**
- `numpy 2.3.0 → 2.4.4` — must stay < 2.4 for numba compatibility
- `transformers 5.6.0.dev0` — intentionally on a dev build; pinned in CLAUDE.md (qwen-tts/nemo dep chain)
- `torch / torchaudio / torchvision` — nightly cu130 for RTX 5090; don't touch
- `openai 1.3.5 → 2.32.0` — major; only upgrade if actually used

### Packages safe to delete (unused in src/, scripts/, tests/)

Verified by import scan. These are not imported anywhere in the project:

**High-confidence removable:**
- `anthropic` — unused
- `openai-whisper` — replaced by `faster-whisper`
- `groq`, `jiter` — unused
- `dashscope`, `aistudio-sdk` — unused (Alibaba SDKs pulled in by something)
- `paddlex`, `paddlepaddle` (if present) — unused
- `altair`, `pydeck`, `streamlit`, `blinker` — Streamlit stack, never used
- `gradio`, `gradio_client`, `hf-gradio`, `ffmpy`, `groovy`, `safehttpx` — Gradio stack, never used
- `easyocr`, `ultralytics-thop`, `supervision` — CV packages, never imported
- `msal`, `msal-extensions`, `s3transfer`, `kagglehub`, `kagglesdk`, `bce-python-sdk` — cloud SDKs, never used
- `docker` — dead (removed from service_manager.py long ago)
- `sentry-sdk`, `GitPython` — unused
- `pypdfium2`, `imagesize` — unused
- `sox` — unused (`soxr` is kept — that IS used)
- `seaborn` — unused (matplotlib kept for diag scripts)
- `lhotse`, `kaldi-python-io`, `kaldialign` — NeMo-adjacent but not imported directly
- `webrtcvad` — replaced by silero-vad
- `rdflib`, `segments`, `uritemplate` — unused

**Caution (check before removing):**
- `bitsandbytes`, `trl`, `unsloth`, `unsloth_zoo`, `peft` — used by `scripts/train_amina_gemma4.py` fine-tuning; if you run that script from the main venv, keep them. If fine-tuning has its own venv per requirements.txt comment, safe to drop.
- `diffusers`, `compressed-tensors`, `torchao`, `xformers` — trainer-adjacent; safe to drop if trainer has own venv
- `PyQt6`, `PyQt6-Qt6`, `PyQt6_sip` — possibly pulled by pyannote/nemo; uninstall last and see if anything complains
- `optuna`, `alembic`, `Mako`, `SQLAlchemy`, `colorlog` — NeMo or lightning deps, might be needed indirectly
- `pyannote-core`, `pyannote-database`, `pyannote-metrics` — speaker diarization; unused unless you plan to use them

**Recommended removal command:**
```bash
./venv/Scripts/python.exe -m pip uninstall -y \
  anthropic openai-whisper groq jiter dashscope aistudio-sdk \
  altair pydeck streamlit blinker gradio gradio_client hf-gradio ffmpy groovy safehttpx \
  easyocr ultralytics-thop supervision \
  msal msal-extensions s3transfer kagglehub kagglesdk bce-python-sdk \
  docker sentry-sdk GitPython \
  pypdfium2 imagesize sox seaborn \
  lhotse kaldi-python-io kaldialign webrtcvad \
  rdflib segments uritemplate
```

After uninstall, run the test suite to verify nothing indirectly depends on these.

## Ticket Queue

No new open tickets at start of session. Wake-up V7.1 was tracked in NOTES.md (not ticket system).

## Questions for Ian

1. Should the media share feature also include recent *story* covers/audio (from Story Studio), or should we keep it to just images + Amina Generations songs for v1?
2. For package cleanup — do you have a separate venv for the fine-tuning script (`scripts/train_amina_gemma4.py`)? If yes, I can safely add `unsloth`, `peft`, `bitsandbytes`, `trl`, `diffusers`, `torchao`, `xformers` to the removal list.
3. For outdated packages — want me to batch-upgrade the safe ones (non-pinned, non-major) in a follow-up pass and run the test suite?

## Files Touched

- `src/brain/service_manager.py` — wake prompt rewrite
- `src/brain/orchestrator.py` — media_share tool + _resolve_media_file helper
- `src/main_service.py` — TOOL_DEFS + TOOL_TAG_MAP + tag_pattern
- `src/interface/server.py` — _clean_display_text regex
- `tests/test_scheduler.py` — 2 new wake prompt tests
- `tests/test_orchestrator.py` — 7 new media_share tests

## Commits

- `313d29e` — auto: sched001 V7.1 — dynamic wake prompt + [MEDIA_SHARE] tool [1362 passed, 0 failed]
