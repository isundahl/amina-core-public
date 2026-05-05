# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

1. **Search reliability**: Migrated from deprecated `duckduckgo-search` to `ddgs` 9.14.2 (the package was renamed; older version had Bing backend parsing failures causing empty results). Added empty-query guard in both `web_search.py` and `orchestrator.py` so a missing query string yields a clear error message instead of an exception.

Can you add an optional test that actually goes through some queries, like a few examples? Then analyze the results to make sure we are getting the search information and organizing it correctly. I want to see what DDGS provides to Amina in a few different search categories and if we are putting it into her context correctly. It should remain in there for a couple turns and then summarized with the rest of the recent_history after. (DONE — added tests/test_search_live.py with 7 live tests across stock/news/weather/format; run with AMINA_LIVE_TESTS=1 pytest tests/test_search_live.py -v -s)

There is also something still wrong with the Magidonia model. After a few turns or so it'll just keep repeating the same response over and over no matter what I say. This didn't happen before though. Something about how we are structuring the context for that model must be causing it. This never happened before. It must be some parameter or change to the context we are using that didn't exist like more than a month ago. (DONE — root cause: journal_max=20 + search max_results 3→5 inflated recent_history. Fixed: max_recent_turns 5→3, repeat_penalty 1.15→1.2, tool summary max_tokens capped at 256)

Also my gemini model went kind of crazy:

GLM] INFO:Amina.Main:Brain cycle using: gemma-4-26B-A4B-it-uncensored-heretic-Q5_K_S.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 0.739s
<end_of_turn>```json
{
  "action": "ATMOSPHERE",
  "action_parameters": {
    "room_lighting": "dim, dark and moody-like a scene from a certain sense of of an adult-oriented orer deley-oriented eyes-oriented eyes-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-erated-
	...
It did that "erated" indefinitely until I cancelled it. I guess that might just be an issue with the model?