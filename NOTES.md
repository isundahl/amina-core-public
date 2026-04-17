# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Let's implement this: 2. **sched001 V7.1** — Implement autonomous daily check-in with Telegram media sharing (DONE)

Make this check-in dynamic again. It's a regular wake-up, not check-in. So she is woken up and given her context and asked if she wants to do a telegram, media + then telegram, or nothing. Again, don't heavily weight her doing something, she can be spontaneaous, but it's not programmed in. And at the same time, make her schedule the next wake-up, recommend like 8-24 hours for the next one. She can choose whenever, but that is recommened. If there isn't one scheduled upon start-up. Just automatically schedule it in like an hour or something.

I did upgrade all these already:

- Safe upgrades still available: aiofiles, fastapi, uvicorn, yt-dlp, pytest, ruff

Can you bring back that list of packages in my venv I can safely delete? It'd be nice if you listed those as well as the upgrades. (DONE — see DAILY_REVIEW.md "Package Audit" section)