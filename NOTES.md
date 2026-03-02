# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can you fix a couple issues with the mobile display? On mobile, the chat selection on the main menu gets cut of so you only see half the button. The rest of the buttons below display fine. Also the playlist entry gets split in half on mobile, on the first screen to enter a playlist idea, that window sticks to the right side of the screen. (DONE) Fixed: menu.html body changed from height:100vh to min-height:100vh with overflow-y:auto, mobile breakpoint uses flex-start instead of center. Playlist workshop form groups forced to width:100% on mobile with !important to override inline flex styles.