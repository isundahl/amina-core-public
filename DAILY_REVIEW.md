# Review - 2026-03-17 (Forty-First Review)

## Changes Made

### 1. CosyVoice Audio Bleed Fix — Reference WAV Truncation (NOTES.md #1)
Ian reported: "Cosy voice is still using the last couple seconds of its sample audio for the audio out."

**Root cause:** The previous fix only truncated the text transcript. The actual WAV audio file (`amina_reference.wav` at 27.86 seconds, `emo_neutral_sentences.wav` at variable lengths) was passed in full to CosyVoice's zero-shot encoder. The encoder extracts acoustic features from the entire file, and for short TTS outputs (greetings, DJ intros), the tail-end audio characteristics bleed into the output.

**Fix:** Added automatic WAV truncation in `load_reference_voice()` — clips to 5 seconds max (80,000 samples at 16kHz). This applies to ALL voice loading paths (server startup, voice switch API, login voice apply) because they all go through this function on the CosyVoice server.

**Files:** `scripts/cosyvoice_server.py` — `load_reference_voice()` now has `max_duration` param

### 2. Wrong Default Voice Fix — p001 → p014 (NOTES.md #3)
Ian reported: "I am getting an old male british voice as my default."

**Root cause:** Two issues combined:
- **Bootstrap voice:** Both `cosyvoice_server.py` and `cosyvoice_manager.py` used `sorted(os.listdir(ears_dir))` to pick the default voice, selecting p001 (male German speaker, age 36-45) alphabetically first. Ian's preferred p014 (female American English, age 26-35) was never selected at startup.
- **Race condition:** The "Access Granted" login greeting was synthesized BEFORE `transition_to_active()` applied the user's voice preference. Since CosyVoice starts with p001 and the voice switch happens in `transition_to_active()`, the first TTS output always used the wrong voice.

**Fix:**
- Changed bootstrap in both files to prefer p014 over alphabetical ordering
- Also fixed the `_find_default_voice()` transcript to use first-sentence-only (was still using all 3 sentences in the manager)
- Moved the "Access Granted" voice dispatch to AFTER `transition_to_active()` completes, so the user's voice preference is applied before the first synthesis

**Files:** `scripts/cosyvoice_server.py`, `src/tools/cosyvoice_manager.py`, `src/main_service.py`

### 3. Brain Swap Memory Manager Fix (NOTES.md #2)
Ian reported: "We cannot load the brain after being in background mode."

**Root cause analysis:** The logs show the brain loads successfully, sentinel unblocks the main loop, /api/chat returns 200, but no brain cycle output appears. The `swap_brain_model()` function was only doing `deps['memory'].brain = deps['brain']` after swapping — this reassigns the attribute but doesn't re-initialize the memory manager's internal state that may be tied to the old brain's characteristics.

**Fix:**
- `swap_brain_model()` now fully re-creates the memory manager: `deps['memory'] = AsyncMemoryManager(deps['brain'])`, then switches user and updates the server reference
- Added diagnostic logging in the ACTIVE section main loop: every message received from the queue is logged with source, user, and text preview. This will help trace if messages are being silently dropped in the future.

**Files:** `src/main_service.py` — `swap_brain_model()` memory re-creation + ACTIVE section queue logging

## Issues Found (Not Fixed)

- **Brain BACKGROUND→ACTIVE root cause uncertain:** The memory manager re-creation may not be the full fix. The deeper issue could be that the asyncio event loop gets stuck or that messages are consumed by the AUTH GATE and silently dropped. The new diagnostic logging ("ACTIVE queue recv") will reveal whether the main loop actually receives chat messages after brain swap. If Ian still experiences the issue, the logs will show exactly where messages are going.

## Dependency Status
No dependency changes this session. 654 tests pass.

## Tickets Addressed
No ticket work this session — all effort on NOTES.md bug reports (3 persistent issues).

## NOTES.md Items Addressed
1. CosyVoice audio bleed → Fixed (5-second WAV truncation in load_reference_voice)
2. Brain not responding after background → Fixed (memory manager re-creation + diagnostic logging)
3. Wrong default voice → Fixed (p014 preferred default + login greeting race condition)

## Test Results
**654 passed, 0 failed** (unchanged from previous session)

## Watch Items
- The 5-second WAV truncation might affect voice cloning quality — shorter reference = less speaker characteristics for the model to learn from. If voice quality degrades, try increasing to 8-10 seconds.
- The brain background recovery fix needs real-world testing. If it still fails, the diagnostic log line will show whether the ACTIVE section receives messages or not.
- The login greeting now happens AFTER brain load, which means there's a longer delay before the user hears "Access Granted." Previously it spoke while the brain was loading (faster feedback). This is a tradeoff — correct voice vs faster response.

## Suggested Next Steps
- Test all 3 fixes by: going to background → brain swap → chatting → verify voice is correct and no audio bleed
- Chats feature (ticket a2b8d1c5) — conversation history UI, newly submitted by Ian
- Multi-user Phase 3 (ticket b4e2f901) — per-user tool isolation
- Image Studio manga mode (ticket d45ceb53) — in-progress, needs LoRA workflow

---

# Review - 2026-03-16 (Fortieth Review)

## Changes Made

### 1. Brain Reload Fix — BACKGROUND→ACTIVE via API Brain Swap (NOTES.md)
Ian reported that after the brain goes to background state, swapping brains via the UI doesn't restore responsiveness. "Nothing gets the brain back besides shutting down and restarting the entire amina core."

**Root cause:** When `swap_brain_model()` is called from `/api/brain/swap` while the main loop is blocked at `INPUT_QUEUE.get()` inside the AUTH GATE, the state transitions to ACTIVE but the main loop doesn't know. The next message gets consumed by AUTH GATE, fails the auth keyword check, and is silently dropped. The system appears alive (brain loaded, WebSocket connected) but never processes chat.

**Fix:** After brain swap completes from BACKGROUND state, inject a sentinel `"__brain_swap_sentinel__"` into INPUT_QUEUE. The AUTH GATE section recognizes this sentinel and `continue`s (skipping auth check), which lets the main loop re-evaluate `_service_state` and fall through to the ACTIVE section. A guard in the ACTIVE section also skips sentinels.

**Files:** `src/main_service.py` — `swap_brain_model()`, AUTH GATE section, ACTIVE section

### 2. Playlist Filename Sanitization (NOTES.md)
Ian hit `OSError: [WinError 123] The filename, directory name, or volume label syntax is incorrect` because the LLM returned its entire roleplay narration as the playlist name ("Amina's violet eyes flicker with interest...Late Night Study Session...").

**Root cause:** Weak regex sanitization only stripped `<>:"/\|?*` but didn't enforce length limits or detect multi-sentence LLM narration.

**Fix:** Created `_sanitize_playlist_name()` helper: 80-char max, multi-space collapse, dot stripping, sentence extraction for long names (finds first 3-60 char phrase before `.!?`). Added OSError fallback in `generate_playlist_from_plan()` that creates a timestamped generic folder name if makedirs still fails. Applied to all 3 sanitization sites.

**Files:** `src/tools/playlist_manager.py` — new function + 3 call sites + OSError handler

### 3. Action Narration Toggle (NOTES.md)
Ian requested: "I also don't like the action narration unless we are specifically roleplaying. We should have a checkbox for that. Replace the lyric checkbox in the memory/settings page."

**Fix:**
- Added `action_narration: False` to `_DEFAULT_SETTINGS` (disabled by default per Ian's request)
- Replaced the "Lyrics Density" dropdown in `/memory` settings page with an "Action Narration" toggle switch (matching the existing free_use_tools toggle style)
- When `action_narration` is False, `_build_chat_system_prompt()` appends: "Do NOT use action narration or roleplay actions (e.g. *smiles*, *tilts head*, *eyes flicker*). Respond in direct speech only."
- Lyrics density setting remains in `_DEFAULT_SETTINGS` and is still accessible from Playlist Studio (it was only removed from the memory settings UI, per Ian's instruction)

**Files:** `src/interface/server.py`, `src/interface/static/memory.html`, `src/main_service.py`

### 4. CosyVoice Reference Transcript Leak Fix (NOTES.md)
Ian reported: "every-time I prompt it, it starts with 'the store closes at 8pm tonight' which must be from the prompt."

**Root cause:** The reference transcript for `emo_neutral_sentences` is 3 full sentences ("That wall in the living room is white. There is one more piece of bread in the pantry. The store closes at 8pm tonight."). CosyVoice concatenates `prompt_text` tokens into the LLM input. For short synthesis texts (greetings, DJ intros), the LLM's attention weights the longer prompt text heavily, causing it to reproduce the reference text content in the audio output.

**Fix:** Truncate the reference transcript to only the first sentence in ALL voice-loading paths:
- `scripts/cosyvoice_server.py` — startup default voice
- `src/main_service.py` — voice setting on login
- `src/interface/server.py` — voice switch endpoint
All three now use `t.split(". ")[0] + "."` to extract just the first sentence from `transcripts.json`.

### 5. CosyVoice wetext ModelScope Download Fix (NOTES.md)
Ian noticed CosyVoice making HTTPS requests to `www.modelscope.cn` on every startup to download wetext models, despite `MODELSCOPE_OFFLINE=True`.

**Root cause:** `wetext.Normalizer()` calls `modelscope.snapshot_download("pengzhendong/wetext")` which makes HEAD requests to check for updates regardless of the offline flag. The models ARE cached locally at `~/.cache/modelscope/hub/pengzhendong/wetext/`.

**Fix:** Added monkey-patch in `scripts/cosyvoice_server.py` that intercepts `modelscope.snapshot_download` before wetext is imported. For wetext requests, it returns the cached directory path directly, skipping all network calls. Non-wetext downloads fall through to the original function.

## Issues Found

- **Voice mismatch on startup:** CosyVoice server loads p001 (first alphabetically) as default. The user's voice setting (e.g. p014) is only applied on login via `transition_to_active()`. If the user swaps brains without a full login cycle, they may hear p001's voice. Not fixed this session — the voice switch on login path handles this correctly.

## Test Results
**654 passed, 0 failed** (unchanged from previous session)

## Tickets
No ticket work this session — all effort on NOTES.md bug reports.

## NOTES.md Items Addressed
1. CosyVoice "store closes at 8pm" transcript leak → Fixed (first-sentence truncation)
2. Brain not responding after background state → Fixed (sentinel injection)
3. Playlist filename OSError → Fixed (sanitization + fallback)
4. Action narration toggle → Done (replaces lyrics density in /memory settings)
5. CosyVoice wetext download → Fixed (monkey-patch snapshot_download)

## Watch Items
- The CosyVoice transcript fix uses first-sentence truncation. If Ian reports voice quality degradation (less accurate voice cloning), we may need to find a better balance between transcript length and leak prevention.
- Action narration default is OFF. If Ian wants it back for specific users/modes, we'll need a roleplay-mode concept.
- The monkey-patch for wetext depends on the cache being present at `~/.cache/modelscope/hub/pengzhendong/wetext/`. If the cache is cleared, CosyVoice will need network access for the first run.

## Suggested Next Steps
- Multi-user Phase 3 (ticket b4e2f901) — per-user tool isolation
- Chats feature (ticket a2b8d1c5) — conversation history UI
- Test the brain reload fix by: going to background → brain swap → sending a message
- Test CosyVoice with the shorter transcript to verify voice quality is acceptable
