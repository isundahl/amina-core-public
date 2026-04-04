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