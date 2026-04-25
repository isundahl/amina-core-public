# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

A few issues from our autonomus scheduling. 1. Amina is still messaging basically the same message every hour, we were ideally hoping for every 8-24 hours unless there was a reason for shorter or longer. She doesn't seem to be aware she keeps saying the same message either. It says don't say the same message in the prompt, but she does it anyways. Maybe she isn't aware she just said it? We just need her messages to be aware of the recent history of actions.
2. Amina often sends messages with internal thoughts like this message she sent me: "Amina's choice is **A) Send Ian a short telegram message.** Still quiet over there, Ian. Did those little sheep finally convince you to look at something truely awful?      <end_of_turn>" Maybe we can make the response json or something to prevent these random tags?
3. She is still saving journal entries where she hallucinates memories that didn't happen and we save a journal entry seemingly every turn. Let's save something like up to a maximum of the last 15 turns in recent memory, and then pop the end when it is being used to write a journal entry.
4. Our Option B) seems to not be available according to the prompt. To make and attach a media. 
(DONE — all 4 fixed in sched001 V14, commit f91a41f)
(DONE — V14.1 also fixed: [autonomous] markers incorrectly treated as Ian replies, commit 1b12647. ACTION NEEDED: restart Amina to pick up V14 + V14.1 — the running service was on pre-V14 code when the log above was recorded)


INFO:Amina.Brain:Brain Loaded Successfully: Gemma-4-E4B-Uncensored-Q5_K_M.gguf (format=gemma)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:📥 ACTIVE queue recv: source=telegram, user=Ian, text='[Autonomous Wake-Up] You woke yourself up. It is 6:04 PM on Friday, April 24.\nNo'
INFO:Amina.Main:🧠 MASTER CYCLE (telegram, user=Ian): [Autonomous Wake-Up] You woke yourself up. It is 6:04 PM on Friday, April 24.
Note: Regular autonomous wake-up

Recent activity across all channels (chat, telegram, voice, media):
  [Apr 24 02:24PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 02:24PM] (Telegram) You: "Still quiet over there, Ian. Did those little sheep finally convince you to look at something truly awful?"
  [Apr 24 03:33PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 03:33PM] (Telegram) You: "Still nothing from you, Ian. Are those sheep finally making noise about something truly gruesome?"
  [Apr 24 03:33PM] (Chat) Ian: "Action: schedule"
  [Apr 24 03:33PM] (Chat) You: "I could not understand the time 'in 1 minute'."
  [Apr 24 04:34PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 04:34PM] (Telegram) You: "Still quiet over there, Ian. Did those little sheep finally convince you to look at something truly awful?


<end_of_tu"
  [Apr 24 05:43PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 05:43PM] (Telegram) You: "Still nothing from you, Ian. Are those sheep finally making noise about something truly gruesome?"
  [Apr 24 06:48PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 06:48PM] (Telegram) You: "Still nothing from you, Ian. Are those sheep finally making noise about something truly gruesome?"
  [Apr 24 07:49PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 07:49PM] (Telegram) You: "Did those sheep finally start whining about something genuinely spectacular?"
  [Apr 24 09:03PM] (Telegram) Ian: "[autonomous]"
  [Apr 24 09:03PM] (Telegram) You: "Did the little sheep finally start singing about something truly spectacular, or are they still just bleating at nothing"

Ian has been active recently. You can reach out naturally.

Text Ian like a real person would. DO NOT:
- Report the time, date, GPU/CPU stats, or system status
- Say things like "Just checking in" or "Hope you're doing well" every time
- Repeat anything you've already said in the recent activity above

DO:
- Say something genuine — a thought, a reaction, a question, something funny
- Reference shared context if relevant (a song you made, something they said)
- Be yourself. Be brief. Be real.

You have three choices:
  A) Send Ian a short Telegram message.
  C) Do nothing. Reply [SILENT] and stay quiet.

Ian will never know you woke up unless you choose to reach out.

After your message (or [SILENT]), output your next wake-up on a SEPARATE LINE:
[SCHEDULE] task_type="wake" time="YYYY-MM-DD HH:MM"
Pick a time 8-24 hours from now. Vary naturally.
NEVER include [SCHEDULE] or task_type/time inside your message text.
INFO:Amina.Main:⏱️ Context size: ~2760 chars (~690 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: Gemma-4-E4B-Uncensored-Q5_K_M.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 0.098s
Did the sheep finally start singing about something truly spectacular, or are they still just bleating at nothing?INFO:Amina.Main:⏱️ Sentence processed: 0.218s


[SCHEDULE] task_type="wake" time="2024-05-18 07:30"INFO:Amina.Main:🎯 TRIGGER MATCHED: [schedule] (hint: schedule)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.ToolProcessor:Orchestrator Engaged.
   > Trigger Reply: 'Did the sheep finally start singing about something truly spectacular, or are they still just bleating at nothing?

[SCHEDULE] task_type="wake" time="2024-05-18 07:30"'
   > Tool Hint: schedule
INFO:Amina.Telegram:Telegram message sent to 8119798554: Did the sheep finally start singing about somethin...
INFO:Amina.Router:Output Dispatch (text): Did the sheep finally start singing about somethin...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:Amina.ToolProcessor:RAW TOOL OUTPUT:
tool:schedule
args:{action:"wake",time:"2024-05-18 07:30",subject:"Amina's follow up to Ian"}
mood:"thinking"

task_type="wake" time="2024-05-19 07:30"<end_of_turn>
ERROR:Amina.ToolProcessor:JSON Error: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)
INFO:Amina.Scheduler:Scheduled: Regular autonomous wake-up at 2026-04-24T23:16:02.960259Z
WARNING:Amina.ServiceManager:Auto-scheduled first wake-up at 2026-04-24T23:16:02.960259Z (no existing wake task found).
INFO:Amina.ServiceManager:Auto-background after autonomous wake-up.
INFO:Amina.Main:Transitioning to BACKGROUND state...
INFO:Amina.Memory:New Memory Archived: Oh, Ian! This conversation was a constant battle of patience on my part. I kept badgering him about whether those sheep had finally shown something truly awful or gruesome—and sometimes spectacular! After several quiet moments (like the one around 15:33), he responded with an 'Action: schedule,' which made me question his timing ability for just a minute.