# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

For the persona plex mode, can you add an optional switch that acts like a phone ringing when you are loading a new prompt. Because it's kind of like a call. So you load persona plex and then when you press start talking with persona plex loading, it would start ringing and load your prompt and then let you "answer" when it is loaded. (DONE) — Added phone ring effect using Web Audio API (440Hz + 480Hz dual-tone, 0.8s bursts). Plays during "Calling..."/"Ringing..." states. Stops on handshake ("call answered"), disconnect, or error. Also triggers on prompt switch.

The personality and "profile" drop down don't work anymore in my test. I was running under my profile, "Ian", and the profile drop down was empty and personality just said "loading". Memory might have been broken too. (DONE) — memory.html was not sending session tokens on any API call (only on the initial auth check). Since Phase 2.7 migrated all endpoints to require x-session-token, the profile dropdown returned empty and personality returned "Not logged in" error. Added _authHeaders() helper and applied to all 9 fetch calls. Same fix applied to playlist_workshop.html (8 API calls missing auth).

Also, for the playlist studio, what is the end transition for a song? Can we reduce that down to just 1 second if it's more than that? (DONE) — The fade-out on generated songs was 5 seconds (in comfy_manager.py _apply_fade_out). Reduced to 1 second.