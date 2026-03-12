# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) Login greeting truncated — "ing, Ian." instead of "Evening, Ian." — Root cause: first stream_token sent before WebSocket finishes handshake. Fixed by adding 0.5s delay before welcome brain cycle to let WS connect.

(DONE) Brain swap "Cannot swap while not in ACTIVE state" — Root cause: LAST_INTERACTION was reset to 0 after login, causing idle_timeout_watcher to immediately transition to BACKGROUND (time.time() - 0 >> 3600s). Fixed by setting LAST_INTERACTION to time.time() - 11 (outside conversation timeout but not idle timeout).

(DONE) Qwen 3.5 35B A3B as default brain for Default user — Added _USER_DEFAULT_BRAIN dict in server.py. Default user now gets Qwen3.5-35B-A3B-Q6_K.gguf as their default brain model.

(DONE) Workspace UI issues — (1) Command panel now expands to full width during planning phase, collapses back when execution starts. (2) Plan steps are now editable: each step has inline text editing, reorder arrows (up/down), remove button, and "Add Step" button. (3) Task input textarea enlarged. (4) Empty steps filtered out before approval.

(DONE) Workspace render_and_screenshot not awaited — Both render_and_screenshot() and run_python_script() were async methods called without await. Added await to both calls. Screenshots and Playwright rendering should now work.

(DONE) Workspace steps not cumulative — Agent now passes the most recent HTML file content to each step's prompt so the LLM builds on previous work instead of generating disconnected files.
