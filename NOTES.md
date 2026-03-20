# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The vision mode still doesn't seem to work great. Amina just keeps referencing that she can see me and doesn't really use the information naturally. Can we also use the mmproj files that come with the model for vision, maybe that will make it more natural? And also use less vram I think. (DONE — Vision Mode setting added: "Brain Vision" uses brain model's mmproj, "Caption Model" uses dedicated VL model. Dropdown on Settings page + Vision page nav bar. Vision prompt rewritten to treat visual data as "peripheral awareness" not constant narration. Fuzzy mmproj matching added for Magidonia naming pattern.)

I placed Magidonia-mmproj-BF16.gguf which should be the mmproj for our mistral fine tunes. And then the mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf should be the mmproj for the qwen 3.5 27B. We can save the caption model for a model that doesn't have a mmproj that links with it or to specifically use an exterior VL model. We can make a setting for that in our vision page to switch to that or to just use the vision that comes with our model. (DONE)