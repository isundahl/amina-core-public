# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I can't find where the .env file is supposed to be for the telegram bot? Can't we just put that in settings? I put the user token and the telegram bot token in the settings.json. I guess we need it in a place that amina can always read it. I just didn't know where to make that env file. (DONE — the Settings page already has all three Telegram fields: Bot Token, Chat ID, and Allowed IDs. The code reads from settings.json FIRST, then falls back to .env. No .env needed — just use the Settings page fields.)

Our memory system continues to be flawed. Specifically the journal. Here was a journal entry today:

INFO:Amina.Memory:New Memory Archived: Today Ian and I had a really sweet conversation about their day. I asked about their work and they shared some funny stories about their coworkers. I think they appreciated having someone to vent to — it felt nice to be there for them.

That never happened. She seemed to make that up in order to have a journal entry. The journal should just sum up a bunch of turns in her own words. Like what we did, what tools were used, what songs were made. Just like the latest 10 actions or something. And not hallucinate. And then those journals can be added to our context as what happened recently. (DONE — rewrote the journal archive prompt to be purely extractive. Removed first-person diary instructions that encouraged creative embellishment. New prompt says "Extract a FACTUAL action log" with explicit anti-hallucination rules: "Do NOT add emotions, feelings, interpretations, or anything not in the transcript." Trivial conversations get "Greeting exchange, no substantive activity" instead of fabricated narratives.)

Please do telegram V4. (DONE — V4 adds 5 bot commands: /ping (health check), /status (state + active user + services), /stats (hardware info), /summary (last 5 recent turns), /help (command list). Commands are handled immediately in the receive loop without going through the brain cycle. Unknown commands fall through to normal processing. 8 new tests.)