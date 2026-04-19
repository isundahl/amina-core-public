# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I'm not sure how you programmed the telegram bot, but it's so unnatural. She messages me every hour and says what time it is and the condition of the rtx 5090. I just want her to text me like a person. And she is doing it every hour and seems to have no knowledge that I haven't responded to any message. The recommendation was supposed to be like between 8-30 hours. She can schedule in quick succession but it has to be for a reason. You were successful in the tags that were plauging us before (DONE — V12: Prompt now explicitly forbids stats reporting and "just checking in" messages. Tracks whether user has responded; if not, tells Amina to stay silent or space out wake-ups to 24-48h. Adaptive scheduling: 8-24h if user is active, 16-30h if no response, 24-48h if 2+ unanswered messages.)

And again, the recent context should be across services. It's the last 8 things that happened. But 8 of any things. The memory should be across telegram, media, and chat. So when you add recent context, you get the last 8 actions + user message of any kind that happened. (DONE — add_turn() now stores a `source` field ("telegram", "voice", "text", "web_voice") in each turn. Wake prompt shows source labels: "[Apr 18 2:00PM] (Telegram) Ian: ..." / "[Apr 18 3:00PM] (Chat) You: ..." so Amina sees the full cross-service picture.)

I saw a post on Reddit that might be helpful for our qwen 3.6 35B A3B agent issues:

"""

I had previously posted here about a fix to their 3.5 template to help resolve the KV cache invalidation issue from their template. A lot of you found it useful.

Qwen 3.6 now addresses this with a new preserve_thinking flag. From their model page:

please use "preserve_thinking": True instead of "chat_template_kwargs": {"preserve_thinking": False}.

This capability is particularly beneficial for agent scenarios, where maintaining full reasoning context can enhance decision consistency and, in many cases, reduce overall token consumption by minimizing redundant reasoning. Additionally, it can improve KV cache utilization, optimizing inference efficiency in both thinking and non-thinking modes.

What this means in practice:
The model's previous reasoning now stays in context instead of getting stripped and re-serialized differently on each turn. That was the root cause of the cache invalidation issue. The model should also give better results in agent/tool-calling workflows since it can reference its own prior reasoning instead of starting from scratch each turn.

How to validate that preserve thinking is on:
Simple test: ask the model:
can you come up with two random 20 digit number and validate that they are 20 digits, do not use any tools, and only give me one of the two and nothing else

Ensure the model actually thinks of two numbers otherwise retry, next turn ask:
now give me the second number that you came up with

preserve_thinking: off - the model loses access to its own reasoning from the previous turn. It doesn't remember generating two numbers and tells you there's no second number to share.

preserve_thinking: on - the model can reference its prior thinking, remembers both numbers, and gives you the second one immediately.

Status:
So far I've confirmed LMStudio does not yet support it. I have an open PR on oMLX to add support for it on oMLX

Edit1: If you are on LM Studio add

{%- set preserve_thinking = true %}

to the Jinja template at the top.

"""
(RESEARCHED — The `preserve_thinking` flag is a Jinja template variable that controls whether the model's `<think>` blocks are preserved between turns. In our architecture, we use llama-cpp-python's registered chat format handlers (chatml, harmony, gemma) rather than Jinja templates, so this flag doesn't apply directly. Our KV cache already retains the full context including think blocks — we only strip them from *display* and TTS output. If you switch to a server that uses Jinja templates (like the llama.cpp HTTP server), we'd need to add `{%- set preserve_thinking = true %}` to the Qwen3.6 template. For now, no code change needed. If you notice the workspace agent "forgetting" its previous reasoning, we should investigate whether our think-block stripping in `strip_llm_thinking()` is inadvertently removing them from the context that gets fed back to the model — but it shouldn't be, since we strip from *output text* not from the KV cache.)

Again, we should be saving configurations per model if we aren't already so that we have the precise arguments per model. Perhaps in like a model configuration file that can be loaded when a model is loaded. (NOTED — Currently we have 5 separate pattern-based registries scattered across server.py and vision.py: _MODEL_PARAMS, _PARAMS_PATTERNS, _MODEL_CHAT_FORMATS, _FORMAT_PATTERNS, _AGENTIC_PATTERNS, _VISION_MODEL_PARAMS. These work but are buried in code. A `data/model_config.json` file that consolidates all per-model settings (chat_format, temperature, repeat_penalty, n_ctx, agentic, vision_params) loaded at brain startup would be cleaner. Adding this as a ticket for the next session.)