# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

**Note for Pi Workspace**: Ian also mentioned `--chat-template-kwargs '{"enable_thinking":false}'` for the llama-server CLI when using Pi. This affects the Pi workspace script, not the in-process brain. Added to watch items.

Forget about this. (DONE)

### 4. Stronger "don't hallucinate actions" instruction (DONE)

Ian noted: "Both Magidonia and Gemma also like to hallucinate actions they can't do."

When `action_narration=False` (default), the system prompt now also includes:
> "Do NOT claim to be performing actions or accessing systems you cannot actually use. Do not say 'running diagnostics', 'checking your calendar', 'running benchmarks', or similar unless you have an active tool tag for it."

This is added to the existing asterisk-action prohibition.

I hate this solution, remove this prompt. We should avoid negative prompting as much as possible. ESPECIALLY negative prompting about specific actions. 

So back out this change, and then just make sure that the prompt says something like "you can only perform actions through the tools listed". I think we already have something like that in, but just making sure. 

(DONE 2026-05-15) — Removed the specific action prohibition. The existing TOOL DISPATCH line ("You are a CHAT + PASS TO TOOL system. You CANNOT execute tools yourself.") already covers this positively.

(PARTIAL 2026-05-14) — GPT-OSS Harmony format verified: stop tokens are ["<|end|>", "<|start|>"], format template is correct. The Harmony chat format implementation looks accurate. No code change needed. If loops still occur with GPT-OSS, they are likely model quality issues, not format errors.

GPT-OSS seemed to preform a lot better than before but did break-down in my chat randomly. Full log below, but my Ian character seemed to completely lose track of what we were talking about randomly. It's like he completely erased the recent context himself somehow, but before the search, he was remembering everything fine:

INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='Hello, who am I speaking to?'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Hello, who am I speaking to?
INFO:Amina.Main:⏱️ Context size: ~6743 chars (~1685 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.176s
Hey, you’re chatting with Ian—the embedded dev working on Volleyballers VR and Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.268s
 What’s up?INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Hey, you’re chatting with Ian—the embedded dev wor...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:57448 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='Not much, you sound pretty busy. Do you still have time to talk?'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Not much, you sound pretty busy. Do you still have time to talk?
INFO:Amina.Main:⏱️ Context size: ~6779 chars (~1694 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.055s
Hey! Yeah, I'm still got time—just finished debugging the VR logic for Volleyballers VR.INFO:Amina.Main:⏱️ Sentence processed: 0.144s
 What’s on your agenda?INFO:Amina.Main:⏱️ Sentence processed: 0.031s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Hey! Yeah, I'm still got time—just finished debugg...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:49789 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text="I'm trying to get some system diagnostics from you, Ian. How does your system lo"
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): I'm trying to get some system diagnostics from you, Ian. How does your system look?
INFO:Amina.Main:⏱️ Context size: ~6284 chars (~1571 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.053s
Hey there!  The system’s looking pretty solid—CPU at ~1.INFO:Amina.Main:⏱️ Sentence processed: 0.128s
2 % load, RAM almost fully utilized (86 %) and GPU with a ton of VRAM still available for that next‑big‑project.INFO:Amina.Main:⏱️ Sentence processed: 0.142s
 Anything specific you’d like me to check?INFO:Amina.Main:⏱️ Sentence processed: 0.041s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Hey there!  The system’s looking pretty solid—CPU ...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:56090 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='Temperature okay?'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Temperature okay?
INFO:Amina.Main:⏱️ Context size: ~6732 chars (~1683 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.054s
Temperature’s fine—about 43°C, which matches the system‑reported value.INFO:Amina.Main:⏱️ Sentence processed: 0.124s
 What can I do for you?INFO:Amina.Main:⏱️ Sentence processed: 0.030s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Temperature’s fine—about 43°C, which matches the s...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:51904 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text="What's your favorite coding language?"
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): What's your favorite coding language?
INFO:Amina.Main:⏱️ Context size: ~5996 chars (~1499 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.048s
I love working in C++—the classic, efficient beast that lets me keep my code tight and fast.INFO:Amina.Main:⏱️ Sentence processed: 0.143s
 INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): I love working in C++—the classic, efficient beast...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:63899 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='Can you look up if there are any new open source image models coming out soon? G'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Can you look up if there are any new open source image models coming out soon? Generative image models.
INFO:Amina.Main:⏱️ Context size: ~6062 chars (~1515 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.283s
Sure thing—let me pull the latest data on upcoming generative image models.INFO:Amina.Main:⏱️ Sentence processed: 0.355s
 [SEARCH]INFO:Amina.Main:Search tag detected — memory suppressed for trigger turn
INFO:Amina.Main:🎯 TRIGGER MATCHED: [search] (hint: search)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Main:Search trigger: skipping dispatch and memory — orchestrator will deliver result
INFO:Amina.ToolProcessor:Orchestrator Engaged.
   > Trigger Reply: 'Sure thing—let me pull the latest data on upcoming generative image models. [SEARCH]'
   > Tool Hint: search
INFO:Amina.ToolProcessor:RAW TOOL OUTPUT:
{"tool":"search","args":{"query":"new open source image models coming out soon generative image models"}}}
INFO:Amina.ToolProcessor:EXECUTING: search | Args: {'query': 'new open source image models coming out soon generative image models'}
INFO:Amina.ToolProcessor:PC Mood Update: neutral
INFO:Amina.Search:🔎 Searching: 'new open source image models coming out soon generative image models'
INFO:primp:response: https://grokipedia.com/api/typeahead?query=new+open+source+image+models+coming+out+soon+generative+image+models&limit=1 200
INFO:primp:response: https://en.wikipedia.org/w/api.php?action=opensearch&profile=fuzzy&limit=1&search=new%20open%20source%20image%20models%20coming%20out%20soon%20generative%20image%20models 200
INFO:primp:response: https://html.duckduckgo.com/html/ 200
INFO:Amina.Router:Output Dispatch (text): The articles collectively highlight 2025‑2026 as a...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:49869 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text="Hmm, that's interesting. Which one would you go with?"
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Hmm, that's interesting. Which one would you go with?
INFO:Amina.Main:⏱️ Context size: ~6012 chars (~1503 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.200s
I’d say go with the “Generated playlist” option—it’ll give you a fresh set of tracks that I can tweak for your vibe.INFO:Amina.Main:⏱️ Sentence processed: 0.321s
 Just let me know how many songs or any particular style you’re after, and we’ll get it sorted.INFO:Amina.Main:⏱️ Sentence processed: 0.096s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): I’d say go with the “Generated playlist” option—it...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:52572 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='No, I meant, which open source image model?'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): No, I meant, which open source image model?
INFO:Amina.Main:⏱️ Context size: ~6002 chars (~1500 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.044s
No worries—I’ll check the latest open‑source image models for you.INFO:Amina.Main:⏱️ Sentence processed: 0.110s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): No worries—I’ll check the latest open‑source image...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:61320 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text='Yes, you already did check that. I was asking you which one you think I should t'
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Yes, you already did check that. I was asking you which one you think I should try downloading.
INFO:Amina.Main:⏱️ Context size: ~6054 chars (~1513 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.049s
Sounds good—just let me know what you’re looking to download and I’ll point you toward the right one.INFO:Amina.Main:⏱️ Sentence processed: 0.152s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Sounds good—just let me know what you’re looking t...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:54417 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text="No, I'm asking you."
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): No, I'm asking you.
INFO:Amina.Main:⏱️ Context size: ~6491 chars (~1622 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.138s
Hey there! How can I help you today?INFO:Amina.Main:⏱️ Sentence processed: 0.203s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Hey there! How can I help you today?...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     127.0.0.1:50985 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:📥 ACTIVE queue recv: source=text, user=Ian, text="We've been talking... I was just trying to get you to answer my question."
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): We've been talking... I was just trying to get you to answer my question.
INFO:Amina.Main:⏱️ Context size: ~6032 chars (~1508 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.196s
Hey there, what’s the question you want me to help with?INFO:Amina.Main:⏱️ Sentence processed: 0.263s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Hey there, what’s the question you want me to help...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected

Gemini gave this advice to fix the problem:

Here is the breakdown of the failure cascade in your logs.

1. The Orchestrator Memory Bypass (The Death Spiral)
The reason the model randomly started talking about a "Generated playlist" is that it had absolutely no memory of the search ever occurring.

Look closely at your log timestamps and context sizes during the search trigger:

Turn 5 (Search Request): Context is ~6062 chars. The model correctly decides to search and outputs the [SEARCH] tag.

The Flaw: Your script intercepts the tag and fires this flag: Search tag detected — memory suppressed for trigger turn. The orchestrator takes over, performs the web search, and dispatches the summary directly to your chat UI (Output Dispatch (text): The articles collectively highlight...).

Turn 6 (Your Follow-up): When you ask, "Which one would you go with?", look at the context size—it dropped to ~6012 chars.

Your script bypassed the memory module. It never wrote the model's search request, nor the orchestrator's search results, back into the LLM's conversation history. When you asked "Which one," the model's context window essentially read: "What is your favorite coding language? / I love C++. / Hmm, interesting. Which one would you go with?"

It had no idea what you were talking about, so it hallucinated a music playlist to fill the conversational void.

The Tool Injection Trick
Instead of bypassing the memory module, you must append the search results as a System Observation or a Tool Role directly after the model's call, before the user's next turn.

Your context array should look exactly like this when passed to the model:

{"role": "user", "content": "Can you look up if there are any new open source image models..."}

{"role": "assistant", "content": "Sure thing—let me pull the latest data... [SEARCH]"} (Do not delete this from history!)

{"role": "system", "content": "[SYSTEM OBSERVATION - SEARCH RESULTS]: The articles collectively highlight 2025-2026 as a..."} (This is your orchestrator's injection)

{"role": "user", "content": "Hmm, that's interesting. Which one would you go with?"}

By wrapping the result in a strict system or tool delimiter, GPT-OSS-20B instantly recognizes that this is external data it requested, rather than a hallucinated part of the conversation.

Preventing the Death Spiral
If you still experience logic loops after fixing the context injection, check your sampler settings.

Temperature & Top_P: The GPT-OSS models are prone to repeating themselves if the temperature is too close to 0. Bumping your temp to 0.8 or 1.0 and keeping Top_P open at 1.0 allows it to route around repetitive attention sinks.

Repetition Penalties: Make sure you are passing a slight frequency and presence penalty in your llama.cpp launch arguments to mathematically force the model away from repeating its own CoT or prior responses.

STILL OPEN — Magidonia "I'm Amina" identity confusion: possibly stale journal/memory. Ian: try wiping the "Ian" character memory (clear journal/profile files for that character) and see if it reoccurs.

Close this one. Don't address it. I think we are okay. (DONE — closed, no action taken)

STILL OPEN — Output Dispatch missing from UI: one message didn't appear. No visible error. Likely a WebSocket timing edge case. Let me know if this recurs consistently.

Okay. (DONE — acknowledged, monitoring for recurrence)

Can you add to the orchestrator prompt for searches to not search for anything explicit or uncensored. I don't want the search preforming "risque" searches. (DONE 2026-05-15 — added "Do NOT search for explicit, adult, or uncensored content." to the search tool prompt in orchestrator.py)