# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Ian's user_registry.json**: Still has `_family` key (if populated). Ian needs to rename it to `_privileged` to restore admin omniscience for his installation.

I renamed it. Should be good now. (DONE)

- **Admin UI for profiles**: Still pending — settings sub-page to add/remove users and change PINs.

We also want the "priviledged user" to be able to modify their own PINs from this ui. It doesn't have to be a subpage, it can just be in the settings page. 

(DONE) — Added "Users" tab in Settings (visible to privileged users only). Features: list users with privileged badges, add user (name + passphrase keywords), delete user, change any user's PIN (privileged) or own PIN (any user), grant/revoke privileged status. PIN changes invalidate all sessions so user must re-login.

- **Default personality (pub00001)**: Ian wants a generic public default personality distinct from the personal Amina personality. Non-trivial content task — left for a future session.

We can let this go. I can change it myself. Just make sure we change that personality text before we commit the first public branch.

I want to audit the search tool soon. I was talking to Amina about stocks and she referenced a stock that no longer exists, she did not use search. We need her to be more liberal with search (especially in asynchronous actions like the telegram bot) and to improve the search functionality. 

(DONE) — Search improvements made: (1) Orchestrator prompt now says "use liberally whenever current/live data matters" with explicit examples of stocks, prices, market data; (2) System prompt adds rule #8 making [SEARCH] an exception to the explicit-request requirement — Amina should search proactively for time-sensitive queries; (3) INTENT_FORCE_MAP expanded with stock/market/news keywords; (4) web_search.py max_results increased 3→5 and URLs now included in results. Note: autonomous Telegram messages still use a slim prompt without tools — proactive search is only active in regular chat/voice/telegram-user-initiated modes.


