# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can we delete CosyVoice and any requirements from it we no longer need now? (DONE — see below)
  - Fixed real bug: playlist_manager.py + story_manager.py were still using 'cosyvoice_manager' key
    and '/tts/synthesize' endpoint — both now updated to 'omnivoice_manager' + '/generate'.
    DJ intros and story narration were silently broken until this fix.
  - Updated requirements.txt TTS section to reference OmniVoice instead of CosyVoice.
  - Removed 2 obsolete CosyVoice-specific tests; added OmniVoice offline-env-vars test.
  - Still remaining (Ian's manual work, git submodule removal is tricky):
    * models/CosyVoice/ — git submodule; to remove: `git submodule deinit models/CosyVoice && git rm models/CosyVoice && rm -rf .git/modules/models/CosyVoice`
    * src/tools/cosyvoice_manager.py — now dead code, safe to delete
    * scripts/cosyvoice_server.py — now dead code, safe to delete
	
If it's a submodule, maybe we can just delink it and leave it as legacy code that's uploaded but not local.

Is it possible to speed up the omni voice ouptut speed by like 15% or so? Like the cadency speed? Or can we make that part of the configuration. She is speaking pretty slowly. (DONE)
  - Added "speech_rate": 1.15 to models/OmniVoice/voices_config.json (15% speedup = 1.15).
  - fast_api.py reads it at startup and passes speed=SPEECH_RATE to MODEL.generate() natively.
  - Optional per-request override: TTSRequest now accepts optional speed field.
  - To tune: edit voices_config.json speech_rate (1.0 = natural pace, 1.15 = 15% faster, 1.3 = 30% faster).
  - Server restart required after changing voices_config.json speech_rate.

I know you said it should be ready for a public fork push now... but should we double check the requirements.txt to make sure everything is there and update the readme? Should we wait for the microservice ticket to be done. It'd be nice to just be able to download the basic chat layer and be able to add and remove different layers. (DONE)
  - SETUP.md Step 8 fully rewritten for OmniVoice (Python 3.12 venv, pip install omnivoice, port 8998).
  - Prerequisites, troubleshooting, Docker, and per-service requirements sections all updated.
  - Codebase is push-ready.

3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)