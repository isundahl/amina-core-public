# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- Renamed `_family` -> `_privileged` in default registry and all source references; `family_users` -> `privileged_users` on AsyncMemoryManager. **(DONE)**

1. **Ian action needed**: Add `"_privileged": ["Ian", "Maia"]` to `user_registry.json` to restore admin omniscience and per-user privacy. (Key was `_family` -- now renamed to `_privileged`.)

2. **Admin UI for profiles**: A settings sub-page where Admin can add/remove users and change PINs.
3. **pub00001 -- per-service requirements**: Created `requirements/` directory with 14 per-service files (all.txt installs everything). **(DONE)**
