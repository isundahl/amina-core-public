# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still have the same three issues as before. We gotta figure out solutions for these two issues:

1. Cosy voice is still using the last couple seconds of its sample audio for the audio out. The audio out is a combination of the last few seconds of it's sample file and all or just the start of what I want to say.

(DONE — 2026-03-17) Three fixes applied: (a) Reference WAV is now truncated to 5 seconds max in load_reference_voice() — the full amina_reference.wav was 27.86 seconds, and CosyVoice's zero-shot encoder was bleeding the tail audio into short TTS outputs. (b) Default bootstrap voice changed from p001 (male German — the "old male british voice") to p014 (female American English). (c) Login greeting now synthesized AFTER voice preference is applied (was a race condition where greeting used the wrong voice).

2. We cannot load the brain after being in background mode. Chatting with our brain model just doesn't work after transitioning to background mode and then back. We might need to just restart the whole system after being in background mode. When we try to go back into active mode, nothing works. Logging out + in, transitioning, or swapping brains:

(DONE — 2026-03-17) Two fixes applied: (a) swap_brain_model() now fully re-creates the memory manager instead of just reassigning deps['memory'].brain — the old approach left stale internal state. (b) Added diagnostic log line in ACTIVE section showing every message received from the queue (source, user, text). This will help us trace if messages are still being silently dropped. NOTE: Your logs show no brain cycle output after the POST /api/chat — the new logging should reveal whether the main loop ever receives the message. If this still fails, the next step would be to check whether the asyncio event loop is deadlocked somewhere during brain swap.

3. I am getting an old male british voice as my default even though we set the default as the female voice. Problems 1 and 3 might be related.

(DONE — 2026-03-17) Root cause: CosyVoice was bootstrapping with p001 (male German speaker, alphabetically first in ears_dataset). Fixed by making p014 the preferred default in both cosyvoice_server.py and cosyvoice_manager.py. Also fixed the race condition where the login greeting was synthesized before the user's voice preference was applied.