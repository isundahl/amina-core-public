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
	
If it's a submodule, maybe we can just delink it and leave it as legacy code that's uploaded but not local. Can we just de-initialize it locally? (DONE — models/CosyVoice/ is NOT a git submodule; it's just an untracked directory (.gitmodules doesn't exist). Nothing to deinitialize. Also deleted the dead Python files: src/tools/cosyvoice_manager.py and scripts/cosyvoice_server.py. The models/CosyVoice/ folder remains locally but is ignored by git — you can delete it manually if you want to reclaim disk space.)

There is an issue with the profile memory where Amina seems confused about whether it's her "profile" or mine. Meaning like for favorite food, she wrote coffee as her favorite food. But for past hobbies, she put playing volleyball, which is something I've done. Maybe we should have two entries to each profile fact, for herself or whatever characters self and for the main user. (DONE — added explicit rule to both _extract_facts and _synthesize_session_facts: "ONLY extract facts from the user's own statements; Amina's lines reveal nothing about the user." This prevents Amina's self-references from polluting Ian's profile. The "two entries" idea (user profile vs character profile) is a bigger schema change that can be revisited as a future enhancement.)


I know you said it should be ready for a public fork push now... but should we double check the requirements.txt to make sure everything is there and update the readme? Should we wait for the microservice ticket to be done. It'd be nice to just be able to download the basic chat layer and be able to add and remove different layers. (DONE)
  - SETUP.md Step 8 fully rewritten for OmniVoice (Python 3.12 venv, pip install omnivoice, port 8998).
  - Prerequisites, troubleshooting, Docker, and per-service requirements sections all updated.
  - Codebase is push-ready.

3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)