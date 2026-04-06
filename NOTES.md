# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.

I had a bit of an issue with the chat: (DONE — greeting system instruction was stored as user text in memory, causing LLM to see "System: The user Ian has just logged in..." in the User role. Fixed: greeting turns now store "[greeting]" marker instead, context builder shows only Amina's reply without the fake user line)

Amina: Good morning, Ian. You're up awfully late tonight—everything alright?
Ian: Everything is okay amina, I am a bit of a night owl
Amina: Good morning, Ian. You're up awfully late tonight—everything alright?Everything is okay amina, I am a bit of a night owl
Ian: Everything is okay amina, I am a bit of a night owl
Amina: Good morning, Ian. You're up awfully late tonight—everything alright?

She got stuck in a loop and didn't seem to recognize whose messages were whose. I think it's because of confusion with the greeting message. I tried to respond to the greeting message and she seemed to get stuck in a loop because of it? 

Another issue is that I don't think transitioning to background because of timing out triggers our encryption:

INFO:Amina.Server:Logout triggered: Executing background transition...
INFO:Amina.Main:Transitioning to BACKGROUND state...
WARNING:Amina.Memory:Archive skipped: Expecting value: line 1 column 1 (char 0)
INFO:Amina.Memory:Session consolidated: 7 turns archived to journal
INFO:Amina.Encryption:Encrypting 88 files (405.0 MB) for Ian...
INFO:Amina.Server:Logout triggered: Executing background transition...
INFO:     127.0.0.1:53640 - "POST /api/auth/logout HTTP/1.1" 200 OK
INFO:Amina.Encryption:User data encrypted: Ian (274706688 bytes)
INFO:Amina.Main:Encrypted data for user: Ian
INFO:Amina.Main:Llama model.close() called — CUDA memory released.
INFO:Amina.Main:Old brain unloaded, VRAM freed.
INFO:Amina.Main:STT disabled — mic not recreated. Login via web UI only.
INFO:Amina.Main:🌙 BACKGROUND state active. Server and web UI remain accessible.
INFO:     127.0.0.1:63314 - "POST /api/auth/logout HTTP/1.1" 200 OK
INFO:     127.0.0.1:50733 - "POST /api/auth/login HTTP/1.1" 200 OK
WARNING:Amina.Main:State changed to background while waiting on queue, dropping input
INFO:     127.0.0.1:61932 - "WebSocket /ws?session_token=5f74eb5d20fe45968b994c12df3a3426" [accepted]
INFO:     connection open
INFO:     127.0.0.1:59980 - "GET /api/settings/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:59980 - "GET /api/brain/models HTTP/1.1" 200 OK
INFO:Amina.CosyVoice:[CosyVoice stdout] INFO:     ::1:63573 - "GET /tts/voices HTTP/1.1" 200 OK
INFO:     127.0.0.1:63569 - "GET /api/voices HTTP/1.1" 200 OK
INFO:     127.0.0.1:63569 - "GET /tickets HTTP/1.1" 200 OK
INFO:     127.0.0.1:63569 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:62841 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:62841 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:62841 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:Amina.Server:Logout triggered: Executing background transition...

I was able to get the data to encrypt later by logging out, but I have to press logout twice to get it to trigger:

INFO:     127.0.0.1:64499 - "POST /api/auth/logout HTTP/1.1" 200 OK
INFO:Amina.Server:Logout triggered: Executing background transition...
INFO:Amina.Main:Transitioning to BACKGROUND state...
WARNING:Amina.Memory:Archive skipped: Expecting value: line 1 column 1 (char 0)
INFO:Amina.Memory:Session consolidated: 10 turns archived to journal
INFO:Amina.Encryption:Encrypting 88 files (405.0 MB) for Ian...
INFO:Amina.Server:Logout triggered: Executing background transition...
INFO:     127.0.0.1:64499 - "POST /api/auth/logout HTTP/1.1" 200 OK
INFO:Amina.Encryption:User data encrypted: Ian (274720009 bytes)
INFO:Amina.Main:Encrypted data for user: Ian
INFO:Amina.Main:Llama model.close() called — CUDA memory released.
INFO:Amina.Main:Old brain unloaded, VRAM freed.
INFO:Amina.Main:STT disabled — mic not recreated. Login via web UI only.
INFO:Amina.Main:🌙 BACKGROUND state active. Server and web UI remain accessible.
INFO:     127.0.0.1:53225 - "POST /api/auth/logout HTTP/1.1" 200 OK

Is it possible to speed up the encryption + decryption too. Like batch it somehow. But I think it's mainly slow because it doesn't finish encrypting until you press log-out twice. And background encryption doesn't work at all. (DONE — double-logout fixed: added _transition_lock to prevent concurrent transition_to_background() calls. UI double-click guard added too. Background encryption was actually working per logs — the confusion was encryption taking time + second click hitting the state guard. JSONL parser also fixed to skip empty lines. RE: speed — py7zr is pure Python, which is slow for 400MB. Fastest option would be using 7z.exe binary via subprocess instead of py7zr. Another option: compress per-file in parallel threads. Can create a ticket if Ian wants this.)