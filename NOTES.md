# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Vision personality stuck** (Ian issue #1): When personality is updated in settings, the brain cycle reloads `_load_personality(user)` fresh each turn — so it should pick up changes. Most likely cause: heavy recent context history from prior turns overwhelms the new system prompt. Fix would be clearing short-term memory on personality change. Needs live testing to confirm root cause.

Yeah, that is probably it, make sure that there is no personality be added anywhere else though then from our personality.txt. We should just allow for multiple personalities or "characters". So when you make a new personality, you can choose to overwrite the old one, which one delete the recent_history. Or you can create a new "character" which would seperate memory systems for each character. That personality would have a brand new journal and recent history. Profile memory can stay consistent for all of them. The personalities + memories should be able to be public or private per user (default user doesn't have this functionality). Then as a V2 you can use those memory systems in the story mode as well to have multiple personalities.

- **Gemma Korean output + repetition loop** (Ian issue #2): Model was in a repetition spiral writing Korean. The `<end_of_turn>` EOS abort and existing channel stripping handle this, but heavy Gemma models still go off-rails sometimes. Not a code bug — this is a model quality/temperature tuning issue. Existing safeguards help. (DONE)

Okay, we can call this done for now then. I just shouldn't use thinking models for vision too, it takes too long. 

- **TTS+STT only mode in vision** (Ian issue #3): Ian wants an option to use voice without screenshots. Deferred — requires UI work (new toggle in vision.html or chat.html).

Yeah, in vision it'd be the same method except no vision model. 

In chat I want the option to toggle STT or TTS if you have STT or TTS enabled. The chat would still continue as normal, but you'd instead be talking. You can use the methods from vision if that's easier? I don't want to add a ton of code for this, the most important thing is just to get vision to work. 

- **Opus packet error** (Ian issue #4): `Error parsing Opus packet header` on first voice input. Appears harmless (no functional impact). Likely a browser codec negotiation blip on first WebRTC connection. Watch item. (DONE)

We can ignore this. 

- **TitaNet/lhotse** (Ian issue #5): `No module named 'lhotse'` — TitaNet speaker ID fails at load. This is a missing optional dependency. The ticket `1908e6ee` is marked done but the feature doesn't work. Would require `pip install lhotse` in venv to fix.

I installed that library, so we should be good. 
(CHECKED: lhotse 1.33.0 is now installed ✓, but TitaNet still fails with `No module named 'kaldialign'`. Need one more install: `pip install kaldialign` in the venv to complete the fix.)

We had an attention collapse with Magidonia again. This never used to happen. I'm using the exact same model. Something about how we are feeding context to that model is probably causing this issue, but I can't determine what because I can't see the context. But after 10 or so messages on either chat or telegram it starts repeating messages. This last time on telegram it decided to just randomly repeat a message it sent way earlier in the conversation.
(DONE — added per-model journal_max=6 override for Magidonia. The existing max_recent_turns=3 limited recent history but journal_max=20 still allowed up to 20 episodic entries, ballooning total context. Now Magidonia gets max 3 recent turns + 6 journal entries. Same override mechanism can be applied to other models via _MODEL_PARAMS.)


These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)