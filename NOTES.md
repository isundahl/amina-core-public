# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I think we should deprecate most of the internals of our sandbox / workspace manager and instead use https://pi.dev/ as the backend of our worskpace pages. I already installed the pi.dev packages. So I need you to make the pi tui as our worskpace default page and cut off our current sandbox / workspace internal code for now. We might want to reuse some of the features as "skills" for pi. But our current workspace manager is so bad, it hardly functions and I've read good reviews about Pi. (DONE) 

I'm basing my first implementation off of this post from reddit:

AI Agent Setup
I'm using the pi coding agent as my primary development assistant. It's a local-first AI coding agent that connects to local models via llama.cpp.

Model: Qwen3.6-35B-A3B (running via llama.cpp)

How pi Connects to llama-server
The pi agent communicates with llama-server via the OpenAI-compatible API. Configuration lives in ~/.pi/agent/models.json:

{
  "providers": {
    "llama-cpp": {
      "baseUrl": "http://127.0.0.1:8080/v1",
      "api": "openai-completions",
      "apiKey": "ignored",
      "models": [{ "id": "Qwen3.6-35B-A3B", "contextWindow": 131072, "maxTokens": 32768 }]
    }
  }
}
The Command
llama-server \
  -hf unsloth/Qwen3.6-35B-A3B-GGUF:UD-Q5_K_XL \
  -c 131072 \
  -n 32768 \
  --no-context-shift \
  --temp 0.6 \
  --top-p 0.95 \
  --top-k 20 \
  --repeat-penalty 1.00 \
  --presence-penalty 0.00 \
  --chat-template-kwargs '{"preserve_thinking": true}' \
  --batch-size 4096 \
  --ubatch-size 4096
Parameter Breakdown
Flag	Value	Why
-hf	unsloth/...:UD-Q5_K_XL	HuggingFace model repo with unsloth's custom UD quantization — good quality/size tradeoff (~29 GB)
-c 131072	128K context	This model supports a massive context window — set it high for long documents or extended conversations
-n 32768	32K output tokens	Allows long single-turn generations without hitting the generation limit
--no-context-shift	Off	Prevents context shifting during generation — keeps long responses coherent
--chat-template-kwargs	preserve_thinking: true	Keeps the model's reasoning/thinking blocks intact in the output
--batch-size 4096	4096	Logical batch size — higher = faster prompt processing, needs more memory
--ubatch-size 4096	4096	Physical batch size — kept equal to logical batch for consistency
Sampling Parameters
The sampling parameters (--temp, --top-p, --top-k, --repeat-penalty, --presence-penalty) are taken directly from unsloth's recommended config for Qwen3.6. I use these as-is since they're the official recommendations from the model's creators and produce good results out of the box.



I saved a models.json file in ~/.pi/agent/models.json with this:

{
  "providers": {
    "llama-cpp": {
      "baseUrl": "http://127.0.0.1:8080/v1",
      "api": "openai-completions",
      "apiKey": "ignored",
      "models": [{ "id": "Qwen3.6-35B-A3B", "contextWindow": 32768, "maxTokens": 32768 }]
    }
  }
}