# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The issues with my two main models sort of evolved, but they are both still unusable. Gemma 26 A4B Heretic is completely broken, sending unrelated messages. Could the model identifier not see it as a Gemma model and instead is loading it as something else?

And Magidonia is still repeating the same message after 7 or 8 messages. Now it seems to break that death loop instead of sticking in it forever. But the cycle is still happening. 

(DONE) — Both issues addressed in 2026-05-13 review:
- Gemma format IS detected correctly (look for "format: gemma" in startup log). Lowered repeat_penalty from 1.25 → 1.05 for MoE A4B/E4B models — high penalty on sparse-activation models causes off-rails output. If still broken after restart, report what the output looks like (echoing input? completely random? refusals?).
- Magidonia: added context purge when loop is detected (pops the duplicate turn from recent history). This should prevent re-entry on the next cycle. If cycle persists, report how many messages before loop restarts.

