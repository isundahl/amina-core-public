# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

From your daily review:

1. **Test WebSocket fix** — Navigate between pages, check logs for absence of "Cannot call receive" errors (DONE)

I tested this, the error is gone.

2. **Answer Image Studio questions** — Provide Illustrious-XL.json workflow or confirm creating a new one

1. Yes, the Illusttrious-XL.json I made is located at C:\Users\Ian\Desktop\amina-core\src\tools\comfyui\Illusttrious-XL.json. That workflow provided decent manga images, but I wasn't able to get the IPAdapter node working correctly yet. Using the adapter right now with a character image causes the final image to be very distorted.

2. Yes, I'm open to using kohya_ss for training, I want the best possible implementation. Let's use that if you think it's best

4. Yes, the dual workflow makes sense for V1, but any hooks for that character consistency should be made if you are already there. For the manga page, we want to be able to create multiple manga panels that can be put together with dialogue and consitency. That's the ultimate goal. So the page isn't complete and won't be used until we can do that. So maybe it's more like version 0.1. For the dialogue bubbles, Gemini mentioned using python pillow to dynamically make the dialogue as a second step. I'm not sure if you think that's the best option? 