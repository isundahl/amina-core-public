# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I want to switch to omnivoice. I feel like that might solve our TTS TTFT issues. I pip installed omnivoice and soundfile inside our venv. I tried a test in a new venv, but I need to install torch to run on the gpu. So I decided to try it in our venv. I'm trying to navigate the dependencies now in our venv to set it up, but I think this might be superior to our cosy voice implementation? I'm working on it now.

**Repeated-token spam detection**: Ian asked if we can stop on repeated spamming text (e.g. the same token looping 100 times). The EOS literal detection handles the `<end_of_turn>` case, but general "same token N times" spam would need a counter tracking consecutive identical tokens in the streaming loop. Skipped for now — harder to do without false-positives on legitimate repeated words.

That's okay, we can skip this for now. I've noticed this issue way more on gemma and open ai models. Our methods seem less robust with those models. But maybe it's improved now.

- **Search lead-in phrase for voice**: If a model still generates text before `[SEARCH]` despite rule 9 (e.g., "One moment. [SEARCH]"), the sentence would already be TTS-queued before we detect `[SEARCH]`. We suppress all further TTS, but can't retroactively un-speak the pre-tag sentence. Rule 9 should prevent this for compliant models.

That's fine, you can leave in the handler for text if the model really wants to say something, but the main goal should be getting the search and the making the real response after the search. (DONE)

- **Search suppression in voice mode**: Monitor whether models emit `[SEARCH]` as the first token (desired) vs. generating a sentence then `[SEARCH]` (which would still be spoken). Most models follow the system prompt rule after a restart.

That's true, maybe we should just let it output the text declaring the search actually and get rid of that previous change. I don't want to complicate the format. (DONE)

These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)
