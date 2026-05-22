# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Amina still hasn't generated me a song or image through automated telegram yet. Like there is 3 options, correct? Generate multimedia like an image or song, or just a text, or do nothing. I haven't seen her send an image or song through telegram yet. I'm not even sure it works. It would require starting the comfyui pipeline and generating it, appending it to the message, and then shutting down the pipeline. (DONE — root cause: generate_image() and compose_and_play() didn't call _ensure_server_running() so ComfyUI was never started during autonomous wakes. Both functions now auto-start ComfyUI before generating. Phase 2 polling will catch the new files and send them via Telegram.)