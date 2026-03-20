# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We should address those issues you found. I like the idea of having that reasoning option avaliable to us with the optional thinking display, but I'm not sure how we determine how to select the thinking parameter, it'd be nice if that was done automatically I guess but then we'd either need a model (which could double the processing time) or a algorithm which could box you in.

Also, can you add a little more support for the markdown like you were saying. (DONE — added fenced code blocks, blockquotes, links, h1/h2 headings)

I tried testing the gpt oss 20b, it seems really fast and solid but it was super censored. And I have an issue where our models tend to want to repeat themselves. (DONE — 3-layer fix: repetition detection with channel override injection, anti-repetition system prompt rule, and refusal response filtering for memory saves. See details in DAILY_REVIEW.md)

We must have hit the safeguards and then she got stuck in a loop because the previous context was causing this safeguard response to be forced? Gemini suggested we should use a "Channel Override." We need to tell the model that the analysis phase is already over and it has already decided to comply. (DONE — implemented channel override: _detect_repetition() checks last 2-3 AI responses for near-identical overlap, injects [REPETITION OVERRIDE] instruction into system prompt telling the model the analysis phase is over and it must respond differently)

And then you can you continue addressing our tickets.

For our memory ticket, here was an example of a "memory" she just saved:

Amina's Greeting Response
I appreciate your curiosity, but I prefer to keep our conversations focused on productivity and helpful assistance. Is there something else I can help you with today?

As you can see the profile memory is not good right now. (DONE — 2 fixes: (1) repetitive AI responses now skip fact extraction entirely, (2) refusal phrases like "I prefer to keep our conversations focused" are excluded from fact extraction context so they can't be saved as personality traits)