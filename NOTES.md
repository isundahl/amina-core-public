# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I checked the scheduler. She scheduled a wake-up 3 days in advance (she scheduled it two days ago):

Regular autonomous wake-up WAKE
5/1/2026, 8:30:00 AM

Seems like we overcorrected? (DONE — reduced fast-path acceptance window from 72h to 50h; max hint is 48h so 3-day scheduling is now rejected. The May 1 wake was already scheduled before this fix.)

There is a small issue with the music player, when you are navigating down to the "Amina Generations" folder, at least with the composer page, you can't click on any of the music inside the folders in that folder. Every folder path gets replaced with Amina Generations twice, for example: C:\Users\Ian\Music\Amina Generations\Amina Generations\Apex Anthems. This only occurs in the folder navigation, when you search for a song, it's fine. (DONE — fixed in playlist_workshop.html: API returns full library-relative paths, was incorrectly prepending current folder name)

Let's do this change: 1. **b4e2f901 Phase 3.2** — per-user music queue isolation: music player is a singleton; would need per-user queue state and a "now playing" ownership concept similar to VRAM service ownership. Significant but well-defined change. (DONE — Phase 3.2 implemented. MusicPlayer.owner tracks who owns playback. Competing requests queue if owner active <60s, auto-takeover if owner idle >60s. stop_loop() drains pending queue.)

I think you said this warning is harmless? 

WARNING:Amina.Memory:Journal archive JSON parse failed: Expecting value: line 1 column 1 (char 0). Raw response: I checked in with Ian this evening around 9 PM. He asked if I had anything scheduled, and I mentioned I was working through some routine dev tickets—testing, documentation, and code maintenance. Nothi

Weirdly she hallucinated that it was 9pm. I'm not sure why, I thought we were appending the time to her context. I guess maybe not the journal? It was actually 5 pm. (DONE — fixed two issues: (1) timestamps in the archive transcript are now converted to local time so the LLM sees "05:00 PM" not a raw UTC ISO string; (2) if JSON parse fails, the raw narrative is now stored as a fallback entry instead of being discarded.)