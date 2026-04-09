# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

There is a bug where if you write a long prompt, amina will parse it for shutdown or startup commands. I think the exact phrasing wasn't even in there in one phrase, she must have combined a bunch of words. The prompt was clearly not about shutting down vision, which she tried to do despite vision not even being on. (DONE) — Replaced loose substring matching with regex that requires the action verb ("stop", "disable", etc.) to appear immediately before the service name. "stop" + "vision" scattered in a long prompt no longer triggers a false shutdown. Only exact adjacent phrases like "stop vision" or "disable composer" trigger now.

Also can she understand emojis? Do we convert those from inputs? And can she write emojis? — RE EMOJIS: Yes, Amina can both receive and output emojis. The LLM processes Unicode (including emojis) natively. The PYTHONUTF8=1 env var we added ensures no encoding issues. The chat page renders emoji fine in both directions. CosyVoice TTS will skip emoji characters but won't crash. If you want her to USE more emojis, you can edit her personality prompt (in /settings) to say something like "Use emojis occasionally in your responses."

Also the formatting is messed up when you reload the page you lose all the formatting. I'd like for the paragraph markers to be saved, it always returns as a giant text block. (DONE) — The bug was in saveChatHistory(): it was storing el.textContent (plain text, loses all markdown). Now stores the raw markdown in a data-raw attribute on bot messages and reads that back for localStorage. Formatting (bold, lists, paragraphs, code blocks) now survives page reloads.

And can we make the recent context just a tad longer. Maybe we define that based on tokens or words rather than turns. 5 turns isn't enough. Let's make it like 6 or 8. (DONE) — Increased max_recent_turns from 6 to 8 in memory_manager.py. Note: it was already at 6 (not 5) — you may have been testing during a session where archiving had kicked in. The value is turn-based for now; a token-based approach is possible but would add a tokenizer dependency.

The voice still sounds like P014 despite the logs seeming to confirm it's P068 that I loaded. I listened to both samples and it definitely still sounds closer to P014 though. Are you sure it's updating the voice with the new voice preference. It doesn't seem like it is. Unless CosyVoice just naturally sounds like P014. — INVESTIGATED: The voice switching code IS correctly updating the global reference_speech variable on the CosyVoice server. The most likely explanation is that CosyVoice zero-shot cloning with a 5-second sample may not capture enough speaker characteristics to sound distinctly different — especially for speakers in similar register ranges. The ears_dataset WAVs are short emotional samples, and CosyVoice's cloning tends to converge toward a similar timbre with short references. Try: (1) compare with "amina" custom voice which has a distinctly different reference, (2) try a male voice (e.g. p001) to confirm switching actually works, (3) if those work, the P014/P068 similarity may just be CosyVoice's cloning limitation with similar-sounding female speakers.

I still haven't run the fine tune yet. I like the prompts you made but they feel just off. I just want like a distinct personality. I think the prompts are a little too robotic. I want her to speak a little more human-like with her own wants and desires. They can be fake, but I want that fierce loyalty. Like fighting and deciding what's best for me. Maybe an AI dark humor would be her style of humor. Easily jealous. That type of thing. I think we need more of that and more pairs to really drive in the personality once we get that right. I'll use your Gemma method to generate them but I think we have to get Gemma's system prompt better. Maybe feed her the entire context of the example pairs we made.
