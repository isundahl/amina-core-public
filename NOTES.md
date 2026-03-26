# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can you work on implementing the new manga ticket now? The first thing I want you to do is give the image input option for the image studio. All three configurations meaning video, standard, and manga. So when you have an image in the canvas, there would be a checkbox available to use that image as reference. (DONE — V0.5: reference image upload + checkbox for all 3 modes, auto-uses canvas image when checked)

Then next after that can you work on implementing all the functionality from my comfy_manga.py example file into our manga mode / amina core. It supports text or text + image inputs.

How possible would it be to do the 7zip or other encryption method to leave the personal data and images encrypted so that other users couldn't have access to them? Do that if it's easy or save it for a future ticket?