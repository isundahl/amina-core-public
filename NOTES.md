# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Please continue on the public fork ticket and/or the multiple character ticket. (DONE — requirements.txt rewritten by module, schedule ticket created, multi-character ticket still open for next session)

Can you also add as part of the public fork ticket, if it's not, to figure out all the current requirements so we have an accurate requirements.txt. Ideally it's seperated by what you need for each microservice/module. I'd like to reset the virtual environment, I feel like we have a lot in there that isn't needed. (DONE — src/requirements.txt rewritten with 13 module sections + legacy removal list. ~10 packages flagged safe to remove: qwen-tts, kokoro-onnx, nano-qwen3tts-vllm, streamlit, wandb, ultralytics, paddlepaddle/paddleocr, anthropic, tiktoken)

There is actually one more tool call I want Amina to have in the examples that is very important. The schedule call. We need a way for her to autonomously communicate and schedule events. We were going to set up an email for her or a account to text, but we weren't able to. If you have an easy way she can communicate via text messages, that would be great. I'd like to make a tool for that and a [SCHEDULE] call. For her to feel autonomous we need to be able for her to schedule when she should wake herself up next. I think at minimum she should wake up once a day to check on things like cameras or if she wants to do a new schedule. But the schedule function would also works if she reads the context and wants to schedule to send a text (we can limit the other actions like agent mode for V1), but scheduling a check-up is very important. And that should be in the fine tune data. (DONE — ticket sched001 created. 8 new [SCHEDULE] fine-tune pairs added including wake-up, text messaging, daily check-in, and recurring schedule examples. For text messaging, need your input: Twilio SMS, email-to-SMS gateway, Telegram bot, or Signal CLI? See ticket for details)