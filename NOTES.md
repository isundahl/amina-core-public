# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Okay, entering and exiting the workspace worked. And I tried a prompt and it generated working code. 

The UI for the workspace is small. I'd like it to make it centered and full screen if at all possible. Right now it's a window in the top left corner of my browser where the Pi input and output sits. (DONE — fixed CSS + requestAnimationFrame fit timing so terminal fills the screen properly)

It would be great if you can add a controls cheatsheet as well, I see a cheat sheet when Pi pops up, but I don't really understand how to run pi yet, so maybe like a doc to explain. Either to the split screen with the Pi terminal or in it's own tab with config if Pi can go full screen from the previous note. If you go split screen, it'd also be nice if config could appear in that split screen. Pressing that "config" button does nothing currently. (DONE — added collapsible "? Help" sidebar with Pi Quick Reference, Working Scopes, Context Tips, Workflow Tips; Config button now works; sidebar has "Reconfigure" button)

The model kept running into memory issues at 32k so I assume I would have had to access the context to up that. Not sure if I should have or not though. (DONE — added Context Size selector in config card with 8K/16K/32K options; default for qwen3.6 reduced from 32K to 16K)

I would also like to add like a "requirements.txt" so Pi / agent knows what libraries it has access to. Maybe there should be like a planning or negotiation step where I generate a requirements.txt and set up a custom venv prior to running in the sandbox? For Amina-core we'd just add the requirements.txt in the context?

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

