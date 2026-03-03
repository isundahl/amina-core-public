# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I tested the single log in flow, it kind of works. It lags a bit setting up the brain I think, we should be able to progress to the main page before that opening message prints. We should just get rid of that access granted message, make it a indicator light or only print / talk when you speak the access code rather than write it. The opening welcome message should be printed on the main menu, instead of "welcome, <user>". Print that initial message there. (DONE) — Login now shows loading indicator (yellow pulsing dot + "Activating...") while brain loads, then streams the brain's welcome greeting directly on the menu page. "Access Granted" message removed for web logins (kept for voice only).

Let's start on that vision page next. (DONE) — V1 Live Vision page at /vision with mood orb, push-to-talk mic, vision context panel, and chat transcript. Camera mode disabled for V1.
