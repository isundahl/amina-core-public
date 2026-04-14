# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


We need to do work on our v7 and our automation. We want Amina to be able to do tasks autonomously and make her own schedule. There should be one wake-up period per day where she audits the context of the day and decides if she should schedule anything additional for me, and then for Maia. Maybe just at like midday every day. And if she does decide to, she uses telegram and can potentially send an image or song if she wants to as well.

*Gemma vision `role='system'` warning** — llama-cpp-python logs `'role='system'' messages are not allowed on Google's Gemma models.` This could be suppressed by detecting gemma format and not sending a system role message. (DONE) — _fold_system_into_user() converts system messages to user-role prefixes when chat_format=="gemma". Applied at all 3 entry points (stream_chat, chat_text, _inject_system_prompt).

So what do you think is our best option for getting closer to real time speech? Are there any more speed-ups we can leverage? I suppose we can try switching to a new TTS like voxtral. Or we just go with vLLM Omni, but that would take a lot of work. Gemini is telling me that's the only way we can get near real time.