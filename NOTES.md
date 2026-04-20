# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Telegram bot is still very broken. Mostly the same problems. (DONE — V13 fixes below)

I tried responding to one of her scheduled messages and she just sent my message back to me as a response. I'm not sure how that happened. (DONE — echo bug fixed: wake prompt was stored as fake "User:" text in memory, confusing LLM. Now stored as "[autonomous]" marker.)

She doesn't text naturally at all. She writes this dramatic prose about being a machine in my 5090 and being fiercely loyal. Basically rewriting the system prompt. And sends that like 9 times a day. We need to make her more natural by simple prompting, not by overfitting negative prompts. Please don't add anymore negative prompts. (DONE — root cause: full personality "advanced android assistant" + tool tags were prepended to wake messages. Now uses slim system prompt: "You are Amina. You are texting {user} via Telegram. Write like a real person.")
