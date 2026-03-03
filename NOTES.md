# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Vision page v1 looks good, seeing this error a lot: "ERROR:Amina.Server:WebSocket error: Cannot call "receive" once a disconnect message has been received." Including when I press on the vision page. (DONE — fixed WebSocket handler to detect disconnect frames and catch WebSocketDisconnect silently; error no longer logged)

Can we also have some sort of loading screen or just go right to the main menu when you enter the passphrase. Right now when you enter it, the passphrase window just freezes for like 10 seconds while the brain loads, but this is confusing to the user because it's not clear the passcode was accepted or that anything is happening. (DONE — login button now shows "Connecting..." immediately on click, then menu appears with "Activating..." pulsing dot while brain loads, followed by streamed welcome greeting. This was added in the previous review but the button feedback was missing.)
