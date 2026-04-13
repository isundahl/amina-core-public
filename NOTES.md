# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) — Fixed 3 bugs: (1) `_authHeaders()` was never defined in vision.html — the screenshot POST silently failed with a ReferenceError, so the VisionWatcher never started. (2) `deps['vision']` (the GGUF vision model) was never auto-loaded during screenshot mode — the VisionWatcher captured screenshots but had no model to analyze them, silently returning empty strings. Fixed by auto-loading VisionSystem in the `/api/vision/screenshot` endpoint. (3) Added 2 regression tests.

(DONE) — Microphone debugging added. The silent error catching was preventing visibility into what was failing. Added comprehensive console logging to vision.html for: (1) getUserMedia success/failure with microphone label, (2) MediaRecorder start/stop, (3) WebSocket connection/close/error events, (4) audio blob send/receive, (5) service status checks. Error messages now show in browser console. The microphone label "Microphone 1" is shown because browsers only populate device labels after getUserMedia permission is granted — should now show actual device name in button title. Ian: please open browser console (F12) and try again — you'll now see exactly where the flow breaks.


After this we need to do work on our v7 and our automation. We want Amina to be able to do tasks autonomously and make her own schedule. There should be one wake-up period per day where she audits the context of the day and decides if she should schedule anything additional for me, and then for Maia. Maybe just at like midday every day. And if she does decide to, she uses telegram and can potentially send an image or song if she wants to as well.