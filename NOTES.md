# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I selected medium on the DJ intros but the playlist are making zero intros: (DONE — see DAILY_REVIEW.md for analysis. Added WARNING-level logging so failures are visible now. Next time, logs will show "DJ intros: generated 0/8 intros" + "All DJ intros failed — check CosyVoice TTS availability". Most likely root cause: CosyVoice TTS was unavailable during generation — old log was at DEBUG level so it was invisible.)

Restarting from the background seems to work now though. As long as you log out than log back in. We should somehow force all the pages to reroute to the login page if a brain isn't loaded. (DONE — all sub-pages now check /api/service/state on load and redirect to menu if brain is in BACKGROUND. Menu page shows login overlay instead of menu cards when brain is not loaded.)