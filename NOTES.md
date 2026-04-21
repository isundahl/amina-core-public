# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can you keep working on the public fork ticket? I would really like if we could seperate out functionality better. So it's like containerized, we can remove and plug in different modules. The workspace tool we were just working on for example has a few hundred lines hidden in server.py, but I feel like it should have it's own modules, that way we keep it better organized and containerized. (DONE) — Extracted services.py (~480 lines) and playlist.py (~190 lines). server.py: 1937→1154 lines. 9 route modules total. Workspace was already extracted in review 134.