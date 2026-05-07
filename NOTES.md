# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Vision personality stuck** (Ian issue #1): When personality is updated in settings, the brain cycle reloads `_load_personality(user)` fresh each turn — so it should pick up changes. Most likely cause: heavy recent context history from prior turns overwhelms the new system prompt. Fix would be clearing short-term memory on personality change. Needs live testing to confirm root cause.

Yeah, that is probably it, make sure that there is no personality be added anywhere else though then from our personality.txt. We should just allow for multiple personalities or "characters". So when you make a new personality, you can choose to overwrite the old one, which one delete the recent_history. Or you can create a new "character" which would seperate memory systems for each character. That personality would have a brand new journal and recent history. Profile memory can stay consistent for all of them. The personalities + memories should be able to be public or private per user (default user doesn't have this functionality). Then as a V2 you can use those memory systems in the story mode as well to have multiple personalities.

→ Tracked in ticket 1705ee92 (multiple character mode, low priority backlog per Ian).

- **TTS+STT only mode in vision** (Ian issue #3): Ian wants an option to use voice without screenshots. Deferred — requires UI work (new toggle in vision.html or chat.html).

Actually, the chat mode appears to already have this option. So we are good there. If you use push to talk, so that's perfect. We just need to add none as a camera option in vision mode and then the vision model isn't loaded.

→ (DONE) Added "None (Voice Only)" as second option in camera selector on vision.html. Selecting it stops screenshot mode and doesn't load vision model.

kaldialign is installed now. (DONE — noted in DAILY_REVIEW)

We are still having model break-down issues with Magidonia. It's frustrating because I was using this exact same model a few weeks ago and the breakdown never happened. And now it happens consistently after 8 or so chats. It'll just repeat a previous response indefinitely. Could the way we set up context be an issue? Maybe it's our configuration for the model. Maybe we have to adjust the arguments for that model or make sure the context + model config changes were actually being implemented. 

It is based on this model: 
mistralai/Magistral-Small-2509

Maybe we should just find the standard configurations for that model. Maybe we overcorrected unless our context fixes aren't actually working. 

→ (DONE) Root cause: repeat_penalty=1.2 was overcorrection for Mistral architecture. Official Magistral config uses no repeat_penalty. Reverted to 1.05 (original working value). Context limits (max_recent_turns=3, journal_max=6) ARE being applied correctly — MemoryManager is recreated fresh on each model load. Please live-test. If still repeating, next lever is top_p tuning.

These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)