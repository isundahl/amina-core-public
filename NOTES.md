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