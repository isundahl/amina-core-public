# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still want the custom venv for the sandbox to download requirements as part of the start-up. And the changes to make the PI window bigger on desktop didn't work. It's still a tiny window in the top left corner of the screen. Pressing "config" just brings you back to the splash screen, but you lose your place with the Pi agent. I'm not sure if it pauses? But I'd prefer the split screen for the those extra windows. With the pi agent always taking up at least half the screen.

And there is an issue where even if we change the context, and the output tokens, Pi still thinks it is the same because the config at C:\Users\Ian\.pi\agent\models.json and currently has:

{
  "providers": {
    "openai": {
      "baseUrl": "http://127.0.0.1:8080/v1",
      "apiKey": "none",
      "models": [
        {
          "id": "qwen-35b",
          "contextWindow": 32768,
          "maxTokens": 32768
        }
      ]
    }
  }
}

We either have to add in a bunch of options here to link to the different tags or we have to edit the file before launching.

(DONE 2026-04-28: sandbox venv now auto-created on first use; models.json rewritten before each launch with correct ctx; terminal sizing fixed with double rAF; "Resume Active Session" button added so config no longer kills the pi session)

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

