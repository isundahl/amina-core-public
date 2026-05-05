# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

1. **Magidonia repetition fix**: Identified root cause — `journal_max=20` (Memory Phase 9) and `max_results 3→5` (search audit Phase 4) both increased the amount of content stored in recent history. After a few turns this pushed Magidonia's context into a tight attractor state. Fixed by reducing `max_recent_turns` 5→3, bumping `repeat_penalty` 1.15→1.2, and capping tool summary `max_tokens` at 256.

Can we have custom settings for different models? Because I think gemma and qwen do better with longer context. (DONE) — Added explicit `max_recent_turns` to `_PARAMS_PATTERNS`: Gemma=8 (documented, 16k context), Qwen3.x=12 (larger 32k+ context). Magidonia stays at 3. All controlled via `_MODEL_PARAMS` and `_PARAMS_PATTERNS` in server.py.

2. **Live search tests**: Added `tests/test_search_live.py` with 7 tests across stock, news, weather, format, and URL-presence categories.

Can you run this test and check the results for me. Let me know how they look. (DONE) — All 7 live tests passed in 11.4s. Results look clean: NVDA stock data from Yahoo Finance/CNN/CNBC (current price ~$198-199), AI news from Reuters/Stanford HAI/artificialintelligence-news.com, Chicago weather from Weather.com/AccuWeather, format is correct `- Title: Body [URL]`, 5 results returned, URLs present. No errors.

- **Gemma "erated" loop**: `gemma-4-26B-A4B-it-uncensored-heretic-Q5_K_S.gguf` sometimes generates `<end_of_turn>` as literal text then continues with raw JSON + infinite token loops on string values. This is a model-quality issue with the heretic fine-tune rather than a code bug. The stop token handling in `stream_chat()` can't intercept a loop inside a JSON string. Adding `max_tokens` to the streaming call would provide a hard kill, but might cut off legitimate long responses. Ian may want to swap this quant for a cleaner fine-tune.

Is it possible to also stop on end_of_turn if it's literal text or repeated spamming text like was given? Or I guess that isn't a limiter that is supported? (DONE) — Added literal EOS detection in the streaming loop. When `<end_of_turn>` or `<|eot_id|>` appears as a token mid-stream (and the buffer already has content), the loop breaks early with a WARNING log. This handles the Gemma heretic loop case. Repeated-token spam (e.g. the same short token 3+ times) would need a separate counter — not added yet since it's harder to implement without false-positives on legitimate repeated words.

- **Double-turn for search in recent_history**: Every search call stores two turns — one for the initial "Let me look that up." reply and one for the tool summary. This produces duplicate user messages in `recent_text`. The 256 max_tokens cap reduces the damage but doesn't eliminate the duplication.

Yeah, let's skip the "Let me look that up" turn, we don't even need to say that. Let's only respond once we have the information and store that in the recent history. (DONE) — Three changes: (1) System prompt rule 9 now says emit ONLY `[SEARCH]` with no lead-in; examples changed from `"Let me look that up. [SEARCH]"` to just `"[SEARCH]"`. (2) Streaming loop detects `[SEARCH]` and sets `search_triggered` flag — stops TTS and web UI token dispatch after the tag. (3) After streaming, if `search_triggered`, the function returns early (skips `router.dispatch` and `add_turn`). The orchestrator handles speaking and archiving the search result. Result: only one turn in memory — the user's question + the actual search answer.