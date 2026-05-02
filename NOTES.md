# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Interactive login still creates blank profile**: The guard only aborts for `source="autonomous"`. An interactive login with a missing/renamed user dir still proceeds. Adding a confirmation dialog was deferred — complex UI change for an edge case.

Just do log-in or log-out failed if there is an Ian folder that's encrypted that it cannot access for whatever reason. Never overwrite. (DONE)

- **Magidonia loops after 10-15 messages**: The repeat_penalty increase (1.05→1.15) should help but the root cause may also be the recent context getting too long. If loops persist, consider reducing `n_ctx` for Magidonia or trimming recent context more aggressively.

Yeah, let's maybe we should make the recent context configurable. And lower it for Magidonia. Make sure it's clear that those messages were already said if it's not. I think it is already though. (DONE — max_recent_turns=5 for Magidonia via _MODEL_PARAMS; applied at login/brain-swap)

1. **Recover Ian's data** (if needed): check if `data/users/Ian.7z` still exists — if so, manually decrypt it and rename the folder to `Ian_privileged`

The folder is gone, let's get rid of the "priviledged" naming scheme though. If a user is created, it is a priviledged users. Whatever users there are fall under that profile. Default and Admin are the only standard ones that are outside the family. So just <user>. (DONE — removed _display_name() helper, new users auto-added to _privileged list on creation)

2. **Multi-character mode** (ticket 1705ee92): V1 text-only implementation with 2-3 characters

Let's put this on hold for now. Put it way in the backlog. (DONE — ticket moved to low priority)

- **Autonomous Telegram wake-ups**: These use a slim system prompt with no tool tags, so Amina still cannot search during autonomous messages. This would require a separate refactor (e.g. a pre-search step in the wake prompt builder).

Yes, do this. But we want more than this. Amina should be able to create and send a song or image or search for something like an interesting fact to send the user. That should be one of the "option 2" options. She's never successfully done the image or music yet. But search should be an option too. And we have to get that working if it's not. 

- **Admin UI PIN change — confirmation UX**: The "Change PIN for other users" uses a `prompt()` dialog. Could be improved to an inline form, but functional for now.

Go ahead with the inline form in the settings page (admin can set any users pin, priviledged user only has access to their own). (DONE — replaced prompt() with inline collapsible form per user row)