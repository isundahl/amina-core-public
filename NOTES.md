# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The tickets page is not accessible anymore because of recent changes. I think that page should be accessible through the memory page. So add the redirect to the tickets page to the memory pages header since that page is more of a system editor. (DONE) — Added "Task Board" link to memory page nav header.

The password entry to access the main menu should also input the pass code to the main service. Right now you have to enter it twice. When you enter the pass code before the main menu, you should be locked into your user authentication under our multiple users format. (DONE) — Login endpoint now pushes passphrase to input queue when service is in background state, triggering brain activation. Single login activates both web session and main service.

The amina_bg.html page was me working on a page for the vision subpage we were working on. I'll put a ticket for that now, but I wanted something to look at during the vision page to represent "amina". (DONE) — Created ticket c3f7a2b1 "Vision HTML page" referencing amina_bg.html.
