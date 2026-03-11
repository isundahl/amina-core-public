# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Bug upon log-in: (DONE) — Fixed: login greeting now skips memory context retrieval (System: messages). Prevents brain from echoing raw context blocks.

INFO:Amina.Brain:✅ Brain Loaded Successfully.
INFO:Amina.Memory:🧠 Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The time is evening. Greet Ian warmly but briefly (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~4090 chars (~1022 tokens est.)

[GLM] INFO:     127.0.0.1:64871 - "WebSocket /ws?session_token=8ec1371dcdb04cff91fa07eb6f362f51" [accepted]
INFO:     connection open
INFO:Amina.Main:⏱️ TTFT: 0.354s
[CURRENT SESSION]
[12:06] User: System: The user Ian has just logged in.INFO:Amina.Main:⏱️ Sentence processed: 0.674s
 The time is evening.INFO:Amina.Main:⏱️ Sentence processed: 0.064s
 Greet Ian warmly but briefly (max 1 sentence).INFO:Amina.Main:⏱️ Sentence processed: 0.172s
 INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): [CURRENT SESSION]
[12:06] User: System: The user I...
INFO:     connection closed

Amina responded with our default greeting chat.

I tried to change the 4B brain to complete our test, but it said I needed to log out. I logged out and back in, but that didn't seem to alter the brain.

INFO:     127.0.0.1:60812 - "GET /memory HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/memory/users HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/memory/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/personality/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/settings/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:60812 - "GET /api/brain/models HTTP/1.1" 200 OK
INFO:     127.0.0.1:51763 - "PUT /api/settings/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:51763 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:51763 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:51763 - "POST /api/auth/logout HTTP/1.1" 200 OK
INFO:     127.0.0.1:51763 - "POST /api/auth/login HTTP/1.1" 200 OK
INFO:     127.0.0.1:64658 - "WebSocket /ws?session_token=44dba76afd624fd48ee4f7c4bb371bfc" [accepted]
INFO:     connection open
INFO:     127.0.0.1:56823 - "GET /chat HTTP/1.1" 200 OK
INFO:     connection closed
INFO:     127.0.0.1:56823 - "GET /api/images/Ian/amina_image_1773099809.png HTTP/1.1" 200 OK
INFO:     127.0.0.1:54255 - "WebSocket /ws?session_token=44dba76afd624fd48ee4f7c4bb371bfc" [accepted]
INFO:     connection open
INFO:     127.0.0.1:56823 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Hello, Amina?
INFO:Amina.Main:⏱️ Context size: ~4274 chars (~1068 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.274s
Hey Ian. [MUSIC]INFO:Amina.Main:🎯 TRIGGER MATCHED: [music] (hint: music)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:Output Dispatch (text): Hey Ian....
INFO:Amina.ToolProcessor:Orchestrator Engaged.
   > Trigger Reply: 'Hey Ian. [MUSIC]'
   > Tool Hint: music
INFO:Amina.ToolProcessor:RAW TOOL OUTPUT:
What's up? { "mood": "happy" }
INFO:Amina.ToolProcessor:Rejection Path taken.

We want to be able to brain swap live. (DONE) — Added POST /api/brain/swap endpoint + "Swap" button on /memory settings page. Unloads old brain, frees VRAM, loads new model without logout. Also as you can see here, Amina attempted to use "music" here despite the music player not being on, her not starting it, and all I said was "Hello, Amina?". (DONE) — Strengthened prompt rules: explicit "Hello, Amina?" no-tag example, stronger language forbidding tags on greetings/hellos.

When I restarted the entire process, qwen 4B did load, but she attempted to use an emoji in the greeting which could not be processed by our title string. I'd like it if emojis were supported though. (DONE) — Made stdout UTF-8 safe (same as stderr logger). Emoji in LLM output no longer crashes the console.

I'm going to rename our original model as amina default as well so it's not confusing. (DONE) — get_brain_model_path now has 3-level fallback: user setting -> default setting -> first available GGUF. Safe if default model is renamed.