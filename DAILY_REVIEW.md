# Review - 2026-04-20 Night (One Hundred and Thirty-Sixth Review)

## Summary

Continued public fork route extraction per Ian's NOTES.md request. Extracted 2 more route modules from server.py (services + playlist workshop), bringing it from 1937 to 1154 lines. Also fixed the 2 pre-existing test failures that have been carrying since review 135.

## Changes Made

### 1. Service management routes (`src/interface/routes/services.py`, NEW ~480 lines)

Extracted all service management endpoints from server.py into a new route module:
- Service state & VRAM endpoints (`/api/service/state`, `/api/service/vram`)
- Composer toggle (`/api/service/composer`)
- Image gen toggle (`/api/service/image_gen`)
- Desktop agent toggle (`/api/service/desktop_agent`)
- PersonaPlex toggle + prompt generation (`/api/service/personaplex`)
- Service ownership (`/api/service/owners`, `/api/service/deload-response`)
- TTS/STT toggles (`/api/service/tts`, `/api/service/stt`)
- Schedule CRUD (`/api/schedule`)
- Vision frame + screenshot (`/api/vision/frame`, `/api/vision/screenshot`)
- `_apply_voice_preference()` helper

### 2. Playlist workshop routes (`src/interface/routes/playlist.py`, NEW ~190 lines)

Extracted all playlist workshop endpoints:
- Plan generation (`/api/playlist/workshop/plan`)
- Track replanning (`/api/playlist/workshop/replan-track`)
- DJ intro regeneration (`/api/playlist/workshop/regenerate-intro`)
- Playlist generation from plan (`/api/playlist/workshop/generate`)

### 3. server.py updates

- Removed ~780 lines of extracted code
- Added re-exports from both new modules for backwards compatibility with tests
- Added `app.include_router()` calls for `_services_router` and `_playlist_router`
- **server.py: 1937 → 1154 lines** (40% reduction this session, 52% total reduction from original 2422)

### 4. Test fixes — 2 pre-existing failures resolved

Both failures were caused by the same pattern: tests patching `src.interface.server.X` for functions that actually run in extracted route modules. The re-export creates a copy of the name in server.py, but `mock.patch()` on the copy doesn't affect the original module.

- **`test_cleanup_removes_old_files`** (test_image_gen.py): Changed patch target from `src.interface.server._REFERENCE_IMAGE_DIR` to `src.interface.routes.image_studio._REFERENCE_IMAGE_DIR`
- **`test_leaderboard_duration_filter`** (test_leaderboard.py): Changed patch target from `src.interface.server._get_mp3_duration` to `src.interface.routes.leaderboard._get_mp3_duration`

### 5. Test fixes — 2 extraction-related failures

- **`test_vram_check_endpoint_exists`** (test_memory_api.py): Updated source file path from `server.py` to `routes/services.py`
- **`test_tts_api_passes_voice_id_on_start`** (test_user_encryption.py): Updated `inspect.getsource()` to read from `routes/services.py` (with server.py pre-import to avoid circular import)

## Route Module Summary (9 modules total)

| Module | Lines | Routes |
|--------|-------|--------|
| `routes/services.py` | ~480 | Service state, VRAM, toggles, schedule, vision |
| `routes/image_studio.py` | ~350 | Image gen, gallery, video, media sharing |
| `routes/workspace.py` | ~280 | Workspace agent, sandbox operations |
| `routes/memory.py` | ~230 | Memory CRUD, settings, voices |
| `routes/playlist.py` | ~190 | Playlist workshop (plan, replan, generate) |
| `routes/tickets.py` | ~170 | Ticket CRUD |
| `routes/leaderboard.py` | ~160 | Leaderboard, ratings |
| `routes/chat.py` | ~120 | Chat messages, multi-chat |
| `routes/story.py` | ~90 | Story studio |

## Issues Found (Not Fixed)

None! Both pre-existing failures resolved this session.

## Dependency Status

No changes.

## Tickets Addressed

- **pub00001** (Public fork preparation): 8th iteration. Extracted services + playlist routes. server.py now 1154 lines (was 2422). 9 route modules. Next: workspace routes, ComfyUI path config.

## Test Results

```
1410 passed, 0 failed, 2 deselected in 33.83s
```

0 regressions. 2 pre-existing failures fixed (+2 from 1408).

## Watch Items

- **Circular import pattern:** When tests directly import a route module (e.g., `import src.interface.routes.services`), it triggers `import src.interface.server` which then tries to import from the route module at the bottom — circular. Works at runtime because server.py loads first. Tests that need to inspect route modules should `import src.interface.server` first. Document this pattern.
- **Patch target pattern:** After route extraction, any test that patches `src.interface.server.function_name` for a function that moved to a route module will silently pass the patch but the function won't actually be mocked. Tests must patch `src.interface.routes.module.function_name` instead. The re-export pattern means both paths exist, but only the route module path is the "real" one.
- **Next extraction candidates:** Remaining in server.py (~1154 lines): WebSocket handler (~200 lines), auth/login (~150 lines), music playback APIs (~100 lines), page route factory (~80 lines), core infrastructure (set_deps, broadcast, sessions, etc.). Workspace routes could also be split if they grow.
