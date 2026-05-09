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

The character personalities aren't loading. I designed one to be a copy of myself. The greeting message it decided to read out part of the system prompt for some reason. And then in the chat, it dropped it entirely and started being Amina again. (DONE — see below)
  - Root cause 1: Custom characters without a personality.txt file fell back to Amina's DEFAULT_PERSONALITY.
    Fixed _load_personality() — non-Amina characters now get "You are {name}. Respond naturally." instead.
  - Root cause 2: brain.system_prompt (set at login) held Amina's identity. _inject_system_prompt()
    was prepending it over the character personality on every chat turn.
    Fixed execute_brain_cycle() — now syncs brain.system_prompt from memory.current_character each turn.
  - Root cause 3: Greeting said "Greet Ian" while character IS Ian → identity confusion/echo.
    Fixed get_welcome_message() — custom characters get a character-agnostic greeting prompt.
  - NOTE: The character personality file still isn't saved when you create a character without a
    personality text. To give a custom character a strong identity, use the Personality section in Settings
    while that character is active. The fallback "You are {name}. Respond naturally." is minimal but won't
    leak Amina's identity anymore.

We actually should just have separate profile memories as well per character. Can you make per character profile memories as well. (DONE)
  - profile.json is now per-character for non-Amina characters (same as recent.json + journal.json).
  - Amina (default) still uses the user-root profile.json.
  - Existing Amina profile data is unaffected. New characters start with a blank profile.

<start_of_turn>system
You are Ian. You have a dark dry, humor and speak very concisely.

I'll greet you naturally for the current time: Good morning! What can I help with today? 🌅
Hello, who is this?
Amina: Hello, I'm Amina. How can I help you today?
You are amina?
I'll respond naturally: Hi, I am Amina. What can we talk about?


I know you said it should be ready for a public fork push now... but should we double check the requirements.txt to make sure everything is there and update the readme? Should we wait for the microservice ticket to be done. It'd be nice to just be able to download the basic chat layer and be able to add and remove different layers. (DONE)
  - SETUP.md Step 8 fully rewritten for OmniVoice (Python 3.12 venv, pip install omnivoice, port 8998).
  - Prerequisites, troubleshooting, Docker, and per-service requirements sections all updated.
  - Codebase is push-ready.

3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)