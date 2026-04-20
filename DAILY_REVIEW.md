# Review - 2026-04-20 Evening (One Hundred and Thirty-Fifth Review)

## Summary

Fixed both Telegram bugs Ian reported in NOTES.md: (1) echo bug — Amina was sending the user's own message back as her response, (2) unnatural prose — Amina was writing dramatic system-prompt regurgitation ("machine in your 5090, fiercely loyal") instead of natural text messages.

## Changes Made

### 1. Autonomous wake prompt isolation (`src/main_service.py`)

**Echo bug fix:** When the scheduler fires a wake-up, it puts a massive multi-paragraph prompt (`[Autonomous Wake-Up] You woke yourself up...`) into the INPUT_QUEUE. This prompt was being stored as the "user" text in `memory.recent`. When Ian replied via Telegram, `get_context()` rendered it as `User: [Autonomous Wake-Up] You woke yourself up...` — the LLM saw this fake "user" message in context alongside Ian's real message and got confused, echoing his input.

**Fix:** Autonomous wake prompts (detected by `[Autonomous Wake-Up]` prefix) are now stored as `"[autonomous]"` marker in memory, similar to how login greetings use `"[greeting]"`. This keeps the wake prompt out of the visible recent context.

### 2. Slim system prompt for autonomous messages (`src/main_service.py`)

**Unnatural prose fix:** The wake prompt's "be natural, be real" guidance was overwhelmed by the full system prompt: personality ("advanced feminine android assistant"), tool dispatch rules (14 tool tags + 7 rules + 8 examples), system status block, and dev tickets context. The LLM read "android assistant" and regurgitated it as "I'm a machine in your 5090."

**Fix:** Autonomous wake-ups now bypass the full personality + chat system prompt and use a minimal 3-line prompt: "You are Amina. You are texting {user} via Telegram. Write like a real person sending a text message — short, casual, natural." No tool tags, no system status, no "android" language. The wake prompt itself already contains recent context, so memory context injection is also skipped.

### 3. Memory context handling for autonomous turns (`src/memory/memory_manager.py`)

Updated `get_context()` in both current-session and prior-session rendering to treat `[autonomous]` turns the same as `[greeting]` turns — show only Amina's reply, no fake "User:" line. Also updated `add_turn()` auto-title logic to skip autonomous turns.

### 4. Improved [SCHEDULE] line stripping (`src/main_service.py`)

Added a more robust regex to strip full `[SCHEDULE] task_type="wake" time="2026-04-21 14:30"` lines from the clean reply, including ISO datetime formats with 'T' separator. Previously only partial matches were caught.

### 5. Test updates (`tests/test_chats.py`)

Updated 2 source-inspection tests (`test_greeting_context_omits_user_line`, `test_main_service_stores_greeting_marker`) to check for both `[greeting]` and `[autonomous]` markers.

## Issues Found (Not Fixed)

2 pre-existing test failures (not from this session):
- `test_cleanup_removes_old_files` (image_gen) — timing issue with file age check
- `test_leaderboard_duration_filter` — ffprobe mock not filtering correctly

## Dependency Status

No changes.

## Tickets Addressed

- **sched001** (Autonomous scheduling + text messaging): V13 — fixed echo bug + unnatural prose. Status: in-progress (monitoring needed to confirm fixes work in production).

## Test Results

```
1408 passed, 2 failed (pre-existing), 2 deselected in 34.14s
```

0 regressions from this session's changes.

## Watch Items

- **Telegram message quality:** The slim system prompt is a significant change — Amina will no longer see tool tags or full personality during autonomous wake-ups. Monitor whether her messages become more natural without losing her personality. If she becomes too generic, the slim prompt could include a one-line personality hint.
- **Tool dispatch from wake-ups:** The wake prompt still mentions `[IMAGE]`, `[COMPOSER]`, and `[SCHEDULE]` as options. These tags are detected post-streaming by the `TOOL_TAG_MAP` regardless of system prompt content. Should still work, but worth monitoring.
- **Wake prompt frequency:** Ian mentioned ~9 messages/day. The adaptive scheduling (8-24h active, 16-30h no response, 24-48h 2+ unanswered) should naturally reduce this, but the core issue was quality, not quantity.

## Suggested Next Steps

1. Test the Telegram bot with these fixes — send a wake-up, reply to it, and verify no echo
2. If the natural texting is still not right, the slim system prompt can be tuned further
3. The 2 pre-existing test failures should be investigated and fixed

---

# Review - 2026-04-20 (One Hundred and Thirty-Fourth Review)

## Summary

Addressed both items from Ian's NOTES.md: (1) Fixed workspace fix-retry path to support edit_file and other tools via shared `_dispatch_tool()` helper, plus graceful handling of KV cache exhaustion crashes. (2) Extracted 3 route groups from server.py into `src/interface/routes/` modules, reducing server.py from 2422 to 1937 lines (~485 lines removed).

## Changes Made

### 1. Workspace fix-retry tool dispatch (`src/interface/routes/workspace.py`)

**Problem:** When the workspace agent hit console errors and the fix-retry path was triggered, it could only process `--- FILE:` markers (full file writes). If the agent tried to use `edit_file`, `read_file`, or any other tool during error recovery, the tool call was silently ignored. This forced the agent into full-file rewrites, which often produced broken results.

**Fix:**
- Extracted shared `_dispatch_tool()` helper function that handles all synchronous tool commands (read_file, edit_file, search, append_file, delete_file, note, diff). The async `run` command returns a sentinel value `"__ASYNC_RUN__"` for inline handling.
- Refactored the main tool-calling loop to use `_dispatch_tool()` instead of inline if/elif chains.
- Added a proper tool-calling loop to the fix-retry path (up to 3 rounds), so the agent can now read files, make targeted edits, and iterate during error recovery — exactly the same tool support as the main execution path.

### 2. KV cache exhaustion handling (`src/interface/routes/workspace.py`)

**Problem:** When the agent's context grew too large (many files, many tool rounds), `Llama.eval(decode): Failed completely even with batch size 1` crashed the entire workspace step with an unhandled exception.

**Fix:** Added try/except around the streaming loop that catches eval/decode/batch errors. On KV cache exhaustion, the agent stops gracefully with a user-facing message ("Context too large, stopping") instead of crashing. The session state is set to "stopped" so the user can adjust and restart.

### 3. Server.py route extraction (`src/interface/routes/`)

**Problem:** server.py was 2422 lines — too large to navigate efficiently. Ian requested splitting it into containerized services.

**Fix:** Extracted 3 route groups into new modules:

| Module | Routes | Lines |
|--------|--------|-------|
| `routes/tickets.py` | Tickets CRUD, recent-activity, tickets-context | ~170 |
| `routes/chat.py` | Command dispatch, chat message, multi-chat management | ~120 |
| `routes/memory.py` | Memory (profile facts) CRUD, personality API | ~230 |

Each module uses `APIRouter`, imports `_srv` helpers via `import src.interface.server as _srv`, and is registered via `app.include_router()`. Server.py re-exports key symbols for backwards compatibility with tests and other modules.

**server.py: 2422 → 1937 lines** (down 20%). Combined with the existing `routes/workspace.py`, `routes/image_studio.py`, `routes/leaderboard.py`, and `routes/story.py`, this brings total extracted routes to 7 modules.

### 4. Test fixes (`tests/test_memory_api.py`, `tests/test_workspace_v2.py`)

**Problem:** Route extraction caused 17 test failures:
- Memory API tests patched `server_mod.data_dir` / `server_mod.PROTECTED_USERS` but the actual route code now uses `memory_mod.data_dir` / `memory_mod.PROTECTED_USERS`.
- Workspace source-inspection tests checked `_run_workspace_agent` for tool dispatch code that now lives in `_dispatch_tool`.
- Workspace session tests broke because fixture teardown used `server_mod._workspace_sessions = original` (replaces binding) instead of in-place mutation (the dict is shared between server.py and routes/workspace.py).

**Fixes:**
- Memory API fixture patches both `server_mod` and `memory_mod` for `data_dir` and `PROTECTED_USERS`.
- 3 standalone memory tests (default user access, personality, user list) also patch `memory_mod.data_dir`.
- 5 workspace source-inspection tests updated to inspect `_dispatch_tool` instead of `_run_workspace_agent`.
- Workspace session fixture teardown uses `dict.clear()` + `dict.update()` for in-place restoration.

## Issues Found (Not Fixed)

2 pre-existing test failures (not from this session):
- `test_cleanup_removes_old_files` (image_gen) — timing issue with file age check
- `test_leaderboard_duration_filter` — ffprobe mock not filtering correctly

## Dependency Status

No changes.

## Tickets Addressed

- **70e54a14** (Workspace improvements): Fix-retry now supports edit_file via _dispatch_tool helper. KV cache crash handled gracefully. Status: in-progress.

## Test Results

```
1408 passed, 2 failed (pre-existing), 2 deselected in 33.27s
```

0 regressions from this session's changes. All 1408 passing tests are clean.

## Watch Items

- **Further server.py extraction:** ~1937 lines remain. Candidates for future extraction: music/playlist routes, gallery/media routes, settings routes, service management routes, WebSocket handlers. Each extraction should be done incrementally with test verification.
- **Module-level variable pattern:** When extracting routes, module-level variables (data_dir, PROTECTED_USERS) become independent copies. Re-exports provide backwards compatibility but tests must patch both locations. Future extractions should use this same pattern.
- **Workspace fix-retry effectiveness:** The _dispatch_tool sharing means the fix path now has the same tool capabilities as the main path. Monitor whether agents actually use edit_file during error recovery vs falling back to rewrites.
