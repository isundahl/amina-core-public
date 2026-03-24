# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I think the footer for the leaderboard is too small in the music player. It also doesn't have to be glued to the page, if you are looking through the songs or picking a song, it should stay at the bottom of the page like so you'd have to scroll down. I also had an issue trying to play the songs on my phone, is that supposed to work? I then gave "debugging my life" a 5 star review. It immediately gave the song allocades and a new color, but the actual leaderboard stayed the same even after restart. How do we get Amina to give her initial ratings as well? (DONE — Fixed phone playback: stream_music endpoint had broken path resolution for library-relative paths + missing auth. Fixed leaderboard footer: now refreshes after rating. RE: Amina initial ratings, the rate_track_programmatic() function + scripts/amina_rate_songs.py can batch-rate songs as Amina — run that script to seed her ratings.)

We need a tab for the video generator / player in the image studio. Image / Manga / Video: (DONE — V2: Image/Manga/Video tabs in Image Studio with full video player, generation UI, and gallery)

- **f8807bb4** (LTX video generator) — V2 complete. Image Studio video player UI added.
