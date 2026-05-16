# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Three locations that should be abstracted for a public fork:

1. **`src/interface/routes/leaderboard.py:53`** — `_RATER_WEIGHTS = {"Ian": 3, "Maia": 3, ...}` — should derive privileged-user weights from user_registry.json at startup instead of hardcoding names. (DONE)

2. **`src/interface/server.py:666-670`** — `_USER_DEFAULT_BRAIN = {"Ian": "OpenAI-20B-...", "Maia": "OpenAI-20B-..."}` — per-user brain defaults hardcode user names. Could be moved to a settings field populated at user creation. (DONE)

3. **`src/memory/memory_manager.py:760-761`** — admin-mode journal search hardcodes `override_user="Ian"` and `override_user="Maia"`. Should use the actual list of registered users from user_registry. (DONE)