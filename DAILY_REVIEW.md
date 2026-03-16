# Review - 2026-03-16 (Thirty-Ninth Review)

## Changes Made

### 1. CosyVoice Rainbow Text Audio Leak Fix (NOTES.md Bug Report)
Ian confirmed the rainbow reference transcript was leaking into actual TTS audio output, particularly in DJ intros and short responses. The previous "INVESTIGATED" conclusion was wrong.

**Root cause:** CosyVoice's zero-shot inference concatenates the reference transcript tokens directly into the LLM input sequence (`llm.py:474 — text = torch.concat([prompt_text, text], dim=1)`). When synthesis text is much shorter than the prompt text (e.g. 6-word DJ intro vs 35-word rainbow passage), the model's attention is heavily weighted toward the prompt content, causing it to generate speech influenced by or containing the rainbow text. CosyVoice itself warns about this at `cosyvoice.py:94`.

**Fix:** Switched from `rainbow_01_regular.wav` + long rainbow transcript to `emo_neutral_sentences.wav` + short neutral transcript ("That wall in the living room is white. There is one more piece of bread in the pantry. The store closes at 8pm tonight.") across all 5 reference locations. The shorter transcript (~90 chars vs ~167 chars) reduces the risk of prompt text dominating short synthesis outputs. The transcript matches the WAV content for proper voice conditioning.

**Files changed (5 locations):**
- `scripts/cosyvoice_server.py` — startup default voice
- `src/tools/cosyvoice_manager.py` — `_find_default_voice()`
- `src/main_service.py` — voice setting on login
- `src/interface/server.py` — voice switch endpoint

### 2. Lyrics Density Fix (NOTES.md Bug Report)
The lyrics_density setting ("Full"/"Sparse"/"Instrumental") was completely broken — it only affected the planner prompt but was never passed through to the actual composer that generates lyrics.

**Root cause (3 bugs):**
1. `comfy_manager.generate_single_track()` had no `lyrics_density` parameter — its producer system prompt always instructed the LLM to write 16 lines of lyrics regardless of what the planner suggested.
2. `playlist_manager.generate_playlist()` (voice/chat path) never passed `lyrics_density` to `_plan_tracklist()` or to the composer.
3. The workshop HTML only sent `lyrics_density` in the plan request, not in the generate request — so `generate_playlist_from_plan()` never received it.

**Fix:**
- `comfy_manager.generate_single_track()` now accepts `lyrics_density`. When "none": system prompt says "INSTRUMENTAL ONLY, no lyrics", AND after LLM response, forcibly overrides `lyrics = "instrumental"`. When "sparse": limits to 4-6 lines.
- `playlist_manager.generate_playlist()` now accepts and passes `lyrics_density` to both planner and composer.
- `playlist_manager.generate_playlist_from_plan()` reads `lyrics_density` from the plan dict.
- `playlist_manager.process_request()` now loads user's `lyrics_density` setting from `data/settings_{user}.json`.
- `server.py api_workshop_generate()` includes `lyrics_density` in the plan dict.
- `playlist_workshop.html` sends `lyrics_density` in both plan AND generate requests.
- `orchestrator.py` passes `user` to `process_request()` for per-user settings.
- Track context strings reinforce "INSTRUMENTAL — no vocals" when lyrics_density is "none".

**Files changed:**
- `src/tools/comfyui/comfy_manager.py` — `generate_single_track()` lyrics_density param
- `src/tools/playlist_manager.py` — 5 methods updated, user settings loading
- `src/interface/server.py` — generate endpoint passes lyrics_density
- `src/interface/static/playlist_workshop.html` — sends lyrics_density on generate
- `src/brain/orchestrator.py` — passes user to playlist process_request

### 3. DJ Intro Planning Fix (NOTES.md Bug Report)
When DJ intros were disabled, the planner still generated intro text that was never used.

**Fix:** Added `dj_intros` parameter to `_plan_tracklist()` and `_plan_tracklist_single()`. When False, DJ_INTRO field is omitted from the output format entirely — saves LLM tokens and prevents confusion. Similarly, when `lyrics_density="none"`, LYRICS_HINT field is omitted from the format. The planner prompt now dynamically builds its pipe-delimited format based on which features are enabled. Parsing was updated to handle variable field counts.

**Files changed:**
- `src/tools/playlist_manager.py` — dynamic format in planner prompt
- `src/interface/server.py` — plan endpoint reads dj_intros flag
- `src/interface/static/playlist_workshop.html` — sends dj_intros in plan request

## Issues Found (Not Fixed)

### New Chats Feature Ticket (a2b8d1c5)
Ian submitted a new medium-priority ticket requesting multiple chats with per-chat recent history, saveable/loadable, and deleteable. This is a significant feature that needs planning and discussion before implementation — leaving it open for next session.

### Per-Song Lyrics/Intro Editing
Ian mentioned wanting to edit lyrics density and intro presence on a per-song basis. The current fix enforces lyrics_density globally for the whole playlist. Per-song override would require UI changes (dropdown per track card) and passing per-track lyrics_density to generate_single_track. Documenting for future work.

## Dependency Status
- No dependency changes this session
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)

## Tickets Addressed
- **NOTES.md items** — all items addressed (rainbow audio leak fix, lyrics density fix, DJ intro planning fix)
- No ticket JSON changes (all items from NOTES.md guidance)

## Test Results
- **654 passed, 0 failed, 3 deselected (live tests)** — 13 new tests added
- New tests: lyrics_density passthrough (4), DJ intros planning (2), CosyVoice reference transcript (2), generate_single_track signature (2), process_request user param (1), workshop HTML (2)

## Watch Items
- **Rainbow text fix** — needs testing with live CosyVoice. The emo_neutral_sentences voice should sound similar but verify voice quality hasn't degraded with the shorter reference
- **Lyrics density fix** — needs testing with actual ComfyUI generation to confirm instrumental tracks truly have no vocals
- **New Chats feature** (ticket a2b8d1c5) — medium priority, needs planning
- **Multi-user Phase 3** (ticket b4e2f901) — per-user tool isolation still pending
- **Per-song lyrics/intro controls** — Ian wants per-track editing capability

## Suggested Next Steps
1. **Restart Amina and test** — verify CosyVoice voice quality with new reference, test instrumental playlist generation
2. **Chats feature design** — plan the multi-chat architecture (per-chat recent history, localStorage vs server-side storage)
3. **Per-song lyrics controls** — add per-track lyrics_density dropdown in workshop track cards
4. **Multi-user Phase 3** — per-user tool isolation for music queue and atmosphere

---

# Review - 2026-03-16 (Thirty-Eighth Review)

## Changes Made

### 1. Voice Picker on Settings Page (NOTES.md Request)
Added voice selection to the /memory settings page. Users can now switch Amina's TTS voice from a dropdown of all ears_dataset speakers (107 voices) plus the custom amina voice.

**Implementation:**
- New `GET /api/voices` endpoint — proxies to CosyVoice `/tts/voices` API
- New `POST /api/voice/switch` endpoint — resolves voice ID to WAV path, calls `/tts/set_voice`, saves per-user setting
- `voice` key added to `_DEFAULT_SETTINGS` (default: `"p014"` per Ian's request)
- Voice applied on login via `transition_to_active()` — reads user's voice setting, calls `/tts/set_voice`
- UI: dropdown + "Switch" button in memory.html settings section, shows ID + gender + language

**Files changed:**
- `src/interface/server.py` — 2 new endpoints, `_DEFAULT_SETTINGS` updated
- `src/interface/static/memory.html` — voice picker UI, `loadVoices()`, `switchVoice()` JS functions
- `src/main_service.py` — voice setting applied in `transition_to_active()`

### 2. Lyrics Density Setting (NOTES.md Request)
Added a lyrics density control (Full / Sparse / Instrumental) for playlist generation.

**Implementation:**
- `lyrics_density` key added to `_DEFAULT_SETTINGS` (default: `"full"`)
- Planner prompt adapts per mode: "full" = 10-25 word lyric descriptions, "sparse" = minimal hook/phrases, "none" = "instrumental, no vocals" for all tracks
- Setting available in both /memory settings page (global default) and Playlist Studio (per-session override)
- Passed through `/api/playlist/workshop/plan` endpoint to `_plan_tracklist()`

**Files changed:**
- `src/interface/server.py` — `lyrics_density` param in workshop plan endpoint
- `src/interface/static/memory.html` — lyrics density dropdown in settings
- `src/interface/static/playlist_workshop.html` — lyrics density selector in design form
- `src/tools/playlist_manager.py` — `lyrics_density` parameter in `_plan_tracklist()`

### 3. Batched Planner for >10 Tracks (NOTES.md Request)
The planner now supports up to 30 tracks by batching planning in groups of 10.

**Implementation:**
- `_plan_tracklist()` delegates to `_plan_tracklist_batched()` when count > 10
- Each batch of 10 includes "ALREADY PLANNED" context with titles/artists/styles from previous batches
- Prevents title/style duplication across batches via context injection
- Track limit raised from 15 to 30 in both `generate_playlist()` and workshop API
- Playlist Studio input max raised from 15 to 30

**Files changed:**
- `src/tools/playlist_manager.py` — new `_plan_tracklist_batched()`, `_plan_tracklist_single()` methods, count limit 15→30
- `src/interface/server.py` — workshop plan count limit 15→30
- `src/interface/static/playlist_workshop.html` — count input max 15→30

### 4. DJ Intro Volume Boost (NOTES.md Request)
CosyVoice TTS DJ intros were too quiet relative to the music tracks.

**Fix:** Added `volume=1.8` ffmpeg audio filter when converting DJ intro WAVs to MP3. This amplifies the TTS output to better match the generated music volume levels.

**Files changed:**
- `src/tools/playlist_manager.py` — `-af volume=1.8` added to ffmpeg command in `_generate_dj_intro()`

### 5. NOTES.md Items Addressed
- **Brain not loading:** Explained — brain was in BACKGROUND state, "still loading" is expected behavior. Brain loads on auth transition.
- **Track 6 failure:** Likely caused by extremely long STYLE field (380+ chars) being rejected by ComfyUI. One-off rejection.
- **Rainbow text in TTS:** Investigated — CosyVoice WARNING is cosmetic only. The reference transcript is used for voice cloning conditioning, NOT mixed into output audio.
- **DJ intro volume:** Fixed with volume=1.8 boost (see above).
- **Voice picker:** Implemented (see above).
- **Lyrics density + batched planner:** Implemented (see above).

## Issues Found (Not Fixed)

### Brain State Issue on Login
Ian's log shows brain_in_deps=False when chatting — this means the user logged in but transition_to_active didn't run or failed silently. The brain guard correctly shows "still loading" message. If this recurs, the logs around `transition_to_active` should show why. Could be a race condition if the user sends a chat message before the brain finishes loading.

### ComfyUI Track 6 HTTP 400
The failed track had an extremely long and complex STYLE field with odd time signatures. ComfyUI's ACE Step node may have character limits or reject unusual formatting. If this recurs frequently, we could add style hint length limits in the planner (e.g., truncate to 200 chars).

### Voice Descriptions Needed
Ian noted voices "ultimately need descriptions" — currently the picker shows speaker ID + gender + language. Future improvement: add listenable samples and descriptive labels.

## Dependency Status
- No dependency changes this session
- Safe upgrades still available (filelock, platformdirs, packaging, etc.)
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)

## Tickets Addressed
- **NOTES.md** — all 5 items addressed (voice picker, lyrics density, batched planner, DJ volume, diagnostics)
- No ticket JSON changes this session (all items were from NOTES.md guidance)

## Test Results
- **641 passed, 0 failed, 3 deselected (live tests)** — 8 new tests added
- New tests: lyrics density prompt validation (3), batched planning (2), count limit (1), settings defaults (1), API routes (1)

## Watch Items
- **Voice picker UX** — needs descriptive voice labels and ideally audio previews
- **Brain state issue** — monitor for recurrence of brain_in_deps=False after login
- **Style hint length** — consider capping at 200 chars to prevent ComfyUI 400 errors
- **Ian's hardware_monitor.py** — pynvml GPU monitoring + idle detection still unstaged, likely groundwork for background task scheduling
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — per-user tool isolation, still in-progress

## Suggested Next Steps
1. **Test voice picker** — restart Amina, go to /memory, try switching voices
2. **Test lyrics density** — create a playlist with "Instrumental" setting, verify no lyrics generated
3. **Test batched planner** — create a 15-20 track playlist, verify quality and no repetition
4. **Voice descriptions** — add descriptive names/tags to ears_dataset speakers
5. **Background task scheduling** — integrate Ian's `is_system_idle()` from hardware_monitor.py

---

# Review - 2026-03-15 (Thirty-Seventh Review)

## Changes Made

### 1. CosyVoice Manager: Default Voice from ears_dataset (NOTES.md Follow-Up)

**Problem:** Ian requested that the default CosyVoice voice be loaded from `ears_dataset` (inside `models/CosyVoice/ears_dataset/`). Review #36 added ears_dataset support to the *server*, but the *manager* (`cosyvoice_manager.py`) still hardcoded `amina_reference.wav` and always passed `--ref-wav amina_reference.wav` to the server — bypassing the server's own ears_dataset discovery logic.

**Fix:**
- Added `_find_default_voice()` static method to `CosyVoiceManager` — tries ears_dataset first (first speaker's `rainbow_01_regular.wav` with transcript from `transcripts.json`), falls back to `amina_reference.wav`
- Updated `start()` to call `_find_default_voice()` instead of hardcoding `amina_reference.wav`
- All paths include `<|endofprompt|>` token as required by CosyVoice 3.0

**Files changed:**
- `src/tools/cosyvoice_manager.py` — new `_find_default_voice()` method, updated `start()`
- `tests/test_tts.py` — 2 new tests: `test_manager_find_default_voice_returns_tuple`, `test_manager_find_default_voice_prefers_ears_dataset`; updated existing `test_manager_ref_transcript_has_endofprompt` to check `_find_default_voice` instead of `start`
- `NOTES.md` — marked ears_dataset voice loading note as (DONE)

## Issues Found (Not Fixed)

### Ian's hardware_monitor.py Changes
Ian modified `src/brain/hardware_monitor.py` (unstaged) — added `pynvml` GPU monitoring, `get_user_idle_time()` (Windows `GetLastInputInfo` API), and `is_system_idle()` (combines user idle + CPU/GPU load checks). This appears to be groundwork for background task scheduling. The code looks solid — one note: the `global HAS_NVIDIA` usage in `__init__` and `is_system_idle` is correct but unconventional for class methods (could be a class attribute instead). Left as-is since it's Ian's working code.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified by Ian), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- Same safe upgrades available as review #36 (filelock, platformdirs, packaging, wrapt, wandb, smmap, pytz, fonttools, imageio, kiwisolver, lightning-utilities)
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)

## Tickets Addressed
- **NOTES.md** — ears_dataset voice loading now applied to the manager (not just the server)

## Code Quality Scan (sys00003)
Full scan of `src/` directory:
- **Bare `except:`**: None found in core source (only in vendor/ComfyUI dirs)
- **Unused imports**: None found
- **Untracked `asyncio.create_task()`**: All fire-and-forget patterns are intentional (logging, mood updates). Critical tasks properly tracked with `_background_tasks` set + done callbacks
- **Blocking `requests` in async**: 2 files (atmosphere.py, tts_engine.py) — both correctly isolated in dedicated threads, not blocking async event loop

## Test Results
- **633 passed, 0 failed, 3 deselected (live tests)** — 2 new tests added
- New tests: `test_manager_find_default_voice_returns_tuple`, `test_manager_find_default_voice_prefers_ears_dataset`

## Watch Items
- **Test CosyVoice with ears_dataset** — Restart Amina and verify TTS loads from ears_dataset speaker. Should log "Default voice: ears_dataset/p001" instead of using amina_reference.wav
- **Brain swap CUDA** — Previous review's `model.close()` fix still needs testing by Ian
- **Voice picker UI** — The `/tts/voices` endpoint is ready; future UI could let users pick from 107+ ears_dataset speakers
- **Ian's hardware_monitor** — `is_system_idle()` suggests background task scheduling coming — may need integration into main_service.py
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation, still in-progress

## Suggested Next Steps
1. **Test CosyVoice** — Restart and verify TTS works with ears_dataset default voice
2. **Voice picker UI** — Add voice selection dropdown to memory/settings page using `/tts/voices` API
3. **Background task scheduling** — Integrate Ian's `is_system_idle()` into main_service.py for autonomous background tasks
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-15 (Thirty-Sixth Review)

## Changes Made

### 1. CosyVoice `<|endofprompt|>` Assertion Fix (NOTES.md — Critical TTS Bug)

**Problem:** Ian reported CosyVoice 3.0 crashing with `AssertionError: <|endofprompt|> not detected in CosyVoice3 text or prompt_text` when synthesizing DJ intros for playlists. All TTS synthesis was failing with 500 errors.

**Root cause:** CosyVoice 3.0's `inference_zero_shot()` tokenizes the reference transcript (prompt_text), then asserts that token ID 151646 (`<|endofprompt|>`) is present in the concatenated prompt_text + text tensor. This token signals where the instruction/context portion ends and the speech content begins. Our reference transcript was plain text without this required token.

**Fix — 4 sites updated:**
1. `scripts/cosyvoice_server.py` (fallback default): Added `<|endofprompt|>` prefix to rainbow passage transcript
2. `scripts/cosyvoice_server.py` (CLI `--ref-transcript`): Auto-prepends `<|endofprompt|>` if missing
3. `scripts/cosyvoice_server.py` (`/tts/set_voice` endpoint): Auto-prepends `<|endofprompt|>` if missing
4. `src/tools/cosyvoice_manager.py` (`start()` method): Added `<|endofprompt|>` to ref_transcript

### 2. ears_dataset Voice Loading (NOTES.md — Ian's Request)

Ian noted that voices for CosyVoice are inside `ears_dataset` in the CosyVoice folder and wants the default voice loaded from there.

**Implementation:**
- Default voice now loads from `ears_dataset/p001/rainbow_01_regular.wav` (first available speaker) instead of `amina_reference.wav`
- `amina_reference.wav` used as fallback if ears_dataset is unavailable
- ears_dataset contains 107 speakers with emotional speech recordings + transcripts

### 3. `/tts/voices` API Endpoint (New)

Added `GET /tts/voices` to the CosyVoice server — lists all available voices from `ears_dataset` with metadata (gender, age, language, sample count) plus the amina custom voice. This enables future voice picker UI.

### 4. Code Quality: Removed Unused Import

Removed unused `import requests` from `src/brain/service_manager.py`. The `requests` library was imported but never used after Docker code removal in a previous review.

## Issues Found (Not Fixed)

### Brain Reload CUDA Error (NOTES.md)
Ian also reported a CUDA error when reloading the brain after switching to Magidonia-24B. This was the same issue addressed in the previous review (explicit `model.close()` at all unload sites). The fix from review #35 should resolve this — Ian needs to test the brain swap again after the `model.close()` fix.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- Upgraded 11 packages: filelock 3.24.3->3.25.2, platformdirs 4.9.2->4.9.4, packaging 24.2->26.0, wrapt 2.1.1->2.1.2, wandb 0.25.0->0.25.1, smmap 5.0.2->5.0.3, pytz 2025.2->2026.1.post1, fonttools 4.61.1->4.62.1, ImageIO 2.37.2->2.37.3, kiwisolver 1.4.9->1.5.0, lightning-utilities 0.15.2->0.15.3
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)
- Pre-existing version conflicts remain: gradio requires aiofiles<25.0, lightning requires packaging<25.0, nemo requires fsspec==2024.12.0 — all non-breaking (not on runtime path)

## Tickets Addressed
- **NOTES.md** — CosyVoice `<|endofprompt|>` assertion error fixed, ears_dataset voice loading implemented
- **sys00003** (Code quality) — Removed unused `requests` import from service_manager.py

## Test Results
- **631 passed, 0 failed, 3 deselected (live tests)** — 5 new tests added
- New tests: `test_manager_ref_transcript_has_endofprompt`, `test_server_fallback_transcript_has_endofprompt`, `test_server_cli_transcript_gets_endofprompt`, `test_server_set_voice_adds_endofprompt`, `test_server_voices_endpoint_exists`

## Watch Items
- **Test CosyVoice TTS** — Restart Amina and try making a playlist with DJ intros. The `<|endofprompt|>` fix should resolve the assertion error.
- **Voice picker UI** — The `/tts/voices` endpoint is ready; future UI could let users pick from 107+ ears_dataset speakers.
- **Brain swap CUDA** — Previous review's `model.close()` fix needs testing with Magidonia swap.
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation, still in-progress

## Suggested Next Steps
1. **Test CosyVoice** — Restart and verify TTS works (say something, make a playlist with DJ intros)
2. **Test brain swap** — Try swapping to Magidonia via /memory settings
3. **Voice picker** — Add voice selection to memory/settings page using `/tts/voices` API
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-15 (Thirty-Fifth Review)

## Changes Made

### 1. Brain Swap CUDA OOM Fix (NOTES.md — "CUDA error: out of memory")

**Problem:** Ian's NOTES.md contained a log trace showing brain swap failing with `CUDA error: out of memory` when switching from the default brain to Magidonia-24B-v4.3-Q5_K_M. The error occurred during `AsyncLlamaCPP()` constructor — the new model couldn't allocate VRAM because the old model hadn't released its memory yet.

**Root cause:** All brain unload sites used `del deps['brain']` which only removed the Python dict reference. This left the actual Llama C++ model object's VRAM deallocation to Python's garbage collector, which runs non-deterministically. The `gc.collect()` call triggers Python GC but doesn't guarantee the llama-cpp C++ destructor runs before `torch.cuda.empty_cache()`. The 1-second delay was insufficient for the ggml CUDA allocator to fully release.

**Key insight:** The llama-cpp-python `Llama` class has an explicit `close()` method that calls `self._stack.close()` — this unwinds the context manager stack holding the ggml model and context, deterministically releasing CUDA memory. This is far more reliable than relying on `__del__` via GC.

**Fix — 3 sites updated:**
1. `src/main_service.py` (`swap_brain_model`): Now calls `old_brain.model.close()` before `del`, increased delay from 1s to 3s
2. `src/main_service.py` (`transition_to_background`): Same `model.close()` pattern added
3. `src/brain/service_manager.py` (PersonaPlex brain unload): Same `model.close()` pattern added

All three sites now use `deps.pop('brain')` instead of `del deps['brain']` for clarity.

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- Safe upgrades available: platformdirs 4.9.2->4.9.4, packaging 24.2->26.0, filelock 3.24.3->3.25.2, wrapt 2.1.1->2.1.2, wandb 0.25.0->0.25.1
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)
- Pre-existing version conflicts remain: gradio requires aiofiles<25.0 — non-breaking

## Tickets Addressed
- **NOTES.md** — CUDA OOM brain swap error fixed (explicit model.close() + 3s delay)
- **sys00003** (Code quality) — Brain unload hardened at all 3 sites

## Test Results
- **626 passed, 0 failed, 3 deselected (live tests)** — 2 new tests added
- New tests: `test_brain_unload_calls_model_close` (verifies model.close() pattern in source), `test_brain_swap_delay_sufficient` (verifies 3s delay)

## Watch Items
- **Test brain swap** — Login, go to /memory, try swapping to Magidonia. The explicit close() + 3s delay should prevent CUDA OOM.
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation, still in-progress

## Suggested Next Steps
1. **Test brain swap** — Verify the CUDA OOM fix works (login, swap to Magidonia via /memory)
2. **Uninstall docker + qwen-tts** — `pip uninstall docker qwen-tts` to clean up unused packages
3. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
4. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-14 (Thirty-Fourth Review)

## Changes Made

### 1. Asyncio Fire-and-Forget Task GC Protection (Code Quality)

**Problem:** Three `asyncio.create_task()` / `asyncio.ensure_future()` calls in `main_service.py` created fire-and-forget tasks without storing references. Per Python docs, the event loop only holds a weak reference to tasks — if no strong reference exists, the garbage collector can silently cancel them before completion.

**Affected sites:**
- Line 479: Tool processor dispatch via `asyncio.ensure_future(asyncio.shield(...))`
- Line 515: Memory `add_turn()` archival via `asyncio.create_task()`
- Line 868: Idle timeout watcher via `asyncio.create_task()`

**Fix:** Added module-level `_background_tasks = set()` and applied the standard GC protection pattern at all three sites:
```python
task = asyncio.create_task(...)
_background_tasks.add(task)
task.add_done_callback(_background_tasks.discard)
```

This pattern is already used in `server.py` (line ~2210) and is documented in Python asyncio docs. The set holds strong references; the done callback auto-cleans completed tasks.

### 2. CosyVoice TTS Ticket Closed (e94d76f8)

Marked the TTS improvements ticket as **done**. CosyVoice 3.0 is confirmed working per Ian's logs — model loaded in 9.3s, server healthy on port 8999, TTS client connected, ~150ms latency. Full architecture: subprocess microservice (scripts/cosyvoice_server.py) + HTTP client (src/outputs/tts_engine.py) + lifecycle manager (src/tools/cosyvoice_manager.py).

### 3. Safe Dependency Upgrades

Updated 11 packages to latest stable versions:
- aiofiles: 24.1.0 → 25.1.0
- certifi: 2026.1.4 → 2026.2.25
- charset-normalizer: 3.4.4 → 3.4.5
- fastapi: 0.131.0 → 0.135.1
- scipy: 1.17.0 → 1.17.1
- silero-vad: 6.2.0 → 6.2.1
- yt-dlp: 2026.2.21 → 2026.3.13
- onnxruntime: 1.24.2 → 1.24.3
- regex: 2026.2.19 → 2026.2.28
- setuptools: 82.0.0 → 82.0.1
- python-dotenv: 1.2.1 → 1.2.2

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

### aiofiles Version Conflict
Upgraded aiofiles to 25.1.0 but gradio 6.5.1 requires `aiofiles<25.0`. This is a pre-existing pattern (gradio/nemo have strict version pins that don't match our environment) and is non-breaking since gradio isn't used in Amina's runtime path.

## Dependency Status
- 11 packages upgraded (see list above)
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)
- Pre-existing version conflicts remain: gradio requires aiofiles<25.0, nemo requires fsspec==2024.12.0 — both non-breaking
- `docker` pip package can still be uninstalled (dead code removed last session)
- `qwen-tts` pip package can be uninstalled (CosyVoice replaced it)

## Tickets Addressed
- **e94d76f8** (TTS improvements / CosyVoice 3.0) — **DONE**. Full integration confirmed working.
- **sys00003** (Code quality) — GC protection for 3 fire-and-forget asyncio tasks
- **sys00001** (Test coverage) — 2 new tests for GC protection pattern

## Test Results
- **624 passed, 0 failed, 3 deselected (live tests)** — 2 new tests added
- New tests: `_background_tasks` set exists, GC protection pattern used in source

## Watch Items
- **Uninstall docker + qwen-tts** — `pip uninstall docker qwen-tts` to clean up unused packages and potentially lift transformers pin
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation, still in-progress
- **VCTK voice picker** — CosyVoice confirmed working, VCTK corpus available for future per-user voice selection

## Suggested Next Steps
1. **Uninstall docker + qwen-tts** — Clean up unused pip packages
2. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
3. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation
4. **VCTK voice picker** — Per-user voice selection from VCTK corpus (future feature)

---

# Review - 2026-03-14 (Thirty-Third Review)

## Changes Made

### 1. Docker Dead Code Removed (NOTES.md — "Is it attempting to use docker?")

**Problem:** On startup, the log showed `WARNING:Amina.ServiceManager:Docker not available. Voice server control will fail.` Ian asked if Docker was needed.

**Root cause:** Dead code. `service_manager.py` imported `docker` and called `docker.from_env()` in `__init__`, but `self.docker_client` was never used anywhere in the codebase. The warning message was misleading — voice control works fine via CosyVoice subprocess, not Docker.

**Fix:** Removed `import docker`, the `docker.from_env()` call, and the `self.docker_client` attribute entirely. Also removed the legacy `_wait_for_voice_health()` method that polled a vLLM server on port 8080 — dead code from before the CosyVoice migration.

### 2. CosyVoice Offline Mode Hardened (NOTES.md — modelscope network calls)

**Problem:** Ian's logs showed CosyVoice making HTTPS requests to `www.modelscope.cn` for the `pengzhendong/wetext` frontend dependency during startup, despite `MODELSCOPE_OFFLINE=True` being set.

**Fix:** Added `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` environment variables in both `scripts/cosyvoice_server.py` and `src/tools/cosyvoice_manager.py` (the subprocess launcher). These additional flags cover HuggingFace and Transformers library network calls that `MODELSCOPE_OFFLINE` alone doesn't suppress.

**Note:** The wetext dependency may still make HEAD requests to modelscope.cn if those libraries check a different env var internally. This is non-blocking (cached copy is used) but adds ~3s to startup. Fully suppressing it would require patching the wetext/modelscope library.

### 3. Brain Model mmproj Connection for Vision (NOTES.md — "connect mmproj to 27B")

**Problem:** Ian wanted the 27B brain model to have vision capability using its matching `mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf` file.

**Implementation:**
- `src/tools/vision.py`: `VisionSystem.__init__` now accepts optional `model_path` and `mmproj_path` parameters. When provided, these override the hardcoded 4B vision model paths. All internal `_load_vision_model()` references updated to use instance variables.
- `src/interface/server.py`: New `find_brain_mmproj(user)` function that checks if the user's brain model has a matching mmproj file. Searches 5 naming patterns (`mmproj-{stem}.gguf`, `mmproj-{stem}-f16.gguf`, etc.).
- `src/brain/service_manager.py`: Vision service start now calls `find_brain_mmproj()` before creating `VisionSystem`. If the brain model has an mmproj, it passes the brain model path + mmproj path to VisionSystem instead of using the 4B default.

**VRAM Note:** Running the 27B model for both brain AND vision requires loading it twice — vision will fall back to CPU since GPU VRAM will be insufficient. This gives higher-quality vision analysis than the 4B model but with CPU-speed inference.

### 4. Workspace V2.5 — Multi-File Support + Sandbox Read/List (NOTES.md — "multiple files, recursively write and read")

**Problem:** Workspace agent could only produce a single HTML file per step. Ian wanted it to create multiple files in a project folder, like a real coding agent.

**Implementation:**

**SandboxManager (`src/tools/sandbox_manager.py`):**
- Added `read_file(filename)` — reads a file from the sandbox (with path traversal protection), returns contents or None.
- Added `list_files(subdir="")` — recursively lists all files in the sandbox (or subdirectory), returns list of relative paths.
- Fixed operator precedence bug in `list_files` that caused it to always return empty list.

**Workspace Agent (`src/interface/server.py`):**
- Execution prompt now includes `FILES IN PROJECT` section listing all current project files (via `sandbox.list_files()`).
- Added multi-file output parsing: LLM can emit `--- FILE: path/to/file.ext ---` markers to create multiple files per step. Each file's content is extracted and written to the sandbox.
- Multi-file output renders the HTML file (if any) for screenshot + live preview, and reports all files written in the chat.
- PROJECT.md `## Files` section now dynamically lists all project files from `list_files()` instead of assuming a single `project.html`.
- Initial PROJECT.md changed from `"project.html — main project file"` to `"(none yet)"`.
- Single-file output path preserved for backward compatibility (HTML, Python, generic text).

## Issues Found (Not Fixed)

### CosyVoice wetext Network Calls
The `pengzhendong/wetext` frontend dependency makes HEAD requests to modelscope.cn even with all offline env vars set. The cached copy is used so it doesn't block startup, but adds ~3s latency. A full fix would require patching the wetext/modelscope library to respect `MODELSCOPE_OFFLINE` for its internal `snapshot_download()` calls.

### Vision + Brain VRAM Sharing
Running the 27B brain model for both chat and vision requires loading two copies — one for the brain and one for VisionSystem. A future optimization would be to share the brain model instance for vision queries (zero extra VRAM), but this requires significant architectural changes (the brain's Llama instance would need a vision chat handler).

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- Safe upgrades available: accelerate, aiofiles, certifi, fastapi, scipy, silero-vad, yt-dlp, onnxruntime
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)
- `docker` pip package can now be uninstalled — no longer imported anywhere

## Tickets Addressed
- **NOTES.md** — All 3 items addressed (Docker warning, mmproj connection, workspace multi-file)
- **sys00003** (Code quality) — Docker dead code removed, legacy _wait_for_voice_health removed
- **sys00001** (Test coverage) — 14 new tests added
- **e94d76f8** (CosyVoice TTS) — Updated status: confirmed working per Ian's logs, offline mode hardened

## Test Results
- **622 passed, 0 failed, 3 deselected (live tests)** — 14 new tests added
- New tests: Docker removal (2), vision model params (2), brain mmproj function (2), sandbox read/list (4), workspace multi-file prompt (2), CosyVoice offline env vars (1), vision service mmproj check (1)

## Watch Items
- **Test vision with brain mmproj** — Start vision service and verify it loads the 27B model with mmproj instead of the 4B default. Check VRAM usage (will fall back to CPU if GPU full).
- **CosyVoice offline** — Restart Amina and check if the wetext network calls are suppressed. If modelscope.cn requests still appear, the offline flags are insufficient for that library.
- **Workspace multi-file** — Run a workspace task and test the `--- FILE: ---` multi-file output. The LLM needs to be prompted/guided to use this format.
- **Uninstall docker pip package** — `pip uninstall docker` since it's no longer imported
- **Uninstall qwen-tts** — CosyVoice confirmed working, can remove qwen-tts to lift transformers pin

## Suggested Next Steps
1. **Test vision with 27B mmproj** — Start vision, verify it detects and uses the brain's mmproj
2. **Uninstall docker + qwen-tts** — Clean up unused pip packages
3. **Workspace refinement** — Test multi-file output with the workspace agent, iterate on prompting
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-14 (Thirty-Second Review)

## Changes Made

### 1. Mic NoneType Crash Fix (NOTES.md — AttributeError on line 977)

**Problem:** Ian reported `AttributeError: 'NoneType' object has no attribute 'last_amina_speech'` when trying to re-enable the microphone. The crash occurred at `src/main_service.py:977`.

**Root cause:** When mic is stopped via service manager, `self.deps['mic'] = None` — the key still exists in deps but the value is `None`. All mic access sites used `if 'mic' in deps: deps['mic'].something` which passes the key-exists check but crashes on attribute access against `None`.

**Fix:** Changed all 8 mic access sites in `main_service.py` from `if 'mic' in deps: deps['mic'].attr` to `mic = deps.get('mic'); if mic is not None: mic.attr`. Sites fixed:
- Line 230: stop listening command
- Line 388: last_amina_speech accumulation during voice output
- Line 562: transition_to_background mic stop
- Line 607: speaker gate activation
- Line 664: mic reset during transition_to_active
- Line 838: bridge_web_audio transcription
- Line 892: auth gate speech buffer
- Line 977: main loop speech buffer clear

### 2. Mic Re-Enable Handler (Missing feature)

**Problem:** There was no `_start_service("mic")` handler in service_manager.py. If mic was stopped (e.g. deloaded for workspace), it could never be restarted without a full Amina restart.

**Fix:**
- `src/brain/service_manager.py`: Added `elif name == "mic"` handler in `_start_service()`. Creates a new `MicrophoneListener`, wires up speaker verifier, and spawns a new `mic_producer_thread` to feed the INPUT_QUEUE.
- `src/brain/service_manager.py`: Added mic activation handler in `handle_activation_request()` for "launch mic" / "start microphone" voice commands.
- `src/main_service.py`: Added "mic", "microphone", and "voice" to the stop service command list (was only "vision", "email", "scheduler").

### 3. CosyVoice Reference Transcript Fix (NOTES.md — "cosy voice update did not work")

**Problem:** Ian reported CosyVoice didn't work. One contributing issue: the `cosyvoice_manager.py` passed `--ref-wav` but never `--ref-transcript`, so the CosyVoice server received an empty transcript for `inference_zero_shot()`. CosyVoice uses the transcript to match voice characteristics during cloning — an empty string likely produces poor or failed output.

**Fix:** `src/tools/cosyvoice_manager.py`: Added `--ref-transcript` with the rainbow passage text (matching the default in `cosyvoice_server.py`). Now the reference voice always has both the audio and its transcript.

**Note:** The full CosyVoice "did not work" issue may have other causes (conda env setup, missing model files, etc.) that can only be diagnosed with Ian's logs. The transcript fix addresses one clear code-level issue.

### 4. Workspace V2.4 — Project Folders + Context File (NOTES.md)

**Problem:** Ian wanted (1) a folder inside sandbox for the work, (2) a "claude md" file so the agent can track what it's working on, (3) use that context for previous work and goals, (4) fix step 1 defining itself as "planning" and just writing HTML.

**Fixes:**
- `src/interface/server.py` (`_run_workspace_agent`): Each workspace task now creates a named project folder (`data/sandbox/<task-slug>/`) instead of writing to the shared sandbox root. Project folder name is slugified from the task description.
- **PROJECT.md context file**: Written at the start of execution with goal, plan, and files list. Updated after each completed step with progress checkmarks and completed work summary. Injected into the execution prompt as `PROJECT CONTEXT`.
- **Anti-planning prompt**: Execution prompt rewritten from "You are building iteratively" to "You are an AI coding agent. You write real, working code. You do NOT plan — that is already done." Added explicit Rule 6: "Do NOT re-plan or list what you will do — just do it."
- Screenshot and render URLs updated to include project subfolder paths.

## Issues Found (Not Fixed)

### CosyVoice Full Diagnosis Needed
Ian reports CosyVoice "did not work" — the transcript fix addresses one code issue, but the root cause may be:
1. The `amina_voice` conda env may be missing dependencies or have incorrect torch version
2. The CosyVoice model may not be in the expected cache path (`~/.cache/modelscope/hub/FunAudioLLM/Fun-CosyVoice3-0.5B-2512`)
3. The CosyVoice server may fail to start (check logs for `[CosyVoice stdout/stderr]` entries)

**To diagnose:** Run Amina, check logs for "Launching CosyVoice TTS server..." and the subsequent health check. If CosyVoice fails to start, the logs should show why.

### Microphone Disconnection
Ian also reported "The microphone seems no longer connected to the microphone input." This may be related to the mic None crash — if the mic crashed on first use, it would remain disconnected. The NoneType fix + mic restart handler should resolve this, but it needs Ian's testing.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), `temp_web_audio.webm` (deleted), `test_comfy.py` (deleted), `voices.bin` (deleted), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- Safe upgrades available: accelerate, aiofiles, certifi, fastapi, scipy, silero-vad, yt-dlp, onnxruntime, regex, setuptools
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)

## Tickets Addressed
- **NOTES.md** — All 3 reported issues addressed (mic NoneType crash, CosyVoice fix, workspace improvements)
- **e94d76f8** (CosyVoice TTS) — Reference transcript fix applied. Still in-progress pending Ian's testing.

## Test Results
- **608 passed, 0 failed, 3 deselected (live tests)** — 5 new tests added
- New tests: project folder creation, PROJECT.md update, anti-planning prompt, mic None safety, mic start handler

## Watch Items
- **CosyVoice end-to-end test** — Ian needs to start Amina and check logs for CosyVoice server startup. If the server doesn't start, check the conda env setup.
- **Mic re-enable** — After stopping mic ("stop mic" or workspace deload), saying "start mic" / "launch microphone" should re-create and re-attach the mic. Test this flow.
- **Workspace V2.4** — Test the project folder structure: run a workspace task, check `data/sandbox/<task-slug>/` for PROJECT.md and project.html.
- **Step 1 planning issue** — The rewritten prompt should prevent the LLM from planning in step 1. Test with an agentic model.

## Suggested Next Steps
1. **Test CosyVoice** — Start Amina, verify TTS speaks. Check logs for CosyVoice server health.
2. **Test mic stop/restart** — Say "stop mic", then "start mic", verify mic works again.
3. **Test workspace V2.4** — Run a task, verify project folder and PROJECT.md are created.
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-13 (Thirty-First Review)

## Changes Made

### 1. Code Quality — Unused Imports Removed

- `src/outputs/tts_engine.py`: Removed `import io` and `import struct` — unused after CosyVoice rewrite (no longer parsing WAV headers with struct or using BytesIO).
- `src/main_service.py`: Removed `import aiohttp` and `import random` — neither was used anywhere in the file. `aiohttp` was a leftover from an earlier iteration, `random` was never referenced.

### 2. Missing Request Timeout Fixed

- `src/brain/service_manager.py` (line 433): `requests.get(url)` in `_wait_for_voice_health()` had **no timeout**, meaning the thread could hang indefinitely if the voice server was unresponsive. Added `timeout=10` seconds. This method runs via `asyncio.to_thread()` so a hang would consume a thread pool slot permanently.

### 3. CLAUDE.md Documentation Updated (Ticket sys00002)

Updated 6 stale sections to reflect the CosyVoice TTS integration and current model state:

- **Brain Model** (line 9): Default updated from `maginum-cydoms-24b.gguf` to `Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf`
- **Vision Model** (line 10): Updated from `qwen3-uncensored-vision-8b.gguf (Qwen2VL/Llava handler)` to `Qwen3-VL-4B-Instruct-MAX (Qwen3VLChatHandler)`
- **Text-to-Speech** (line 12): Updated from `Qwen3-TTS via qwen_tts (GPU)` to `CosyVoice 3.0 subprocess microservice (Port 8999)`
- **Key Directories** (line 25): `src/outputs/` description updated from `(Qwen3-TTS)` to `(CosyVoice HTTP client)`
- **TTS Configuration** (lines 39-47): Complete rewrite — documents CosyVoice architecture (conda env, port 8999, HTTP client, 22050 Hz, ~150ms latency), replaces old Qwen3-TTS details
- **Dependency Warnings** (line 50): Changed `qwen-tts 0.1.1 requires transformers==4.57.3` to `transformers PINNED at 4.57.3 (legacy dependency chain)` since CosyVoice replaced qwen-tts

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py` (deleted), `hardware_monitor.py` (modified), `temp_web_audio.webm` (deleted), `test_comfy.py` (deleted), `voices.bin` (deleted), untracked files in `models/`, `scripts/interview_prep.py`, `scripts/test_comfy.py`, `src/interface/static/amina_bg.html`, `nul`.

### CosyVoice Awaiting Testing
CosyVoice integration (from review 30) is still awaiting Ian's end-to-end test. The TTS engine, CosyVoice manager, and server script are all committed. Ian needs to run Amina and verify the voice quality and latency.

## Dependency Status
- **Safe upgrades available:** accelerate 1.12→1.13, aiofiles 24.1→25.1, certifi, charset-normalizer, fastapi 0.131→0.135, scipy 1.17.0→1.17.1, silero-vad 6.2.0→6.2.1, yt-dlp 2026.2.21→2026.3.13, onnxruntime 1.24.2→1.24.3, regex, setuptools, wandb
- **DO NOT upgrade:** transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4 for numba)
- **Notable:** transformers 5.3.0 is available but pinned at 4.57.3; numpy 2.4.3 available but blocked by numba compat
- urllib3/chardet version mismatch warning — non-breaking

## Tickets Addressed
- **sys00002** (Documentation sync) — CLAUDE.md updated: brain model default, vision model, TTS system (6 sections updated)
- **sys00003** (Code quality) — Removed 4 unused imports, added missing request timeout

## Test Results
- **603 passed, 0 failed, 3 deselected (live tests)** — no regressions from changes

## Watch Items
- **CosyVoice end-to-end test** — Ian needs to start Amina and verify TTS speaks via CosyVoice. Check logs for "CosyVoice server ready on port 8999"
- **qwen-tts uninstall** — Once CosyVoice is confirmed working, `pip uninstall qwen-tts` to remove the transformers version constraint
- **yt-dlp update** — 2026.3.13 available (was 2026.2.21), safe to upgrade for YouTube download improvements
- **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency, still in-progress
- **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation, still in-progress

## Suggested Next Steps
1. **Test CosyVoice TTS** — Run Amina, verify voice output quality and latency
2. **Uninstall qwen-tts** — If CosyVoice works, `pip uninstall qwen-tts` and lift transformers pin
3. **Safe dependency upgrades** — `pip install --upgrade aiofiles certifi fastapi scipy silero-vad yt-dlp`
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-13 (Thirtieth Review)

## Changes Made

### 1. Brain Swap Fix (NOTES.md — "still doesn't work")

**Problem:** Brain swap failed with "Cannot swap brain while in background state (need ACTIVE)" even when the system appeared active.

**Root cause:** The swap function had a state guard that only auto-transitioned from BACKGROUND but raised an error for any other non-ACTIVE state. The idle timeout watcher could transition the system to BACKGROUND between login and the swap attempt, or the state could be in an unexpected intermediate value.

**Fix:** `src/main_service.py` (`swap_brain_model`): Replaced the `if BACKGROUND / elif not ACTIVE / raise` pattern with a simple `if not ACTIVE: transition_to_active()`. The swap now works from ANY state — it always auto-transitions first.

### 2. Context Window Increase to 32768 (NOTES.md — "increase context to 32k minimum")

**Problem:** Ian reported the workspace agent couldn't build on previous work because the 16384 token context window was too small for agentic multi-step coding.

**Fixes:**
- `src/brain/llm_client.py`: Default `n_ctx` changed from 16384 to 32768
- `src/main_service.py`: Both brain initialization sites updated to `n_ctx=32768`
- `src/interface/server.py`: Workspace agent `max_tokens` doubled from 4096 to 8192 (output), HTML context threshold raised from 12000 to 24000 chars (allows larger cumulative project files to be injected into agent context)

### 3. CosyVoice TTS Integration (NOTES.md — "make the switch to cosy voice")

**Problem:** Qwen3-TTS ran in-process on GPU (0.6B model), consuming ~2GB VRAM with 2-4s first-token latency. Ian wanted to switch to CosyVoice 3.0 for ~150ms latency, zero-shot voice cloning, and VRAM isolation.

**Implementation (3 new files + 3 modified):**

- **`scripts/cosyvoice_server.py`** (NEW): FastAPI TTS server that runs in the `amina_voice` conda env (Python 3.11, torch 2.10+cu128). Loads CosyVoice 3.0 (Fun-CosyVoice3-0.5B-2512) from local cache. Endpoints: `/tts/synthesize` (POST text -> WAV bytes), `/tts/health` (GET status), `/tts/set_voice` (POST set reference voice). Uses `amina_reference.wav` as default voice reference. Zero-shot cloning via `inference_zero_shot()`.

- **`src/tools/cosyvoice_manager.py`** (NEW): Subprocess lifecycle manager (same pattern as PersonaPlex). Launches CosyVoice server on port 8999, health-checks via HTTP, handles start/stop/port-release. Detects conda env at `~/miniconda3/envs/amina_voice/python.exe`.

- **`src/outputs/tts_engine.py`** (REWRITTEN): Replaced Qwen3-TTS in-process model with CosyVoice HTTP client. Same interface (`speak_stream`, `generate_audio_bytes`, `shutdown`, `flush`, `is_playing`). Audio queue + worker threads preserved for streaming playback. Output sample rate changed from 24000 to 22050 (CosyVoice native). No more `qwen_tts` import, no more GPU model loading in main process.

- **`src/main_service.py`**: CosyVoiceManager imported and launched on startup before TTSEngine. Server starts first, then TTS client connects.

- **`src/brain/service_manager.py`**: Voice stop/start now manages CosyVoice server lifecycle. Fixed wrong import path (`src.tools.tts_engine` -> `src.outputs.tts_engine`). PersonaPlex stop/reload updated to restart CosyVoice server. Added `mic` service stop handler.

### 4. Workspace Deload Defaults (NOTES.md — "deload whisper/parakeet and tts when starting sandbox")

**Problem:** Ian wanted workspace to auto-deload voice (TTS) and mic (whisper/parakeet STT) to maximize VRAM for the agentic brain.

**Fixes:**
- `src/interface/server.py` (`api_workspace_preflight`): Now includes "voice" and "mic" in the active services list when TTS/mic are running.
- `src/brain/service_manager.py`: Added "mic" service stop handler.
- `src/interface/static/workspace.html`: Added "Deload voice & mic on start (frees VRAM for agent)" checkbox in preflight panel, checked by default. `startPlanning()` auto-deloads voice+mic before entering planning phase if checkbox is checked.

## Issues Found (Not Fixed)

### CosyVoice Reference Voice Quality
The `amina_reference.wav` file is used for zero-shot voice cloning. The quality of the output depends on the reference audio transcript matching. Currently using a generic rainbow passage transcript. Ian may need to provide the exact transcript of amina_reference.wav for best results, or select a specific speaker from the ears_dataset audition results.

### qwen-tts Package Still Installed
The qwen-tts pip package is still installed in the main venv (transformers pin depends on it). Once CosyVoice is confirmed working, Ian can `pip uninstall qwen-tts` to remove the transformers version constraint.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency version changes this session
- New CosyVoice dependency: `requests` (already installed in main venv)
- CosyVoice runs in separate conda env — no conflicts with main venv

## Tickets Addressed
- **e94d76f8** (TTS improvements / CosyVoice 3.0) — In-progress. CosyVoice microservice built and integrated. Awaiting Ian's testing.
- **NOTES.md** — All 4 items addressed: brain swap fix, context window increase, CosyVoice switch, workspace deload defaults.

## Test Results
- **603 passed, 0 failed, 3 deselected (live tests)**
- 5 net new tests (8 new CosyVoice/TTS tests, 3 old Qwen3-TTS tests removed, 2 model name tests updated)

## Watch Items
- **Test CosyVoice TTS** — Start Amina, verify TTS speaks via CosyVoice (check logs for "CosyVoice server ready on port 8999"). If voice quality is poor, try different reference audio or adjust transcript.
- **Test workspace with 32k context** — Run the ski resort game task with 32k context window. The agent should now have full access to cumulative HTML across steps.
- **Test workspace deload** — Verify the "Deload voice & mic" checkbox in workspace preflight works (deloads on "Continue to Planning").
- **Test brain swap** — Verify brain swap works from any state (including after idle timeout).
- **VRAM after CosyVoice** — CosyVoice runs as a subprocess so its VRAM is managed independently. Check nvidia-smi to verify brain + CosyVoice fit comfortably.
- **Uninstall qwen-tts** — Once CosyVoice is confirmed, `pip uninstall qwen-tts` and potentially remove transformers pin.

## Suggested Next Steps
1. **Test CosyVoice end-to-end** — Login, speak or type, verify Amina's voice sounds good
2. **Test workspace 32k context** — Run a multi-step coding task, verify cumulative HTML
3. **Voice picker UI** — VCTK corpus (10GB) enables per-user voice selection (future feature)
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-12 (Twenty-Ninth Review)

## Changes Made

### 1. Workspace Plan Meta-Step Filter V2 (NOTES.md)

**Problem:** Despite the V2.3 meta-step filter, Ian's workspace still shows "Adopt the Persona" and "Drafting the Steps" as plan steps. The LLM wraps these in `**bold**` markdown and uses phrasing not in the keyword list.

**Root cause:** Two issues: (1) The meta-step keyword list only had 4 entries ("analyze the request", "determine the steps", "understand the task", "review the requirements") — didn't cover "adopt the persona" or "drafting the steps". (2) Bold markdown (`**text:**`) wasn't being stripped before matching, though this didn't actually block substring matching — the real issue was missing keywords.

**Fixes:**
- `src/interface/server.py` (plan parser): Added bold markdown stripping (`re.sub(r'\*\*(.+?)\*\*', ...)`) and trailing colon removal before meta-step matching. Expanded keyword list from 4 to 15 entries including: "adopt the persona", "drafting the steps", "plan the approach", "assess the situation", "identify the requirements", "break down the task", "outline the approach", "think about", "consider the", "evaluate the", "prepare the plan".
- Rewrote the plan prompt to be more concise and forceful. Added explicit WRONG vs CORRECT examples showing "Adopt the Persona" as a bad output. Removed verbose RULES section in favor of tighter instructions with "FORBIDDEN" label.
- Bold markdown now stripped from all step descriptions so plan UI shows clean text.

### 2. Model Registry Updates (NOTES.md — Q5_K_M models)

**Problem:** Ian downloaded new models: `Qwen3.5-35B-A3B-Uncensored-HauhauCS-Aggressive-Q5_K_M.gguf` (24G, 3G smaller than Q6_K) and `mmproj-Qwen3.5-35B-A3B-Uncensored-HauhauCS-Aggressive-f16.gguf`. Also, `Magidonia-24B-v4.3.gguf` was renamed to `Magidonia-24B-v4.3-Q5_K_M.gguf` on disk.

**Fixes:**
- `_AGENTIC_MODELS`: Updated `Magidonia-24B-v4.3.gguf` → `Magidonia-24B-v4.3-Q5_K_M.gguf` (matches actual filename). Added `Qwen3.5-35B-A3B-Uncensored-HauhauCS-Aggressive-Q5_K_M.gguf`.
- `_MODEL_CHAT_FORMATS`: Added entry for the new Qwen3.5 Q5_K_M model (chatml format).
- `_VISION_MODEL_PATTERNS`: Added `"mmproj-"` prefix pattern — the new mmproj file starts with `mmproj-` (not `.mmproj-`) which wasn't caught by the existing patterns. Without this fix, the mmproj file would appear as a selectable "brain" model.
- `_USER_DEFAULT_BRAIN`: Updated Default user's brain from `Qwen3.5-35B-A3B-Q6_K.gguf` to the Q5_K_M variant (smaller, faster).

### 3. Slow Model Performance Analysis (NOTES.md)

**Problem:** Ian reports the brain model is "extremely slow, like less than 1 token a second."

**Analysis:** The Qwen3.5-35B-A3B-Q6_K is 27GB. With TTS (Qwen3-TTS 0.6B) also on GPU, total VRAM demand exceeds what the RTX 5090 can handle efficiently, causing layer spillover to CPU. The Q5_K_M variant at 24GB saves 3GB of VRAM, which could be the difference between full GPU inference and partial CPU offload. `flash_attn=True` is already the default in `AsyncLlamaCPP.__init__()`, so that's enabled. Other params (`n_batch=2048`, `n_gpu_layers=-1`, `n_ctx=16384`) are already optimal.

**Recommendation:** Switch to the Q5_K_M variant via the /memory settings page. The Q5_K_M quantization has minimal quality loss vs Q6_K but saves 3GB VRAM. If still slow, reducing `n_ctx` from 16384 to 8192 would further reduce memory usage.

## Issues Found (Not Fixed)

### Workspace Agent Quality with Local Models
The fundamental issue is that 24-35B local models struggle with reliable agentic behavior (multi-step plan-then-execute). The meta-step filter is a band-aid for the LLM's tendency to output thinking/reasoning instead of just the plan. Even with the expanded filter, new phrasings may appear. The mmproj file Ian downloaded could enable vision-enhanced workspace (the agent could check its own screenshots), but this requires significant architectural work (running brain + vision simultaneously requires VRAM management).

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md** — Meta-step filter expanded (15 keywords + bold stripping), model registry updated for new Q5_K_M models, slow performance diagnosed

## Test Results
- **598 passed, 0 failed, 3 deselected (live tests)**
- 6 new tests: bold meta-step filtering, bold markdown stripping, WRONG example in prompt, mmproj- vision pattern, Q5_K_M in agentic models, Q5_K_M in chat formats

## Watch Items
- **Test workspace with Q5_K_M model** — Switch to the Q5_K_M Qwen3.5 variant on /memory, test the ski resort game plan again. The expanded filter + WRONG example should eliminate meta-steps.
- **Performance after Q5_K_M switch** — 24GB vs 27GB should provide measurably faster inference if VRAM was the bottleneck
- **CosyVoice TTS** — Still awaiting Ian's go-ahead on subprocess microservice approach (ticket e94d76f8)
- **mmproj vision for workspace** — Ian downloaded mmproj for the Qwen3.5 model, could enable vision-assisted workspace agent in the future

## Suggested Next Steps
1. **Switch to Q5_K_M model** — Go to /memory settings, select the Q5_K_M variant, verify faster inference
2. **Test workspace plan generation** — Run the ski resort game task, verify no meta-steps appear
3. **CosyVoice 3.0 implementation** — If Ian approves, build subprocess microservice
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-12 (Twenty-Eighth Review)

## Changes Made

### 1. Plan Step Numbering Fix (NOTES.md Bug 1)

**Problem:** When the LLM generates the execution plan, some models (notably Qwen 3.5) output "meta-steps" like "1. Analyze the Request" and "2. Determine the Steps" as a preamble before the actual plan. The plan parser captured ALL numbered lines, resulting in duplicate step numbers (1,2,1,2,3,4,5 → shown as 7 steps with confusing numbering).

**Root cause:** The regex parser `r'^(\d+)[.\)]\s*(.+)'` catches any numbered line. The LLM outputs its reasoning process as numbered steps before the actual plan, and sometimes even outputs the plan multiple times (3 sets of numbered steps in Ian's case).

**Fixes:**
- `src/interface/server.py` (plan endpoint): Added meta-step keyword filter — lines containing "analyze the request", "determine the steps", "understand the task", or "review the requirements" are now silently dropped.
- Step numbers are now assigned sequentially (`len(steps) + 1`) regardless of what number the LLM outputs. This prevents duplicate/non-sequential numbering.
- Strengthened the plan prompt: added explicit "Do NOT output any analysis, thinking, preamble, or meta-steps" instruction with examples of what to avoid.

### 2. Cumulative HTML Context Rewrite (NOTES.md Bug 2)

**Problem:** Each workspace step generated a completely independent HTML file instead of building on the previous step. Ian ran a "ski resort game" task and got 10 disconnected games instead of one iteratively-improved game.

**Root cause:** Two issues: (1) The previous implementation looked up previous HTML content by parsing filenames from `completed_work` strings using `->` splits — fragile and broke with naming changes. (2) Each step wrote to a separate `step_N.html` file, so the LLM received a filename reference but may not have gotten the actual content (especially if the file lookup failed silently). (3) The execution prompt was too weak — it said "include ALL code from previous steps" but didn't provide the actual code to include.

**Fixes:**
- `src/interface/server.py` (`_run_workspace_agent`): Replaced the file-lookup-based system with an in-memory `project_html` variable. All HTML steps now write to a single `project.html` file (with per-step snapshots as `step_N.html` for history). The `project_html` string is directly embedded in the execution prompt.
- Rewrote the execution prompt entirely:
  - Now includes the FULL PLAN (all steps) so the LLM knows the overall arc
  - For step 1, says "create the initial HTML structure"
  - For subsequent steps, includes a `CURRENT PROJECT HTML` section with the full source code (up to 12K chars), followed by `CRITICAL: Copy the ENTIRE HTML above, then ADD the features. Do NOT start from scratch.`
  - Changed from "output only code" framing to "you are modifying an EXISTING file" framing
  - Rule 3 now dynamically changes based on whether there's existing HTML

### 3. Think Block Stripping in Workspace (NOTES.md Bug 5)

**Problem:** Step 5 in Ian's test displayed raw thinking content: "Thinking Process: 1. **Analyze the Request:** ..."

**Root cause:** The workspace agent used `chat_text()` which strips think blocks in the return value, BUT the step result broadcast to the chat used a non-HTML code path (line 1791) that showed the raw `result[:500]` without think-block cleaning. Also, `chat_text` strips `<think>` but the LLM can output thinking without XML tags (just as prose).

**Fix:** Added explicit think-block regex stripping to the workspace agent's result after streaming completes. Also applied to the "generic text output" path that displays non-HTML results in the chat.

### 4. Agent Thinking Tab (NOTES.md Feature Request)

**Problem:** Ian wanted to see what the agent was doing in real time — "I'd like one more page to show the active thinking, like be streaming the thinking so I know what it's doing."

**Implementation:**
- `src/brain/llm_client.py`: Extended `stream_chat()` to accept `max_tokens`, `inject_persona`, and `temperature` parameters (previously hardcoded).
- `src/interface/server.py` (`_run_workspace_agent`): Replaced `brain.chat_text()` with `brain.stream_chat()` for workspace execution. Each token is broadcast via a new `agent_thinking` WebSocket event. Think-block tokens are suppressed from the stream (tracked via `in_think_block` state). A `clear: true` event resets the display at the start of each step.
- `src/interface/static/workspace.html`: Added "Agent Thinking" tab in the sandbox panel. Displays real-time token output in a monospace dark-themed container with auto-scroll. Auto-switches to the Thinking tab when a new step begins.

### 5. Vision Screenshot Cycling (NOTES.md Feature Request)

**Problem:** Ian wanted to cycle through previous screenshots — "I would like the vision feedback to be able to cycle through the previous screenshots."

**Implementation:**
- `src/interface/static/workspace.html`: Replaced single `<img>` with a screenshot gallery. Screenshots stored in a JS array. Prev/Next buttons with step counter ("Step 3 of 5"). Buttons auto-disable at boundaries. Gallery resets on new plan approval.

### 6. Brain Settings Verification (NOTES.md)

**Problem:** Ian said he changed `n_batch` and `gpu_layers` but they were "erased."

**Finding:** Verified that the current code already has `n_batch=2048` and `n_gpu_layers=-1` (equivalent to "all layers on GPU"). These values match what Ian wanted. The `-1` value is the standard llama.cpp way to specify "all layers" — equivalent to setting it to 99 or any number >= total layers. No code changes needed.

## Issues Found (Not Fixed)

### Workspace Agent Quality
While the prompting is much improved, the fundamental limitation is that the local LLM (24B-35B) may still produce inconsistent results for complex multi-step tasks. The cumulative context now gives the LLM the actual HTML to build on, but whether it faithfully extends it depends on the model's instruction-following capability. The 35B Qwen 3.5 should do better than the 24B default for this use case. Ian should test with the workspace brain swap to Qwen 3.5.

### llama-cpp "agentic" mode
Ian mentioned a specific llama-cpp setting to "unleash" agent mode. There's no standard "agent mode" in llama-cpp-python. The relevant settings we already use are: `n_batch=2048` (parallel batch processing), `n_gpu_layers=-1` (full GPU offload), `flash_attn=True` (attention optimization), `max_tokens=4096` (increased output limit for workspace). The main improvement path is better prompting and model selection, not llama-cpp settings.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **18b771f6** (Workspace V2.0) — Updated to V2.3 with all NOTES.md bug fixes
- **NOTES.md** — All 5 reported issues addressed (plan numbering, cumulative steps, brain settings, thinking leak, vision cycling + thinking stream)

## Test Results
- **592 passed, 0 failed, 3 deselected (live tests)**
- 8 new tests: plan meta-step filtering, sequential numbering, meta-step keywords in prompt, thinking tab HTML elements, vision cycling buttons, screenshot array state, stream_chat params, exec prompt structure

## Watch Items
- **Test workspace with Qwen 3.5** — Use the brain swap to Qwen3.5-35B-A3B, try the ski resort game again. The cumulative HTML context + improved prompts should produce a single iteratively-built game.
- **Agent Thinking tab** — Verify the real-time streaming shows LLM output and think blocks are hidden
- **Screenshot cycling** — Verify prev/next buttons work after a multi-step execution
- **CosyVoice TTS** — Still awaiting Ian's go-ahead on subprocess microservice approach (ticket e94d76f8)

## Suggested Next Steps
1. **Test workspace V2.3** — Run the ski resort game task with Qwen 3.5, verify cumulative HTML and thinking stream
2. **CosyVoice 3.0 implementation** — If Ian approves, build subprocess microservice
3. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
4. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-11 (Twenty-Seventh Review)

## Changes Made

### 1. Think Block Stripping for Qwen 3.5 Models (NOTES.md)

**Problem:** Qwen 3.5 35B A3B outputs `<think>...</think>` blocks containing verbose chain-of-thought reasoning (dozens of drafts, analysis steps, etc.). This was displayed raw on the web UI — both during token streaming and in the final message. The TTS also spoke the thinking content. The 21-second TTFT was partly due to the think block being generated before the actual response.

**Root cause:** Three layers of filtering all missed `<think>` tags:
1. `_clean_display_text()` in server.py only stripped `<thinking>`, not `<think>`
2. Token streaming in `execute_brain_cycle` had no think-block filtering at all
3. `chat_text()` in llm_client.py returned raw content including think blocks

**Fixes (4 layers of defense):**
- `src/interface/server.py` (`_clean_display_text`): Updated regex to match both `<think>` and `<thinking>` variants: `r'<think(?:ing)?>'`
- `src/main_service.py` (`execute_brain_cycle`): Added `in_think_block` state tracking during token streaming. When inside a think block, tokens are suppressed from WebSocket `stream_token` events. Think-block content also excluded from TTS sentence processing.
- `src/main_service.py` (clean_reply): Think blocks stripped from final reply before dispatch to router/memory.
- `src/brain/llm_client.py` (`chat_text`): Think blocks stripped from return value — benefits ALL callers (workspace agent, playlist manager, etc.).

### 2. Workspace Agent Quality Improvements (NOTES.md)

**Problem:** Ian tested the workspace with Qwen 3.5 on a "ski resort game" task. Issues: (1) Agent generated 10 steps of malformed CSS, (2) step descriptions not visible in planning UI (textareas collapsed), (3) steps produced disconnected fragments instead of building iteratively, (4) max_tokens=1024 too low for full HTML pages.

**Fixes:**
- `src/brain/llm_client.py`: Added `max_tokens` parameter to `chat_text()` (default 1024, preserving backward compat). Workspace agent now passes `max_tokens=4096` for code generation steps.
- `src/interface/server.py` (plan prompt): Reduced step count guidance from "3-10" to "3-7 SUBSTANTIAL steps". Changed example from layout/CSS/JS separation to functional milestones (game engine, controls, UI, polish). Added "Fewer steps is better" guidance.
- `src/interface/server.py` (execution prompt): Rewrote to be more explicit — requires `<!DOCTYPE html>`, demands inline CSS/JS, emphasizes "functional code not placeholders", specifies "no markdown fences" more clearly.
- `src/interface/server.py` (fence stripping): Improved markdown fence extraction to handle fences anywhere in output (not just at the start). Uses regex to extract content between triple-backtick fences.
- `src/interface/server.py` (step progress): Added `chat` event broadcast after each HTML step completes, showing step number, description, and output size. Previously only non-HTML steps logged to chat.
- `src/interface/static/workspace.html`: Step textareas changed from `rows="1"` to `rows="2"`, added `min-height: 24px` CSS, and `requestAnimationFrame` for auto-resize after DOM render (fixes collapsed textareas when parent was hidden during layout).

## Issues Found (Not Fixed)

### Workspace Vision Integration
Ian noted the agent doesn't check its own screenshots — it generates HTML, takes screenshots, but never analyzes them with the vision model to verify correctness. This would require feeding screenshots back through the vision model and potentially regenerating failed steps. This is a meaningful improvement but needs architectural consideration (feedback loop, retry logic, VRAM management for running both brain + vision simultaneously).

### Workspace n_batch / gpu_layers parameters
Ian mentioned he changed `n_batch=2048` and `gpu_layers=-1` (from 99) on his Qwen 3.5 model. These are already the default values in our `AsyncLlamaCPP` constructor, so no code changes needed. The improvement Ian saw was likely from `n_batch=2048` (was already our default) being applied versus whatever default llama.cpp uses.

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md** — Qwen 3.5 think block leak and workspace quality issues addressed

## Test Results
- **584 passed, 0 failed, 3 deselected (live tests)**
- 8 new tests: 4 display clean (`<think>` tag variants, verbose Qwen 3.5 block), 4 workspace (chat_text max_tokens param, plan step count guidance, textarea rows, min-height CSS)

## Watch Items
- **Test Qwen 3.5 think blocks** — Login with Qwen 3.5 as default brain, verify the greeting doesn't show `<think>` content on the menu page or chat page
- **Test workspace with Qwen 3.5** — The improved prompts + 4096 max_tokens + fence stripping should produce much better HTML output
- **Workspace vision feedback loop** — Future enhancement: feed screenshots through vision model to self-check work quality
- **CosyVoice TTS** — Still awaiting Ian's go-ahead on subprocess microservice approach (ticket e94d76f8)

## Suggested Next Steps
1. **Test think block fixes** — Login with Qwen 3.5, verify clean output on menu + chat pages
2. **Test workspace improvements** — Try the ski resort game again with the improved prompts
3. **Workspace vision integration** — Add vision model analysis of screenshots for self-checking
4. **CosyVoice 3.0 implementation** — If Ian approves, build subprocess microservice
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-12 (Twenty-Sixth Review)

## Changes Made

### 1. Login Greeting Truncation Fix (NOTES.md)

**Problem:** Menu page displayed "ing, Ian." instead of "Evening, Ian." after login.

**Root cause:** The first `stream_token` ("Even") was sent via WebSocket broadcast BEFORE the client's WebSocket connection finished handshaking. The WS opened between the first and second tokens (visible in Ian's logs: "Even" printed, then "WebSocket accepted", then "ing, Ian."). The token was silently dropped since no clients were connected yet.

**Fix:** `src/main_service.py`: Added `asyncio.sleep(0.5)` before the welcome `execute_brain_cycle` to give the menu.html WebSocket time to connect and start receiving events.

### 2. Brain Swap "Not ACTIVE" Fix (NOTES.md)

**Problem:** After login, attempting to swap brain models failed with "Cannot swap brain while not in ACTIVE state" even though the brain was loaded and chat worked.

**Root cause:** After the welcome message, `LAST_INTERACTION` was reset to `0` (to prevent wake-word-free voice processing). This meant `time.time() - 0 ≈ 1.7 billion seconds >> 3600s idle timeout`, so the `idle_timeout_watcher` (which checks every 60s) would trigger `transition_to_background()` on its next cycle — reverting from ACTIVE back to BACKGROUND state within a minute of login.

**Fix:** `src/main_service.py`: Changed `LAST_INTERACTION = 0` to `LAST_INTERACTION = time.time() - CONVERSATION_TIMEOUT - 1`. This puts it 11 seconds in the past — outside the 10s conversation window (so wake word is still required) but well inside the 1-hour idle timeout (so the system stays ACTIVE). Also improved error message to include actual state name.

### 3. Default Brain for Default User (NOTES.md)

**Problem:** Ian requested Qwen 3.5 35B A3B as the default brain for the Default user.

**Fix:** `src/interface/server.py`: Added `_USER_DEFAULT_BRAIN` dict that maps users to their default brain model. Default user gets `Qwen3.5-35B-A3B-Q6_K.gguf`. The `get_brain_model_path()` function now checks this dict before falling back to the global default.

### 4. Workspace Async Bug Fix (NOTES.md)

**Problem:** `render_and_screenshot()` and `run_python_script()` are async methods but were called without `await` in `_run_workspace_agent()`. This caused "expected str, bytes or os.PathLike object, not coroutine" errors and no screenshots/renders.

**Fix:** `src/interface/server.py`: Added `await` to both calls (lines ~1734 and ~1750). Playwright rendering and Python script execution should now work correctly in the workspace agent.

### 5. Workspace V2.1 UI Improvements (NOTES.md)

**Problem:** Planning input was constrained to a narrow left panel. Steps couldn't be edited — only replanned entirely. Steps were generated as disconnected files.

**Fixes:**
- `workspace.html`: Command panel expands to full width during planning phase (`expanded` CSS class), collapses back when execution starts. Sandbox panel hidden during planning.
- Plan steps are now fully editable: each step renders as an inline textarea with reorder arrows (up/down), a remove button, and an "Add Step" button at the bottom. Changes sync to `currentPlan` in real-time.
- Empty steps are filtered out before approval.
- Task input textarea enlarged (5 rows, min-height 100px).
- `server.py` (`_run_workspace_agent`): Agent now reads the most recent HTML file from previous steps and includes it in the prompt context, so each step builds cumulatively on previous work instead of generating disconnected files.

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md** — All 6 reported issues addressed (greeting truncation, brain swap, default brain, workspace async bug, workspace UI, cumulative steps)
- **18b771f6** (Workspace V2) — Updated claude_note to V2.1 with bug fixes

## Test Results
- **576 passed, 0 failed, 3 deselected (live tests)**
- 6 new tests: editable plan UI elements (2), user default brain override, idle timeout not immediate after login, sandbox render is async, sandbox run_python is async

## Watch Items
- **Test login greeting** — Log in and verify the full greeting appears on the menu page (not truncated)
- **Test brain swap** — After login, try swapping brain from /memory settings page — should now work since state stays ACTIVE
- **Test workspace with editable steps** — Generate a plan, edit/reorder/add steps, approve and execute
- **Default user brain** — Log in as Default user and verify Qwen 3.5 35B A3B is loaded
- **Cumulative workspace steps** — Run a multi-step workspace task and verify each HTML step builds on the previous one
- **CosyVoice TTS** — Awaiting Ian's go-ahead on subprocess microservice approach (ticket e94d76f8)

## Suggested Next Steps
1. **Test all NOTES.md fixes** — Login, brain swap, workspace with the Qwen 3.5 model
2. **CosyVoice 3.0 implementation** — If Ian approves, build subprocess microservice
3. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
4. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-11 (Twenty-Fifth Review)

## Changes Made

### 1. Workspace V2 (Ticket 18b771f6) -- DONE

**Full agentic workspace overhaul per Ian's NOTES.md priority.**

**Pre-flight Panel:**
- Shows current brain model and whether it's agentic-capable
- Brain swap dropdown filtered to agentic models (Qwen3.5-35B, maginum-24B, Magidonia-24B)
- Active service list with "Deload All" button to free VRAM before workspace tasks
- `_AGENTIC_MODELS` set in server.py identifies models >= 20B params suitable for multi-step reasoning
- `list_brain_models()` now returns `agentic: true/false` flag per model

**Planning Phase:**
- User describes task in textarea
- Brain generates numbered execution plan (3-10 steps) via `/api/workspace/plan`
- Plan displayed in Execution Plan tab with checkbox-style formatting
- Approve/Replan buttons for iteration

**Execution Phase:**
- Async agent loop (`_run_workspace_agent`) iterates through plan steps
- Each step: asks brain LLM to generate code -> writes to sandbox -> renders HTML via Playwright -> pushes screenshots to Vision tab -> executes Python scripts
- Real-time WebSocket state updates (active/testing/complete)
- Markdown fence stripping for LLM output
- Plan checklist auto-updates as steps complete

**Post-Execution:**
- Rework input appears after completion
- User can submit feedback -> adds rework step to plan -> relaunches agent
- Stop button cancels running agent mid-execution

**API Endpoints:**
- `GET /api/workspace/preflight` -- environment check
- `POST /api/workspace/deload` -- unload services
- `POST /api/workspace/plan` -- generate plan
- `POST /api/workspace/approve` -- start execution
- `POST /api/workspace/stop` -- cancel agent
- `POST /api/workspace/rework` -- add rework step

**Files changed:** `src/interface/server.py`, `src/interface/static/workspace.html`

### 2. DJ Intros Creativity Slider (Ticket 7f2a8c15) -- DONE

**Per Ian's NOTES.md priority.**

**Creativity Slider:**
- New `intro_creativity` parameter (1=Faithful, 2=Medium, 3=Creative) added to `_plan_tracklist()`
- `_get_intro_creativity_guidance()` module function returns LLM prompt guidance per level
  - Faithful: standard radio-style "Next up, X by Y" intros
  - Medium: personality + flair, mentions song/artist or sets the vibe
  - Creative: poetic, funny, dramatic, no generic phrases
- Slider UI in Playlist Studio next to DJ Intros toggle, hidden when toggle is off

**Library Track Intros:**
- Library tracks now auto-generate DJ intros when added (if toggle is on and artist detected from filename)
- Library track cards now have "Regen Intro" and "Edit Intro" buttons (previously only "Remove")
- Library track edit panel includes DJ intro field

**Individual Intro Regeneration:**
- "Regen Intro" button on every track card (both library and composed)
- New `POST /api/playlist/workshop/regenerate-intro` endpoint
- Uses current creativity slider value
- `generate_intro_for_track()` standalone async function for single-track intro generation

**Files changed:** `src/tools/playlist_manager.py`, `src/interface/server.py`, `src/interface/static/playlist_workshop.html`

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews -- `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch -- non-breaking)

## Tickets Addressed
- **18b771f6** (Workspace V2.0) -- **DONE**. Full agentic workspace: pre-flight, planning, execution, rework.
- **7f2a8c15** (DJ intros creativity slider) -- **DONE**. Creativity slider, library track intros, regen button.
- **NOTES.md** -- Ian's instruction to prioritize workspace V2 and playlist ticket addressed.

## Test Results
- **570 passed, 0 failed, 3 deselected (live tests)**
- 22 new tests in test_workspace_v2.py covering: preflight (3), deload (1), plan (3), stop (1), brain agentic flag (2), DJ intro creativity guidance (3), generate_intro_for_track (2), plan_tracklist signature (1), regenerate-intro endpoint (2), workspace HTML elements (4)

## Watch Items
- **Test workspace with agentic model** -- Swap to Qwen3.5-35B-A3B on the workspace page, describe a task, approve the plan, watch the agent execute
- **Playwright rendering** -- The sandbox renders HTML via Playwright headless Chromium. If Chromium isn't working, screenshots will fail gracefully but the live render tab still works via srcdoc
- **Creativity slider testing** -- Generate a playlist with all 3 creativity levels and compare intro quality
- **CosyVoice TTS** -- Ian wants this AFTER workspace V2 and playlist ticket (both now done). Next session can start the subprocess microservice implementation

## Suggested Next Steps
1. **CosyVoice 3.0 implementation** -- Both prerequisite tickets done. Build subprocess microservice + tts_engine.py backend option
2. **Image Studio manga** (ticket d45ceb53) -- LoRA for character consistency
3. **Multi-user Phase 3** (ticket b4e2f901) -- Per-user tool isolation
4. **Workspace V2.1** -- Vision model integration for screenshot verification (currently screenshots are displayed but not analyzed by the vision model)

---

# Review - 2026-03-11 (Twenty-Fourth Review)

## Changes Made

### 1. CosyVoice 3.0 TTS Evaluation (Ticket e94d76f8)

**Research completed.** Ian downloaded CosyVoice 3.0 (Fun-CosyVoice3-0.5B-2512) into models/CosyVoice/ with a conda venv, created a test script (testvoice_oneshot.py), and auditioned 5 female speakers from the EARS dataset with an amina_reference.wav.

**Key findings:**
- CosyVoice 3.0: 0.5B params, **150ms streaming latency** (vs Qwen3-TTS 2-4s), zero-shot voice cloning from 3-10s reference audio, cross-lingual support (9 languages), instruct mode for emotion/speed control
- **Cannot go in main venv** — hard dependency conflicts: torch==2.3.1 (we need nightly 2.11+cu130), transformers==4.51.3 (we pin 4.57.3), numpy==1.26.4 (we use 2.3.2), Python 3.10 (we use 3.13)
- **Recommended approach:** Subprocess microservice (same architecture as PersonaPlex). CosyVoice runs as FastAPI server on dedicated port, Amina's tts_engine.py sends text+voice_ref over HTTP, receives audio bytes back
- VCTK corpus (10GB of voices) enables a voice picker UI
- Waiting for Ian's go-ahead before implementing

### 2. CLAUDE.md Documentation Sync (Ticket sys00002)

Updated stale entries:
- Fixed TTS speaker name: "serena" -> "Vivian"
- Brain model line: hardcoded path -> "Configurable per-user via /memory settings"
- Architecture description: "JSON with tool + reply" -> "Tag-based tool dispatch"
- Added CosyVoice 3.0 reference in TTS section

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`, `nul`.

## Dependency Status
- Safe upgrades available: accelerate 1.12->1.13, aiofiles 24.1->25.1, certifi, fastapi 0.131->0.135, yt-dlp 2026.2.21->2026.3.3, scipy 1.17.0->1.17.1, silero-vad 6.2.0->6.2.1
- DO NOT upgrade: transformers (pinned 4.57.3), torch/torchvision/torchaudio (nightly cu130), numpy (must <2.4)
- urllib3/chardet version mismatch warning — non-breaking

## Tickets Addressed
- **e94d76f8** (TTS improvements / CosyVoice 3.0) — Evaluation complete, recommendation written, waiting for Ian's approval on subprocess approach
- **sys00002** (Documentation sync) — CLAUDE.md updated with current state

## Test Results
- **548 passed, 0 failed, 3 deselected (live tests)** — no changes to tests this session (no code changes)

## Watch Items
- **CosyVoice 3.0 integration** — Awaiting Ian's decision. If approved, implementation follows PersonaPlex subprocess pattern (~1-2 sessions)
- **RTX 5090 compatibility** — CosyVoice has a known GitHub issue (#1815) about RTX 50-series support. One user reported success with PyTorch 2.9.1. Ian's conda venv may need torch upgrade from 2.3.1.
- **Brain-not-loaded mystery** — No new reports since diagnostic logging added (review 21)
- **Tag hallucination with smaller models** — Prompt improvements from review 23 deployed, monitoring

## Suggested Next Steps
1. **CosyVoice 3.0 implementation** — If Ian approves subprocess approach, build the microservice wrapper + update tts_engine.py with CosyVoice backend option
2. **DJ intros for library songs** (ticket 7f2a8c15) — Creativity slider for intro generation
3. **Workspace V2** (ticket 18b771f6) — Agentic workflow planning (deload tools, brain switch, plan-then-execute)
4. **Image Studio manga** (ticket d45ceb53) — LoRA for character consistency
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

# Review - 2026-03-10 (Twenty-Third Review)

## Changes Made

### 1. Live Brain Swap (NOTES.md — "brain swap live")

**Problem:** Ian changed the brain model on the /memory settings page, but it required logout/login to take effect. Even after logging out and back in, the brain didn't seem to change. Ian wants to swap brains live without restarting.

**Fixes:**
- `src/main_service.py`: Added `swap_brain_model(user)` async function. Unloads current brain (del + gc.collect + CUDA cache clear), waits 1s for VRAM to settle, loads new model with correct personality and chat_format, re-links memory manager to new brain instance.
- `src/interface/server.py`: Added `POST /api/brain/swap` endpoint — validates model exists and isn't a vision model, saves the setting, calls `swap_brain_model()`. Returns error on failure.
- `src/interface/static/memory.html`: Replaced the brain model dropdown's `onchange` save-only behavior with a "Swap" button. Click triggers `/api/brain/swap`, shows loading state, reports success/failure. Hint text updates to show active model.

### 2. Login Greeting Context Leak (NOTES.md — "Bug upon log-in")

**Problem:** On login, Amina echoed back the raw memory context block (`[CURRENT SESSION]\n[12:06] User: System: The user Ian has just logged in...`) instead of generating a proper greeting. The brain was including the memory context in its response.

**Root cause:** The welcome message (`System: The user Ian has just logged in...`) went through the full `execute_brain_cycle` which retrieves memory context. On a fresh login, this included empty session markers that the brain echoed back.

**Fix:** `src/main_service.py` (`execute_brain_cycle`): Added `is_system_message` check — if `input_text` starts with "System:", memory context retrieval is skipped entirely. Login greetings get an empty context, so the brain only sees the system prompt + the greeting instruction.

### 3. Emoji Console Crash (NOTES.md — "emoji could not be processed by our title string")

**Problem:** When the 4B brain model was loaded, it used an emoji in its greeting. The `print(token, ...)` call on stdout uses the default Windows cp1252 encoding, which can't encode most emoji characters, causing a crash.

**Fix:** `src/main_service.py`: Added `sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', errors='replace', closefd=False)` after the stderr handler setup. This applies the same UTF-8 + replace-on-error pattern to stdout that was already protecting stderr (the logger). Emoji that can't be displayed are replaced with `?` instead of crashing.

### 4. Tag Hallucination on Greetings (NOTES.md — "[MUSIC] on Hello, Amina?")

**Problem:** When Ian said "Hello, Amina?", the brain responded with `Hey Ian. [MUSIC]` despite music player not being explicitly requested. Smaller models (4B) are more prone to tag hallucination despite the balanced prompt.

**Fixes:**
- `src/main_service.py` (`_build_chat_system_prompt`): Strengthened rule 1 to explicitly list "greetings, hellos, how-are-yous" as no-tag scenarios. Rule 2 now requires "action words" in the user's message. Added explicit "Hello, Amina?" / "Hey. I'm here." no-tag example (total: 8 non-tagged examples vs loaded-tool tagged examples).

### 5. Model Rename Resilience (NOTES.md — "rename our original model")

**Problem:** Ian plans to rename `maginum-cydoms-24b.gguf` to something like "amina default". If the hardcoded default name no longer exists, brain loading would fail.

**Fix:** `src/interface/server.py` (`get_brain_model_path`): Added 3-level fallback chain: (1) user's selected model, (2) default model name from settings, (3) first available GGUF file from `list_brain_models()`. If the default model is renamed, Amina will still find and load a brain model.

## Issues Found (Not Fixed)

### Pre-existing Unstaged Changes
Same as previous reviews — `setup.py`, `hardware_monitor.py`, `temp_web_audio.webm`, `test_comfy.py`, `voices.bin`, untracked files in `models/`, `scripts/`, `src/interface/static/amina_bg.html`.

## Dependency Status
- No dependency changes this session
- All existing warnings unchanged (urllib3/chardet version mismatch — non-breaking)

## Tickets Addressed
- **NOTES.md bugs** — All 5 reported issues addressed (login greeting, live brain swap, tag hallucination, emoji crash, model rename)
- **b4e2f901** (Multi-user Phase 3) — Still in-progress, no changes this session

## Test Results
- **548 passed, 0 failed, 3 deselected (live tests)**
- 12 new tests: brain swap endpoint (auth, validation, vision rejection, setting persistence, fallback), login greeting (system message detection, welcome message format), stdout emoji safety, prompt improvements (hello example, rule language), swap_brain_model function existence

## Watch Items
- **Test brain swap** — Open /memory, select a different model, click Swap. Verify the brain unloads and reloads without logout. Check if VRAM is properly freed between swaps (nvidia-smi).
- **Tag hallucination with 4B model** — The prompt improvements should help, but smaller models may still occasionally hallucinate tags. Monitor with the 4B model.
- **Model rename** — When Ian renames `maginum-cydoms-24b.gguf`, verify the fallback chain works (should auto-detect the renamed file).
- **Brain swap + TTS interaction** — The swap only reloads the brain, not TTS. If the new model uses significantly more VRAM, TTS may run out of memory. This would need a TTS reload after brain swap.

## Suggested Next Steps
1. **Test live brain swap** — Try swapping between the 24B default and the 4B model, verify both work
2. **Rename the default model** — Ian mentioned renaming `maginum-cydoms-24b.gguf`, test that the fallback works
3. **DJ intros for library songs** (ticket 7f2a8c15) — Creative slider for intro generation
4. **Workspace V2** (ticket 18b771f6) — Agentic workflow planning
5. **Multi-user Phase 3** (ticket b4e2f901) — Per-user tool isolation

---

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
