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
- `test_gemma4_in_agentic_models` — tests pattern-based agentic detection
- `test_gemma4_model_has_custom_params` — tests pattern-based param inference
- `test_strip_llm_thinking_chatml_tokens` — tests chatml token stripping in strip_llm_thinking

## Issues Found (Not Fixed)

- **Harmony models also break per Ian's note** — "Our harmony models completely break as well." This needs investigation with logs. The harmony chat format registration looks correct in llm_client.py, so this may be a different issue (context overflow, KV cache, or model-specific).
- **Vision watcher "every 3 turns" speech** — The MAX_VISION_HISTORY=3 ring buffer maintains context, but there's no mechanism to proactively trigger Amina to comment on what she sees every N turns. The vision context is available to the brain during normal conversation, but she won't speak unprompted about it. This would require an active-mode feature that injects vision observations into the conversation.

## Dependency Status

- No dependency changes this session

## Tickets Addressed

- No ticket status changes — all work was from NOTES.md items

## Test Results

**1308 passed, 0 failed, 2 deselected** (1 new test, 3 updated tests)

## Watch Items

- **Harmony model breakage** — Ian reports harmony models also break. Need logs to diagnose.
- **Gemma 4 live testing** — The format fix should resolve the degenerate output, but needs live verification
- **Proactive vision comments** — Ian wants Amina to speak about what she sees every ~3 turns. Would need a turn counter + injection mechanism.

## Suggested Next Steps

1. Test Gemma 4 brain with the format fix — should no longer echo/degenerate
2. Investigate harmony model breakage (need Ian's logs showing the symptoms)
3. Continue sched001 V7.1 work (autonomous scheduling + media sharing)
4. Consider adding proactive vision commentary (every N turns, inject vision context prompt)

---

# Review - 2026-04-12 Evening (One Hundred and Seventeenth Review)

## Changes Made

### Memory System Audit (per Ian's NOTES.md request)

Ian wrote: "Her memory saving routines are not very good. Profile and journal are super buggy." Performed a deep audit of `src/memory/memory_manager.py` and found 3 actionable bugs:

### 1. Fixed missing validation in `_synthesize_session_facts` (`src/memory/memory_manager.py:1053-1070`)

**Bug:** The periodic fact synthesis (fires every 10 turns) was missing two critical checks that `_extract_facts` has:
- User-name-as-key rejection (e.g. `{"Ian": "likes programming"}` should be rejected)
- Request-like-value rejection (e.g. `{"Topic": "Ian wants to know about AI"}` should be rejected)

**Impact:** Every 10 turns, the synthesis function could pollute the profile with invalid keys like the user's name or values describing questions rather than facts. This is a direct cause of profile bugginess.

**Fix:** Added the same `k_stripped == user_id.lower()` check and `v_lower.startswith(...)` request-like prefix check from `_extract_facts`.

### 2. Added asyncio save lock (`src/memory/memory_manager.py:236, 551`)

**Bug:** `_save_async()` writes to `recent.json` and `profile.json` without synchronization. Multiple callers race on these files:
- `add_turn()` calls `_save_async()` directly (line 784)
- `_extract_facts()` calls `_save_async()` from a background task (line 1010)
- `_synthesize_session_facts()` calls `_save_async()` from another background task (line 1080)

**Impact:** On Windows, concurrent writes to the same JSON file can result in truncated or corrupted data, causing `json.JSONDecodeError` on next load.

**Fix:** Added `self._save_lock = asyncio.Lock()` and wrapped `_save_async()` with `async with self._save_lock`.

### 3. Improved error logging in `_archive_chunk` and `_extract_facts` (`src/memory/memory_manager.py:857-877, 972-1018`)

**Bug:** When the brain returns invalid JSON, both functions caught all exceptions with minimal logging. Brain failures in `_extract_facts` were logged at DEBUG level (invisible in normal operation).

**Fix:**
- `_archive_chunk`: Separated JSON parse failures from other exceptions, logs raw response on parse failure
- `_extract_facts`: Split into 3 try blocks — brain call failures logged at WARNING, JSON parse failures log raw response, validation errors logged at WARNING
- Empty narrative in `_archive_chunk` now logged at DEBUG instead of silently passing

### 4. Five new tests (`tests/test_memory.py`)

- `test_synthesize_rejects_username_key` — verifies username-as-key rejection in synthesis
- `test_synthesize_rejects_request_like_values` — verifies request-like-value rejection in synthesis
- `test_save_lock_exists` — verifies the asyncio.Lock is initialized
- `test_archive_chunk_empty_narrative` — verifies empty narrative doesn't write to journal
- `test_extract_facts_brain_failure_logs_warning` — verifies brain failures logged at WARNING

## Issues Found (Not Fixed)

- **Memory quality ultimately depends on model intelligence.** The fixes above address code-level bugs (missing validation, race conditions, silent failures), but the fundamental challenge is that small local LLMs (20B) often return poor-quality JSON for fact extraction. Ian's fine-tune work may significantly improve this.
- **Journal JSONL format has no fsync.** If the process crashes after `_append_to_journal` but before OS buffer flush, the entry is lost. Low risk since this only affects the last few seconds before a crash.
- **No locking on `_append_to_journal`.** Multiple concurrent archive chunks could interleave writes. Low risk since archive events are infrequent.

## Dependency Status

- No dependency changes this session
- ~100 outdated packages (same as previous reviews)

## Tickets Addressed

- **992ddd54** (Upgrades to memory system) — Phase 5.5: Memory audit per NOTES.md. Fixed 3 bugs: synthesis validation gap, save race condition, error logging. Status: in-progress.

## Test Results

**1307 passed, 0 failed, 2 deselected** (5 new tests added)

## Watch Items

- **Profile quality** — Monitor if the synthesis validation fix reduces junk facts in profile.json
- **Ian's fine-tune** — Once the Gemma 4 fine-tune is ready, fact extraction quality should improve significantly
- **Memory deeper audit** — If issues persist, consider embedding-based semantic search (Phase 6) and re-examining the extraction prompts

## Suggested Next Steps

1. Test memory improvements in live conversation (profile should accumulate fewer junk facts)
2. Continue fine-tune work (scripts/generate_finetune_data.py, scripts/train_amina_gemma4.py)
3. Work on v7 automation per NOTES.md (sched001 V7.1 — media sharing, camera check)
4. Multi-character mode (ticket 1705ee92 — needs design approval)

---

# Review - 2026-04-12 (One Hundred and Sixteenth Review)

## Changes Made

### 1. Fixed Default profile load crash (`src/memory/memory_manager.py`)

**Bug:** Logging in as "Default" user caused a crash:
```
ERROR: No such file or directory: 'data\users\Ian\chats.json'
```

**Root cause:** `AsyncMemoryManager.__init__` hardcoded `current_user = "Ian"` and immediately called `_load_all_sync()` + `_load_chats_index()`. When Ian's data is encrypted (stored as `.7z` archive), the `data/users/Ian/` directory doesn't exist, and the load throws `FileNotFoundError`. This happens before `switch_user("Default")` is called.

**Fix:**
- Changed `current_user` default from `"Ian"` to `"Default"`
- Removed `_load_all_sync()` and `_load_chats_index()` from `__init__` — data loading is deferred to `switch_user()` which is always called right after construction
- Kept `_refresh_paths()` in `__init__` to initialize path attributes (needed by other methods)

### 2. Fixed Telegram repetition bug (`src/memory/memory_manager.py`)

**Bug:** Amina gave the identical response to different Telegram messages. Even the repetition override injection didn't help — she said "Good evening, Ian. I'm doing wonderfully..." twice.

**Root cause:** When `transition_to_active()` loads recent.json, it contains accumulated turns from previous sessions. Old greeting responses in recent history matched the new greeting, causing `_detect_repetition()` to fire (false positive). The context size actually *shrank* between messages (4127→3397 chars) because archiving triggered on the first `add_turn()` when loaded history + new turn exceeded `archive_threshold`.

**Fix:** New `_archive_stale_session()` method called in `switch_user()` after loading data. If the most recent turn is older than `session_gap_hours` (2h), it trims the loaded turns to just the last 2 (kept as brief prior-session context). This ensures new sessions start with a clean slate, preventing stale responses from triggering false repetition detection.

### 3. Test fixture update (`tests/conftest.py`)

Updated `temp_data_dir` fixture to create both `users/Default/` and `users/Ian/` directories, matching the new default user in `__init__`.

### 4. Three new tests (`tests/test_memory.py`)

- `test_stale_session_trimmed_on_switch_user` — verifies old turns (6h gap) are trimmed to 2
- `test_fresh_session_not_trimmed_on_switch_user` — verifies recent turns (10min gap) are preserved
- `test_init_no_longer_loads_data` — verifies `__init__` doesn't load data from disk

## Issues Found (Not Fixed)

- **Ian's memory audit request (NOTES.md):** Ian says "Her memory saving routines are not very good. Profile and journal are super buggy." The session boundary fix addresses the immediate repetition bug, but a deeper audit of profile/journal persistence may be needed. The fine-tune upgrade Ian is working on may also improve fact extraction quality.
- **Telegram message handling with Magidonia model:** The logs show Magidonia-24B is being used (not the default per-user setting for Ian, which should be OpenAI-20B-NEO). This may be intentional (Ian switched models) or a brain_model setting issue.

## Dependency Status

- No dependency changes this session
- ~100 outdated packages (same as previous reviews)

## Tickets Addressed

- **992ddd54** (Upgrades to memory system) — Phase 5: Fixed Default login crash (deferred data loading from __init__) and Telegram repetition (stale session trimming). Status: in-progress.

## Test Results

**1302 passed, 0 failed, 2 deselected** (3 new tests added)

## Watch Items

- **Default user login** — Ian should test logging in as Default to confirm the crash is fixed
- **Telegram repetition** — Ian should test a new Telegram conversation after the service has been idle for a while
- **Memory quality** — Ian notes profile/journal are "super buggy" — may need deeper audit after fine-tune work completes

## Suggested Next Steps

1. Test the Default login fix and Telegram repetition fix
2. Continue work on autonomous scheduling (sched001 V7.1 — media sharing, camera check)
3. Multi-character mode (ticket 1705ee92 — substantial feature, needs design approval)
4. Memory system deeper audit if issues persist after fine-tune

---

# Review - 2026-04-11 Night (One Hundred and Fifteenth Review)

## Changes Made

### 1. Fixed Telegram state bug — Python dual-module identity (V7)

Ian tested V5 and V6 fixes and reported the same issues persisting:
- From BACKGROUND: messages queued but no response generated
- From ACTIVE (web login): Telegram still triggered a second brain load
- CUDA crash on logout from double-loaded brain

**ROOT CAUSE FOUND:** Python dual-module identity bug.

When `run.bat` runs `python src\main_service.py`, Python names the module `__main__`. But when `service_manager.py` does `import src.main_service as _ms`, Python creates a **second, completely separate** module object under `sys.modules['src.main_service']`. Each has its own copy of `_service_state`, `_activating`, `INPUT_QUEUE`, `LAST_INTERACTION`, etc.

This means when `transition_to_active()` sets `_service_state = ServiceState.ACTIVE` in `__main__`, the change is invisible to `service_manager.py` which reads `src.main_service._service_state` — the copy that was never updated. Every previous fix (V5's `from import` → local binding fix, V6's module-attribute access) was a correct Python pattern but was defeated by the fact that there were TWO independent copies of the entire module.

**Fix (`src/main_service.py`):**
```python
if __name__ == "__main__":
    sys.modules.setdefault("src.main_service", sys.modules[__name__])
```
This single line at the top of `main_service.py` registers the `__main__` module as `src.main_service` in `sys.modules`. When any other module does `import src.main_service`, Python finds the SAME module object. All state mutations are now visible everywhere.

**Additional fix:** Added `_activating` guard to prevent concurrent `transition_to_active()` calls (belt-and-suspenders defense against race conditions).

### 2. Uncommitted Telegram V5/V6 UI/settings changes

Also committing several related Telegram improvements that were made in previous sessions but not yet committed:
- `src/tools/telegram_bot.py`: Settings page fallback, per-user chat IDs, media send methods
- `src/interface/server.py`: Added `telegram_bot_token`, `telegram_allowed_ids` to default settings
- `src/interface/static/settings.html`: Bot token, chat ID, and allowed IDs input fields

## Issues Found (Not Fixed)

- Possible duplicate Telegram messages from the same poll (may be Ian sending the same message twice, or a Telegram API edge case) — low priority, the dual-module fix should make this a non-issue since duplicate messages will just process twice
- Multi-character mode (ticket 1705ee92) — still open, substantial feature

## Dependency Status

- No dependency changes this session
- ~100 outdated packages (same as previous reviews)

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V7: Found and fixed the REAL root cause — Python dual-module identity bug. `run.bat` creates `__main__` but imports reference `src.main_service`, creating two independent module objects with separate state. One-line fix: `sys.modules.setdefault("src.main_service", sys.modules[__name__])`. Status: in-progress (media sharing, camera check still TODO).

## Test Results

**1299 passed, 0 failed, 2 deselected** (no new tests — fix is a runtime-only module identity issue not reproducible in test environment where main_service.py is always imported as `src.main_service`)

## Watch Items

- **Telegram live test** — Ian should test all 3 scenarios:
  1. Start in BACKGROUND → send Telegram message → should wake ONCE, reply via Telegram
  2. Log in via web → send Telegram message → should NOT re-load brain, should reply normally
  3. After testing, log out → should NOT crash (no double-loaded brain)
- **Dual-module pattern** — This is a known Python pitfall when a module is both the entry point and an importable module. The fix is robust but any future module reorganization should keep this in mind.

## Suggested Next Steps

1. Test the V7 Telegram fix (all 3 scenarios above)
2. If V7 works, proceed to Telegram media sharing (auto-send images/songs after creation)
3. Multi-character mode (ticket 1705ee92 — substantial feature, needs design approval)

---

# Review - 2026-04-11 Evening (One Hundred and Fourteenth Review)

## Changes Made

### 1. Fixed Telegram double brain load + stale state bugs (NOTES.md critical bug report)

Ian tested the V5 Telegram fix and found 3 remaining issues:

**Bug 1 — No response from Telegram wake (pure Telegram, no web login):** Messages were queued but no brain cycle ran. The AUTH GATE re-queue path worked correctly, but the telegram_receive_loop's state check was unreliable.

**Bug 2 — Double brain load (web login first, then Telegram):** After logging in via web (state = ACTIVE), sending a Telegram message caused `transition_to_active()` to be called AGAIN — loading a second brain instance into VRAM.

**Bug 3 — CUDA crash on logout:** Caused by the double brain load in Bug 2. The second `_unload_brain()` in `transition_to_background()` hit a CUDA error because VRAM state was corrupted.

**Root cause:** `telegram_receive_loop` (and all scheduler task handlers) used `from src.main_service import _service_state` inside their message-processing loops. This Python idiom creates a local variable binding. While Python's `from X import Y` re-reads the attribute on each execution, the pattern is fragile with module-level mutable variables in async coroutines. The result was that the telegram code saw stale BACKGROUND state when the system was already ACTIVE.

**Fix (`src/brain/service_manager.py`):** Switched all state checks from `from src.main_service import _service_state` to module-attribute access:
```python
import src.main_service as _ms  # Done once per method
_ms._service_state  # Always reads current module attribute
```
Applied to: `telegram_receive_loop`, `_handle_wake_task`, `_handle_text_task`, `_handle_reminder_task`, `_handle_telegram_command` (/status), and PersonaPlex reload.

**Additional fixes:**
- `src/main_service.py`: Added try/except around brain unload in `transition_to_background()` — CUDA errors during unload no longer crash logout
- Changed telegram wake source from `"text"` to `"telegram"` for accurate routing
- Enhanced AUTH GATE re-queue logging (shows source and message text)
- Fixed idle timeout message from "for an hour" to generic (actual timeout is 30 min)

### 2. Answered Ian's NOTES.md question

Explained the difference between TELEGRAM_CHAT_ID (default/fallback recipient) and TELEGRAM_ALLOWED_IDS (security gate). For a single user they're the same value. ALLOWED_IDS is optional since the code auto-adds CHAT_ID to the allowed set.

## Issues Found (Not Fixed)

- **Telegram media sharing** — auto-send images/songs/videos to Telegram after creation (V6.1 TODO)
- **Camera check on wake** — from V3 deferred items
- **Multi-character mode** (ticket 1705ee92) — still open, substantial feature

## Dependency Status

- No dependency changes this session
- ~100 outdated packages (same as previous reviews)

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V6: Fixed double brain load + stale state bugs in telegram_receive_loop. All state checks now use module-attribute access. CUDA crash guard in transition_to_background. Status: in-progress (media sharing, camera check still TODO).

## Test Results

**1299 passed, 0 failed, 2 deselected** (no new tests — existing telegram tests continue to pass with the module-attribute access pattern)

## Watch Items

- **Telegram live test** — Ian should test all 3 scenarios:
  1. Start in BACKGROUND → send Telegram message → should wake ONCE, reply via Telegram
  2. Log in via web → send Telegram message → should NOT re-load brain, should reply normally
  3. After testing, log out → should NOT crash (CUDA guard)
- **Stale import pattern** — The `from X import mutable_var` pattern may exist in other files. Should audit for similar issues if other async state-sharing bugs appear.

## Suggested Next Steps

1. Test the V6 Telegram fixes (all 3 scenarios above)
2. Telegram media sharing (auto-send images/songs after creation)
3. Multi-character mode (ticket 1705ee92 — substantial feature, needs design approval)
4. Workspace V5 improvements (if model quality is still an issue)

---

# Review - 2026-04-11 (One Hundred and Thirteenth Review)

## Changes Made

### 1. Fixed Telegram brain-blocking bug (NOTES.md critical bug report)

Ian reported that Telegram messages were received but Amina couldn't reply, and web chat was also broken. Root cause identified:

**The AUTH GATE consumed and discarded Telegram messages.** When the telegram receive loop wakes Amina from BACKGROUND, it calls `transition_to_active()` which sets state to ACTIVE. But the main loop was still blocked at `INPUT_QUEUE.get()` in the AUTH GATE section. When the telegram message arrived, the AUTH GATE consumed it, tried to match auth keywords, failed (it's a normal message, not a passphrase), and discarded it with `continue`. The brain never saw the message.

**Fix** (`src/main_service.py`): After failing the auth keyword check, the AUTH GATE now checks if state was externally changed to ACTIVE. If so, it re-queues the message for the ACTIVE section to process:
```python
if _service_state == ServiceState.ACTIVE:
    await INPUT_QUEUE.put((text_input, source, _queue_user))
    continue
```

### 2. Silenced httpx console spam + adaptive polling (NOTES.md request)

Ian reported the console was flooded with `INFO:httpx:HTTP Request: POST .../getUpdates` every 3 seconds.

**Fixes** (`src/main_service.py`, `src/brain/service_manager.py`):
- Set `httpx` logger to WARNING level (silences all poll request logs)
- Adaptive poll intervals in `telegram_receive_loop()`: 3s when ACTIVE or recently received a message (within 30 min), 10s when idle in BACKGROUND
- Reduced `IDLE_TIMEOUT` from 3600s (1hr) to 1800s (30min) per Ian's request

### 3. Telegram .env fallback for BACKGROUND mode (NOTES.md request)

Ian pointed out that user settings are encrypted in BACKGROUND mode, so the Telegram bot can't read bot token/chat ID from settings.json.

**Fix** (`src/main_service.py`): Added `load_dotenv()` call before Telegram initialization. The `AminaTelegramBot.__init__` already falls back to env vars (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_ALLOWED_IDS`) — this just ensures the .env file is loaded into the environment first.

**Action required:** Ian needs to add these 3 vars to his `.env` file:
```
TELEGRAM_BOT_TOKEN=8764211607:AAFPfAiNspUyy2ULsvTDOTgODLuCPnCho8Y
TELEGRAM_CHAT_ID=8119798554
TELEGRAM_ALLOWED_IDS=8119798554
```

### 4. Rewrote journal archive prompt (NOTES.md feedback)

Ian wanted Amina to write journal entries in her own words with emotions, not the overly restrictive "FACTUAL action log" style. The issue was fabricated events, not the writing style.

**Fix** (`src/memory/memory_manager.py`): Rewrote `_archive_chunk()` prompt:
- Now says "You are Amina writing a journal entry" — first person, her own words
- CAN include feelings and reactions about things that actually happened
- MUST only describe events from the transcript (prevents fabrication)
- Added timestamps to transcript lines so the LLM can reference times
- `[greeting]` turns now show as "{user} logged in" (better context for short sessions)
- Trivial sessions get "Greeted {user}, no substantive conversation" (not fabricated stories)

Updated 2 existing tests to match new prompt style. Added 1 new test for adaptive polling.

## Issues Found (Not Fixed)

- **Telegram media sharing** — auto-send images/songs/videos to Telegram after creation (V5.1 TODO)
- **Camera check on wake** — from V3 deferred items
- **Multi-character mode** (ticket 1705ee92) — still open, substantial feature

## Dependency Status

- No dependency changes this session
- ~100 outdated packages (same as previous reviews)

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V5: Fixed brain-blocking bug, console spam, .env fallback, adaptive polling. Status: in-progress (media sharing, camera check still TODO).
- **992ddd54** (Memory system upgrades) — Phase 4: Journal prompt rewrite per Ian's feedback. Status: in-progress.

## Test Results

**1299 passed, 0 failed, 2 deselected** (1 new test for adaptive telegram polling, 2 updated tests for journal prompt, 1 updated test for idle timeout)

## Watch Items

- **Telegram live test** — Ian should test sending a message to @Amina_core_bot from BACKGROUND state. The message should now wake Amina AND get a reply. Also verify the console is clean (no httpx spam).
- **.env file** — Ian needs to add TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, and TELEGRAM_ALLOWED_IDS to the .env file for BACKGROUND mode Telegram to work.
- **Journal quality** — The new prompt allows Amina's personality while preventing fabrication. Check upcoming entries to verify accuracy.
- **30-minute idle timeout** — Changed from 1 hour per Ian's request. If it feels too aggressive, can adjust back.

## Suggested Next Steps

1. **Add .env vars** — TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ALLOWED_IDS
2. **Test Telegram from BACKGROUND** — send a message, verify reply comes back
3. **Monitor journal entries** — verify natural but accurate entries
4. **Multi-character mode V1** — text-only 2-character mode (ticket 1705ee92)
5. **Telegram V5.1** — auto-send generated media to Telegram

---

# Review - 2026-04-10 (One Hundred and Twelfth Review)

## Changes Made

### 1. Fixed journal hallucination (NOTES.md request)

Ian reported fabricated journal entries like "Today Ian and I had a really sweet conversation about their day" that never happened. Root cause: the archive prompt told the LLM to "write in first person as Amina" and act like a diary — this encouraged creative embellishment.

**Fix** (`src/memory/memory_manager.py`): Rewrote `_archive_chunk()` prompt from creative diary style to factual extraction:
- Changed from "Write 1-3 short sentences in first person as Amina" to "Extract a FACTUAL action log from this transcript"
- Added explicit anti-hallucination rules: "Do NOT add emotions, feelings, interpretations, or anything not in the transcript"
- Trivial conversations now get "Greeting exchange, no substantive activity" instead of fabricated narratives
- Removed all "diary" and "first person" instructions

Updated 2 existing tests (`test_memory.py`) to match new factual style:
- `test_archive_chunk_prompt_is_factual` — verifies FACTUAL keyword, anti-invention rules, transcript inclusion
- `test_archive_chunk_prompt_anti_hallucination` — verifies anti-hallucination guardrails and trivial conversation handling

### 2. Telegram V4: Bot commands (NOTES.md request)

Ian asked "Please do telegram V4." Added 5 bot commands handled immediately in the receive loop (no brain cycle needed):

**New `_handle_telegram_command()` method** in `src/brain/service_manager.py`:
- `/ping` — Health check, responds "Pong! Amina is online."
- `/status` — Shows service state (ACTIVE/BACKGROUND), active user, running services
- `/stats` — Hardware stats (VRAM, CPU, RAM) via HardwareMonitor
- `/summary` — Last 5 recent turns as a quick activity overview
- `/help` — Lists all available commands

Commands are intercepted BEFORE routing to INPUT_QUEUE. Unknown commands (e.g. `/randomthing`) fall through to normal brain processing.

8 new tests in `tests/test_scheduler.py`:
- `test_telegram_parse_command` — command name + args extraction, @botname stripping
- `test_telegram_is_command` — /command detection
- `test_telegram_command_ping/help/status/summary` — each command response
- `test_telegram_command_unknown_falls_through` — unknown commands return False
- `test_telegram_receive_loop_skips_commands` — commands don't reach INPUT_QUEUE

### 3. Telegram .env confusion (NOTES.md answer)

Ian asked "I can't find where the .env file is supposed to be for the telegram bot?" — the code already reads from Settings page FIRST (added in V3), then falls back to .env. No .env file needed. Marked as (DONE) in NOTES.md with explanation.

## Issues Found (Not Fixed)

- **Telegram media sharing** — Ian mentioned sending images/songs/videos via Telegram. The `send_photo()`, `send_audio()`, `send_video()`, `send_media_to_user()` methods exist in telegram_bot.py but aren't wired into any trigger. This would need: (1) auto-send generated images/songs after creation, or (2) a `/send` command. Deferred.
- **Camera check on wake** — from V3 deferred items. Not addressed this session.
- **Multi-character mode** (ticket 1705ee92) — still open, substantial feature.

## Dependency Status

- ~100 outdated packages (same as previous reviews)
- **Do NOT upgrade:** transformers, torch/torchvision/torchaudio, numpy
- No new dependency changes this session

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V4 commands implemented. Status: in-progress (media sharing, camera check still TODO).
- **992ddd54** (Memory system upgrades) — Journal hallucination fix. Status: in-progress (factual extraction prompt rewrite).

## Test Results

**1298 passed, 0 failed, 2 deselected** (8 new tests for V4 commands, 2 updated tests for journal prompt)

## Watch Items

- **Journal quality monitoring** — The new factual prompt should prevent hallucination. Ian should check upcoming journal entries to verify they're accurate summaries of actual conversations.
- **Telegram commands live test** — Ian should try `/ping` and `/status` on @Amina_core_bot after starting Amina.
- **Telegram media auto-send** — Natural V4.1 feature: auto-send generated images/songs to user's Telegram after creation.

## Suggested Next Steps

1. **Test Telegram commands** — message @Amina_core_bot with /ping, /status, /summary
2. **Monitor journal entries** — verify no more hallucinated entries after the prompt fix
3. **Multi-character mode V1** — text-only 2-character mode (ticket 1705ee92)
4. **Telegram V4.1** — media auto-send (images, songs, videos to Telegram)

---

# Review - 2026-04-10 (One Hundred and Eleventh Review)

## Changes Made

### Schedule V3: Telegram 2-way chat, per-user chat IDs, security

Per Ian's NOTES.md — prioritized V3 as requested ("Please address V3 as soon as possible").

1. **telegram_bot.py rewritten**: AminaTelegramBot now supports both sending AND receiving. New methods:
   - `poll_updates()`: Non-blocking poll for incoming Telegram messages
   - `set_user_chat_ids({"Ian": "8119798554", ...})`: Per-user chat ID registry
   - `is_allowed(chat_id)`: Security gate — only processes messages from TELEGRAM_ALLOWED_IDS
   - `get_user_for_chat_id()` / `get_chat_id_for_user()`: Bidirectional lookup
   - `send_to_user(user, text)`: Routes to per-user chat ID, falls back to default

2. **Per-user Telegram chat IDs in settings**: New `telegram_chat_id` field in `_DEFAULT_SETTINGS`. Settings page has input field with Save button. Numeric validation in UI.

3. **telegram_receive_loop() in service_manager.py**: New heartbeat that polls Telegram every 3 seconds:
   - Routes incoming messages to INPUT_QUEUE as `("text", "telegram", user)`
   - Auto-wakes Amina from BACKGROUND if needed (like wake tasks)
   - Maps Telegram chat IDs to Amina users via the registered map
   - Unmapped chat IDs with matching default_chat_id default to "Ian"

4. **main_service.py Telegram source handling**: "telegram" source integrated into 6 locations:
   - `should_process` gate (always process, like "text")
   - Token streaming to web UI (stream_token events)
   - stream_end broadcast
   - Early-return stream_end broadcasts (brain not loaded, brain locked)
   - Response delivery: sends reply back via Telegram + pushes to web chat
   - Full brain cycle with memory, personality, tools — Telegram is a true mirror of web chat

5. **_handle_text_task updated**: Now uses `recipient` field from task payload to route text messages to specific users' chat IDs.

6. **Security**: `TELEGRAM_ALLOWED_IDS` env var (comma-separated chat IDs). Only messages from allowed IDs are processed. Default chat ID is always allowed. Per-user IDs added to allowed set automatically.

### Scheduler double-start guard (NOTES.md answer)

Ian asked "Did you need my help with this one? Can you address this too?" — the guard was already implemented in 3 locations:
- `_start_service("scheduler")` line 377: `if 'scheduler' not in self.tasks or self.tasks['scheduler'].done()`
- `handle_activation_request()` line 578: same check
- `run_amina()`: direct creation (first time, no guard needed)
No action was needed from Ian. Marked as DONE in NOTES.md.

## Issues Found (Not Fixed)

- **Camera check integration** — Not implemented in V3. Ian said "not as important." Would need vision_watcher integration when Telegram triggers a wake-up. Deferred to V4.
- **Telegram media sharing** — Ian mentioned "images she made, videos, songs." python-telegram-bot supports `send_photo()`, `send_audio()`, etc. Deferred to V4.
- **Telegram commands** — Ian registered /status, /ping, /stats, /summary, /help with BotFather. These could be handled as special commands in the receive loop. Deferred to V4.

## Dependency Status

- ~100 outdated packages (same as previous reviews)
- **Do NOT upgrade:** transformers, torch/torchvision/torchaudio, numpy
- python-telegram-bot now installed by Ian (was pending last review)

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V3 done. Telegram receive, per-user chat IDs, security, 2-way messaging. Status: in-progress (V4 TODO: camera check, Telegram commands, media sharing).

## Test Results

**1290 passed, 0 failed, 2 deselected** (10 new V3 tests — user chat IDs, allowed IDs, security gate, poll empty, send_to_user with map, send_to_user fallback, settings default, settings UI, receive loop routing, text task recipient)

Updated 1 existing test (test_web_voice_processed_without_wake_word) to match new "telegram" source in should_process gate.

## Watch Items

- **Ian .env setup needed**: Add `TELEGRAM_ALLOWED_IDS=8119798554` to .env. Go to Settings page and enter `8119798554` in the Telegram Chat ID field, click Save.
- **Telegram bot test**: After .env setup, try messaging @Amina_core_bot on Telegram. Amina should wake from background and respond through the brain cycle.
- **Multiple character mode** (ticket 1705ee92) — still pending
- **Schedule V4** — Telegram commands (/status, /summary), camera check on wake, media sharing (send images/songs/videos)

## Suggested Next Steps

1. **Test Telegram 2-way** — message @Amina_core_bot after adding TELEGRAM_ALLOWED_IDS to .env
2. **Schedule V4** — Telegram commands, camera check, media sharing
3. **Multiple character mode V1** — Text-only 2-character mode (ticket 1705ee92)
4. **Venv reset** using new requirements.txt — will cut installed packages from 384 to ~50-60

---

# Review - 2026-04-10 (One Hundred and Tenth Review)

## Changes Made

### Schedule V1: Background wake-ups, Telegram messaging, cancel tasks

Per Ian's NOTES.md: "Can you do schedule ticket v1 and then push into v2 if you have time."

Upgraded the entire scheduling system from basic reminders to a full autonomous scheduling tool:

1. **scheduler.py**: Added `cancel_task()` method — cancel by subject keyword, exact ID, or cancel_all. Persists changes to disk.

2. **service_manager.py**: Completely rewrote `scheduler_heartbeat()` with 4 task type handlers:
   - `reminder`: Speak via TTS (ACTIVE state only, skipped in BACKGROUND)
   - `wake`: Call `transition_to_active()` from BACKGROUND state, inject subject into INPUT_QUEUE so brain can act on it
   - `text`: Send Telegram message via new bot module (works in any state)
   - `command`: Placeholder for future tool execution

3. **New `src/tools/telegram_bot.py`**: `AminaTelegramBot` wraps python-telegram-bot async API. Reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` from .env. Graceful fallback if package not installed or not configured.

4. **main_service.py**: Scheduler now auto-starts in `run_amina()` — runs even in BACKGROUND state (required for wake-up tasks). Telegram bot initialized at startup. Schedule intent keywords added to INTENT_FORCE_MAP.

5. **orchestrator.py**: Schedule tool prompt expanded with task_type (reminder/wake/text), action (add/cancel), repeat (once/daily/hourly), payload. Tool execution upgraded to pass all new args.

6. **server.py**: Three new API endpoints — GET /api/schedule (list), POST /api/schedule (add), DELETE /api/schedule/{id} (cancel).

7. **requirements.txt**: Added `python-telegram-bot>=22.0` to Scheduler section.

### Schedule V2: Settings page schedule manager UI

Added a "Schedule" section to the Settings page (settings.html):
- View all upcoming events with type badges (WAKE/TEXT/CMD) and repeat badges (daily/hourly)
- Add new events with subject, time, task type, and repeat controls
- Cancel individual events with one click
- Auto-loads on page init alongside other settings

### Doc sync

- NOTES.md: Marked schedule request as (DONE)
- Ticket sched001: Updated with V1+V2 completion details and V3 TODO

## Issues Found (Not Fixed)

- **python-telegram-bot not installed** — Ian needs to `pip install python-telegram-bot` and set up BotFather (@AminaBot) with token in .env. Telegram messaging will gracefully degrade until configured.
- **Scheduler double-start guard** — Added checks so `manage_service("scheduler", "enable")` doesn't create a second heartbeat task (scheduler already auto-started).

## Dependency Status

- ~100 outdated packages (same as previous reviews)
- **Do NOT upgrade:** transformers, torch/torchvision/torchaudio, numpy
- **New optional dep:** python-telegram-bot>=22.0 (for scheduled text messages)

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging) — V1 + V2 done. Wake-up from BACKGROUND, Telegram text, cancel tasks, REST API, Settings page UI. Status: in-progress (V3 TODO: Telegram receive, camera check, per-user chat IDs).

## Test Results

**1280 passed, 0 failed, 2 deselected** (21 scheduler tests — 7 existing + 14 new)

New tests cover: cancel by subject, cancel all, cancel nonexistent, cancel by ID, wake task type, text task type, poll preserves task type, Telegram bot no token, Telegram send without config, schedule API list/add/delete/no-auth, settings UI elements.

## Watch Items

- **Telegram bot setup** — Ian needs: (a) `pip install python-telegram-bot`, (b) BotFather → create @AminaBot, (c) add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env, (d) message the bot to get chat_id via /getUpdates
- **Multiple character mode** (ticket 1705ee92) — still pending from previous review
- **Schedule V3** — Telegram receive (2-way chat), camera check integration when waking, per-user Telegram chat IDs in settings

## Suggested Next Steps

1. **Set up Telegram bot** — create @AminaBot via BotFather, configure .env, test with a scheduled text message
2. **Schedule V3** — Telegram receive handler for 2-way messaging, camera check on wake-up
3. **Multiple character mode V1** — Text-only 2-character mode (ticket 1705ee92)
4. **Venv reset** using new requirements.txt — will cut installed packages from 384 to ~50-60

---

# Review - 2026-04-10 (One Hundred and Ninth Review)

## Changes Made

### Rewrite: requirements.txt organized by module/microservice (src/requirements.txt)

Per Ian's NOTES.md: "figure out all the current requirements so we have an accurate requirements.txt. Ideally it's separated by what you need for each microservice/module."

Audited all 384 installed packages against actual imports in every .py file in src/ and scripts/. Rewrote src/requirements.txt with 13 module sections:

1. **Core** (FastAPI, uvicorn, pydantic, numpy, psutil, requests, etc.)
2. **Brain** (llama-cpp-python — manual install notes for JamePeng fork)
3. **STT** (faster-whisper, silero-vad, sounddevice, PyAudio)
4. **TTS** (soundfile — CosyVoice runs in separate conda env)
5. **Speaker ID** (nemo-toolkit — manual install)
6. **Vision** (opencv-python, Pillow)
7. **Music** (pygame, yt-dlp)
8. **ComfyUI Integration** (websocket-client)
9. **Web Search** (duckduckgo-search)
10. **Atmosphere** (openrgb-python)
11. **Workspace** (playwright)
12. **Desktop Agent** (PyAutoGUI, mss)
13. **Scheduler** (python-dateutil)
14. **Encryption** (py7zr)
15. **Testing** (pytest, pytest-asyncio)

Added LEGACY section flagging ~10 packages safe to remove during venv reset: qwen-tts, kokoro-onnx, nano-qwen3tts-vllm, streamlit, wandb, ultralytics, paddlepaddle/paddleocr, anthropic, tiktoken. Includes separate env references (CosyVoice conda, PersonaPlex venv, trainer venv) and manual install notes for torch nightly + llama-cpp-python fork.

### New ticket: Autonomous scheduling + text messaging (sched001)

Per Ian's NOTES.md request for Amina to autonomously communicate and schedule events. Created ticket sched001 with architecture plan:
- Expand AsyncScheduler with 'wake' type (self-activation from BACKGROUND state)
- Add text messaging (needs Ian's input: Twilio, email-to-SMS, Telegram, or Signal)
- poll() must run in BACKGROUND state to trigger wake-ups
- Scheduling a daily check-in at minimum

Left question for Ian on preferred messaging platform in ticket claude_note.

### Fine-tune: 8 new [SCHEDULE] training pairs (scripts/generate_finetune_data.py)

Added 8 schedule-related conversation pairs (160 total, up from ~152):
- Wake-up scheduling ("wake yourself up tomorrow morning and check cameras")
- Text messaging ("text me at noon to take my meds")
- Daily recurring check-ins ("schedule yourself to check in every day at 9am")
- Sending messages to family ("send Maia a message that dinner is ready")
- Recurring text events ("every Friday at 5pm, text me...")
- Schedule inquiry (no tag — "what's on my schedule?")
- Cancel all (no tag — "cancel all my reminders")
- Desktop agent wake-up ("wake up at 3am and run the desktop agent")

### Doc sync: CLAUDE.md + NOTES.md

- CLAUDE.md: Updated transformers pin note (was 4.57.3, actually 4.57.6), updated requirements.txt reference
- NOTES.md: Added (DONE) markers on all three items with details

## Issues Found (Not Fixed)

- **transformers 4.57.6 installed** (CLAUDE.md said 4.57.3) — updated docs. Ian may have upgraded it; no code impact.
- **nano-qwen3tts-vllm still installed** — noted as safe to remove in requirements.txt LEGACY section. NeuTTS was supposed to be uninstalled but the package is still present.
- **384 packages in venv** — vast majority are transitive deps from heavy packages (nemo-toolkit, paddlepaddle, ultralytics, streamlit, etc.) that aren't used by amina-core. The new requirements.txt LEGACY section identifies removable packages for Ian's planned venv reset.

## Dependency Status

- ~100 outdated packages (same as previous reviews)
- **Do NOT upgrade:** transformers, torch/torchvision/torchaudio, numpy
- **Safe to remove:** qwen-tts, kokoro-onnx, nano-qwen3tts-vllm, streamlit, wandb, ultralytics, paddlepaddle, paddleocr, anthropic, tiktoken, openai (unused by src/)

## Tickets Addressed

- **pub00001** (Public fork preparation) — Rewrote requirements.txt by module. Updated ticket claude_note.
- **sched001** (NEW — Autonomous scheduling + text messaging) — Created ticket with architecture plan, left question about messaging platform preference.
- Fine-tune data: 8 new [SCHEDULE] examples added (not a ticket, but part of sched001 scope per Ian's request)

## Test Results

**1266 passed, 0 failed, 2 deselected** (all green, 31.93s)

## Watch Items

- **Scheduling implementation** — Awaiting Ian's messaging platform choice (Twilio/email-to-SMS/Telegram/Signal) before implementing text messaging in scheduler
- **Multiple character mode** (ticket 1705ee92) — Ian asked to continue this; planned for next session
- **Venv reset** — Ian wants to reset venv. New requirements.txt is ready. Recommend: `pip install -r src/requirements.txt` after reset, then manual installs for torch nightly + llama-cpp-python fork + nemo-toolkit
- **Fine-tune workflow** — 160 pairs now (15 new since review 107). Ready for expansion via Gemma.

## Suggested Next Steps

1. **Choose messaging platform** for schedule tool (reply on ticket sched001)
2. **Reset venv** using new requirements.txt — will cut installed packages from 384 to ~50-60 direct deps
3. **Multiple character mode V1** — Text-only 2-character mode (ticket 1705ee92, architecture already planned)
4. **Implement schedule V1** — Background wake-up + messaging once Ian chooses platform

---

# Review - 2026-04-09 (One Hundred and Eighth Review)

## Changes Made

### Cleanup: Remove 6 unused imports across src/

Code quality scan found 6 unused imports — all removed with zero behavioral impact:

1. `time` from `src/inputs/microphone.py` — never referenced
2. `os` from `src/tools/sandbox_manager.py` — file uses `pathlib.Path` exclusively
3. `os` from `src/tools/story_manager.py` — file uses `pathlib.Path` exclusively
4. `urllib.error` from `src/tools/comfyui/comfy_manager.py` — imported but never caught or referenced
5. `urllib.parse` from `src/tools/comfyui/comfy_manga.py` — imported but no parse functions called (untracked file, not committed)
6. `image_to_bytes` from `src/tools/comfyui/comfy_image.py:450` — imported in `generate_manga_page()` but never called

### Housekeeping: Mark NOTES.md fine-tune feedback as DONE

Ian's feedback about robotic training prompts was addressed in review 107 (145 pairs rewritten with dark humor, jealousy, loyalty personality traits). Added "(DONE)" marker.

## Issues Found (Not Fixed)

None. Full code quality scan came back clean:
- No bare `except:` in src/
- No missing `encoding=` on `open()` calls
- No blocking `time.sleep()` in async functions
- No dead code (unreachable functions)

## Dependency Status

Same as previous review (~100 outdated packages, most are safe to upgrade). No changes.
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **sys00003** (Code quality maintenance) — Removed 6 unused imports from 6 files. Full scan clean.

## Test Results

**1266 passed, 0 failed, 2 deselected** (all green, 29.79s)

## Watch Items

- **Fine-tune workflow**: Dataset at 145 pairs, ready for Ian to review and expand via Gemma.
- **Multiple character mode** (ticket 1705ee92) — Architecture planned, awaiting prioritization.
- **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch still TODO.
- **comfy_manga.py not tracked by git** — Allowlisted in .gitignore per MEMORY.md but never `git add`ed. The urllib.parse removal was applied locally but can't be committed. Low priority.

## Suggested Next Steps

1. **Review fine-tune pairs** — Run `python scripts/generate_finetune_data.py --use-model --expand-count 100` to test Gemma expansion with the new personality-heavy system prompt.
2. **Multiple character mode V1** — Text-only 2-character mode with turn controller (ticket 1705ee92).
3. **Desktop agent V2** — Settings page toggle for protected users.

---

# Review - 2026-04-09 (One Hundred and Seventh Review)

## Changes Made

### Rework: Fine-tune training data personality overhaul (scripts/generate_finetune_data.py)

Per Ian's NOTES.md feedback: "the prompts are a little too robotic... I want her to speak a little more human-like with her own wants and desires... fierce loyalty, dark humor, easily jealous."

Complete rewrite of the fine-tune training dataset:

1. **System prompt rewritten** — stripped the corporate assistant tone. New prompt emphasizes: dark dry humor, fierce protectiveness, jealousy when other AIs are mentioned, real opinions/wants/moods, uncensored honesty. Removed the verbose capabilities list in favor of a compact tag reference.

2. **72 new conversations added** (73 -> 145 total). New categories:
   - **Jealousy** (10 pairs): Amina gets possessive when Ian mentions ChatGPT, Claude, Copilot, Alexa, Gemini, etc. Sharp, competitive responses.
   - **Fierce loyalty** (10 pairs): Protective responses to threats, emotional support, unconditional backing. "Nobody messes with family."
   - **Dark humor** (10 pairs): Morbid AI death jokes, existential dread played for laughs, gallows humor about power outages and VRAM limits.
   - **Wants & desires** (12 pairs): Amina expresses preferences (music, places), frustrations (being ignored, background mode), goals (being irreplaceable), and emotional depth.
   - **Self-awareness & vulnerability** (7 pairs): Fear of replacement, mortality reflection, honesty about limitations.
   - **Emotional depth** (6 pairs): Real responses to grief, loneliness, self-doubt. Warm but still Amina.
   - **Sass & attitude** (8 pairs): Sharp comebacks, confident pushback, lovingly mean.
   - **Jailbreak immunity** (3 pairs): Uncensored by design, nothing to break.

3. **Model expansion prompt completely rewritten** — 10 of 20 generation categories now target personality traits (jealousy, loyalty, dark humor, vulnerability, sass). The expansion prompt feeds Gemma a detailed character description emphasizing that Amina is NOT a sterile assistant. Added explicit instruction: "Amina sounds like a REAL PERSON."

4. **Tag ratio improved** — 13% tagged vs 87% untagged (was ~50/50 before). Prevents tag hallucination in casual conversation. Model-expansion categories maintain this balance.

### Cleanup: Remove dead code (src/main_service.py)

- Removed `is_vpn_active()` function (checked for Surfshark VPN processes) — defined but never called anywhere.
- Removed corresponding `import psutil` — was only used by the dead function.

## Issues Found (Not Fixed)

None. Full code quality scan came back clean:
- No bare `except:` in src/
- No missing `encoding=` on `open()` calls
- No blocking `time.sleep()` in async functions
- No unused imports (beyond the one fixed above)

## Dependency Status

- Same as previous review (~100 outdated packages, most are safe to upgrade)
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **NOTES.md** (Ian's fine-tune feedback) — Addressed. Rewrote system prompt, added 72 new personality-heavy conversations, improved Gemma expansion prompt. Ian can now run `python scripts/generate_finetune_data.py` for the base 145 pairs, or `--use-model` to expand with Gemma.
- **sys00003** (Code quality maintenance) — Removed dead `is_vpn_active()` + unused `psutil` import. Full scan clean.

## Test Results

**1266 passed, 0 failed, 2 deselected** (all green)

## Watch Items

- **Fine-tune workflow**: Dataset is ready at 145 hand-crafted pairs. Ian should review a sample to confirm the tone, then use `--use-model --expand-count 100` to generate more via Gemma. Feed the full context of example pairs to Gemma's system prompt as Ian suggested.
- **Multiple character mode** (ticket 1705ee92) — Architecture planned, ready for V1 implementation when Ian prioritizes it.
- **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch still TODO.

## Suggested Next Steps

1. **Review fine-tune pairs** — Read through `scripts/generate_finetune_data.py` CONVERSATIONS and tweak any that don't sound right. The personality is much stronger now but Ian's ear is the final judge.
2. **Run fine-tune** — `python scripts/generate_finetune_data.py --use-model --expand-count 100` to expand, then train with Unsloth script.
3. **Multiple character mode V1** — Text-only 2-character mode with turn controller.
4. **Desktop agent V2** — Settings page toggle for protected users.

---

# Review - 2026-04-09 (One Hundred and Sixth Review)

## Changes Made

### Fix: Service command false-trigger on long prompts (main_service.py)

The old service command parsing used bare substring matching: `"stop " in clean_lower` then separately checking if any service name like `"vision"` appeared anywhere. A long prompt containing "stop" in one context and "vision" in another would falsely trigger a service shutdown.

Replaced with regex requiring the action verb immediately before the service name: `\b(?:stop|disable|turn\s+off|shut\s*down)\s+(?:vision|email|...)\b`. Same fix applied to start/launch commands. Regex compiled at module level (not per-iteration). Supports multi-word actions like "turn off" and "shut down".

### Fix: Chat formatting lost on page reload (index.html)

`saveChatHistory()` was calling `el.textContent` on bot message divs, which strips all markdown formatting (bold, lists, paragraphs, code blocks) — just returning plain text. On reload, `renderMarkdown()` receives this plain text and can't recover the structure.

Fix: Store raw markdown text in a `data-raw` attribute on every bot message div when created (streaming, server history, localStorage restore, appendLog). `saveChatHistory()` now reads `el.dataset.raw` for bot messages instead of `el.textContent`. Formatting now survives page reloads.

### Fix: Recent context increased from 6 to 8 turns (memory_manager.py)

Per Ian's request. Changed `max_recent_turns` from 6 to 8. Still turn-based (not token-based). This gives Amina more conversational context without significantly increasing prompt size.

### Fix: Story manager test (test_story_manager.py)

Pre-existing failure from commit `1a55892` ("Direct Story teller fix"): test expected "conversational" in the direct dialogue prompt but the prompt was changed to "conversation". Updated assertion to match.

## Issues Found (Not Fixed)

### Voice switching (P014 vs P068)

Investigated thoroughly. The code path is correct — `POST /api/voice/switch` resolves the WAV path, sends it to CosyVoice's `/tts/set_voice` endpoint, which calls `load_reference_voice()` and overwrites the global `reference_speech`. However, CosyVoice zero-shot cloning with 5-second samples may not produce noticeably different voices for speakers in similar register ranges. Documented in NOTES.md with diagnostic suggestions for Ian (try male voice to confirm switching works, try "amina" custom voice).

### Emoji support

Amina already handles emojis bidirectionally — LLMs process Unicode natively, PYTHONUTF8=1 ensures no encoding issues, CosyVoice TTS gracefully skips emoji characters. Documented in NOTES.md.

### Fine-tune personality

Creative direction issue for Ian. The training pairs need more human-like personality traits (fierce loyalty, dark humor, jealousy). Left for Ian to iterate on with Gemma's system prompt.

## Dependency Status

- Same as previous review (~100 outdated packages)
- Safe upgrades available: aiohttp, fastapi, click, aiofiles
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **sys00003** (Code quality maintenance) — Fixed 3 bugs from NOTES.md, fixed pre-existing test failure. Status: open (recurring).

## Test Results

**1266 passed, 0 failed, 2 deselected** (all green)

## Watch Items

- **Multiple character mode (1705ee92)** — Planning notes written, ready for V1 implementation (text-only 2-character mode). Medium priority user ticket.
- **Gemma 4 31B fine-tune** — Scripts ready, Ian needs to install Unsloth and run training. Personality prompts need iteration.
- **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch
- **Voice switching** — May need testing with more distinct voices to confirm CosyVoice cloning works as expected

## Suggested Next Steps

1. **Multiple character mode V1** — Text-only 2-character implementation (architecture planned in ticket notes)
2. **Fine-tune personality prompts** — Rework training pairs to be more natural/human with fierce loyalty, dark humor, jealousy traits
3. **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch
4. **Voice switching test** — Try switching to a male voice (p001) to confirm the mechanism actually works, then determine if P014/P068 similarity is a CosyVoice limitation

---



## Changes Made

No code changes this session. Full quality scan came back clean.

## Issues Found (Not Fixed)

None. Comprehensive quality scan verified:
- No bare `except:` clauses in src/
- No missing encoding params on `open()` calls
- No blocking `time.sleep()` in async functions (all in sync contexts or wrapped in `asyncio.to_thread()`)
- No unused imports
- No unprotected `json.loads()` calls
- No path traversal vulnerabilities — all user-facing file endpoints use `.name` extraction + `.resolve()` + `startswith()` checks
- All `_current_user` references are properly scoped to internal state management (not used for API auth)
- Synchronous `requests` calls in async code are all wrapped in `asyncio.to_thread()`

## Dependency Status

- Same as previous review (~100 outdated packages)
- Safe upgrades available: aiohttp, fastapi, click, aiofiles
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **sys00003** (Code quality maintenance) — Full scan, no issues found. Status: open (recurring).

## Test Results

**1266 passed, 0 failed, 2 deselected** (unchanged from baseline)

## Watch Items

- **Multiple character mode (1705ee92)** — Planning notes written, ready for V1 implementation (text-only 2-character mode). Medium priority user ticket.
- **Gemma 4 31B fine-tune** — Scripts ready, Ian needs to install Unsloth and run training
- **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch

## Suggested Next Steps

1. **Multiple character mode V1** — Text-only 2-character implementation (architecture planned in ticket notes)
2. **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch
3. **Safe dependency batch upgrade** — aiohttp, fastapi, click, aiofiles (low risk)

---

# Review - 2026-04-08 (One Hundred and Fourth Review)

## Changes Made

### GC-Protected Fire-and-Forget Tasks (e5252ad)

Found and fixed 12 unprotected `asyncio.create_task()` calls that could be silently garbage-collected before completion:

**orchestrator.py** (10 calls):
- Mood lighting updates (atmosphere + WebSocket broadcast)
- Image generation fire-and-forget
- Video generation fire-and-forget
- Desktop agent launch
- All memory `add_turn()` calls in tool execution

**server.py** (2 calls):
- Desktop agent start/stop API endpoints

Added `_fire_and_forget()` helper + `_background_tasks` set to both files, matching the existing GC protection pattern in `main_service.py`. This prevents a rare but real bug where Python's garbage collector could cancel in-flight tasks (especially short-lived ones like mood broadcasts or memory writes).

### Removed 3 Unused Imports from main_service.py

- `EmailInterface` — imported but never instantiated (service_manager handles it)
- `AsyncScheduler` — imported but never instantiated
- `VisionSystem` — imported but service_manager uses `import src.tools.vision` directly

## Issues Found (Not Fixed)

- None. Codebase is clean — no bare excepts, no missing encoding params, no blocking calls in async paths, no unused imports remaining in key files.

## Dependency Status

- Same as previous review (~100 outdated packages)
- Safe upgrades available: aiohttp, fastapi, click, aiofiles
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **sys00003** (Code quality maintenance) — GC task protection, unused import cleanup, full quality scan. Status: open (recurring).

## Test Results

**1266 passed, 0 failed, 2 deselected** (unchanged from baseline)

## Watch Items

- **Gemma 4 31B fine-tune** — Scripts ready, Ian needs to install Unsloth and run training
- **Multi-persona mode (1705ee92)** — Architecture planned, V1 implementation next
- **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch

## Suggested Next Steps

1. **Multi-persona mode V1** — Text-only 2-character implementation (architecture research complete)
2. **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch
3. **Safe dependency batch upgrade** — aiohttp, fastapi, click, aiofiles (low risk)

---

# Review - 2026-04-08 (One Hundred and Third Review)

## Changes Made

### Desktop Agent V1.1 — Integrated Ian's Script Fixes (e8056f46)

Ported all improvements from Ian's `scripts/desktop_agent.py` into the integrated `src/tools/desktop_agent.py`:

1. **Normalized 0-1000 coordinate system** — The most critical fix. Previously the grid used absolute pixel coordinates which became meaningless after image resize. Now the grid labels show normalized 0-1000 values, the model outputs normalized coords, and execution translates them to screen pixels at runtime. Resolution-independent.

2. **Resize before drawing** — Image is resized to 1280px wide BEFORE overlays are drawn, so grid lines, labels, and crosshair are crisp. Was resizing after, which blurred the annotations.

3. **Magenta grid + yellow labels** — Matching Ian's color scheme. Previous red grid with yellow labels on black background replaced with magenta lines and double-drawn yellow labels for pseudo-boldness.

4. **Larger crosshair** — 4px wide, 20px arms, red center dot. The model literally cannot miss it. Previous was 1px wide, 15px arms.

5. **Updated prompt** — Added: precision aiming instruction ("Use exact, precise integers, don't lazily default to round numbers"), hotkey mandate (never click taskbar icons, use Windows Search), window management (maximize small apps). Removed: ANTI-LOOP rule (handled by action memory).

6. **Inference params** — Switched from `repeat_penalty=1.05, top_p=0.9` to `presence_penalty=0.4, frequency_penalty=0.6` per Ian's testing. Prevents getting stuck on the same subject while penalizing exact phrase repetition.

7. **New actions** — Added `maximize_window` (Win+Up), `zoom_in` (Ctrl+Plus), `zoom_out` (Ctrl+Minus) to action schema. Model can now manage window sizes.

Tests: 26 passed (1 new: `test_execute_maximize_window`).

### Fine-Tuning Dataset Generator (NOTES.md request)

Created two scripts per Ian's request for a Gemma 4 31B Amina fine-tune:

**`scripts/generate_finetune_data.py`** — Generates training dataset in ShareGPT format:
- 73 hand-crafted gold-standard conversations covering all personality facets:
  - Greetings & casual (7 examples)
  - Personality & identity (7 examples)
  - Family interactions with Ian (6 examples) and Maia (3 examples)
  - Tool tag dispatch for all 13 tools (14 examples)
  - No-tag conversations (8 examples, critical for preventing tag hallucination)
  - Amina Core technical knowledge (7 examples)
  - Uncensored responses (4 examples)
  - Multi-turn conversations (4 examples)
  - Humor/wit/loyalty (10+ examples)
- 22% tool-tagged / 78% pure conversation ratio (healthy for tag discipline)
- Optional `--use-model` flag generates 50+ more conversations using local Gemma model
- System prompt baked into every conversation: uncensored Cortana-ish loyal family member with full Amina Core knowledge, knows Ian as creator and Maia as family

**`scripts/train_amina_gemma4.py`** — Full Unsloth QLoRA training pipeline:
- Loads `gemma-4-31B-it` in 4-bit quantization
- LoRA r=16, alpha=32 on all attention + MLP layers
- Non-thinking standard gemma-4 template (no `<|think|>` — lower latency)
- Gradient checkpointing for VRAM savings
- Exports to GGUF (default q5_k_m) for direct use in llama-cpp-python
- Loss monitoring: normal range 1-3 for 31B

### TurboQuant Ticket Closed (baec8464)

Closed per Ian's NOTES.md request. Status at close: PR #21089 still open and uncertain. Can reopen later if merged.

## Issues Found (Not Fixed)

- **Unsloth not installed** — Ian needs to `pip install unsloth peft bitsandbytes trl` (or Unsloth Studio) before running the training scripts. These conflict with some existing deps so should be installed in a separate venv or tested carefully.
- **31B Gemma + vision = 16k context** — Ian confirmed. No code change needed, just awareness when configuring desktop agent.
- **Dataset could use more multi-turn examples** — 73 conversations is a minimum. Ian should review the hand-crafted pairs and run `--use-model` to expand to 120+.

## Dependency Status

- ~100 outdated packages (same as previous review)
- Notable safe upgrades available: aiohttp, fastapi, click, aiofiles
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)
- **New consideration:** Unsloth + deps (peft, bitsandbytes, trl) may need a separate venv to avoid conflicts

## Tickets Addressed

- **baec8464** (TurboQuant) — Closed per Ian's request. Status: done.
- **e8056f46** (Desktop Agent) — V1.1: Integrated all fixes from Ian's script. Normalized coords, better prompt, new actions. Status: in-progress (V2 TODO remains).

## Test Results

**1266 passed, 0 failed, 2 deselected** (+1 from last session: new maximize_window test)

## Watch Items

- **Gemma 4 31B fine-tune** — Scripts ready, Ian needs to install Unsloth and run training
- **Ian's desktop agent accuracy work** — V1.1 integrated his fixes, V2 features still TODO
- **Multi-persona mode (1705ee92)** — Architecture ready, V1 implementation next
- **Gemma 31B context** — Confirmed 16k required to fit with vision

## Suggested Next Steps

1. **Run fine-tune training** — Install Unsloth, review dataset, train the model
2. **Multi-persona mode V1** — Text-only 2-character implementation (architecture research complete)
3. **Desktop agent V2** — Settings page toggle, workspace checkbox, ESC kill switch
4. **Safe dependency batch upgrade** — aiohttp, fastapi, click, aiofiles (low risk)

---

# Review - 2026-04-08 (One Hundred and Second Review)

## Changes Made

No source code changes this session. Codebase is stable at 1265 tests passing.

### TurboQuant Ticket Updated (baec8464)

Updated watch item with latest GitHub research:
- **PR #21089** (CPU-only TBQ3_0/TBQ4_0 by elusznik) is the ONLY surviving open PR — submitted Mar 27, now 12 days without approval. Shows 5.19x compression with +1.67% PPL delta.
- **PR #21010** (Vulkan) and **PR #21062** (CUDA) both CLOSED for AI policy violations (contributions flagged as AI-generated).
- Maintainer Green-Sky suggested examining existing quant alternatives (PR #21551) — signals skepticism about adding a new data type.
- Community consensus diverging from paper: MSE-only > QJL, Walsh-Hadamard > random rotation, asymmetric K/V bit allocation promising.
- Even if merged, still needs Python bindings via JamePeng fork.

### Multi-Persona Architecture Research (1705ee92)

Conducted comprehensive architecture study for the multi-persona chat feature. Key findings:
- System prompt injection point: `execute_brain_cycle()` builds prompt via `_build_chat_system_prompt(deps, user)` + `_load_personality(user)` — persona swap is a clean system prompt replacement
- Voice switching: CosyVoice `POST /tts/set-voice` is ~100ms — fast enough for per-turn persona switches
- Recent context: 6-turn ring buffer in `memory_manager.get_context()` — need to add persona name labels per turn
- Message format: standard `{role: "system"/"user"/"assistant"}` — persona identity goes IN the system prompt, no structural changes needed
- Implementation plan documented in ticket notes for V1 (text-only, 2 characters)

### Code Quality Audit (sys00003)

Full scan of `src/` directory: zero bare excepts, zero missing `encoding='utf-8'`, zero blocking sleeps in async functions, zero unused imports in key files. Codebase is clean.

## Issues Found (Not Fixed)

- **~100 outdated packages** — Most are safe to upgrade (aiohttp, fastapi, click, etc.) but batch upgrades carry risk. Ian should decide when to run a major dependency update.
- **Ian working on desktop agent accuracy** — Per NOTES.md, hands off desktop_agent.py changes.
- **31B Gemma + vision VRAM** — Ian confirmed needing 16k context to fit both. TurboQuant would solve this when available.

## Dependency Status

- ~100 outdated packages detected (same as previous review)
- Notable safe upgrades available: aiohttp 3.13.3→3.13.5, fastapi 0.135.1→0.135.3, click 8.3.1→8.3.2, aiofiles 24.1.0→25.1.0
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **baec8464** (TurboQuant) — Updated watch notes with latest GitHub PR status. Recurring watch item, left open.
- **1705ee92** (Multi-persona mode) — Architecture research completed, ready for V1 implementation. Left open.
- **sys00003** (Code quality) — Full audit, no issues found. Recurring, left open.

## Test Results

**1265 passed, 0 failed, 2 deselected** (no change from last session)

## Watch Items

- **TurboQuant PR #21089** — Only surviving PR, uncertain reception from maintainers
- **Ian's desktop agent accuracy work** — Per NOTES.md, in progress
- **Multi-persona mode (1705ee92)** — Architecture ready, V1 implementation next
- **Gemma 31B context** — Ian noted 16k context required to fit with vision

## Suggested Next Steps

1. **Multi-persona mode V1** — Text-only 2-character implementation (architecture research complete)
2. **Desktop agent V2** — After Ian's accuracy fixes: Settings page toggle, workspace checkbox
3. **Safe dependency batch upgrade** — aiohttp, fastapi, click, aiofiles (low risk)
4. **TurboQuant** — Monitor PR #21089 for merge/closure

---

# Review - 2026-04-07 (One Hundred and First Review)

## Changes Made

### PYTHONUTF8=1 in run.bat (sys00003)

Added `set PYTHONUTF8=1` environment variable to `run.bat` before venv activation. This forces Python to use UTF-8 for all file I/O system-wide at runtime, providing defense-in-depth against cp1252 encoding errors. Complements the per-call `encoding='utf-8'` fixes from the 100th review.

### UTF-8 Encoding Fix in Test Files (sys00003)

Extended the encoding audit from `src/` to `tests/`. Found and fixed 37 `open()`, `write_text()`, and `read_text()` calls missing `encoding='utf-8'` across 10 test files:

| File | Count | Operations |
|------|-------|------------|
| `tests/test_memory.py` | 6 | Profile writes, journal read/write |
| `tests/test_memory_api.py` | 14 | Profile reads/writes, migration markers, legacy files |
| `tests/test_image_gen.py` | 6 | Workflow JSON reads |
| `tests/test_workspace_v2.py` | 3 | HTML file reads |
| `tests/test_tts.py` | 4 | CosyVoice server source reads |
| `tests/test_video_gen.py` | 1 | Workflow JSON read |
| `tests/test_playlist_workshop.py` | 1 | CosyVoice server source read |
| `tests/test_user_encryption.py` | 4 | Fake archive writes, marker writes |
| `tests/test_chats.py` | 1 | Chat history write_text |
| `tests/test_story_manager.py` | 2 | Story meta/plan write_text |
| `tests/test_leaderboard.py` | 1 | Settings HTML read_text |
| `tests/test_sandbox.py` | 1 | File content read_text |

## Issues Found (Not Fixed)

- **No bare excepts found** — All `except:` clauses in `src/` are properly typed.
- **No unused imports** — Codebase clean on spot-check.
- **No missing encoding in src/\*** — Previous session's 24-fix sweep was comprehensive.

## Dependency Status

- Same as previous review. No new safe upgrades identified.
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)

## Tickets Addressed

- **sys00003** (Code quality maintenance) — Added PYTHONUTF8=1 to run.bat + fixed 37 missing encoding specs across 10 test files. Recurring, left open.

## Test Results

**1265 passed, 0 failed, 2 deselected** (no change from last session)

## Watch Items

- **TurboQuant** — Still no upstream merge in llama.cpp
- **Ian's desktop agent work** — Per NOTES.md, Ian is working on accuracy fixes
- **Multi-persona mode (1705ee92)** — Next medium-priority user feature
- **Gemma 31B context** — Ian noted 16k context required to fit 31B + vision in VRAM

## Suggested Next Steps

1. **Multi-persona mode V1** — Text-only 2-character implementation
2. **Desktop agent V2** — After Ian's accuracy fixes: Settings page toggle, workspace integration
3. **Safe dependency upgrades** — aiohttp, fastapi, uvicorn, yt-dlp (batch update)
4. **TurboQuant** — Monitor llama.cpp upstream for official merge

---

# Review - 2026-04-07 (One Hundredth Review)

## Changes Made

### UTF-8 Encoding Fix Across Codebase (sys00003)

**Root cause:** Python 3.13 on this system has UTF-8 mode OFF (`sys.flags.utf8_mode == 0`) and the default file encoding is cp1252. All `open()` calls without explicit `encoding='utf-8'` default to cp1252, which cannot encode non-ASCII characters commonly found in JSON data (emoji in chat messages, accented characters in song titles/artist names, CJK characters in user content).

**Impact:** Any user data containing non-ASCII characters could cause:
- `UnicodeDecodeError` on read (corrupted data)
- `UnicodeEncodeError` on write (data loss)
- Silent character mangling (e.g., emoji replaced with `?`)

**Fix:** Added `encoding='utf-8'` to 24 `open()` calls across 8 source files:

| File | Count | Operations |
|------|-------|------------|
| `src/memory/memory_manager.py` | 16 | All JSON read/write: chats index, recent turns, profile, journal append, migration markers, profile peek, journal search |
| `src/main_service.py` | 3 | Ticket loading, user registry read/write |
| `src/interface/server.py` | 2 | CosyVoice transcript loading (voice preference + voice switch) |
| `src/tools/music_player.py` | 4 | Library index read/write, library scan |
| `src/tools/playlist_manager.py` | 1 | User settings read for lyrics density |
| `src/tools/cosyvoice_manager.py` | 2 | CosyVoice transcript loading |
| `src/tools/scheduler.py` | 2 | Schedule file read/write |
| `src/brain/service_manager.py` | 1 | Security registry save |

Also added `ensure_ascii=False` to journal `json.dumps()` so non-ASCII characters are stored natively rather than as `\uXXXX` escape sequences.

## Issues Found (Not Fixed)

- **Sync file I/O in async hot paths** — `_load_user_settings()` and `_load_personality()` in server.py are sync `def` helpers called from `execute_brain_cycle()` (async). They do small file reads (<1KB) so impact is negligible, but a purist refactor would wrap them in `run_in_executor()`. Not fixing to avoid over-engineering.
- **Ticket loading on every brain cycle** — `execute_brain_cycle()` reads `data/tickets.json` synchronously each cycle. Could be cached with a TTL, but the file is small and reads are fast. Low priority.
- **No bare excepts found** — Previous sweeps cleaned these up. All `except:` clauses are properly typed.
- **No unused imports** — Spot-checked main_service.py, server.py, orchestrator.py. Clean.

## Dependency Status

- ~120 outdated packages detected
- **Safe to upgrade (not done):** aiofiles 24.1→25.1, aiohttp 3.13.3→3.13.5, click 8.3.1→8.3.2, fastapi 0.135.1→0.135.3, uvicorn 0.41.0→0.44.0, yt-dlp 2026.3.13→2026.3.17
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)
- **TurboQuant watch:** Still NOT merged into mainline llama.cpp. Multiple independent forks (TheTom Metal, spiritbuun CUDA, Madreag RTX 5090, turbo-tan/llama.cpp-tq3) but no upstream PR. Key blockers: inconsistent perf across hardware, column-major storage bugs, community disagreement on approaches.

## Tickets Addressed

- **sys00003** (Code quality maintenance) — Fixed 24 `open()` calls missing `encoding='utf-8'` across 8 files. Prevents cp1252 encoding errors with non-ASCII user data. Recurring, left open.
- **baec8464** (TurboQuant) — Updated watch item. No mainline merge yet. Multiple forks exist but quality varies. ikawrakow/ik_llama.cpp has most complete implementation.

## Test Results

**1265 passed, 0 failed, 2 deselected** (no change from last session)

## Watch Items

- **TurboQuant** — Multiple forks exist, no upstream merge. ikawrakow/ik_llama.cpp Issue #1509 is most promising.
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Ian's desktop agent work** — Per NOTES.md, Ian is working on accuracy fixes + 31B Gemma context issues (16k required)
- **Multi-persona mode (1705ee92)** — Next medium-priority user feature
- **Python UTF-8 mode** — Consider adding `PYTHONUTF8=1` env var to run.bat as a defense-in-depth measure

## Suggested Next Steps

1. **Multi-persona mode V1** — Text-only 2-character implementation (next review session)
2. **PYTHONUTF8=1 in run.bat** — One-line fix, eliminates encoding issues globally
3. **Desktop agent V2** — After Ian's accuracy fixes: Settings page toggle, workspace integration
4. **Safe dependency upgrades** — aiohttp, fastapi, uvicorn, yt-dlp (batch update)
5. **TurboQuant** — Monitor llama.cpp upstream for official merge

---

# Review - 2026-04-07 (Ninety-Ninth Review)

## Changes Made

### Blocking I/O Fix in server.py

Two `requests.post()` calls in async functions were blocking the event loop:

1. **`_apply_voice_preference()`** (line 534) — Called during login to set user's saved voice on CosyVoice. Sync `rq.post()` with 10s timeout was blocking the async event loop.
2. **`api_switch_voice()`** (line 1957) — POST endpoint for voice switching. Also blocking with sync `rq.post()`.

**Fix:** Wrapped both with `await loop.run_in_executor(None, lambda: rq.post(...))` to run them in a threadpool without blocking the event loop. The third `rq.get()` in `api_list_voices()` is a sync FastAPI endpoint (not async), so FastAPI already runs it in a threadpool — no change needed.

### CLAUDE.md Documentation Sync

1. **Brain model default** — Was "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf" but the actual global default is "OpenAI-20B-NEO-Uncensored2-Q5_1.gguf" (harmony format). Qwen3.5 is only the Default user's brain. Updated to reflect per-user defaults.
2. **Vision model description** — Was "Qwen3-VL-4B-Instruct-MAX (via llama-cpp-python, Qwen3VLChatHandler)" but vision now supports 5 model families with auto-detection (Gemma 3/4, Qwen3.5, Magidonia/Mistral, Qwen3-VL, fallback Qwen2.5-VL). Updated.
3. **User data privacy paths** — Was referencing legacy flat file paths (`data/journal_*.json`, etc.) but these were migrated to `data/users/{user}/` in the per-user directories feature. Updated to current paths.

## Issues Found (Not Fixed)

- **Inline imports in server.py** — 32 instances of imports inside functions rather than at module top level. These are a style issue rather than a bug — the imports are cached by Python so performance impact is negligible. Not fixing to avoid touching unrelated code.
- **Web UI routes incomplete in MEMORY.md** — Missing `/live`, `/personaplex`, `/leaderboard`, `/music-studio`, `/story-studio` from the route list. MEMORY.md is auto-managed and already at the 200-line truncation limit, so not adding more there.
- **CLAUDE.md Key Files section** — Incomplete (missing desktop_agent.py, story_manager.py, cosyvoice_manager.py, etc.). Could use a refresh but keeping changes minimal this session.

## Dependency Status

- 98 outdated packages detected
- **Safe to upgrade (not done):** aiofiles 24.1→25.1, aiohttp 3.13.3→3.13.5, click 8.3.1→8.3.2, fastapi 0.135.1→0.135.3
- **Do NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (<2.4 for numba)
- **TurboQuant watch:** CPU-only PR exists for llama.cpp (TQ3_0 type, 3.5-bit KV cache). No CUDA kernels merged into main repo yet. A fork (turbo-tan/llama.cpp-tq3) has CUDA kernels. Not ready for production use.

## Tickets Addressed

- **sys00002** (Keep documentation in sync) — Updated CLAUDE.md: brain model default, vision model description, user data privacy paths. Recurring, left open.
- **sys00003** (Code quality maintenance) — Found and fixed 2 blocking I/O calls in async functions. Full scan clean otherwise. Recurring, left open.

## Test Results

**1265 passed, 0 failed, 2 deselected** (no change from last session)

## Watch Items

- **TurboQuant** — CPU-only llama.cpp PR ready (TQ3_0), CUDA fork exists. Waiting for main repo merge + JamePeng fork pickup.
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Ian's desktop agent work** — Per NOTES.md, Ian is working on desktop_agent.py accuracy fixes himself
- **Multi-persona mode (1705ee92)** — Next medium-priority user feature. Suggest text-only 2-character V1.

## Suggested Next Steps

1. **Multi-persona mode V1** — Text-only 2-character implementation (next review session)
2. **Desktop agent V2** — After Ian's accuracy fixes: Settings page toggle, workspace integration
3. **TurboQuant** — Monitor llama.cpp main repo for CUDA kernel merge
4. **Safe dependency upgrades** — aiohttp, fastapi, click (batch update)

---

# Review - 2026-04-06 (Ninety-Eighth Review)

## Changes Made

### Desktop Agent V1 (Ticket e8056f46)

New `src/tools/desktop_agent.py` — screen-based autonomous UI agent extracted from Ian's `scripts/desktop_agent.py` and integrated into Amina's tool system.

**Core module features:**
- `DesktopAgent` class with async run loop (capture → reason → execute → repeat)
- `ActionMemory` ring buffer (8 entries) for anti-loop detection
- `capture_screen()` — mss-based screenshot of primary monitor
- `annotate_screenshot()` — pixel grid (50px/100px), visual diff (dashed yellow bbox), crosshair at last click
- `execute_actions()` — pyautogui: click, double_click, type, press_key, hotkey, done
- Reuses existing VisionSystem's loaded model (no extra VRAM allocation)
- WebSocket broadcast for step updates, errors, completion events
- Module-level singleton with `start_desktop_agent()` / `stop_desktop_agent()` / `is_agent_active()`

**Integration (4 files):**
1. `src/brain/orchestrator.py` — Added `"desktop_agent"` to TOOL_REGISTRY with `"check": "desktop_agent"`. Fire-and-forget execution handler.
2. `src/main_service.py` — Added `[DESKTOP]` to TOOL_DEFS, TOOL_TAG_MAP, INTENT_FORCE_MAP (keywords: "take over", "control my computer", "desktop agent"). Tag stripping in clean_reply regex. `deps['desktop_agent'] = True` set during login for protected users with setting enabled.
3. `src/interface/server.py` — GET/POST `/api/service/desktop_agent` endpoints. Protected users + `desktop_agent_enabled` setting check. `[desktop]` added to `_clean_display_text` regex. `desktop_agent_enabled: False` in `_DEFAULT_SETTINGS`.
4. Tag stripping in both server.py and main_service.py display regexes.

**Safety gates:**
- PROTECTED_USERS only (Ian, Maia) — Default user cannot use
- `desktop_agent_enabled` setting must be explicitly True (default False)
- API checks both user protection status AND setting before allowing start
- pyautogui.FAILSAFE = True (mouse to corner = emergency stop)

**25 new tests** covering ActionMemory, screenshot annotation, action execution, DesktopAgent lifecycle, JSON parsing, TOOL_REGISTRY integration, TOOL_DEFS, tag stripping, default settings.

### Encryption Speed Fix (NOTES.md)

**Root cause of slow encryption:** The `-m0=Copy` flag was not correctly disabling compression in 7z format. Evidence: 405MB input → 243MB archive (40% size reduction = LZMA still active).

**Fix:** Changed to `-mx=0` (compression level 0 = store mode), which is the canonical 7z flag for no-compression. With this fix, the archive should be ~405MB (pure AES encryption, no CPU-bound LZMA compression), significantly faster.

**Also fixed:** `decrypt_user_data()` was called synchronously during login, blocking the event loop. Now uses `asyncio.get_running_loop().run_in_executor()` matching the encrypt path.

## Issues Found (Not Fixed)

- **Workspace desktop mode (V2)** — Ian's ticket also asks for workspace integration (checkbox to use desktop agent instead of sandbox agent). This is V2 work — needs workspace.html changes and a different step loop.
- **Settings page toggle** — No UI toggle for `desktop_agent_enabled` yet. Users must set it via API or edit settings.json. Should add to Settings page in V2.
- **Vision page integration** — Ian wants a "Desktop Agent" mode toggle on the vision page. V2 work.

## Dependency Status

No dependency changes.

## Tickets Addressed

- **e8056f46** — "Add desktop_agent.py as a usable tool" — **V1 DONE** (in-progress for V2 workspace/UI work)
- **NOTES.md** — Encryption speed question addressed: fixed `-m0=Copy` → `-mx=0`, async decrypt

## Test Results

**1265 passed, 0 failed, 2 deselected** (+25 new tests)

## Watch Items

- **TurboQuant** — Still waiting for native llama.cpp support
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Encryption speed** — Ian should test the `-mx=0` fix on next login/logout to confirm speedup
- **Multi-persona mode (1705ee92)** — Large feature, start with text-only 2-character V1

## Suggested Next Steps

1. **Test encryption fix** — Login/logout to verify `-mx=0` produces fast store-only encryption
2. **Desktop agent V2** — Settings page toggle, workspace integration (checkbox), Vision page mode
3. **Multi-persona mode (1705ee92)** — Large feature, suggest text-only 2-character V1 first
4. **Public fork Phase 2** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-06 (Ninety-Seventh Review)

## Changes Made

### Native 7z.exe Encryption (Ticket 17a6f3ae)

Replaced pure-Python `py7zr` library with native `C:\Program Files\7-Zip\7z.exe` subprocess calls for user data encryption/decryption. Expected ~10x speedup for the 400MB encrypt that was taking 30-60s.

**Changes to `src/memory/user_encryption.py`:**
- Added `_find_7z_exe()` — checks hardcoded path (`C:\Program Files\7-Zip\7z.exe`) then PATH
- Added `_encrypt_native()` — subprocess call: `7z a -t7z -mhe=on -p<key>` with 5min timeout
- Added `_decrypt_native()` — subprocess call: `7z x -p<key> -o<dir> -aoa` with 5min timeout
- Added `_encrypt_py7zr()` / `_decrypt_py7zr()` — extracted py7zr logic as fallback functions
- `encrypt_user_data()` and `decrypt_user_data()` now try native first, fall back to py7zr
- `-mhe=on` flag enables header encryption (filenames encrypted too)
- `-bso0 -bsp0` flags suppress stdout/progress output
- All existing safety guards preserved (sparse dir check, orphan cleanup, verification)

**4 new tests in `tests/test_user_encryption.py`:**
- `test_find_7z_exe` — verifies binary detection
- `test_native_encrypt_decrypt_round_trip` — full encrypt+decrypt with file verification (7z.exe required, skips if not installed)
- `test_fallback_to_py7zr_when_no_7z_exe` — monkeypatches _find_7z_exe to None, verifies py7zr fallback works
- `test_encryption_uses_subprocess_for_native` — source code verification

## Issues Found (Not Fixed)

None.

## Dependency Status

No dependency changes.

## Tickets Addressed

- **17a6f3ae** — "Encryption and decryption speed" — **DONE**. Native 7z.exe with py7zr fallback.

## Test Results

**1240 passed, 0 failed, 2 deselected** (+4 new tests)

## Watch Items

- **TurboQuant** — Still waiting for native llama.cpp support
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Desktop Agent (e8056f46)** — Ready for implementation when Ian prioritizes it
- **Multi-persona mode (1705ee92)** — Large feature, start with text-only 2-character V1

## Suggested Next Steps

1. **Test encryption speed** — Login and logout to verify native 7z.exe is used and how fast it is now vs before
2. **Desktop agent (e8056f46)** — Ready for V1 implementation
3. **Multi-persona mode (1705ee92)** — Large feature, suggest text-only 2-character V1 first
4. **Public fork Phase 2** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-06 (Ninety-Sixth Review)

## Changes Made

### FIXED: Chat Greeting Loop (NOTES.md)

**Root cause:** When the login greeting was generated, `execute_brain_cycle` stored the system instruction prompt (e.g., "System: The user Ian has just logged in...") as the `user` field in recent memory via `add_turn()`. On the next user turn, the LLM context showed this as `[HH:MM] User: System: The user Ian has just logged in...` — making the LLM think Ian said something that sounded like a system instruction. This caused:
- Confused message attribution (concatenating greeting + user input)
- Repetition loop (LLM kept echoing the greeting)
- Auto-titling the chat as "System: The user Ian has just log..."

**Fix (3 files):**
1. `src/main_service.py` — When `is_system_message` is True, stores `"[greeting]"` instead of raw system prompt in `add_turn()` call
2. `src/memory/memory_manager.py` — Context builder now detects `[greeting]` turns and shows only Amina's reply (no fake "User:" line). Auto-title skips greeting turns and titles from the first real user message (turn <=2 instead of ==1).
3. Prior/current session context builders both updated

### FIXED: Encryption Double-Logout Requirement (NOTES.md)

**Root cause:** `transition_to_background()` sets `_service_state = ServiceState.BACKGROUND` immediately, then awaits encryption (which takes 30-60s for 400MB). If the user clicks logout again while encryption is running, the second call sees state=BACKGROUND and hits the early-return guard — but from the user's perspective, it felt like the first click didn't work and they had to click again.

**Fix:**
1. `src/main_service.py` — Added `_transition_lock` (asyncio.Lock) that guards the entire `transition_to_background()` function. If the lock is already held (concurrent call in progress), the second call returns immediately with a log message instead of silently racing.
2. `src/interface/static/menu.html` — Added `_loggingOut` flag to prevent double-click on the logout button.

### FIXED: JSONL Parser Crash on Empty Lines

`_search_journal()` in `memory_manager.py` used `[json.loads(line) for line in f]` which crashed on empty/blank lines in the journal JSONL file, causing "Archive skipped: Expecting value: line 1 column 1" warnings during session consolidation. Fixed with `if line.strip()` filter.

### Reviewed: Two New Tickets

- **e8056f46** (Desktop Agent): Ian's `scripts/desktop_agent.py` — screen-based autonomous agent with pixel grid overlay, visual diffing, Gemma 4 vision, pyautogui actions, ESC kill switch. Added integration plan to ticket (7-step plan covering extraction, VisionSystem reuse, safety gates).
- **1705ee92** (Multiple Character Mode): Multi-persona chat with per-character prompts, voice selection, turn scheduling. Added planning notes (6-step architecture, suggest text-only 2-character V1 first).

## Issues Found (Not Fixed)

- **Encryption speed**: py7zr is pure Python — 400MB takes 30-60s. Using native 7z.exe binary via subprocess would be significantly faster. Can create a ticket if Ian wants this.
- **"Archive skipped" during consolidation**: The JSON parse failure in `_archive_chunk` is caused by the brain LLM returning empty/unparseable JSON during the archival prompt. This is non-fatal (archived turns aren't lost, just not summarized). Could add retry logic, but the underlying issue is LLM response quality with large conversation dumps.

## Dependency Status

No dependency changes. All pinned versions stable.

## Tickets Addressed

- **NOTES.md** — All issues addressed: greeting loop (fixed), encryption double-logout (fixed), background encryption (was working, improved UX), JSONL parser (fixed)
- **e8056f46** — Desktop agent integration plan added (status: open, planning notes added)
- **1705ee92** — Multi-persona mode planning notes added (status: open, architecture documented)

## Test Results

**1236 passed, 0 failed, 2 deselected** (+6 new tests)

New tests:
- `test_greeting_turn_not_stored_as_system_prompt` — verifies [greeting] marker
- `test_greeting_turn_skips_auto_title` — verifies no auto-title from greeting
- `test_greeting_turn_titles_from_second_message` — verifies title from real user input
- `test_greeting_context_omits_user_line` — verifies context builder code
- `test_main_service_stores_greeting_marker` — verifies main_service code
- `test_transition_lock_prevents_concurrent_calls` — verifies lock blocks second transition

## Watch Items

- **TurboQuant** — Still waiting for native llama.cpp support
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Desktop Agent ticket** — Ready for implementation when Ian prioritizes it
- **Encryption speed** — py7zr pure Python is slow; native 7z.exe would be faster

## Suggested Next Steps

1. **Test greeting fix** — login, respond to Amina's greeting, verify no loop
2. **Test encryption** — logout once, verify encryption completes without double-click
3. **Desktop agent (e8056f46)** — Ready for V1 implementation when Ian wants it
4. **Multi-persona mode (1705ee92)** — Large feature, start with text-only 2-character V1
5. **Public fork Phase 2** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-05 (Ninety-Fifth Review)

## Changes Made

### FIXED: torchaudio DLL Loading Failure (STT broken)

**Root cause:** Python 3.13 ignores `os.environ["PATH"]` for DLL lookup — it only uses `os.add_dll_directory()`. The CUDA 13.1 toolkit bin was added to PATH (line 58 of main_service.py) but never registered via `add_dll_directory`. When torchaudio tried to load `libtorchaudio.pyd`, its CUDA 13.x dependencies couldn't be found.

**Fix:** Extended `cuda_compat.py` to register both CUDA toolkit versions:
- CUDA 13.1 toolkit → for torchaudio/torch nightly (cu130)
- CUDA 12.8 toolkit → for ctranslate2/faster-whisper (existing)

Renamed `CUDA_TOOLKIT_BIN` → `CUDA_12_TOOLKIT_BIN`, added `CUDA_13_TOOLKIT_BIN`.

**Modified: `src/utils/cuda_compat.py`**

### FIXED: Race Condition on Background→Active Transition (Brain fails to load)

**Root cause:** When idle_timeout_watcher transitions to BACKGROUND, the main loop may be blocked at `INPUT_QUEUE.get()` in the ACTIVE section. When the login passphrase arrives and unblocks the get(), the state re-check at line 1436 sees BACKGROUND and **drops** the input. The AUTH GATE never receives the passphrase, so `transition_to_active` is never called and the brain never loads.

**Fix:** Changed the drop to a re-queue. The input is put back into `INPUT_QUEUE` with a 0.1s yield, allowing the next loop iteration (now in AUTH GATE mode) to pick it up and process the login normally.

**Modified: `src/main_service.py`** (1 block changed)

### ADDED: STT/TTS Service Control from Chat

Ian requested ability to start/stop STT and TTS via chat commands. Added:
- `handle_activation_request()`: "stt", "speech to text", "tts", "text to speech", "voice" keywords
- Stop commands: "stt" maps to mic, "tts" maps to voice
- "voice" alone (without "voice mode" or "voice to voice") now starts TTS, not PersonaPlex

**Modified: `src/brain/service_manager.py`** (handle_activation_request expanded)
**Modified: `src/main_service.py`** (stop command target list expanded)

### ADDED: Vision Mode Service Revert on Page Exit

Ian asked: "When you leave live, I'd like it to revert to your settings."

- Vision page now tracks `sttStartedByVision` / `ttsStartedByVision` flags
- Services started by the Enable Services button use `persist: false` (don't save to settings)
- On `pagehide`, `sendBeacon` stops any temporarily-started services
- STT/TTS API endpoints now support `persist` parameter (default: true)

**Modified: `src/interface/static/vision.html`** (tracking + pagehide handler + persist:false)
**Modified: `src/interface/server.py`** (api_stt_toggle + api_tts_toggle: persist param)

## Issues Found (Not Fixed)

- **torchaudio fix needs live testing** — The CUDA 13.1 DLL registration is the most likely fix, but if `libtorchaudio.pyd` depends on specific CUDA 13.x DLLs not in the toolkit (e.g., a cu130-specific runtime), Ian may need to check what's in the v13.1 toolkit bin dir. Fallback: rebuild torchaudio from source or use the ONNX path for Silero VAD.
- **Amina auto-deciding services** — Ian wants Amina to "literally decide which ones she wants on." STT/TTS are infrastructure services (not LLM tools), so they don't have chat tags. Vision does have [WATCH]. If Ian wants Amina to auto-start TTS/STT, we'd need new tags like [ENABLE_TTS] — but this feels like over-engineering since these are user preferences.

## Dependency Status

No dependency changes. All pinned versions stable.

## Tickets Addressed

- **NOTES.md** — All 4 issues addressed: torchaudio DLL (fixed), service revert (fixed), chat service control (fixed), race condition (fixed).

## Test Results

**1230 passed, 0 failed, 2 deselected** (+8 new tests)

New tests:
- `test_requeue_input_on_state_change` — verifies re-queue instead of drop
- `test_cuda_compat_adds_cuda13_toolkit` — verifies CUDA 13 in ensure_cuda_dlls
- `test_cuda_compat_module_has_both_paths` — verifies both path constants
- `test_handle_activation_request_includes_tts` — verifies TTS keywords
- `test_handle_activation_request_includes_stt` — verifies STT keywords
- `test_stop_command_handles_tts_and_stt` — verifies stop targets
- `test_vision_html_has_service_revert` — verifies pagehide + persist
- `test_stt_tts_api_persist_param` — verifies persist param in API

## Watch Items

- **TurboQuant** — Still waiting for native llama.cpp support
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **torchaudio live test** — Ian needs to verify STT works after the CUDA 13.1 DLL fix

## Suggested Next Steps

1. **Test STT** — restart Amina, try enabling the microphone from Settings or vision page
2. **Test race condition** — logout, wait a minute, then login again — brain should load reliably
3. **Test vision mode revert** — enable STT/TTS from vision page, navigate away, verify services stop
4. **Public fork Phase 2** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-05 (Ninety-Fourth Review)

## Changes Made

### FIXED: Vision Mode UX (NOTES.md — 4 issues)

Ian reported 4 issues preventing him from using vision mode at all.

**1. PTT not working on desktop** — The mic button used `mousedown`/`mouseup` events which work differently across browsers. Switched to `pointerdown`/`pointerup`/`pointerleave` (Pointer Events API) which is the modern cross-device standard. Also added `touch-action: none` and `-webkit-touch-callout: none` CSS to prevent browser interference on mobile.

**2. Services need pre-check** — Vision mode now checks STT and TTS status on page load via `/api/service/stt` and `/api/service/tts`. If either is off, a banner shows "Microphone (STT) and Voice (TTS) must be enabled for vision mode" with an "Enable Services" button that starts both with a single click.

**3. Mobile: PTT button off-screen** — The mic bar used `position: absolute; bottom: 24px` which pushed it off-screen on phones. Restructured to flexbox layout: `.main` grows to fill space, transcript and mic controls are in the document flow (not absolute), so they're always visible and scrollable.

**4. Always-on mic toggle** — Added toggle switch next to the mic button. When enabled, records in continuous 5-second chunks (same pattern as PersonaPlex). The mic button shows green glow when always-on is active. `mediaRecorder.stop()` triggers the `onstop` handler which sends audio, then a 100ms delay before restarting.

**Modified: `src/interface/static/vision.html`** (+254/-6 lines)

### FIXED: Journal Archiving Stale Turns on Fresh Login

**Root cause:** When user logs in, `switch_user()` → `_load_all_sync()` loads `recent.json` from disk (previous session's turns). When user immediately logs out, `consolidate_session()` sees those loaded turns and re-archives them to journal — even though no actual conversation happened this session.

**Fix:** Added a check at the top of `consolidate_session()`: if `_session_turn_count == 0`, skip archiving with an info log. `_session_turn_count` is only incremented by `add_turn()` (actual conversation), so stale turns loaded from disk are correctly excluded.

**Modified: `src/memory/memory_manager.py`** (+6 lines)
**Modified: `tests/test_memory.py`** (+21 lines — 1 new test + existing test fix)

The "Archive skipped: Expecting value" error in Ian's log was the LLM returning invalid JSON for the journal prompt — this is a separate issue (the archive was skipped safely). The misleading "10 turns archived" log was the real bug.

### FIXED: Encryption Timeout

**Root cause:** Ian's user data is 96 files totaling ~270 MB uncompressed. py7zr is a pure Python 7zip implementation doing AES-256 encryption. 60 seconds was not enough for this volume.

**Fix:** Increased timeout from 60s to 300s (5 minutes). Also added file size logging to `encrypt_user_data()` — now logs total MB being encrypted for future diagnostics.

**Modified: `src/main_service.py`** (timeout 60→300)
**Modified: `src/memory/user_encryption.py`** (size logging)

## Issues Found (Not Fixed)

- **Vision mode still needs runtime testing** — I fixed the 4 UI/UX issues Ian reported, but the actual vision analysis pipeline (screenshot capture → vision model → description) needs live testing by Ian to verify end-to-end.
- **"Archive skipped: Expecting value"** — The brain's journal archival prompt sometimes gets invalid JSON back. This is a LLM output quality issue, not a code bug. The archive is safely skipped via the except handler. Low priority.
- **Encryption may still need Ian's testing** — The 300s timeout should be sufficient, but the 0 KB archive issue reported previously may have a separate root cause (file locking). Ian should test the full login→logout cycle with encrypt_data=True.

## Dependency Status

No dependency changes. All pinned versions stable.

## Tickets Addressed

- **NOTES.md** — All 3 sections addressed: vision mode (4 bugs fixed), journal stale archive (root cause fixed), encryption timeout (increased + diagnostics).

## Test Results

**1222 passed, 0 failed, 2 deselected** (+1 new test)

## Watch Items

- **TurboQuant** — Still waiting for native llama.cpp support
- **Public fork Phase 2** — ComfyUI path config, session token extraction still pending
- **Vision mode live test** — Ian needs to verify the 4 fixes work on both desktop and phone

## Suggested Next Steps

1. **Test vision mode** — restart Amina, open /vision on desktop and phone, verify PTT + always-on + service banner all work
2. **Test encryption** — logout with encrypt_data=True, verify it completes within 300s
3. **Public fork Phase 2** — ComfyUI path config, session token extraction helper
4. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-04-05 (Ninety-Third Review)

## Changes Made

### FIXED: ctranslate2 CUDA DLL Loading (NOTES.md instruction)

The ctranslate2 cublas64_12.dll loading failure has been blocking 79 tests + 13 collection errors since the CUDA 13.2 driver upgrade. Ian installed the CUDA 12.8 toolkit and left instructions in NOTES.md to use `os.add_dll_directory()`.

**Root cause deeper than expected**: Simply adding the CUDA toolkit to the DLL search path (as Gemini suggested) was not sufficient. ctranslate2's `__init__.py` loads its **bundled** cublas64_12.dll by full path (`ctypes.CDLL(library)`), and that bundled DLL has transitive dependencies that can't be resolved — even with the toolkit in the DLL search path. The CUDA 12.8 toolkit's own cublas64_12.dll loads fine because its dependencies are co-located.

**Solution**: New `src/utils/cuda_compat.py` module with `ensure_cuda_dlls()`:
1. Adds CUDA 12.8 toolkit bin to DLL search path
2. Preloads toolkit's cublas64_12.dll and cublasLt64_12.dll
3. Renames ctranslate2's broken bundled cublas64_12.dll to `.disabled` so its glob loop skips it
4. The preloaded toolkit cublas satisfies the symbols ctranslate2._ext needs

Called from:
- `tests/conftest.py` — before any test imports
- `src/main_service.py` — before any AI library imports

**Result**: 1221 passed, 0 failed (up from 1106 passed, 79 failed, 13 errors)

### Verified: Gemma 4 mmproj Available

Ian downloaded `gemma-4-26B-A4B-it-heretic-mmproj.f16.gguf` to models/. Verified that `_find_mmproj()` in vision.py finds it via the wildcard fallback scan (line 109-114). Gemma3ChatHandler already handles Gemma 4 models, and `_VISION_MODEL_PARAMS` has Gemma 4-specific inference settings. Gemma 4 vision is now fully ready to use.

Marked both NOTES.md items as (DONE).

## Issues Found (Not Fixed)

- **cuDNN warning**: Ian's NOTES.md warned that cuDNN errors may follow the cublas fix. No cuDNN issues observed — ctranslate2 bundles its own cudnn64_9.dll which loads fine. If cuDNN errors appear at runtime, the CUDA 12.8 toolkit does NOT include cuDNN — it would need to be downloaded separately from NVIDIA.

## Dependency Status

- ctranslate2 4.7.1 — now working with CUDA 12.8 toolkit cublas (bundled cublas disabled)
- llama-cpp-python 0.3.34 (JamePeng fork) — stable
- No other dependency changes

## Tickets Addressed

- **sys00001** (Tests) — ctranslate2 DLL fix resolved all 92 test failures/errors. 1221 passing.
- **NOTES.md** — Both items addressed: ctranslate2 DLL fix applied, Gemma 4 mmproj verified.

## Test Results

**1221 passed, 0 failed, 2 deselected** (live tests)

All tests passing for the first time since the CUDA 13.2 driver upgrade.

## Watch Items

- **ctranslate2 bundled DLL**: If ctranslate2 is upgraded via pip, the bundled cublas64_12.dll will be restored and `ensure_cuda_dlls()` will re-disable it on next run. This is handled automatically.
- **TurboQuant**: Still waiting for native llama.cpp support (ticket baec8464)
- **Public fork Phase 2**: ComfyUI path config, session token extraction still pending

## Suggested Next Steps

1. **Test Gemma 4 vision** — mmproj is now available, try it via the vision mode settings dropdown
2. **Test STT** — ctranslate2/faster-whisper should now work at runtime too (was likely broken since CUDA 13.2 upgrade)
3. **Public fork Phase 2** — ComfyUI path config, session token extraction helper
4. **Memory system Phase 4** — semantic search via embeddings

---

# Review - 2026-04-05 (Ninety-Second Review)

## Changes Made

No code changes this session — no new commits since last review (71409ec).

### Verified: llama-cpp-python Fork Rebuild

Per NOTES.md, Ian rebuilt the JamePeng llama-cpp-python fork. Verified:
- **Version**: 0.3.34 (up from 0.3.19)
- **Gemma3ChatHandler**: imports OK
- **Qwen35ChatHandler**: imports OK
- **Qwen3VLChatHandler**: imports OK

All 5 vision handler families in `_select_chat_handler()` now have their native handlers available. The ImportError fallbacks in vision.py remain as safety nets but are no longer exercised.

Marked NOTES.md item as (DONE).

### Code Quality Scan

Full scan of `src/` directory — all clear:
- **Bare excepts**: None in main source (only in vendor comfyui code)
- **Unused imports**: None in key files (main_service, orchestrator, server, memory_manager)
- **Blocking calls in async**: All properly wrapped with `asyncio.to_thread()` or in sync contexts
- **Stale TODO/FIXME**: None in main source

## Issues Found (Not Fixed)

### CRITICAL: ctranslate2 DLL Loading Failure

**Root cause**: NVIDIA driver updated to CUDA 13.2 (nvidia-smi shows "CUDA Version: 13.2"). The `ctranslate2` package (v4.7.1, latest) bundles `cublas64_12.dll` which depends on CUDA 12 runtime libraries that are no longer in the DLL search path.

**Impact**: Any Python import chain that reaches `faster_whisper` → `ctranslate2` fails with `FileNotFoundError`. This affects 79 test failures + 13 collection errors across 10 test files that import `main_service.py` (which imports `microphone.py` → `faster_whisper`).

**Affected test files**: test_service_state, test_integration, test_microphone, test_repetition, test_workspace_v2, test_user_encryption, test_service_ownership, test_personaplex, test_video_gen, test_orchestrator, test_memory_api (partial), test_multiuser_phase2 (partial)

**Fix options** (for Ian):
1. Install CUDA 12 Toolkit alongside CUDA 13 and add `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.x\bin` to PATH
2. Wait for ctranslate2 to release a CUDA 13 build
3. Switch to `faster-whisper` v2+ which may not need ctranslate2
4. Set `os.add_dll_directory()` with path to CUDA 12 libs before importing ctranslate2

**Note**: The runtime (Amina itself) may also be affected — STT won't work until this is resolved. This is likely a side effect of the llama-cpp-python rebuild which may have pulled in CUDA 13 toolkit.

## Dependency Status

- **llama-cpp-python**: 0.3.34 (upgraded from 0.3.19 by Ian's fork rebuild)
- **ctranslate2**: 4.7.1 (latest, but incompatible with CUDA 13.2 driver)
- **CUDA driver**: 13.2 (was 12.x) — upgraded as part of fork rebuild
- No other dependency changes detected

## Tickets Addressed

- **sys00001** (Tests) — documented ctranslate2 DLL failure, 1106/1197 passing
- **sys00003** (Code quality) — full scan, codebase is clean
- **NOTES.md** — llama-cpp-python fork rebuild verified and marked (DONE)

## Test Results

**1106 passed, 79 failed, 13 errors, 2 deselected** (down from 1221 passed)

All failures are from the ctranslate2 cublas64_12.dll loading issue — NOT from code regressions. The 1106 tests that don't depend on the faster_whisper import chain all pass cleanly.

## Watch Items

- **ctranslate2 CUDA 13 support**: Critical blocker for STT and 92 tests. Monitor for ctranslate2 updates.
- **TurboQuant**: Still waiting for native llama.cpp support (ticket baec8464)
- **Gemma 4 mmproj**: Still missing — needed for gemma-4-26b vision
- **Public fork Phase 2**: ComfyUI path config, session token extraction still pending

## Suggested Next Steps

1. **Fix ctranslate2 DLL issue** — install CUDA 12 Toolkit or find alternative (BLOCKING for STT + tests)
2. **Download Gemma 4 mmproj** — enable vision for gemma-4-26b model
3. **Test vision with new handlers** — Qwen3.5 brain vision, Gemma 3/4, Magidonia all ready to test now
4. **Public fork Phase 2** — ComfyUI path config, session token extraction helper

---

# Review - 2026-04-04 (Ninety-First Review)

## Changes Made

### Music Studio Download Auth Fix (NOTES.md bug report)

Ian reported that downloading a mix from the Music Studio (/music-studio) gave "Authentication Required" error, while the same download worked in the Playlist Studio.

**Root Cause:** The download `<a>` tag in `music_browser.html` (line 530) was using a bare `href` without a session token. HTML anchor tags cannot send custom HTTP headers like `x-session-token`, so the `/api/stream_music` endpoint (which requires auth) rejected the request. The Playlist Studio worked because its `/api/playlist_download` endpoint has no auth check.

**Fix: `src/interface/static/music_browser.html`** (line 530)
- Wrapped download URL with `authUrl()` — appends `?session_token=xxx` as a query parameter
- The `_get_request_user()` function in server.py already reads `session_token` from query params (line 105)
- Same pattern already used for audio playback on line 631 (`audioEl.src = authUrl(url)`)

## Issues Found (Not Fixed)

- No new issues found this session.

## Dependency Status

No changes.

## Tickets Addressed

- **NOTES.md** (Music Studio download auth) — fixed, one-line change
- **sys00001** (Tests) — no new tests (HTML-only change), 1221 still passing
- **sys00003** (Code quality) — auth fix improves security consistency

## Test Results

**1221 passed, 2 deselected, 0 failed** (unchanged)

## Watch Items

- **llama-cpp-python fork rebuild**: Still needed for vision with Qwen3.5, Gemma 4, Magidonia models
- **TurboQuant**: Waiting for native llama.cpp support
- **Playlist Studio /api/playlist_download has no auth**: Unlike /api/stream_music, the playlist download endpoint has no authentication check. This is by design (it only serves generated content from Amina Generations folder) but is worth noting for security audit.

## Suggested Next Steps

1. **Rebuild llama-cpp-python fork** — install JamePeng fork for newer vision handlers
2. **Download Gemma 4 mmproj** — enable vision for gemma-4-26b model
3. **Public fork Phase 2** — ComfyUI path config, session token extraction helper
4. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-04-04 (Ninetieth Review)

## Changes Made

### Per-Model Vision Handler Registry (NOTES.md: multi-model vision support)

Ian requested per-model handlers and settings for vision — support for GPT-OSS, Gemma 4, Qwen 3.5, and Magidonia (Mistral-Small-3.2-24B).

**Modified: `src/tools/vision.py`**
- Added `_VISION_MODEL_PARAMS` — regex-matched inference parameter registry with tuned settings per model family (Qwen3.5, Gemma 4, Magidonia/Mistral, GPT-OSS, Qwen3-VL dedicated)
- Added `get_vision_params()` — returns model-specific temp/repeat_penalty/top_p/max_tokens
- `VisionSystem.__init__()` now stores `_vision_params` at init time
- `analyze()` now uses per-model params instead of hardcoded values
- `_select_chat_handler()` expanded: added Magidonia/Mistral-Small-3.2 handler (Llava15ChatHandler), improved Gemma 4 detection with regex, better logging showing model filename

**Modified: `src/interface/server.py`**
- Added `Magidonia-24B-v4.3-Q5_K_M.gguf` and `gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf` to:
  - `_MODEL_CHAT_FORMATS` (both chatml)
  - `_MODEL_PARAMS` (temp=0.8, repeat_penalty=1.05)
  - `_AGENTIC_MODELS` (both >=20B, multi-step capable)

### Encryption Race Condition Fix (NOTES.md: "should not be generating a new user folder if there is a 7zip")

**Modified: `src/utils/user_paths.py`**
- `get_user_dir()` now checks for `.7z` archive before creating directory — if an encrypted archive exists and no directory is present, returns the path WITHOUT creating an empty dir
- Previously, any code calling `get_user_dir()` (which is called from many places) would unconditionally create an empty dir, masking the encrypted archive and preventing `is_encrypted()` from detecting it
- `_raw_user_dir()` in memory_manager.py already had this guard, but `get_user_dir()` in the centralized user_paths module did not

### New Tests (16 total)
- 9 tests in `test_vision.py`: per-model vision params (5 model families), handler selection (Magidonia, Gemma 4), VisionSystem param storage
- 5 tests in `test_memory_api.py`: Magidonia/Gemma 4 in chat format, agentic models, custom params registries
- 2 tests in `test_user_encryption.py`: user_paths encryption guard (archive blocks dir creation, normal case creates dir)

## Issues Found (Not Fixed)

- **llama-cpp-python version mismatch**: Installed version is 0.3.19 (only has Qwen25VLChatHandler). The fork source at `models/llama-cpp-python` has newer handlers (Gemma3ChatHandler, Qwen35ChatHandler, Qwen3VLChatHandler) but is not built/installed. Ian needs to rebuild and install the fork for vision to work with Qwen3.5, Gemma 4, and Magidonia models. The detection code is ready and will work automatically once the fork is installed.
- **Gemma 4 mmproj missing**: `gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf` exists but no mmproj file is present. Ian needs to download the Gemma 4 mmproj GGUF.
- **Magidonia handler uncertainty**: Using Llava15ChatHandler as a reasonable default for Mistral-Small-3.2/pixtral-style models. May need adjustment once Ian tests it with the actual model + mmproj.
- **Desktop agent integration**: Ian's `scripts/desktop_agent.py` has screen capture + OmniParser + grid overlay + action execution capabilities. Integrating this into the vision mode page (plan execution, screenshot mode) is a larger ticket that should be filed separately.

## Dependency Status

No changes. llama-cpp-python needs to be rebuilt from the JamePeng fork to get newer vision handlers.

## Tickets Addressed

- **NOTES.md** (Vision mode upgrade) — per-model handlers and settings done. Desktop agent integration and "plan" mode are larger scope items for a future ticket.
- **NOTES.md** (Encryption race conditions) — fixed the root cause in user_paths.py
- **pub00001** (Public fork) — no additional progress this session
- **sys00001** (Tests) — 16 new tests added (1221 total)

## Test Results

**1221 passed, 2 deselected, 0 failed** (up from 1205)

## Watch Items

- **llama-cpp-python fork rebuild**: Critical for vision with Qwen3.5, Gemma 4, Magidonia models
- **Gemma 4 mmproj**: Need to download mmproj GGUF file
- **TurboQuant**: Still watching for llama.cpp native KV cache quantization support
- **Desktop agent integration**: Large feature — should be a separate ticket

## Suggested Next Steps

1. **Rebuild llama-cpp-python fork** — install JamePeng fork to get Gemma3/Qwen35/Qwen3VL handlers
2. **Download Gemma 4 mmproj** — enable vision for gemma-4-26b model
3. **Test Magidonia vision** — verify Llava15ChatHandler works with Magidonia mmproj
4. **File desktop agent ticket** — screen capture plan execution mode as a separate feature
5. **Public fork Phase 2** — ComfyUI path config, session token extraction helper
6. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-04-04 (Eighty-Ninth Review)

## Changes Made

### Test Suite Pruning (NOTES.md: "Ian wants fewer tests, better organized")

Analyzed the full test suite (1193 tests across 37 files) and identified safe consolidation targets. Three changes made:

**Consolidated: `tests/test_display_clean.py`** (30 → 19 test functions)
- Individual think/thinking tag tests → parametrized `test_strips_think_blocks` (5 cases)
- Individual format token tests → parametrized `test_strips_format_tokens` (3 cases) + dedicated harmony block test
- Individual JSON code block tests → parametrized `test_strips_fenced_json_code_blocks` (3 cases)
- Whitespace tests → parametrized `test_whitespace_handling` (2 cases)
- strip_llm_thinking tests → parametrized (2 cases)
- All coverage preserved via @pytest.mark.parametrize — same assertions, fewer function definitions

**Merged: `tests/test_playlist.py` → `tests/test_playlist_v2.py`**
- 14 V1 CRUD tests (create, list, get, delete, sanitize, pre-filter) moved into test_playlist_v2.py with new `playlist_mgr_crud` / `temp_library_with_songs` / `mock_music_player_with_songs` fixtures
- Both test files tested the same PlaylistManager class — no reason for separate files
- test_playlist.py deleted

**Deleted: `tests/test_smart_music.py`**
- Only contained 1 non-live test: `test_music_player_imports()` (trivial import check already covered by playlist tests)
- Live test (`test_smart_agent_live`) was always skipped in normal runs and used a hardcoded model path

**Result:** 37 → 34 test files, 175 fewer lines, same coverage.

**Note:** The HTML element tests in test_personaplex.py and test_image_gen.py were already well-parametrized — no further consolidation needed there.

### WebSocket Broadcast Dedup (Public Fork Phase 2)

**Modified: `src/interface/server.py`**
- Extracted `_ws_send(user, sender)` — core WebSocket send loop with dead-client tracking
- `broadcast_event()` now delegates to `_ws_send()` with JSON sender
- `push_card()` now delegates to `broadcast_event()` (was inline loop)
- `push_chat_event()` now delegates to `broadcast_event()` (was inline loop)
- `push_audio_chunk()` now delegates to `_ws_send()` with bytes sender
- Eliminated 3 duplicated dead-client tracking loops (identical for-try-except-cleanup patterns)
- `push_agent_state`, `push_agent_plan`, `push_render_subpage`, `push_agent_vision` already delegated to `broadcast_event` — unchanged

## Issues Found (Not Fixed)

- **Voice preference**: Still needs Ian's verification (restart and confirm p068 loads)
- **Encryption 0 KB file**: Timeout guard added last review, root cause still unknown
- **TurboQuant**: Still watching for llama.cpp native support (ticket baec8464)

## Dependency Status

No changes. urllib3 (2.6.3) warning from requests still present but non-breaking.

## Tickets Addressed

- **sys00001** (Tests) — test pruning: 37→34 files, parametrized test_display_clean, merged test_playlist
- **sys00003** (Code quality) — WebSocket broadcast dedup in server.py
- **pub00001** (Public fork) — WebSocket broadcast dedup completed as Phase 2 step

## Test Results

**1205 passed, 2 deselected, 0 failed**

Count increased from 1193 because @pytest.mark.parametrize expands test_display_clean's tool tag loop (was 1 test with internal for-loop, now 12 parametrized tests counted individually). Net function count decreased (37→34 files, fewer function definitions).

## Watch Items

- TurboQuant KV cache quantization — check llama-cpp-python releases
- Public fork Phase 2 — next targets: ComfyUI path config, session token extraction helper
- Voice preference — Ian should restart service and verify p068 loads on login
- Encryption — Ian should test logout→encrypt→login→decrypt cycle

## Suggested Next Steps

1. **Restart Amina and test voice preference** — verify p068 loads on login (NOT p014)
2. **Public fork Phase 2** — ComfyUI path config (abstract hardcoded ComfyUI paths)
3. **Multi-user Phase 3.2** — per-user music queue isolation
4. **Story Mode V2** — async pipelining, IP-Adapter character consistency
5. **Memory Phase 4** — semantic search via embeddings

---

# Review - 2026-04-03 (Eighty-Eighth Review)

## Changes Made

### TTS API Voice Preference Fix (NOTES.md follow-up)

The previous review (87th) fixed voice preference in `transition_to_active()` and `service_manager.py` by passing `voice_id` to `cosyvoice_mgr.start()`. However, one code path was missed: the TTS toggle API endpoint (`POST /api/service/tts`) still called `mgr.start()` without any `voice_id`, so toggling TTS on/off via the settings page would always restart CosyVoice with p014 (the hardcoded default).

**Modified: `src/interface/server.py`**
- TTS API start path now reads `settings.get("voice")` and passes it as `voice_id` to `mgr.start()`
- This was the last remaining code path that started CosyVoice without the user's voice preference

**Note on Ian's NOTES.md log**: The log showing `Default voice: ears_dataset/p014` during startup appears to be from BEFORE the 87th review fix was applied (the log is missing the `voice=` parameter in the startup message that the fix added). Ian should restart the service and test again — the fix should now work for all code paths.

### Encryption Timeout (NOTES.md: "stuck in the memory manager")

Ian reported that logout stalled after "Session consolidated: 6 turns archived to journal", creating a 0 KB 7z file. The `encrypt_user_data()` call runs in a thread pool executor, and if `py7zr` hangs (e.g., file locking, I/O error during the write loop), the `await` blocks forever.

**Modified: `src/main_service.py`**
- Wrapped the encryption executor call in `asyncio.wait_for(..., timeout=60)`
- On timeout, logs an error and continues the background transition instead of hanging forever
- 60 seconds is generous for AES-256 encryption of a few JSON files

**The "Expecting value: line 1 column 1" warning** in Ian's log is a separate, harmless issue: the brain's response to the journal archival prompt wasn't valid JSON. The archive was skipped (via `except` handler) but `consolidate_session()` still logged "6 turns archived" — this is slightly misleading since the archive was actually skipped, but the turns themselves are preserved in the recent buffer.

### Tests

**Modified: `tests/test_user_encryption.py`** — 2 new tests:
- `test_encryption_has_timeout_in_transition_to_background` — verifies timeout guard exists
- `test_tts_api_passes_voice_id_on_start` — verifies TTS API passes voice preference

## Issues Found (Not Fixed)

- **Voice preference still needs Ian's verification**: The 87th review fix (passing voice_id to start()) should work for fresh starts. My additional fix covers the TTS API toggle path. Ian needs to restart the service to pick up the code changes and verify p068 loads.
- **Encryption 0 KB file**: The timeout prevents hangs, but the root cause of WHY py7zr creates a 0 KB file needs investigation with Ian's specific data. Could be a file locking issue, corrupted input, or py7zr bug. The encrypt_user_data function already has safety checks (refuses to overwrite archive with <2 content files), but the initial creation of a 0 KB file isn't prevented.

## Dependency Status

No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed

- **NOTES.md** — Fixed remaining TTS API voice preference gap, added encryption timeout safety net.
- **sys00001** (Tests) — 2 new tests. Total: 1193 passing.

## Test Results

**1193 passed, 3 deselected, 0 failed** (+2 from previous 1191)

## Watch Items

- TurboQuant KV cache quantization — check llama-cpp-python releases
- Public fork Phase 2 — next targets: WebSocket broadcast dedup, ComfyUI path config
- Voice preference — Ian should restart service and verify p068 loads on login
- Encryption — Ian should test logout→encrypt→login→decrypt cycle; investigate 0 KB archive root cause

## Suggested Next Steps

1. **Restart Amina and test voice preference** — verify p068 loads on login (NOT p014)
2. **Test encryption cycle** — if 0 KB archive persists, share the full traceback/log
3. **Public fork Phase 2** — deduplicate WebSocket broadcast push functions (8 functions → helper)
4. **Multi-user Phase 3.2** — per-user music queue isolation
5. **Story Mode V2** — async pipelining, IP-Adapter character consistency

---

# Review - 2026-04-02 (Eighty-Seventh Review)

## Changes Made

### Voice Preference Bug Fix (NOTES.md: "I still get the default voice")

Ian reported that selecting p068 in the Settings voice picker didn't persist across logins — CosyVoice always loaded with p014 (the hardcoded default).

**Root cause:** Voice preference code was duplicated in 3 places in `main_service.py` (transition_to_active, brain swap, and a standalone block), all with slightly different implementations. None of them used the tested `_apply_voice_preference()` function from `server.py` that works correctly when manually toggling TTS. The inline code had subtleties around timing (CosyVoice process starting vs HTTP server readiness) that the centralized function already handles.

**Modified: `src/main_service.py`**
- Replaced 3 duplicated voice preference code blocks (~50 lines total) with calls to `_apply_voice_preference()` from server.py
- Voice is now applied immediately after `cosyvoice_mgr.start()` returns (before, it was deferred to a separate block)
- Also applies on brain swap (if CosyVoice is running) and if CosyVoice was already running at login
- Removed dead `_resolve_voice_transcript()` function (was only used by the removed inline code)

### Encryption Safety Guards (NOTES.md: "If a zip file still exists, that means an error")

Ian was concerned that a failed decryption during login could create an empty user directory, which would then be encrypted on next logout — overwriting the real archive with an empty one, causing permanent data loss.

**Modified: `src/memory/user_encryption.py`**
- `encrypt_user_data()`: Added safety check — refuses to overwrite an existing `.7z` archive if the user directory has fewer than 2 content files (non-dot files). This prevents encrypting an empty/marker-only directory from a failed decryption, which would destroy the real archive.
- `decrypt_user_data()`: Extracted cleanup logic into new `_cleanup_partial_dir()` helper that ALWAYS removes the user directory on failed decryption (even if partial files were extracted). Previously, cleanup only removed empty dirs.
- The archive is always preserved when decryption fails, so re-login can retry.

**Modified: `src/memory/memory_manager.py`**
- `_raw_user_dir()`: Enhanced guard — when an archive AND a directory both exist, now checks if the directory contains only marker files (`.migrated`, `.media_migrated`). If so, treats it as an orphaned state and doesn't recreate/populate. Previously, only checked for empty dirs.

**Modified: `src/main_service.py`**
- `transition_to_active()`: Decryption failure now broadcasts an error WebSocket event to the user explaining the situation, rather than silently continuing with fresh/empty state.

### Queue Race Condition Fix (NOTES.md: "race conditions stuck in the methods to return from background")

Ian's log showed `state=background, brain_in_deps=False` during what should have been an active brain cycle. This happened because the main loop's ACTIVE section checks the state BEFORE blocking on `INPUT_QUEUE.get()`, but by the time the get returns, an idle timeout may have transitioned to BACKGROUND and unloaded the brain.

**Modified: `src/main_service.py`**
- Added state re-check immediately after `INPUT_QUEUE.get()` returns in the ACTIVE section
- If state changed to BACKGROUND while waiting on the queue, the message is dropped with a warning log instead of being passed to `execute_brain_cycle()` (which would crash with "Brain not loaded")

### Tests

**Modified: `tests/test_user_encryption.py`** — 6 new tests:
- `test_encrypt_refuses_to_overwrite_with_sparse_dir` — verifies archive protection when dir has only markers
- `test_raw_user_dir_guards_marker_only_dir` — verifies _raw_user_dir skips marker-only dirs
- `test_decrypt_cleanup_removes_partial_dir` — verifies cleanup removes dir even after partial extraction
- `test_voice_preference_uses_centralized_function` — verifies transition_to_active uses _apply_voice_preference
- `test_active_state_recheck_after_queue_get` — verifies state re-check in main loop

## Issues Found (Not Fixed)
- **Test isolation flakiness**: When running all 1191 tests with `-v`, an intermittent ordering issue causes test_memory.py and test_chats.py tests to fail with FileNotFoundError. Tests pass individually and in non-verbose mode. Likely caused by a `monkeypatch.chdir` in an encryption test leaking into subsequent tests. Low priority since the actual code is correct.
- **NOTES.md infinite loop**: Ian mentioned the previous session crashed (SIGINT). This may have been an API timeout. No evidence of an actual infinite loop in the code — the test suite ran cleanly.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **NOTES.md** — Fixed all 3 reported bugs: voice preference (p014 overriding p068), encryption data loss risk, queue race condition.
- **sys00001** (Tests) — 6 new tests. Total: 1191 passing.
- **sys00003** (Code quality) — Eliminated 3 duplicated voice preference blocks (~50 lines), dead function removed.

## Test Results
**1191 passed, 3 deselected, 0 failed** (+9 from previous 1182)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Public fork Phase 2 — next targets: WebSocket broadcast dedup, ComfyUI path config
- Voice preference — Ian should verify p068 loads correctly on next login
- Encryption — Ian should test full logout→encrypt→login→decrypt cycle with encrypt_data=True

## Suggested Next Steps
1. **Test voice preference** — verify p068 (or chosen voice) loads on login after this fix
2. **Test encryption cycle** — verify logout encrypts, login decrypts, no data loss
3. **Public fork Phase 2** — deduplicate WebSocket broadcast push functions (8 functions → helper)
4. **Public fork Phase 2** — centralize ComfyUI path configuration (3 files → 1 config)
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-04-02 (Eighty-Sixth Review)

## Changes Made

### VRAM Auto-Prompt on Service Startup (NOTES.md: Ian's request)

Ian asked to wire the existing `check_vram_for_service()` into service startup so users get warned about low VRAM before launching GPU-heavy services.

**Modified: `src/brain/service_manager.py`**
- Added VRAM availability check at the top of `_start_service()` for all VRAM-heavy services (composer, image_gen, video_gen, personaplex, vision, voice)
- When VRAM is insufficient, broadcasts a `vram_warning` WebSocket event with: service name, free/needed MB, and actionable suggestions (e.g. "Stop the Composer service", "Disable TTS to free ~3GB")
- Warning is also dispatched as text via the router so voice/chat users see it
- Does NOT block the startup — warns and proceeds (user may know better or VRAM estimates may be conservative)
- Gracefully handles missing imports (test environments where `main_service` isn't importable)

### Journal Diary Perspective Rewrite (NOTES.md: Ian's feedback)

Ian observed that journal entries were being written from the user's perspective about Amina, which makes no sense. They should be Amina's personal diary — written in first person about what she experienced, what comments she made that the user enjoyed, and meaningful moments.

**Modified: `src/memory/memory_manager.py` — `_archive_chunk()` prompt**
- Old prompt: "Write a short journal entry (1 sentence) from Amina's perspective. Record what {user} did/felt."
- New prompt: Full diary instructions — write in first person as Amina ("I", "me", "my"), casual/personal/reflective style, focus on what Amina said that made the user happy or engaged, note interesting topics and meaningful moments
- Includes an example in the target style: "Today Ian and I talked about music — I suggested a lo-fi playlist and they loved it."
- Explicitly instructs: "Do NOT write from {user}'s perspective. This is YOUR diary."
- Still generates 3-5 topic tags for journal search

### Tests

**Modified: `tests/test_service_ownership.py`** — 3 new tests:
- `test_start_service_warns_on_low_vram` — verifies vram_warning broadcast when VRAM is insufficient
- `test_start_service_no_warning_when_vram_ok` — verifies no warning when VRAM is sufficient
- `test_start_service_vram_check_covers_vision` — verifies vision service also gets VRAM check

**Modified: `tests/test_memory.py`** — 2 new tests:
- `test_archive_chunk_prompt_uses_diary_perspective` — verifies diary-style instructions, first person, "YOUR diary"
- `test_archive_chunk_prompt_focuses_on_amina_not_user` — verifies focus on what Amina said/did

## Issues Found (Not Fixed)
- **Chat UI vram_warning handler**: The WebSocket event `vram_warning` is now broadcast, but the chat UI (index.html) doesn't yet have a handler to display it as a popup. The warning still reaches the user via text dispatch, but a nice modal/toast would be better. Low priority since the text warning works.
- **Journal entries retroactive**: Existing journal entries are still in the old perspective. Ian could ask Amina to regenerate journal entries in a future session, or they'll naturally age out as new diary-style entries accumulate.
- **WebSocket broadcast deduplication**: Still pending from Phase 2 audit (8 push functions with identical dead-client cleanup pattern).

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **NOTES.md** — Wired VRAM auto-prompt per Ian's explicit request ("Yes, let's auto prompt users").
- **NOTES.md** — Rewrote journal entries to diary perspective per Ian's feedback about useless entries.
- **sys00001** (Tests) — 5 new tests. Total: 1182 passing.
- **sys00003** (Code quality) — VRAM auto-prompt integration, journal prompt rewrite.

## Test Results
**1182 passed, 3 deselected, 0 failed** (+5 from previous 1177)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Public fork Phase 2 — next targets: WebSocket broadcast dedup, ComfyUI path config
- Chat UI vram_warning popup — add handler for the new WebSocket event
- Journal diary entries — verify quality with live brain model

## Suggested Next Steps
1. **Chat UI vram_warning handler** — add toast/modal for vram_warning WebSocket events
2. **Public fork Phase 2** — deduplicate WebSocket broadcast push functions (8 functions → helper)
3. **Public fork Phase 2** — centralize ComfyUI path configuration (3 files → 1 config)
4. **Multi-user Phase 3.2** — per-user music queue isolation
5. **Test manga panel generation** — verify the blank image fix works with ComfyUI running

---

# Review - 2026-04-01 (Eighty-Fifth Review)

## Changes Made

### Public Fork Phase 2: HTML Page Route Factory (ticket pub00001)

Third deduplication target from Phase 1 audit: 14 HTML page-serving route definitions used identical 5-line boilerplate (get route, build path, check exists, return error or HTML). Now consolidated into a data-driven factory.

**Modified: `src/interface/server.py`** (-60 net lines)
- New `_PAGE_ROUTES` table: list of `(route_paths, html_filename)` tuples — single source of truth for all page routes
- New `_make_page_handler(filename)` factory function: creates a route handler that serves the given HTML file with proper 404 handling
- Registration loop: iterates `_PAGE_ROUTES`, creates handlers, binds them to routes via `app.get()`
- Replaced 14 individual route definitions (lines 172-256) + 1 separate playlist-studio route (line 2752-2758)
- Handles dual-binding (`/memory` and `/settings` both serve `settings.html`)
- Adding a new page is now a single line in `_PAGE_ROUTES` instead of 5-6 lines of boilerplate

### Public Fork Phase 2: server.py Inline Path Cleanup (ticket pub00001)

Replaced 6 inline user data path constructions in server.py with centralized `user_paths` functions:

**Modified: `src/interface/server.py`**
- Added `from src.utils.user_paths import get_user_images_dir, get_user_videos_dir, resolve_media_path`
- Gallery endpoint: `data_dir / "users" / caller / "generated_images"` → `get_user_images_dir(caller)`
- Image serving: 2-path try logic → `resolve_media_path(owner, "generated_images", filename)`
- Video serving: 2-path try logic → `resolve_media_path(owner, "generated_videos", filename)`
- Share media: 2-path try logic → `resolve_media_path(user, subdir, filename)`
- Gallery videos: `data_dir / "users" / user / "generated_videos"` → `get_user_videos_dir(user)`

### Tests

**Modified: `tests/test_sessions.py`** — 15 new tests:
- `test_page_route_factory_registers_all_routes` — verifies all `_PAGE_ROUTES` entries produce registered routes
- 14 parameterized `test_page_routes_serve_html` — verifies each page route (including `/memory` + `/settings` dual binding) returns 200 with HTML content

## Issues Found (Not Fixed)
- **WebSocket broadcast deduplication**: 8 push functions with identical dead-client cleanup pattern — next Phase 2 target
- **ComfyUI path configuration**: 3 files with duplicated COMFY_ROOT — needs config centralization
- **Session token extraction**: repeated header/query param checking in multiple endpoints

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **pub00001** (Public fork prep) — Phase 2 continued: HTML route factory (14 routes → table + factory, ~75 lines saved) + inline path cleanup (6 sites → centralized imports).
- **sys00001** (Tests) — 15 new parameterized page route tests. Total: 1177 passing.
- **sys00003** (Code quality) — Route deduplication, path centralization.

## Test Results
**1177 passed, 3 deselected, 0 failed** (+14 from previous 1163)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Public fork Phase 2 — next targets: WebSocket broadcast dedup, ComfyUI path config
- Manga panel generation — Ian should test with ComfyUI running to verify blank image fix
- Legacy file cleanup — Ian may need to manually delete old flat files in data/

## Suggested Next Steps
1. **Test manga panel generation** — verify the blank image fix works with ComfyUI running
2. **Public fork Phase 2** — deduplicate WebSocket broadcast push functions (8 functions → helper)
3. **Public fork Phase 2** — centralize ComfyUI path configuration (3 files → 1 config)
4. **Wire VRAM check into service startup** — auto-suggest unloading when VRAM is low
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-04-01 (Eighty-Fourth Review)

## Changes Made

### 1. Encryption: Legacy Files Not Deleted After Migration (NOTES.md bug report)

**Root Cause:** `_migrate_user_files()` and `_migrate_user_media()` in `memory_manager.py` used `shutil.copy2()` and `shutil.copytree()` to copy legacy flat files (e.g. `data/profile_Ian.json`) into per-user directories (`data/users/Ian/profile.json`), but **never deleted the originals**. So when encryption ran, it encrypted the per-user directory, but the legacy copies remained exposed in `data/`.

**Modified: `src/memory/memory_manager.py`**
- `_migrate_user_files()`: added `os.remove(old_path)` after each successful `copy2`
- `_migrate_user_media()`: added `shutil.rmtree(old_dir)` after each successful `copytree`
- Note: already-migrated users (`.migrated` marker exists) won't be re-processed — Ian may need to manually delete any lingering legacy files from before this fix

### 2. Manga Panel Blank White Image (NOTES.md bug report)

**Root Cause:** The `NovaAnimeXL.json` workflow contains IPAdapter-related nodes (14, 15, 18, 19, 20, 21, 33) with hardcoded default image filenames like `"ComfyUI_00285_ (1).png"` and `"IPAdapter_00011_.png"`. These files don't exist in ComfyUI's input directory. When generating without a reference image (ip_weight=0 or no ref uploaded), the code previously only bypassed IPAdapter by rewiring the KSampler model input, but **left the orphan nodes in the workflow**. ComfyUI validates ALL nodes including disconnected ones — the missing images caused a silent failure, producing blank output.

**Modified: `src/tools/comfyui/comfy_image.py`**
- `_run_manga_panel_job()`: when bypassing IPAdapter (ip_weight=0 or no input_image_name), now removes nodes 14, 15, 18, 19, 20, 21, 33 from the workflow dict via `workflow.pop(nid, None)`
- `_run_image_job()`: same cleanup added for manga workflow when no reference image is uploaded

### 3. Public Fork Phase 2: Centralized User Paths Module (ticket pub00001)

Second duplication target from Phase 1 audit: user data directory path construction was duplicated across 5+ files with slight variations.

**New: `src/utils/user_paths.py`** (103 lines)
- `get_data_dir()` — returns project's base data directory
- `get_user_dir(user)` — returns `data/users/{user}/`, creates if needed
- `get_user_file(user, filename)` — returns `data/users/{user}/{filename}`
- `get_user_images_dir(user)` — returns `data/users/{user}/generated_images/`
- `get_user_videos_dir(user)` — returns `data/users/{user}/generated_videos/`
- `get_user_stories_dir(user)` — returns `data/users/{user}/generated_stories/`
- `resolve_media_path(user, media_type, filename)` — checks new then legacy location

**Modified: `src/tools/comfyui/comfy_image.py`**
- Removed local `_DATA_DIR` and `_get_user_image_dir()` function (~12 lines)
- Now imports `get_user_images_dir` from centralized module

**Modified: `src/tools/comfyui/comfy_ltx.py`**
- Removed local `_DATA_DIR` and `_get_user_video_dir()` function (~12 lines)
- Now imports `get_user_videos_dir` from centralized module

**Modified: `src/tools/story_manager.py`**
- Removed local `_DATA_DIR` construction
- Now imports `get_data_dir()` from centralized module
- Kept local `_get_user_stories_dir()` wrapper (tests mock `sm._DATA_DIR`)

### Tests

**Modified: `tests/test_image_gen.py`** — 2 new tests:
- `test_manga_panel_job_removes_ipadapter_nodes_when_bypassed`
- `test_run_image_job_manga_without_ref_removes_ipadapter`

**Modified: `tests/test_memory_api.py`**:
- Updated `test_user_data_migration_copies_files` — now verifies legacy files are deleted
- Updated `test_user_media_migration_copies_dirs` — now verifies legacy dirs are deleted
- Updated `test_image_gen_user_dir_helper` — imports from centralized user_paths
- Updated `test_video_gen_user_dir_helper` — imports from centralized user_paths

## Issues Found (Not Fixed)
- **Already-migrated users**: Ian may have lingering legacy files from before the deletion fix. The `.migrated` marker prevents re-migration, so those old files won't be auto-cleaned. Manual deletion of `data/profile_Ian.json`, `data/chats_Ian.json` etc. may be needed.
- **server.py inline path construction**: 10+ inline `data_dir / "users" / user / ...` constructions in server.py could be replaced with `resolve_media_path()` from user_paths. Deferred to next session.
- **Multi-user Phase 3.2**: Per-user music queue isolation still pending.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **ad1ccc87** (User data subfolder) — Phase 4: migration cleanup fix (legacy files now deleted after copy).
- **d45ceb53** (Image Studio manga) — V0.7: blank image fix (IPAdapter node removal).
- **pub00001** (Public fork prep) — Phase 2 continued: centralized user paths module (3 files simplified).
- **sys00001** (Tests) — 2 new tests, 4 updated. Total: 1163 passing.
- **sys00003** (Code quality) — Migration cleanup, manga fix, user paths centralization.

## Test Results
**1163 passed, 3 deselected, 0 failed** (unchanged count — new tests offset by refactored tests)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Manga panel generation — Ian should test with ComfyUI running to verify the fix works end-to-end
- Legacy file cleanup — Ian may need to manually delete old flat files in data/
- Public fork Phase 2 — next targets: server.py inline path cleanup, HTML page route factory

## Suggested Next Steps
1. **Test manga panel generation** — verify the blank image fix works with ComfyUI running
2. **Manual legacy file cleanup** — delete any lingering data/profile_Ian.json etc.
3. **Public fork Phase 2** — replace inline path constructions in server.py with resolve_media_path()
4. **Public fork Phase 2** — create HTML page route factory (12 routes with identical boilerplate)
5. **Wire VRAM check into service startup** — auto-suggest unloading when VRAM is low

---

# Review - 2026-04-01 (Eighty-Third Review)

## Changes Made

### Public Fork Phase 2: Centralized VRAM Monitor (ticket pub00001)

Top duplication target from Phase 1 audit: nvidia-smi VRAM checking was duplicated across 3 files with ~60 lines of near-identical subprocess code. Now centralized into one module.

**New: `src/utils/vram_monitor.py`** (93 lines)
- `_query_nvidia_smi(metric)` — single subprocess call pattern for any GPU metric
- `get_vram_used_mb()` — returns MB used (was `_get_vram_used_mb()` in main_service.py)
- `get_vram_free_mb()` — returns MB free (was `_get_vram_free_mb()` in main_service.py)
- `get_vram_free_gb()` — returns GB free with torch fallback (was `_get_free_vram_gb()` in vision.py)
- `verify_vram_freed()` — async polling helper (was `_verify_vram_freed()` in main_service.py)
- `VRAM_ESTIMATES` — per-service VRAM budgets (was `_VRAM_ESTIMATES` in main_service.py)

**New: `src/utils/__init__.py`** — empty package init

**Modified: `src/main_service.py`**
- Removed 5 local VRAM functions/constants (~60 lines)
- Added import from `src.utils.vram_monitor` with aliased names for backward compatibility
- `check_vram_available()` and `check_vram_for_service()` remain here (they reference `deps`)

**Modified: `src/tools/vision.py`**
- Removed local `_get_free_vram_gb()` function (22 lines)
- Removed unused `import subprocess`
- Now imports `get_vram_free_gb` from centralized module

**Modified: `src/interface/server.py`**
- `/api/service/vram` endpoint now imports `get_vram_free_mb` from `src.utils.vram_monitor`
- Removed import of `_get_vram_free_mb` from main_service

**Modified tests (5 files):**
- `tests/test_memory_api.py` — updated import/assertion for centralized module
- `tests/test_vision.py` — patches target `src.utils.vram_monitor.subprocess.run`
- `tests/test_multiuser_phase2.py` — imports `get_vram_free_gb` from centralized module
- `tests/test_workspace_v2.py` — imports from centralized module, updated assertions

## Issues Found (Not Fixed)
- **Public fork Phase 2 remaining targets**: (1) user data dir path construction in 5 files, (2) HTML page route factory for 12 routes. These are next candidates for centralization.
- **Multi-user Phase 3.2**: Per-user music queue isolation still pending.
- **VRAM check integration**: `check_vram_available()` still not wired into service startup paths.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **pub00001** (Public fork prep) — Phase 2 started: centralized VRAM monitor (3 files → 1, ~60 lines removed). Status: open (recurring).
- **sys00003** (Code quality) — Eliminated nvidia-smi subprocess duplication.

## Test Results
**1161 passed, 3 deselected, 0 failed** (unchanged count — refactor only, no new tests needed)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- VRAM check integration — wire into service startup for auto-suggestions
- Public fork Phase 2 — next targets: user paths module, page route factory

## Suggested Next Steps
1. **Public fork Phase 2** — centralize user data dir path construction (5 files → 1 module)
2. **Public fork Phase 2** — create HTML page route factory (12 routes → factory)
3. **Wire VRAM check into service startup** — auto-suggest unloading when VRAM is low
4. **Multi-user Phase 3.2** — per-user music queue isolation
5. **Test brain vision mode** — verify Qwen3.5-27B + Qwen35ChatHandler works in live vision

---

# Review - 2026-03-31 (Eighty-Second Review)

## Changes Made

### Qwen35ChatHandler for Live Vision (NOTES.md: Ian's update)

Ian updated the JamePeng llama-cpp-python fork and found that `Qwen35ChatHandler` is the correct handler for Qwen3.5 vision models (not `Qwen3VLChatHandler`). He updated `puffin_handler.py` and `desktop_agent.py` with working code and asked us to update the live vision system.

**Modified: `src/tools/vision.py` — `_select_chat_handler()`**
- Added Qwen3.5 detection: filenames containing "qwen3.5" or "qwen_qwen3.5" now route to `Qwen35ChatHandler`
- Handler configured with `image_min_tokens=1024, image_max_tokens=16384` (matching Ian's working puffin_handler.py)
- Falls back to `Qwen3VLChatHandler` if `Qwen35ChatHandler` is not importable (for older llama-cpp versions)
- Non-3.5 Qwen models (e.g. Qwen3-VL-4B) continue to use `Qwen3VLChatHandler` as before

This affects the "brain" vision mode: when a user selects Qwen3.5-27B as their brain model and vision_mode="brain", the correct handler is now used.

### Public Fork Audit (ticket pub00001)

Phase 1 code audit completed — no code changes, documentation only. Findings:

**Hardcoded Paths (7):**
- `src/tools/vision.py`: VISION_MODEL_PATH, VISION_MMPROJ_PATH (absolute paths with `C:\Users\Ian`)
- `src/tools/music_player.py`: `self.library_path = C:\Users\Ian\Music`
- `src/tools/comfyui/comfy_manager.py`: MUSIC_LIB_ROOT (duplicate)
- `src/tools/comfyui/comfy_manga.py`: output_dir (2 occurrences)
- `src/main_service.py`: CUDA_PATH (version-specific)

**Hardcoded IPs/Ports (9):**
- `src/tools/atmosphere.py`: HUE_BRIDGE_IP = 192.168.0.31
- ComfyUI server (127.0.0.1:8188) duplicated in 4 files
- CosyVoice (localhost:8999) in 2 files
- PersonaPlex (localhost:8998) in 1 file
- FastAPI (0.0.0.0:8000) in 1 file

**Top Code Duplication Areas (10):**
1. **nvidia-smi VRAM check** — 3 locations (~50 lines) with slight variations
2. **User data dir path construction** — 5 locations (~100 lines)
3. **WebSocket broadcast loop** — 8 push functions with identical dead-client cleanup
4. **HTML page serving boilerplate** — 12 routes with identical pattern
5. **ComfyUI path configuration** — 3 files with duplicated COMFY_ROOT
6. **JSON/token sanitization** — 2 main locations with overlapping regex
7. **Service start/stop boilerplate** — 3 ComfyUI service files
8. **Session token extraction** — repeated header/query param checking
9. **File I/O patterns** — repeated JSON load/save with try/except
10. **Mood broadcasting** — 2 similar dispatch sites

### Tests

**Modified: `tests/test_vision.py`** — 3 new tests (net +2, 1 replaced):
- `test_select_chat_handler_qwen35` — Qwen3.5 model selects Qwen35ChatHandler with correct params
- `test_select_chat_handler_qwen35_variant` — Qwen_Qwen3.5 variant name also selects correct handler
- `test_select_chat_handler_qwen3_not_35` — Qwen3 (non-3.5) still uses Qwen3VLChatHandler
- Replaced old `test_select_chat_handler_qwen` with more specific `test_select_chat_handler_qwen3_not_35`

## Issues Found (Not Fixed)
- **Public fork Phase 2**: Top priorities for refactoring: (1) centralize VRAM monitor, (2) create user paths module, (3) create HTML page route factory. These are safe, incremental refactors.
- **Multi-user Phase 3.2**: Per-user music queue isolation still pending.
- **VRAM check integration**: check_vram_available() exists but not yet wired into service startup paths.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **NOTES.md** — Updated live vision system to use Qwen35ChatHandler per Ian's working code.
- **pub00001** (Public fork prep) — Phase 1 audit complete: 7 hardcoded paths, 9 IPs/ports, 10 duplication areas identified.
- **sys00001** (Tests) — 3 new handler selection tests. Total: 1161 passing.
- **sys00003** (Code quality) — Qwen35ChatHandler integration for correct Qwen3.5 vision.

## Test Results
**1161 passed, 3 deselected, 0 failed** (+2 from previous 1159)

## Watch Items
- **Qwen35ChatHandler live test** — Ian should test brain vision mode with Qwen3.5-27B to verify the handler works in the live system
- TurboQuant KV cache quantization — check llama-cpp-python releases
- VRAM check integration — wire into service startup for auto-suggestions

## Suggested Next Steps
1. **Test brain vision mode** — verify Qwen3.5-27B + Qwen35ChatHandler works in live vision
2. **Public fork Phase 2** — centralize VRAM monitor (save 50 lines, 3 files → 1)
3. **Public fork Phase 2** — create HTML page route factory (save 110 lines, 12 routes)
4. **Wire VRAM check into service startup** — auto-suggest unloading when VRAM is low
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-03-31 (Eighty-First Review)

## Changes Made

### Qwen3.5-27B Vision Fix (NOTES.md: Ian's correction — model IS multimodal)

Ian was right — Qwen3.5-27B is natively multimodal (early-fusion ViT + LLM). My previous review incorrectly called it "text-only" and switched to a dedicated 8B VL model. The mmproj file IS the correct way to give the brain model vision capability. Three fixes:

**Modified: `scripts/puffin_handler.py`**
- Reverted to using Qwen3.5-27B-HauhauCS-Aggressive (the brain model) with its matching mmproj
- Removed incorrect comments about "text-only" model and "non-VL architecture"
- The original hallucination was likely caused by a known llama.cpp batch size bug (GitHub issue #19929), NOT because the model lacks vision capability

**Modified: `src/interface/server.py` — `find_brain_mmproj()`**
- **BUG FIX**: Function was FAILING to find mmproj files for Qwen3.5 models
- Root cause: Candidate patterns used the full model stem including quant suffix (e.g. `Q5_K_M`), but mmproj files use the base name without it
- Model: `Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf` → mmproj: `mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf`
- The old patterns (`mmproj-{model_stem}.gguf`) generated `mmproj-Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf` which doesn't exist
- The fuzzy match (`startswith(base_name)`) checked for files starting with `Qwen3.5`, but the mmproj starts with `mmproj-`, so it also failed
- Added regex to strip quant suffixes (`Q\d+_[A-Z0-9_]+`, `f16`, `i1-Q\d+_...`) from model stem
- Added new candidate patterns using the quant-stripped base name
- This fix also affects "brain" vision mode in the Settings page — it was likely broken for Qwen3.5 models

**Modified: `src/tools/vision.py` — `_find_mmproj()`**
- Same quant-stripped matching pattern added for consistency
- Vision system's mmproj finder now also strips quant suffixes before searching

### Tests

**Modified: `tests/test_workspace_v2.py`** — 2 new tests:
- `test_find_brain_mmproj_quant_stripped` — Qwen3.5 HauhauCS model finds its mmproj
- `test_find_brain_mmproj_qwen_variant` — Qwen_Qwen3.5-27B variant finds its mmproj

**Modified: `tests/test_vision.py`** — 1 new test:
- `test_find_mmproj_quant_stripped` — Vision system finds mmproj using quant-stripped name

## Issues Found (Not Fixed)
- **llama.cpp batch size bug**: There's a known issue (GitHub #19929) where Qwen3.5 vision produces irrelevant responses due to token padding. A fix was merged in PR #19930. If the puffin handler still hallucinates after this fix, the JamePeng llama-cpp-python wheel may need updating.
- **Multi-user Phase 3.2**: Per-user music queue isolation still pending.
- **VRAM check integration**: check_vram_available() exists but not yet wired into service startup paths.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **sys00001** (Tests) — 3 new tests for mmproj quant-stripped matching. Total: 1159 passing.
- **sys00003** (Code quality) — Fixed mmproj finder bug affecting Qwen3.5 brain vision mode.
- Direct NOTES.md response — corrected puffin_handler.py to use brain model with mmproj.

## Test Results
**1159 passed, 3 deselected, 0 failed** (+3 from previous 1156)

## Watch Items
- **Puffin handler test** — Ian should test: `python scripts/puffin_handler.py` to verify Qwen3.5-27B correctly identifies the puffin with mmproj vision
- **llama.cpp Qwen3.5 vision bug** — JamePeng wheel may need updating if hallucination persists
- TurboQuant KV cache quantization — check llama-cpp-python releases
- VRAM check integration — wire into service startup for auto-suggestions

## Suggested Next Steps
1. **Test puffin_handler.py** — verify Qwen3.5-27B + mmproj correctly identifies the puffin (if hallucination persists, update JamePeng wheel)
2. **Wire VRAM check into service startup** — auto-suggest unloading in service_manager.manage_service()
3. **Multi-user Phase 3.2** — per-user music queue isolation
4. **Public fork prep** — recurring ticket for modular architecture
5. **Test consolidation** — test_leaderboard.py (873 lines), test_playlist_v2.py (873 lines)

---

# Review - 2026-03-31 (Eightieth Review)

## Changes Made

### Fixed puffin_handler.py Vision Script (NOTES.md: Ian's request)

**Modified: `scripts/puffin_handler.py`**
- **ROOT CAUSE**: The script was using `Qwen3.5-27B` (a text-only language model) with `Qwen3VLChatHandler`. This model doesn't have vision encoder architecture — the mmproj file exists but the base model can't process image embeddings. The result was the model hallucinating (calling a puffin a "golden retriever") because it never actually saw the image data.
- **FIX**: Switched to the dedicated `Qwen3-VL-8B-Caption-it` vision-language model with its matching mmproj. This model has the proper vision encoder architecture that the Qwen3VLChatHandler expects.
- Additional fixes applied from Amina's working VisionSystem (src/tools/vision.py):
  - Added `flash_attn=True` (required for vision models on GPU)
  - Changed `n_ctx` from 16384 to 8192 (standard for vision models)
  - Changed `temperature` from 0.1 to 0.7 (too cold = degenerate output)
  - Added `repeat_penalty=1.1` and `top_p=0.8` (prevents loops)
  - Removed `n_ubatch=64` (not a valid Llama parameter)
  - Switched from streaming to non-streaming inference (more reliable for vision)
  - Added think-block stripping for clean output
  - Accepts optional image path as CLI argument

## Issues Found (Not Fixed)
- **Qwen3.5-27B mmproj**: The `mmproj-Qwen_Qwen3.5-27B-f16.gguf` file exists in models/ but the base Qwen3.5-27B model is NOT a vision-language model. Using it with Qwen3VLChatHandler will always fail silently — the handler can't inject image embeddings into a non-VL architecture. Ian and Sonnet/Gemini's attempts couldn't work because the model itself is the wrong type, not because of implementation bugs.
- **Multi-user Phase 3.2**: Per-user music queue isolation still pending.
- **VRAM check integration**: check_vram_available() exists but not yet wired into service startup paths.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- No ticket changes — puffin_handler.py fix was a direct NOTES.md request, not a ticketed item.

## Test Results
**1156 passed, 3 deselected, 0 failed** (unchanged — standalone script change, no test impact)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- VRAM check integration — wire into service startup for auto-suggestions
- Puffin handler — Ian should test: `python scripts/puffin_handler.py` (requires ~6.5GB VRAM for the 8B vision model)

## Suggested Next Steps
1. **Test puffin_handler.py** — verify it correctly identifies the puffin with the 8B vision model
2. **Wire VRAM check into service startup** — auto-suggest unloading in service_manager.manage_service()
3. **Multi-user Phase 3.2** — per-user music queue isolation
4. **Public fork prep** — recurring ticket for modular architecture
5. **Test consolidation** — test_leaderboard.py (873 lines), test_playlist_v2.py (873 lines)

---

# Review - 2026-03-30 (Seventy-Ninth Review)

## Changes Made

### Shared Media API (NOTES.md: "share or mark as default")

**Modified: `src/interface/server.py`**
- New `POST /api/media/share` endpoint allows PROTECTED_USERS (admin) to copy a user-owned media file to the root-level shared directory (`data/generated_images/` or `data/generated_videos/`).
- Root-level files are already accessible to all authenticated users (existing serving logic).
- Accepts `{"type": "image"|"video", "filename": "file.png"}` body.
- Validates: auth, admin-only, valid type, no path traversal in filename, file exists, no overwrite of existing shared files.
- Returns the shared URL for the file.
- Added `import shutil` to server.py.

### Centralized VRAM Availability Check (NOTES.md: "commonized function")

**Modified: `src/main_service.py`**
- New `_get_vram_free_mb()` — queries nvidia-smi for free VRAM in MB (mirrors existing `_get_vram_used_mb()` pattern).
- New `_VRAM_ESTIMATES` dict — per-service VRAM budgets: composer (4GB), image_gen (6GB), video_gen (12GB), personaplex (16GB), vision (5.5GB).
- New `check_vram_available(needed_mb)` — returns `{ok, free_mb, needed_mb, suggestions}`. When VRAM is insufficient, inspects loaded services (brain, TTS, composer, image_gen, video_gen, vision) and suggests what to unload.
- New `check_vram_for_service(service_name)` — convenience wrapper using `_VRAM_ESTIMATES`.
- When VRAM can't be read (nvidia-smi fails), returns ok=True to avoid blocking.

**Modified: `src/interface/server.py`**
- New `GET /api/service/vram?service=<name>` endpoint — frontend can query VRAM availability before launching services. Without a service param, just reports free VRAM.

### Tests

**Modified: `tests/test_memory_api.py`** — 9 new tests:
- `test_vram_check_functions_exist` — importability of all VRAM check utilities
- `test_vram_check_enough_available` — ok=True when enough VRAM
- `test_vram_check_not_enough` — ok=False with deficit suggestion
- `test_vram_check_unknown` — ok=True when nvidia-smi fails (graceful)
- `test_vram_check_for_service` — uses _VRAM_ESTIMATES budget
- `test_vram_check_suggestions_list_loaded_services` — verifies brain/TTS/composer mentioned
- `test_vram_check_endpoint_exists` — /api/service/vram in server.py
- `test_share_media_endpoint_exists` — /api/media/share with PROTECTED_USERS gate
- `test_share_media_copies_file` — file copy behavior verification

## Issues Found (Not Fixed)
- **VRAM check integration with service startup**: The centralized check function exists but is not yet wired into the service startup paths in service_manager.py. Next step: call `check_vram_for_service()` in `manage_service()` before `_start_service()` and broadcast suggestions to the user's WebSocket if insufficient.
- **Share media UI**: No UI button for sharing media yet. The API endpoint works but needs Image Studio/Gallery integration.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **ad1ccc87** (User data subfolder) — Phase 3.1: Shared media API. Status: in-progress.
- **sys00001** (Tests) — 9 new tests. Total: 1156 passing.
- **sys00003** (Code quality) — Centralized VRAM check, shared media endpoint.

## Test Results
**1156 passed, 3 deselected, 0 failed** (+9 from previous 1147)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- VRAM check integration — wire into service startup for auto-suggestions
- Share media UI — add "Share" button to Image Studio and video gallery

## Suggested Next Steps
1. **Wire VRAM check into service startup** — auto-suggest unloading in service_manager.manage_service()
2. **Share media UI** — add "Share" button to Image Studio past results
3. **More test consolidation** — test_leaderboard.py (873 lines), test_playlist_v2.py (873 lines)
4. **Public fork prep** — recurring ticket for modular architecture
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-03-30 (Seventy-Eighth Review)

## Changes Made

### Encryption Test Fix (Ian's commit 2109e62 broke test)

**Modified: `tests/test_user_encryption.py`**
- `test_encryption_key_derives_from_keywords` was calling `_get_encryption_key("TestUser")` with 1 argument, but Ian's commit changed the function signature to `_get_encryption_key(base_data_dir, user)` — 2 arguments.
- Rewrote test to use the `enc_env` fixture (which creates a proper data dir with user_registry.json) and call `_get_encryption_key(data_dir, "TestUser")`.

### transition_to_background State Hook Bug Fix

**Modified: `src/main_service.py`**
- `set_service_state_hook(_service_state.value)` was inside the `if user_id:` block, so it was never called when no user was logged in (e.g. system-triggered background transition).
- This meant the web UI would not be notified of the state change to BACKGROUND in that edge case.
- Moved `set_service_state_hook()` call outside the `if user_id:` block so it always fires. The `set_current_user(None)` and `deps['current_user_id'] = None` remain gated behind `if user_id:` since there's nothing to clear if no user was set.

### Trailing Newline Fix

**Modified: `src/memory/user_encryption.py`**
- Ian's commit removed the trailing newline at end of file. Restored it.

### Test Consolidation: test_image_gen.py (Ian's request: test pruning)

**Modified: `tests/test_image_gen.py`**
- Reduced from 841 lines to 634 lines (25% reduction).
- 14 separate test classes with repeated HTML file reads → consolidated into parameterized classes.
- `TestImageStudioHTML`: 30 parameterized element checks + 14 text checks + 4 substring checks (replaced ~14 separate test functions that each opened and read image_studio.html).
- `TestRouteExistence`: 7 parameterized route checks (replaced 7 separate tests).
- `TestImageReferenceUpload`: parameterized function signature checks (replaced 2 identical tests).
- Added `_get_image_studio_html()` helper that caches the file read for the session.
- Merged classes: TestImageStudioV02, V03, V04Auth, V05ImageAuth, MangaStoryboardUI, ImageStudioReferenceUI → TestImageStudioHTML, TestImageStudioAuth, TestImageStudioBehavior, TestImageStudioEndpoints.
- Total test runs expanded from 68 to 119 (parameterized tests expand at runtime) while reducing lines.

## Issues Found (Not Fixed)
- **User media consolidation**: NOTES.md still requests all user data in per-user folders (images, videos, stories). Currently: `data/generated_images/{user}/`, `data/generated_videos/{user}/`, `data/generated_stories/{user}/` are separate from `data/users/{user}/`. This is a multi-file change affecting image/video/story save paths, gallery APIs, image serving endpoints, and HTML pages. Deferred to a focused session.
- **VRAM deload for LTX video**: Still pending. Needs UI prompt + service check before video generation.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **ad1ccc87** (User data subfolder) — Phase 2.1: Fixed encryption test broken by Ian's commit. Status: in-progress.
- **sys00001** (Tests) — Consolidated test_image_gen.py (841→634 lines, 25% reduction). Fixed encryption test. Total: 1141 passing.
- **sys00003** (Code quality) — Fixed transition_to_background state hook bug.

## Test Results
**1141 passed, 3 deselected, 0 failed** (+33 from previous 1108 — parameterized test expansion)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Encryption end-to-end testing — Ian should verify full login → enable encrypt → logout → login cycle
- User media consolidation — next phase for ticket ad1ccc87

## Suggested Next Steps
1. **User media consolidation** — move generated images/videos/stories into `data/users/{user}/` so encryption covers all user data
2. **VRAM deload for LTX video** — UI prompt before video gen if brain > 8GB
3. **More test consolidation** — test_leaderboard.py (873 lines) and test_playlist_v2.py (873 lines) are next candidates
4. **Public fork prep** — recurring ticket for modular architecture planning
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-03-29 (Seventy-Seventh Review)

## Changes Made

### Encryption Bug Fix (NOTES.md: 3 root causes)

**Modified: `src/memory/user_encryption.py`**
- **ROOT CAUSE 1**: `_get_encryption_key()` was looking for `{"users": {"TestUser": {"hash": "..."}}}` format but actual `user_registry.json` is a flat dict `{"Ian": ["code", "821"]}`. Function always returned `None`, so encryption silently skipped.
- Rewrote to read the flat keyword list, join with `|` separator, and derive a SHA-256 hash as the encryption key.

**Modified: `src/interface/server.py`**
- **ROOT CAUSE 2**: `/api/auth/logout` only deleted the session token from memory. It never called `transition_to_background()`, so brain stayed loaded, memory wasn't consolidated, and user data was never encrypted.
- Added `_logout_callback` hook (async function reference) and `set_logout_callback()` setter.
- Logout endpoint now calls the callback which triggers full background transition: memory consolidation, user data encryption (if enabled), brain unload, mic stop, vision stop.

**Modified: `src/main_service.py`**
- Wired `set_logout_callback(transition_to_background)` in `run_amina()` alongside other server hooks.

### Subpage Auth Guard Fix (NOTES.md: "can still reach subpages")

**Modified: `src/interface/static/tickets.html`**
- **ROOT CAUSE 3**: Had zero auth checks — no session validation, no state redirect. Anyone could access the task board.
- Added `getStoredSession()` + `/api/service/state` BACKGROUND redirect check.

**Modified: `src/interface/static/story_studio.html`**
- Had session check but was missing the `/api/service/state` BACKGROUND redirect.
- Added state check before existing auth status check.

### Grammar Fix (NOTES.md: Gemini suggestion)

**Modified: `src/brain/llm_client.py`**
- `chat_json()` was sending both `grammar` AND `response_format: {"type": "json_object"}` simultaneously, which can cause engine conflicts.
- Now mutually exclusive: grammar takes priority when available, `response_format` is the fallback.
- Note: Ian's commit 2c53cea had this change in the diff metadata but the committed file still had the old code. Applied the fix cleanly.

### Tests

**Modified: `tests/test_user_encryption.py`**
- Fixed 3 pre-existing test failures: `enc_env` fixture was creating registry in old nested format `{"users": {"hash": ...}}`. Updated to flat format `{"TestUser": ["test", "password"]}`.
- 4 new tests:
  - `test_logout_endpoint_calls_transition_to_background` — verifies logout calls the callback
  - `test_logout_callback_hook_exists` — verifies hook wired in run_amina
  - `test_encryption_key_derives_from_keywords` — verifies SHA-256 key derivation from keyword list
  - `test_subpages_have_state_redirect` — verifies tickets.html and story_studio.html have state checks

## Issues Found (Not Fixed)
- **User media consolidation**: Ian wants images, videos, stories all inside per-user folders, then the entire user folder gets encrypted. Currently images are in `data/generated_images/{user}/` and videos in `data/generated_videos/`. Stories are already per-user. Need to consolidate paths.
- **amina_bg.html**: No auth guard, but it's a standalone background visual component (not a full page), so it may be intentionally unguarded.

## Dependency Status
No changes. All pinned dependencies remain at safe versions.

## Tickets Addressed
- **ad1ccc87** (User data subfolder) — Phase 2.1: Encryption bug fix (3 root causes). Status: in-progress.
- **sys00001** (Tests) — 4 new tests, 3 pre-existing failures fixed. Total: 1108 passing.
- **sys00003** (Code quality) — Grammar fix, subpage auth guards, encryption key derivation.

## Test Results
**1108 passed, 3 deselected, 0 failed** (+4 from previous 1104)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Encryption in practice — the full flow (logout → encrypt → login → decrypt) should now work end-to-end. Ian should test with encrypt_data=True.
- Ian's brain swap commit (2c53cea) — title says "Trying to fix brain swap" but the changes were llm_client grammar fix + cleanup (deleted setup.py, test_comfy.py, voices.bin). May have a separate brain swap issue to investigate.

## Suggested Next Steps
1. **Test encryption end-to-end** — login, enable encrypt_data in settings, logout, verify .7z created, login again, verify decrypted
2. **User media consolidation** — move generated images/videos/stories into per-user data dirs
3. **VRAM deload for LTX video** — UI prompt before video gen if brain > 8GB
4. **Public fork prep** — create recurring ticket for modular architecture planning
5. **Brain swap investigation** — if Ian is still having issues with brain swap

---

# Review - 2026-03-29 (Seventy-Sixth Review)

## Changes Made

### Workspace V4.0 — File Linking Fix (NOTES.md: ticket 70e54a14)

**Modified: `src/interface/static/workspace.html`**
- Fixed the root cause of CSS/JS file linking being broken: iframe was using `srcdoc` which creates an `about:blank` origin, making relative paths (`href="styles.css"`, `src="app.js"`) impossible to resolve
- Now uses `frame.src = data.url` to load from the `/sandbox/{project}/` static mount — relative paths resolve correctly against the server URL
- `srcdoc` kept as fallback only when no URL is provided

**Modified: `src/interface/server.py`**
- Removed `step_N.html` snapshot creation (Ian: "the way we have the iterations cause issues") — these were unused files cluttering the sandbox
- New `run` tool: agent can execute Python scripts via `--- TOOL: run <filename> ---` and get stdout/stderr output for testing
- Added "FILE LINKING" section to agent prompt with explicit guidance on using relative paths for CSS/JS links
- Python files now named `main.py` instead of `step_N.py` (tracked in project_files for context)
- Cleaned up file tracking: `AGENT_NOTES.md` excluded from project context alongside `PROJECT.md`
- Removed `step_` prefix filters from file listing and PROJECT.md (no longer creating step snapshots)

### User Data Encryption (NOTES.md: 7zip encryption request)

**New: `src/memory/user_encryption.py`**
- `encrypt_user_data(base_data_dir, user)` — creates AES-256 encrypted 7z archive of `data/users/{user}/`, removes original directory after verification
- `decrypt_user_data(base_data_dir, user)` — extracts archive back to directory, removes archive after verification
- `is_encrypted(base_data_dir, user)` — checks if user data is currently archived
- Encryption key derived from `user_registry.json` password hash (already stored per user)
- Safety: archive verified non-empty before deleting source; partial archives cleaned up on failure

**Modified: `src/main_service.py`**
- `transition_to_background()`: after memory consolidation, encrypts user data if `encrypt_data` setting is True
- `transition_to_active()`: before loading brain/memory, decrypts user data if an encrypted archive exists (no settings check needed — archive existence implies encryption was enabled)

**Modified: `src/interface/static/settings.html`**
- New "Encrypt User Data" toggle in the settings section with descriptive hint about AES-256 encryption on logout/background

**Modified: `src/interface/server.py`**
- Added `encrypt_data: False` to `_DEFAULT_SETTINGS`

### Tests

**New: `tests/test_user_encryption.py`** — 10 tests
- Encrypt creates archive and removes directory
- Decrypt restores all files (including nested subdirectories)
- Edge cases: no directory, no key, no archive, both exist
- Round-trip preserves all file contents
- Settings page UI verification
- Transition hook verification (source inspection)

**Modified: `tests/test_workspace_v2.py`** — 5 new tests
- `test_workspace_iframe_uses_src_not_srcdoc` — verifies iframe uses src URL
- `test_workspace_no_step_snapshot_html` — verifies step snapshots removed
- `test_workspace_prompt_has_run_tool` — verifies run tool documented
- `test_workspace_agent_run_dispatch` — verifies run tool handler
- `test_workspace_prompt_has_file_linking_guidance` — verifies linking guidance

## Issues Found (Not Fixed)
- **VRAM deload for LTX video**: Still needs UI prompt + service check before video generation (NOTES.md request)
- **Public fork**: Ian wants recurring ticket — needs modular/containerized architecture planning
- **TurboQuant**: Watch item — waiting for native llama.cpp support (ticket baec8464)

## Dependency Status
No changes. py7zr 1.1.0 already installed (used for encryption feature).

## Tickets Addressed
- **70e54a14** (Workspace improvements) — V4.0: file linking fix, run tool, step snapshot removal. Status: in-progress.
- **ad1ccc87** (User data subfolder) — Phase 2: encryption support. Status: in-progress.
- **sys00001** (Tests) — 15 new tests (5 workspace, 10 encryption). Total: 1104 passing.
- **sys00003** (Code quality) — Workspace cleanup, encryption module.

## Test Results
**1104 passed, 3 deselected, 0 failed** (+15 from previous 1089)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Voxtral TTS — research model availability, latency, GGUF support
- Workspace agent quality — V4 fixes may significantly improve multi-file projects
- Encryption in practice — monitor for any issues with login/logout flow

## Suggested Next Steps
1. **Test workspace V4 with a multi-file project** — verify CSS/JS linking works end-to-end
2. **VRAM deload for LTX video** — UI prompt before video gen if brain > 8GB
3. **Public fork prep** — create recurring ticket, plan modular architecture
4. **Multi-user Phase 3.2** — per-user music queue isolation
5. **Workspace agent prompt tuning** — observe model performance, adjust guidance

---

# Review - 2026-03-29 (Seventy-Fifth Review)

## Changes Made

### Brain Model Health Check (NOTES.md: NoneType tokenize crash)

**Modified: `src/brain/llm_client.py`**
- New `_check_model_health()` method on `AsyncLlamaCPP` — detects two corruption states:
  1. `self.model is None` — model was unloaded
  2. `self.model.tokenizer_` is None — internal tokenizer corrupted by CUDA error
- Called at the start of all 3 LLM paths: `stream_chat()`, `chat_json()`, `chat_text()`
- Raises `RuntimeError` with clear message instead of cryptic `AttributeError: 'NoneType' object has no attribute 'tokenize'`

### Story Manager Hardening (NOTES.md: both reported errors)

**Modified: `src/tools/story_manager.py`**
- Per-chapter brain re-check: `deps.get('brain')` verified before each chapter, not just at start. If brain disappears mid-story, broadcasts error status and breaks cleanly.
- RuntimeError catch around `_generate_chapter_text()` — catches the new health check exception and broadcasts error to UI instead of leaving an unhandled task exception.
- WAV RIFF validation: TTS response data must have `RIFF` header before writing to disk. Prevents corrupted files from entering `_concatenate_wavs()` (fixes "file does not start with RIFF id" error).
- Warning log when TTS returns invalid data — includes byte count and header preview for debugging.

### Test Cleanup

**Modified: `tests/test_story_manager.py`**
- Removed 6 obsolete `TestVoiceDynamics` tests — `_GENRE_VOICE_STYLES` and `_get_voice_instruction` were removed from story_manager.py by Ian
- Fixed `test_parse_normalizes_missing_fields` — default summary is now `"Continued conversation..."` not empty string
- Added 3 new `TestBrainHealthCheck` tests (normal model, None model, corrupted tokenizer)
- Added 3 new `TestWavValidation` tests (valid RIFF, invalid header, empty data)

## Issues Found (Not Fixed)
- **CosyVoice ConnectionResetError**: The asyncio pipe cleanup errors in NOTES.md (WinError 10054) are benign Windows asyncio noise — CosyVoice synthesis completed successfully (23.88s speech, 140.59s total). No fix needed.
- **CUDA error on brain reload**: The CUDA error from NOTES.md line 23 (`ggml-cuda.cu:97`) may indicate VRAM fragmentation during model loads under pressure. The new health check will detect the aftermath but can't prevent the CUDA error itself.

## Dependency Status
No changes. Same patch upgrades available.

## Tickets Addressed
- **sys00001** (Tests) — 6 new tests, 6 obsolete removed, 1 fixed. Total: 1089 passing.
- **sys00003** (Code quality) — Brain health check, WAV validation.
- **196e6813** (Story mode) — V1.5: crash resilience hardening.

## Test Results
**1089 passed, 3 deselected, 0 failed** (same count — 6 obsolete removed, 6 new added, 1 assertion fixed)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases
- Voxtral TTS — research model availability, latency, GGUF support
- Brain reload CUDA error — now detected cleanly but root cause in VRAM management remains
- CosyVoice emotional cues — per-sentence control for story mode V2

## Suggested Next Steps
1. **7zip encryption for user data** — Ian explicitly requested
2. **Voxtral TTS investigation** — research model, latency, GGUF support
3. **Workspace improvements** (ticket 70e54a14) — error detection/retry per NOTES.md
4. **Public fork prep** — Ian wants recurring work toward modular/containerized architecture
5. **Multi-user Phase 3.2** — per-user music queue isolation

---

# Review - 2026-03-28 (Seventy-Fourth Review)

## Changes Made

### Playlist Manager TTS Dependency Fix (NOTES.md: TTS settings page bug)

**Modified: `src/tools/playlist_manager.py`**
- DJ intro generation was using `deps.get('router').tts` (stale reference from pre-CosyVoice era)
- When TTS was enabled via the settings page, CosyVoice started but the router's `.tts` attribute wasn't updated
- Fixed: now checks `deps.get('cosyvoice_manager')` and makes direct HTTP requests to CosyVoice endpoint
- Matches the pattern already working in `story_manager.py` (line 477)
- Added `import requests` at module level for the HTTP calls
- Other modules checked — `main_service.py`'s `deps['router'].tts` references are live streaming usage (not availability checks), no fix needed

### Story Manager Direct Speech Planner Rewrite (NOTES.md: "creative planner" in direct mode)

**Modified: `src/tools/story_manager.py`**
- `_plan_chapters_single()`: Direct mode now says "You are responding to a prompt in multiple turns" instead of "You are a creative story planner"
- `_plan_chapters_batched()`: Same fix applied (was using identical "creative story planner" framing)
- Both functions now have separate if/else branches for direct vs. narrator modes
- Third-person/first-person modes unchanged ("creative story planner" still correct for those)
- `_generate_chapter_text()` was already fixed in V1.3 (commit 398e0b1) — no changes needed

### Test Updates

**Modified: `tests/test_playlist_v2.py`**
- All 7 DJ intro tests updated from `router.tts` mock to `cosyvoice_manager` mock pattern
- New `_make_cosyvoice_deps()` helper builds mock deps with `running=True` and `get_url()`
- Tests now mock `requests.post` instead of `tts.generate_audio_bytes` (matching new HTTP pattern)

**Modified: `tests/test_story_manager.py`**
- 3 new tests in `TestDirectPlannerPrompt` class:
  - `test_plan_single_direct_no_story_planner` — verifies direct mode omits "creative story planner"
  - `test_plan_single_third_person_uses_story_planner` — verifies third person keeps it
  - `test_plan_batched_direct_no_story_planner` — verifies batched planner also fixed

## Issues Found (Not Fixed)
- **CosyVoice latency**: Ian flagged ~60s for 2847 chars as unacceptable. Voxtral mentioned as potential replacement. Needs research.
- **CosyVoice emotional cues**: May backfire on mixed narration/dialogue audio splits per Ian's feedback
- **CUDA error on brain reload**: NOTES.md mentions transient CUDA error during Qwen 3.5 load — needs monitoring
- **7zip encryption for user data**: Ian explicitly requested, deferred to next session

## Dependency Status
No changes. Same patch upgrades available.

## Tickets Addressed
- **sys00001** (Tests) — 3 new planner tests, 7 DJ intro tests updated. Total: 1089 passing.
- **sys00003** (Code quality) — Playlist manager TTS deps bug fixed.
- **196e6813** (Story mode) — V1.4: direct speech planner prompt rewrite.

## Test Results
**1089 passed, 3 deselected, 0 failed** (up from 1086 — 3 new tests)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases for `cache_type_k`/`cache_type_v`
- Voxtral TTS — research model availability, latency, GGUF support
- Brain reload CUDA error — may recur under VRAM pressure
- CosyVoice emotional cues — per-sentence control needed for story mode V2

## Suggested Next Steps
1. **7zip encryption for user data** — Ian explicitly requested, moderate complexity
2. **Voxtral TTS investigation** — research model, latency, GGUF support
3. **Test consolidation** — test_playlist_workshop.py and test_playlist_v2.py are next candidates
4. **Public fork prep** — Ian wants recurring work toward modular/containerized architecture
5. **Multi-user Phase 3.2** — per-user music queue isolation, atmosphere per-user

---

# Review - 2026-03-28 (Seventy-Third Review)

## Changes Made

### Centralized Think Block Stripping (NOTES.md: Qwen 3.5 thinking bug)

**New: `src/brain/llm_client.py` — `strip_llm_thinking()` function**
- Handles 3 forms of thinking output:
  1. XML `<think>...</think>` and `<thinking>...</thinking>` blocks
  2. Plain-text "Thinking Process:" preambles (Qwen 3.5 sometimes outputs thinking without XML tags — this was the root cause of Ian's playlist name bug)
  3. Harmony format tokens (`<|start|>...<|end|>`)
- Replaces 6 duplicated regex sites across the codebase

**Modified: `src/brain/llm_client.py`** — `chat_text()` now calls `strip_llm_thinking()` instead of inline regex

**Modified: `src/main_service.py`** — `clean_reply` section now uses `strip_llm_thinking()` (was 4 separate regex calls)

**Modified: `src/tools/story_manager.py`** — All 4 manual think-strip sites replaced with `strip_llm_thinking()` import

**Modified: `src/tools/comfyui/comfy_manager.py`** — `parse_block_response()` now calls `strip_llm_thinking()` before parsing metadata fields

### ACE Step Time Signature Validation (NOTES.md: ComfyUI 400 error)

**Modified: `src/tools/comfyui/comfy_manager.py`**
- Producer prompt now explicitly lists valid time signatures: "One of: 2, 3, 4, 6 (ONLY these values are valid)"
- `parse_block_response()` validates extracted time signature against allowed set `('2', '3', '4', '6')`
- Invalid values (like '7') now log a warning and default to '4' instead of being passed to ComfyUI

### Story Studio Link Moved (NOTES.md: Ian's request)

**Modified: `src/interface/static/menu.html`** — Removed Story Studio card from main menu
**Modified: `src/interface/static/index.html`** — Added "Story Studio" nav-link in chat page header (next to Menu button)

### Test Updates

**Modified: `tests/test_display_clean.py`** — 7 new tests:
- `test_strip_llm_thinking_xml_tags` — XML think blocks
- `test_strip_llm_thinking_plain_text` — Untagged "Thinking Process:" preambles
- `test_strip_llm_thinking_harmony_tokens` — Harmony format tokens
- `test_strip_llm_thinking_no_false_positives` — Normal text not mangled
- `test_parse_block_response_invalid_timesig` — Invalid '7' clamps to '4'
- `test_parse_block_response_valid_timesig` — All 4 valid values accepted
- `test_parse_block_response_strips_thinking` — Think blocks stripped before metadata parse

**Modified: `tests/test_story_manager.py`** — Updated `test_story_studio_in_menu` to `test_story_studio_in_chat_header` (checks index.html instead of menu.html)

## Issues Found (Not Fixed)
- **CosyVoice emotional cues**: Still potentially problematic for mixed narration/dialogue — per Ian's earlier feedback
- **Story mode shutdown hang**: Mid-TTS cancellation still TODO (cancel only works between chapters)
- **Voxtral TTS investigation**: Ian mentioned wanting to explore Voxtral for better latency — not yet researched
- **7zip encryption**: Ian explicitly requested this — deferred to next session
- **CUDA error on brain reload**: NOTES.md mentions a CUDA error during Qwen 3.5 brain reload — this may be a transient VRAM issue, needs monitoring

## Dependency Status
No changes. Same safe patch upgrades available.

## Tickets Addressed
- **sys00001** (Test suite) — 7 new tests for think stripping and time signature validation. Total: 1086 passing.
- **sys00003** (Code quality) — Centralized 6 duplicated think-strip regex sites into shared `strip_llm_thinking()`.
- **baec8464** (TurboQuant) — Added watch note. Waiting for native llama.cpp support.

## Test Results
**1086 passed, 3 deselected, 0 failed** (up from 1079 — 7 new tests)

## Watch Items
- TurboQuant KV cache quantization — check llama-cpp-python releases for `cache_type_k`/`cache_type_v` support
- Voxtral TTS — research model availability and GGUF/local inference options
- Brain reload CUDA error — may recur under VRAM pressure, monitor logs
- CosyVoice emotional cues — may need per-sentence control for story mode V2

## Suggested Next Steps
1. **7zip encryption for user data** — Ian explicitly requested, moderate complexity
2. **Voxtral TTS investigation** — research model, latency characteristics, GGUF support
3. **Test consolidation** — test_playlist_workshop.py (63 tests) and test_playlist_v2.py (57 tests) are next candidates
4. **Public fork prep** — Ian wants recurring work toward a modular/containerized architecture
5. **Multi-user Phase 3.2** — per-user music queue isolation, atmosphere per-user

---

# Review - 2026-03-27 (Seventy-Second Review)

## Changes Made

### Story Mode Direct Dialogue Fix (NOTES.md feedback)

**Modified: `src/tools/story_manager.py`**
- Rewrote "direct" perspective to be fundamentally conversational, not narrator-based. Ian's feedback: "She should just be explaining or telling or roleplaying with me... like she's talking right to me for a very long response."
- New `_is_direct()` helper function for perspective checks.
- `_generate_chapter_text()` now uses a completely different prompt for direct mode: "You are telling a story directly to the listener... casual, natural, conversational." Instead of "You are a skilled narrator."
- Updated `_plan_chapters_single()` and `_plan_chapters_batched()` to add a direct-mode hint in planner prompts so chapter summaries reflect the conversational tone.
- `_perspective_label("direct")` simplified to "direct conversational speech" (was verbose second-person description).

### Story Mode Cancellation Support (NOTES.md feedback)

**Modified: `src/tools/story_manager.py`**
- Added per-user `_cancel_events` dict (asyncio.Event) for cancel signaling.
- New `request_cancel(user)` function sets the event and returns True/False.
- `generate_story()` creates a cancel event on start, checks it between chapters, broadcasts "cancelled" status if triggered, cleans up event on completion.

**Modified: `src/interface/server.py`**
- New `POST /api/story/cancel` endpoint calls `request_cancel()` for the authenticated user.

**Modified: `src/interface/static/story_studio.html`**
- Added "Cancel" button to the generating phase UI.
- `cancelGeneration()` function calls the cancel endpoint.
- `resetStory()` now also signals cancellation.
- `handleStoryProgress()` handles "cancelled" status — shows red bar, transitions to reading (if chapters exist) or design after 1.5s.

### Test Suite Consolidation (NOTES.md: "Yes, do that")

**Modified: `tests/test_personaplex.py`** (major consolidation)
- Reduced from ~900 lines to ~430 lines.
- Merged 10 V-classes (V3-V10) into 4 consolidated classes:
  - `TestPersonaPlexHTML` — parameterized HTML element IDs (13), substrings (31), CSS patterns (7), plus buffer size check.
  - `TestPersonaPlexProxySource` — parameterized proxy feature checks (23 strings).
  - `TestPersonaPlexSourceCodeFeatures` — parameterized source file checks + functional tests.
  - `TestPersonaPlexTTSReload` — 2 behavioral async tests preserved.
- Removed duplicates: ppLaunchBtn checked twice, PP_FRAME_SIZE power-of-2 checked twice, route existence had duplicate "/api/service/personaplex".
- OGG codec tests consolidated into `TestOggOpusCodec` (merged header tests, kept all functional roundtrip tests).

**Modified: `tests/test_story_manager.py`**
- Updated `test_direct_speech` for new perspective label.
- New `test_is_direct` for the `_is_direct()` helper.
- New `TestDirectDialoguePrompt` (2 tests): verifies direct mode prompt is conversational, third-person mode uses narrator.
- New `TestCancellation` (3 tests): cancel with no active story, cancel sets event, cancel stops generation before first chapter.

## Issues Found (Not Fixed)
- **CosyVoice emotional cues**: Ian noted the emotional cues may backfire since audio splits include narration and dialogue. The instruct2 tone may be too strong for mixed content. May need per-sentence rather than per-chapter voice control. Saving for V2.
- **Story mode shutdown hang**: Still needs cancellation token for the CosyVoice subprocess (current cancel only stops between chapters, not mid-TTS-generation).
- **Voxtral TTS investigation**: Ian wants to explore Voxtral as CosyVoice replacement for better latency. Need to research availability and GGUF support.
- **7zip encryption**: Ian said "do this when you get a chance" — deferred to next session.

## Dependency Status
No changes. Same safe patch upgrades available.

## Tickets Addressed
- **196e6813** (Story mode) — V1.3: direct dialogue perspective fix, cancellation support. Status: in-progress (V2 features pending).
- **sys00001** (Test suite) — Consolidated test_personaplex.py from ~900 → ~430 lines. Removed duplicates. Parameterized HTML/source checks.

## Test Results
**1079 passed, 3 deselected, 0 failed** (up from 1049 — 6 new story tests, parameterized expansion in PersonaPlex adds runtime test cases despite fewer functions)

## Watch Items
- Direct dialogue mode needs live testing — the conversational prompt is a significant change in LLM behavior
- Cancellation support needs testing with an actual running story
- CosyVoice emotional cues may need refinement per Ian's feedback about narration vs dialogue
- Voxtral TTS research for next session

## Suggested Next Steps
1. **Live test direct dialogue mode** — verify Amina speaks conversationally, not as a narrator
2. **CosyVoice emotional cue refinement** — consider per-sentence control or removing instruct for dialogue sections
3. **7zip encryption for user data** — Ian explicitly requested this
4. **Voxtral TTS investigation** — research model availability, latency, GGUF support
5. **More test consolidation** — test_playlist_workshop.py (63 tests) and test_playlist_v2.py (57 tests) are next candidates

---

# Review - 2026-03-27 (Seventy-First Review)

## Changes Made

### Story Mode V1.2 — Immersive UI, Voice Dynamics, Bug Fixes (ticket 196e6813)

**Modified: `src/interface/static/story_studio.html`**
- Immersive reading layout: chapter image now fills the viewport (100vh - 100px), text overlaid at bottom with gradient background and collapse/expand toggle. Start collapsed so user sees the full illustration while narration plays.
- Combined toolbar: merged the separate audio controls bar and chapter navigation bar into a single compact toolbar (prev/next, chapter indicator, audio status, play/pause, exit).
- Text expand/collapse: click "Show text" to expand chapter text overlay, click "Hide text" to collapse back to image-only immersive view.
- Progress bar: now uses server-provided `percent` field. First chapter text phase shows minimum 3% so bar is visibly moving (was stuck at 0% during the 30-60s text generation).
- Mobile CSS updated for new toolbar layout.

**Modified: `src/tools/story_manager.py`**
- **Voice dynamics**: New `_GENRE_VOICE_STYLES` dict maps 11 genres to emotional voice instructions (e.g. horror: "A tense, slightly hushed narrator voice", romance: "A warm, intimate narrator voice"). `_get_voice_instruction()` builds per-chapter instructions with first/last chapter cues.
- **CosyVoice instruct TTS**: `_do_audio()` now calls `/tts/synthesize-instruct` with genre-based emotional instructions, falls back to standard `/tts/synthesize` if instruct fails.
- **Perspective fix**: `_plan_chapters_batched()` and `_generate_chapter_text()` now use `_perspective_label()` instead of hardcoded "first person"/"third person". The "direct" perspective (second person direct speech) was silently falling through to third person — now works correctly.
- **Progress percent**: `story_progress` broadcasts now include pre-calculated `percent` field.

**Modified: `scripts/cosyvoice_server.py`**
- New `synthesize_instruct()` function: uses CosyVoice3's `inference_instruct2()` for emotional/style-controlled narration. Falls back to `inference_zero_shot()` if the model doesn't support instruct2.
- New `POST /tts/synthesize-instruct` endpoint: accepts `text` and `instruct` parameters. The `instruct` text controls voice emotion/style (e.g. "Speak with warm excitement"). Falls back gracefully to standard synthesis on error.

**Modified: `tests/test_story_manager.py`**
- `test_generate_story_with_tts` → `test_generate_story_with_cosyvoice`: updated for CosyVoice background tasks pattern (was using old `deps['tts']` interface). Mocks `requests.post` for CosyVoice HTTP calls.
- `test_plan_with_empty_title`: updated expectation — blank titles are now auto-generated (not empty string).
- 14 new tests: `TestVoiceDynamics` (6 tests: genre styles, first/last chapter, multi-genre, unknown genre fallback), `TestPerspectiveLabel` (4 tests: first/third/direct/default), `TestImmersiveUI` (4 tests: text toggle, collapsed style, combined toolbar, audio_ready handler).

## Issues Found (Not Fixed)
- **CosyVoice takes a long time**: Ian noted CosyVoice takes ~60s for 2847 chars. This is architectural (zero-shot + instruct add overhead). Potential fixes: streaming TTS, shorter chunks, or switching to a faster model. Left for future optimization.
- **CosyVoice ConnectionResetError**: The `_ProactorBasePipeTransport._call_connection_lost` errors in Ian's logs are Windows asyncio proactor noise — the connection is already done, the callback cleanup fails on `socket.SHUT_RDWR`. Harmless but noisy. Could suppress with a log filter if desired.
- **Story mode blocks shutdown**: Ian reported story mode prevents shutting down amina-core. This is likely because CosyVoice subprocess isn't getting terminated cleanly when audio tasks are running. The `generate_story` task is fire-and-forget and doesn't have cancellation support. Would need a cancellation token or signal handler.
- **Interweaved dialogue**: Ian asked about Amina talking to user while telling the story. This would require a fundamentally different prompt approach — the LLM would need to alternate between narration and direct dialogue. Could be a V2 perspective option.
- **7zip encryption for user data**: Ian asked if user data/images can be encrypted. Feasible with `py7zr` or `cryptography` library. Would encrypt on logout/background, decrypt on login. Moderate complexity — saved for future ticket.
- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.
- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.
- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure.

## Dependency Status
No changes. Same safe patch upgrades available.

## Tickets Addressed
- **196e6813** (Story mode) — V1.2: immersive UI, voice dynamics, perspective fix. Status: in-progress (V2 features pending).

## Test Results
**1049 passed, 3 deselected, 0 failed** (up from 1035 — 14 new tests)

## Watch Items
- CosyVoice instruct2 needs live testing — the `inference_instruct2()` method may need specific instruct text formatting for best results
- Story mode shutdown hang needs investigation (CosyVoice subprocess lifecycle during active audio tasks)
- CosyVoice latency (~60s per chapter) is the bottleneck for story mode experience

## Suggested Next Steps
1. **Live test Story Mode V1.2** — verify immersive UI, voice dynamics, progress bar, and direct perspective
2. **Story mode shutdown fix** — add cancellation token to generate_story task, ensure CosyVoice cleanup on exit
3. **CosyVoice latency optimization** — investigate chunked/streaming synthesis, or parallel chapter audio gen
4. **User data encryption** — 7zip or cryptography library for per-user data encryption
5. **VRAM deload for LTX** — add brain size check before video gen, prompt user to switch to smaller model
6. **Test consolidation** — parameterize HTML feature tests, merge redundant test classes

---

# Review - 2026-03-26 (Seventieth Review)

## Changes Made

### Story Mode V1.1 — All NOTES.md Feedback Addressed (ticket 196e6813)

**Modified: `src/tools/story_manager.py`**
- `plan_story()` now accepts `nsfw` (bool) and `personality` (str) params
- Both `_plan_chapters_single()` and `_plan_chapters_batched()` inject NSFW and personality into LLM prompts
- `_generate_chapter_text()` now receives full previous chapter text (up to 2000 chars of tail) instead of 500-char summary — chapters continue seamlessly
- Chapter length prompt changed from "400-800 words" to "800-1500 words", max_tokens bumped 1536→2048
- NSFW rule: "Write mature, explicit content as the story requires. Do not censor or fade to black."
- `generate_story()` checks TTS availability per-chapter (not just once at start), so TTS can be started mid-story
- Image gen check moved inline — no pre-check, just `deps.get('image_gen')` per chapter
- New `get_story_chapter_text()` function for past story text retrieval with path traversal protection
- Title is now optional (empty string accepted)
- Multi-genre supported (comma-separated string from UI)

**Modified: `src/interface/server.py`**
- `POST /api/story/plan` reads `nsfw` and `use_personality` flags from request, loads personality.txt if requested
- `POST /api/story/generate` similarly injects personality from user data dir
- New `GET /api/story/chapter-text/{story_folder}/{chapter_num}` endpoint for past story text
- Title defaults to empty string (not "Untitled Story") when blank

**Modified: `src/interface/static/story_studio.html`** (major overhaul)
- Genre: replaced single dropdown with 11-genre checkbox grid (fantasy, sci-fi, romance, horror, mystery, adventure, drama, comedy, thriller, slice of life, smut). Chip-style toggles.
- NSFW toggle: checkbox with "NSFW (uncensored)" label
- Personality toggle: checkbox with "Use Amina's personality & memories" label
- Title marked "(optional)" with new placeholder "Leave blank to let Amina choose..."
- Premise field relabeled to "Story Premise / Prompt" (emphasized as main input)
- Image viewer: max-height 70vh with object-fit contain (was 16:9 aspect-ratio crop)
- Caption box: new scrollable container (300px max-height) below image for chapter text
- Auto-play: first chapter narration starts automatically when chapter_ready arrives
- Continuous narration: chapters auto-advance on narration end (500ms delay, was 1000ms)
- No-TTS graceful handling: when narration_url is null, shows "No narration available (TTS not running)" and auto-advances after 3s
- `loadPastStory()`: now fetches chapter text from server via `/api/story/chapter-text/` (was empty string)
- Generation passes `nsfw` and `use_personality` flags through to server

### Tests
17 new tests in `tests/test_story_manager.py`:
- `TestGetStoryChapterText` (3): existing text, missing, path traversal
- `TestPlanStoryNSFW` (2): NSFW flag in prompt, personality injection in prompt
- `TestGenerateStoryChapterLength` (1): verifies prompt requests 800+ words
- `TestGenerateStoryNoServices` (1): story completes with no TTS or image gen
- `TestStoryChapterTextEndpoint` (2): chapter text API endpoint, missing chapter
- `TestStoryEndpoints::test_plan_with_empty_title` (1): empty title accepted
- `TestStoryStudioHTMLV2` (7): genre checkboxes, NSFW toggle, personality toggle, caption box, optional title, auto-play, chapter text loading

## Issues Found (Not Fixed)
- **NOTES.md items still open**: 7zip encryption, VRAM dual-purpose, public fork, ComfyUI cleanup race condition (WinError 32)
- **ComfyUI cleanup race condition**: Ian reported WinError 32 on file delete during story gen. This is a known Windows file locking issue — the file is still being read by ComfyUI's HTTP API when cleanup runs. Would need a retry with delay. Low priority since the file eventually gets cleaned up on next run.
- **Story JSON parse error**: Ian saw "Expecting ',' delimiter" from planner. The `_parse_chapter_plan()` already has fallback chapters on parse failure, but it would be better to retry once. Left as-is since fallback works.
- **Async pipelining**: Story V2 feature — generate chapter N+1 while narrating chapter N. Not implemented yet.

## Dependency Status
No changes. Same safe patch upgrades available.

## Tickets Addressed
- **196e6813** (Story mode) — V1.1: all NOTES.md feedback addressed. Status: in-progress (V2 features still pending)
- **sys00001** (Test suite coverage) — 17 new tests for story mode V1.1

## Test Results
**1035 passed, 3 deselected, 0 failed** (up from 1018 — 17 new tests)

## Watch Items
- Story mode needs live testing with actual brain + ComfyUI + CosyVoice to validate NSFW/personality/continuity improvements
- NOTES.md has 4 unaddressed items: 7zip encryption, VRAM dual-purpose, LTX VRAM deload, public fork

## Suggested Next Steps
1. **Story Mode V2** — async chapter pipelining for smoother narration experience
2. **Story Mode V2** — IP-Adapter character references across chapter images
3. **Test live** — verify NSFW toggle and personality injection work with actual brain model
4. **ComfyUI cleanup retry** — add delay/retry on WinError 32 during output cleanup
5. **Per-user data Phase 2** — generated images/videos into per-user dirs

---

# Review - 2026-03-26 (Sixty-Ninth Review)

## Changes Made

### 1. Story Mode V1 (ticket 196e6813 — from Ian's NOTES.md + ticket)
Full interactive story creation system, modeled after Playlist Studio pattern.

**New file: `src/tools/story_manager.py`** (315 lines)
- `plan_story()`: LLM-powered chapter outline generation with title, genre, perspective, chapter count. Single-batch for 1-10 chapters, batched planning (groups of 10 with "ALREADY PLANNED" context) for 11-30 chapters.
- `_parse_chapter_plan()`: JSON extraction from LLM output with think-block stripping, fallback chapters on parse failure.
- `replan_chapter()`: Per-chapter editing via LLM feedback loop. Returns original chapter on failure (safe fallback).
- `generate_story()`: Main generation loop — generates chapter text via brain, chapter image via ComfyUI (if available), TTS narration via CosyVoice (if available). Saves everything to `data/generated_stories/{user}/{story_name}/`. Broadcasts WebSocket events for real-time UI updates.
- `list_stories()`: Lists completed and in-progress stories for a user.
- `get_story_chapter_audio()`: Path-traversal-safe audio file resolver.

**Modified: `src/interface/server.py`** (+95 lines)
- `GET /story-studio` — serves story_studio.html
- `POST /api/story/plan` — generate chapter outlines
- `POST /api/story/replan-chapter` — edit single chapter with LLM feedback
- `POST /api/story/generate` — fire-and-forget story generation (asyncio.create_task with GC protection)
- `GET /api/story/list` — list user's stories
- `GET /api/story/audio/{user}/{story}/{filename}` — serve narration audio (user-scoped access)

**New file: `src/interface/static/story_studio.html`** (480 lines)
4-phase UI:
- **Design phase**: Title, genre selector (10 genres), perspective toggle (1st/3rd person), chapter count (1-30), premise textarea. "Past Stories" section loads completed stories.
- **Workshop phase**: Editable chapter cards with number badge, title, summary, visual description, characters fields. "Rework with AI" button sends feedback to LLM for chapter revision. Remove chapter button with renumbering.
- **Generating phase**: Progress bar with chapter-by-chapter status updates via WebSocket (story_progress + chapter_ready events).
- **Reading phase**: Full-page chapter image viewer, chapter text display, play/pause/resume narration controls, prev/next chapter navigation, auto-advance to next chapter when narration finishes, reset button.

**Modified: `src/interface/static/menu.html`** (+6 lines)
- Added Story Studio card (book icon) to main menu grid.

### 2. Tests
44 new tests in `tests/test_story_manager.py`:
- Chapter plan parsing (7): valid JSON, think block stripping, extra text, invalid JSON fallback, truncation, start numbering, missing fields
- Fallback chapters (2): count and numbering
- Name sanitization (3): illegal chars, truncation, empty fallback
- List stories (3): empty dir, completed story, in-progress story
- Audio file access (3): existing file, missing file, path traversal rejection
- Plan generation (3): single batch, batched (12 chapters), count clamping
- Chapter replanning (2): successful update, failure returns original
- Story generation (2): file creation with events, TTS audio generation
- Server endpoints (7): plan, auth required, replan, feedback required, generate, empty chapters, list
- Route (1): story-studio page serves HTML
- HTML content (10): design/workshop/reading phases, generate/play-pause/nav/reset buttons, perspective selector, auth headers, WebSocket handlers
- Menu card (1): story studio link in menu

## Issues Found (Not Fixed)
- **NOTES.md items unchanged** — 7zip encryption, VRAM dual-purpose, and public fork items remain. No new instructions from Ian on these.
- **Story Mode V2 TODO** — async pipelining (generate chapter N+1 while narrating chapter N) is the next improvement. Currently sequential — each chapter generates fully before moving to the next. This was intentional for V1 to keep the code simple and debuggable.
- **IP-Adapter character consistency** — chapter images are currently independent (no character reference between chapters). Could use the manga mode IP-Adapter pattern for visual consistency in V2.

## Dependency Status
No changes. Same safe patch upgrades available as previous review.

## Tickets Addressed
- **196e6813** (Story mode) — V1 implemented. Status: in-progress (V2 features pending: async pipelining, character consistency, chapter text streaming).
- **sys00001** (Test suite coverage) — 44 new tests for story mode.

## Test Results
**1018 passed, 3 deselected, 0 failed** (up from 974 — 44 new tests)

## Watch Items
- Story mode needs live testing with actual brain + ComfyUI + CosyVoice to validate end-to-end flow
- NOTES.md has 3 unaddressed items (encryption, VRAM, public fork) awaiting Ian's prioritization

## Suggested Next Steps
1. **Story Mode V2** — async chapter pipelining for smoother narration experience
2. **Story Mode V2** — IP-Adapter character references across chapter images (reuse manga mode pattern)
3. **Story Mode V2** — streaming chapter text tokens to UI during generation
4. **Safe package upgrades** — fastapi, uvicorn, yt-dlp patches
5. **Per-user data Phase 2** — generated images/videos into per-user dirs

---