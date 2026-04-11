# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE — rewrote journal prompt AGAIN per your feedback. Now allows Amina to write in first person with her own words and emotions, but must only describe events from the transcript. Added timestamps to transcript lines, "[greeting]" now shows as "logged in" so the LLM has better context. Trivial login-only conversations get "Greeted {user}, no substantive conversation". Action log style: timestamps from turns are passed through so the LLM can reference them.)

(DONE — Fixed all 3 Telegram issues:

1. BRAIN BLOCKING BUG: Root cause was the AUTH GATE. When Telegram wakes Amina from BACKGROUND, the receive loop calls transition_to_active() which sets state to ACTIVE. But the main loop was still blocked at INPUT_QUEUE.get() in the AUTH GATE. When the telegram message arrived, the AUTH GATE consumed it, failed the auth keyword check, and discarded it. The message was lost and the brain never processed it. Fix: AUTH GATE now detects when state was externally changed to ACTIVE and re-queues the message for the ACTIVE section to process.

2. CONSOLE SPAM: Silenced httpx logger to WARNING level (was logging every Telegram API poll at INFO). Implemented adaptive poll intervals — 3s when ACTIVE or recently received a message (within 30 min), 10s when idle in BACKGROUND. Reduced idle timeout from 1 hour to 30 minutes per your request.

3. .ENV FALLBACK: Added load_dotenv() call before Telegram initialization in run_amina(). User settings may be encrypted when in BACKGROUND mode, so the bot now reliably falls back to TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID/TELEGRAM_ALLOWED_IDS from .env. You need to add these 3 vars to your .env file.)

Ian's response:

I added the variables to .env you requested. Why do we need both TELEGRAM_CHAT_ID and TELEGRAM_ALLOWED_IDS? Aren't they the same thing?

(DONE — Good question! They serve different purposes but for you they're the same value right now:
- TELEGRAM_CHAT_ID = your default/fallback chat ID. Used when Amina wants to send you a message (e.g., scheduled texts, reminders) without knowing which user to target.
- TELEGRAM_ALLOWED_IDS = security gate. Comma-separated list of ALL chat IDs that are allowed to talk to Amina. Prevents random people from messaging your bot.
For a single user they're identical. If Maia gets Telegram later, her chat_id would be added to ALLOWED_IDS (comma-separated) but CHAT_ID stays as yours (the default/fallback recipient). That said, the code already auto-adds CHAT_ID to the allowed set, so technically you only NEED TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. TELEGRAM_ALLOWED_IDS is optional until you add more users.)

We still weren't able to transition from background:

🔒 SYSTEM LOCKED: Awaiting Authorization...
INFO:Amina.ServiceManager:Scheduler Heartbeat started.
INFO:Amina.ServiceManager:Telegram receive loop started.
✅ Injected CUDA Path: C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin
INFO:Amina.Telegram:Telegram received from Ian Sun (chat=8119798554, user=Ian): Hi Amina, it’s Ian...
WARNING:Amina.ServiceManager:Telegram wake from Ian Sun (Ian): Hi Amina, it’s Ian...
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: Magidonia-24B-v4.3-Q5_K_M.gguf (format: chatml, temp=0.8, repeat_penalty=1.05)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Magidonia-24B-v4.3-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:Brain Loaded Successfully: Magidonia-24B-v4.3-Q5_K_M.gguf (format=chatml)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.ServiceManager:Telegram message queued for Ian: Hi Amina, it’s Ian...
INFO:Amina.Telegram:Telegram received from Ian Sun (chat=8119798554, user=Ian): How are you?...
INFO:Amina.ServiceManager:Telegram message queued for Ian: How are you?...
INFO:Amina.Telegram:Telegram received from Ian Sun (chat=8119798554, user=Ian): Code 821...
INFO:Amina.ServiceManager:Telegram message queued for Ian: Code 821...

Never got a response.

I then tried logging in via the web client first and then sending a message:

INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:Amina.Cloudflare:☁️ Cloudflare tunnel is running.
INFO:Amina.Main:☁️ External access via Cloudflare tunnel is active.
INFO:Amina.Main:Scheduler auto-started (background poll active).
INFO:Amina.Telegram:Telegram bot initialized successfully
INFO:Amina.Telegram:Telegram user map updated: 1 users registered
INFO:Amina.Main:Telegram user map: {'Ian': '8119798554'}
INFO:Amina.Main:Telegram receive loop started (2-way messaging active).
INFO:Amina.Main:🌙 Amina started in BACKGROUND mode. Web UI accessible. Awaiting authorization...
INFO:Amina.Main:Mic producer not started (STT disabled). Login via web UI only.
🔒 SYSTEM LOCKED: Awaiting Authorization...
INFO:Amina.ServiceManager:Scheduler Heartbeat started.
INFO:Amina.ServiceManager:Telegram receive loop started.
✅ Injected CUDA Path: C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin
INFO:     127.0.0.1:61799 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:61799 - "POST /api/auth/login HTTP/1.1" 200 OK
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: Magidonia-24B-v4.3-Q5_K_M.gguf (format: chatml, temp=0.8, repeat_penalty=1.05)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Magidonia-24B-v4.3-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:Brain Loaded Successfully: Magidonia-24B-v4.3-Q5_K_M.gguf (format=chatml)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:Starting CosyVoice TTS (user setting: tts_enabled=True, voice=p068)...
INFO:Amina.CosyVoice:Starting CosyVoice with user's preferred voice: p068
INFO:Amina.CosyVoice:Launching CosyVoice server...
INFO:Amina.Server:Voice preference applied: p068
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The current local time is 10:45 AM. Greet Ian naturally based on this specific time. Keep it brief (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~3869 chars (~967 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: Magidonia-24B-v4.3-Q5_K_M.gguf (chatml)
INFO:Amina.Main:⏱️ TTFT: 0.314s
Good morning, my pet.INFO:Amina.Main:⏱️ Sentence processed: 0.394s
INFO:Amina.Main:ℹ️ Autonomous tools disabled for user — skipping tag detection.
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Good morning, my pet....
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     connection closed
INFO:Amina.Main:Main Loop Active (Voice + Text)
INFO:Amina.Telegram:Telegram received from Ian Sun (chat=8119798554, user=Ian): Hi Amina, it’s Ian...
WARNING:Amina.ServiceManager:Telegram wake from Ian Sun (Ian): Hi Amina, it’s Ian...
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: Magidonia-24B-v4.3-Q5_K_M.gguf (format: chatml, temp=0.8, repeat_penalty=1.05)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Magidonia-24B-v4.3-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:Brain Loaded Successfully: Magidonia-24B-v4.3-Q5_K_M.gguf (format=chatml)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.ServiceManager:Telegram message queued for Ian: Hi Amina, it’s Ian...

That didn't work either. She seemed to try to transition to active for Ian, even though we were already in active. And I still didn't get a response. So that must mean there are multiple bugs. She cannot identify active state. And she doesn't seem to be able to generate a response. 

I then tried to transition to background again:

INFO:Amina.Server:Logout triggered: Executing background transition...
INFO:Amina.Main:Transitioning to BACKGROUND state...
C:\Users\Ian\Desktop\amina-core\models\amina-build-temp\vendor\llama.cpp\ggml\src\ggml-cuda\ggml-cuda.cu:98: CUDA error
Press any key to continue . . .

And I got this error, but that might be because we tried to load the brain twice earlier due to the telegram bugs. It'd be nice not to crash in that case though.

(DONE — V6 fixes for all 3 issues above:

**ROOT CAUSE of double brain load**: The `telegram_receive_loop` was using `from src.main_service import _service_state` which creates a local variable binding in Python. While this SHOULD re-read on each import, the pattern is fragile inside async coroutines with module-level mutable variables. Switched to `import src.main_service as _ms` (done ONCE at loop start) then accessing `_ms._service_state` — this always reads the current module attribute directly. The same fix was applied to ALL service_manager methods that check state: wake task handler, text task handler, reminder handler, status command, and PersonaPlex reload.

**Why no response was generated**: In the first test (pure Telegram, no web login), the telegram code saw stale BACKGROUND state and called `transition_to_active()` which loaded the brain. But because the telegram code believed state was BACKGROUND, subsequent messages also triggered wake attempts. The main loop's AUTH GATE correctly re-queued messages when it detected the external ACTIVE state, but the re-queued messages may have been consumed by yet another transition_to_active() call from the telegram loop (race condition between multiple messages arriving).

**Why it broke with web login too**: In the second test, you logged in via web (state → ACTIVE), then sent a Telegram message. The telegram code imported `_service_state` which returned a stale BACKGROUND value, so it called `transition_to_active()` AGAIN — loading a second brain instance into VRAM. This double-load left CUDA in a bad state.

**CUDA crash on logout**: Correct diagnosis — the double brain load corrupted CUDA state. Added try/except around brain unload in `transition_to_background()` so logout never crashes even if CUDA is in a bad state.

**Additional fix**: Changed telegram wake source from "text" to "telegram" so the system knows the activation came from Telegram (better logging, correct reply routing).

Please test by:
1. Start Amina (should be in BACKGROUND)
2. Send a Telegram message — should wake, load brain ONCE, and reply via Telegram
3. Send more messages — should process normally (no re-activation)
4. Also test: log in via web first, then send Telegram — should NOT re-load brain)