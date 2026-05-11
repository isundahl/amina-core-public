# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **i2v_audio workflow**: To expose it, need audio file upload widget in the video tab + backend route change. Medium effort, low urgency.
- **Manga compose-prompt**: The Compose Prompt button only optimizes the single prompt textarea, not per-panel prompts in storyboard mode. Would need a "Compose All Panels" pass that calls the endpoint once per panel card. (DONE — 2026-05-11: compose-all-panels implemented in image_studio.html)

I deleted the Cosy Voice module. I'm ready for the public fork. But I want the public fork to be able to pull down just parts of our repo. Like the barebones chat and settings is the standard. Then you can add each microservice. (DONE — 2026-05-11: .env.example updated with ENABLE_* flags + OmniVoice vars; SETUP.md updated with core vs optional microservice sections)