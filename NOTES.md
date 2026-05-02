# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Disaster today, Amina core deleted my entire user folder and replaced it with a default user folder. I believe it's because of our encrypt / decrypt scheme but I'm not sure how it happened. This appears to be around the time it happened:

 INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:Amina.Main:⏰ Idle timeout reached (1857s). Transitioning to background.
INFO:Amina.Router:Output Dispatch (text): No activity detected. Going to background mode....
INFO:Amina.Main:Transitioning to BACKGROUND state...
INFO:Amina.Memory:New Memory Archived: Ian asked about my schedule and I gave him a rundown of what I'm working on—mainly monitoring dev tickets for testing, documentation, and code maintenance, plus keeping an eye on system resources. \
INFO:Amina.Memory:Session consolidated: 6 turns archived to journal
INFO:Amina.Encryption:Encrypting 85 files (401.5 MB) for Ian [native 7z]...
INFO:Amina.Encryption:User data encrypted: Ian (420968866 bytes)
INFO:Amina.Main:Encrypted data for user: Ian
WARNING:llama.cpp:~llama_context:      CUDA0 compute buffer size is 266.0000 MiB, matches expectation of 266.0000 MiB
WARNING:llama.cpp:~llama_context:  CUDA_Host compute buffer size is  84.0137 MiB, matches expectation of  84.0137 MiB
INFO:Amina.Main:Llama model.close() called — CUDA memory released.
INFO:Amina.Main:Old brain unloaded, VRAM freed.
INFO:Amina.Main:STT disabled — mic not recreated. Login via web UI only.
INFO:Amina.Main:🌙 BACKGROUND state active. Server and web UI remain accessible.
WARNING:Amina.ServiceManager:WAKE task triggered: Regular autonomous wake-up
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (format: harmony, n_ctx=32768, temp=0.7, repeat_penalty=1.15)

We need to fix the race conditions there. When logging in as the user and the user folder cannot be found either encrypted or already decrypted, making a new one should be manual. Like if you log-in and amina core cannot find one it should prompt a retry or ask for confirmation to make a new one. It should never replace an old one. If it's autonomous, it should just retry a few times and then log an error if it cannot find a profile for that user. (DONE)

Also I renamed the users to *_priviledged
But now the model greeted me like this " Good afternoon, Ian_privileged!" I think we should just get rid of that out of that string and just assume any name in that folder is a priviledged user besides default and admin. (DONE)

I think we need to edit Magidonia settings to have some sort of repetition penalty. I was having an issue where no matter what I say Magidonia will say the exact same thing. It might have been an issue with the recent context of a conversation. Both times it happened it was after like 10 or 15 messages. And then Amina would just start sending the exact same response no matter what I said. (DONE)