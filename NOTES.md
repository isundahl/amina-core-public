# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


- **python-telegram-bot not installed** — Ian needs to `pip install python-telegram-bot` and set up BotFather (@AminaBot) with token in .env. Telegram messaging will gracefully degrade until configured.

I installed python-telegram-bot and I set up the BotFather: (DONE — V3 implemented with Telegram receive + per-user chat IDs)

Done! Congratulations on your new bot. You will find it at t.me/Amina_core_bot. You can now add a description, about section and profile picture for your bot, see /help for a list of commands. By the way, when you've finished creating your cool bot, ping our Bot Support if you want a better username for it. Just make sure the bot is fully operational before you do this.

Use this token to access the HTTP API:
8764211607:AAFPfAiNspUyy2ULsvTDOTgODLuCPnCho8Y
Keep your token secure and store it safely, it can be used by anyone to control your bot.

For a description of the Bot API, see this page: https://core.telegram.org/bots/api

And then I got my user id:

Id: 8119798554
First: Ian
Last: Sun
Lang: en
Registered: Check Date

And then Gemini recommmended I register some command words (just in case we want to use them? We don't have to):

status - Check if amina-core and your PC are online
ping - Quick latency check
stats - Check RTX 5090 and CPU usage/temp
reboot - Restart the local amina-core service
help - Show all available functions
summary - Get a TL;DR of what happened while you were away

Please address V3 as soon as possible as well: (DONE)

Status: in-progress (V3 TODO: Telegram receive, camera check, per-user chat IDs).

Receive seems very important so she can communicate. Make sure we use common memory and personality across all our functionality so she remembers everything. Per user chat IDs are also very important, make sure she has that so she doesn't respond to random people. I included mine, just make a section in that env file for it so Maia can make one too and Amina only responds to us.

The camera check is not as important. I'd like if the telegram was basically a mirror of the chat. That way she can access tools if she has to after being scheduled something too. Like it'd be nice if she scheduled telegram check-ins and they could include images she made or found, videos, songs, etc. So she could check in like look at this song I made for you.



- **Scheduler double-start guard** — Added checks so `manage_service("scheduler", "enable")` doesn't create a second heartbeat task (scheduler already auto-started). (DONE — no action needed from Ian, guard was already implemented in 3 locations: manage_service, handle_activation_request, and run_amina)

Did you need my help with this one? Can you address this too?
