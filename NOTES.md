# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

1. (DONE — append_file tool added to SandboxManager + workspace agent prompt + tool dispatch) I tried the workspace again with a very detailed prompt and it failed. I fed all the files into gemini and asked what is wrong with the files she generated:

The server logs make it obvious, Ian. Your agent is trapped in a debugging death spiral because it doesn't realize it ran out of tokens.

Here is exactly what happened based on the Amina core logs and your sandbox_manager.py:

The Truncation: Qwen 35B was writing app.js but hit its maximum output token limit right at } else if (guest.skiTimer <= 0).

The Render Check: Your render_and_screenshot function fired. Playwright loaded the HTML, tried to parse the incomplete app.js, and immediately threw a JavaScript syntax error (likely Unexpected end of input or Unexpected identifier).

The Confusion: The console_errors were fed back to the agent. Because the agent thinks it finished writing the file, it assumed it made a logic error.

The Loop: Look at your logs. The agent explicitly uses your search tool to look for "Unexpected identifier". Then, it frantically reads app.js, index.html, and styles.css over twenty times in a row, desperately trying to find a bug that doesn't exist.

It is trying to debug a half-written file.

You might need to add an append_file tool to your SandboxManager. Forcing a 35B model to generate a massive 600+ line JavaScript engine in a single write_file operation is going to cause it to stall almost every time
"""

Our sandbox / workspace agent seems deeply flawed. Make sure the agent is aware of where it left off the last run.

(DONE — already per-model via _PARAMS_PATTERNS regex matching) Gemma 4 repetiton fix response: Make sure the configuration is for specific models, like each "type" of model has a configuration. I don't Gemma settings to mess up other models.

(DONE — V11: recent turns bumped 4→8, includes both user+assistant messages, natural tone, naming songs/images allowed) Telegram bot V10 response:

The memory should build for the last 8 messages of any kind. That's what recent is for. We shouldn't be seperating out memories. And then the journal / profile should be the longer term memory.

 "Do NOT name specific songs or files — just say you are making something." - No, I just want her to talk like it's an actual text message. She can name the song or talk about it if it's a real song or image (it should be in the recent history what she had designed). Like look I made this song or image for you about x to brighten your day. It's already made because she sent it, not she's "making" it.
 

(DONE — TTS NoneType guard added at all 3 voice synthesis paths; root cause: TTS can be None when user setting is disabled or service unloaded) I couldn't run Gemma 4 E4B in visual mode, I got a couple of errors in the cmd. She was able to produce the visual data, but she wasn't able to talk or hear it seemed.

INFO:Amina.VisionWatcher:Vision update (Screen/Passive): A high-resolution, complex visual scene is presented, dominated by a software interface running within what appears to b...
ERROR:libav.opus:Error parsing Opus packet header.
INFO:Amina.Main:Web Input: Amina, can you hear me?
INFO:Amina.Main:📥 ACTIVE queue recv: source=web_voice, user=Ian, text='Amina, can you hear me?'
WARNING:llama.cpp:set_causal_attn: value = 0
WARNING:llama.cpp:sched_reserve: reserving ...
WARNING:llama.cpp:sched_reserve: max_nodes = 5768
WARNING:llama.cpp:sched_reserve: reserving full memory module
WARNING:llama.cpp:sched_reserve: worst-case: n_tokens = 512, n_seqs = 1, n_outputs = 1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:sched_reserve:      CUDA0 compute buffer size =   517.00 MiB
WARNING:llama.cpp:sched_reserve:  CUDA_Host compute buffer size =    58.02 MiB
WARNING:llama.cpp:sched_reserve: graph nodes  = 1867
WARNING:llama.cpp:sched_reserve: graph splits = 4
WARNING:llama.cpp:sched_reserve: reserve took 19.44 ms, sched copies = 1
WARNING:llama.cpp:set_causal_attn: value = 1
WARNING:llama.cpp:sched_reserve: reserving ...
WARNING:llama.cpp:sched_reserve: max_nodes = 5768
WARNING:llama.cpp:sched_reserve: reserving full memory module
WARNING:llama.cpp:sched_reserve: worst-case: n_tokens = 512, n_seqs = 1, n_outputs = 1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:sched_reserve:      CUDA0 compute buffer size =   517.00 MiB
WARNING:llama.cpp:sched_reserve:  CUDA_Host compute buffer size =    58.02 MiB
WARNING:llama.cpp:sched_reserve: graph nodes  = 1867
WARNING:llama.cpp:sched_reserve: graph splits = 4
WARNING:llama.cpp:sched_reserve: reserve took 22.39 ms, sched copies = 1
INFO:Amina.VisionWatcher:Fresh vision capture for STT: A high-resolution, digitally captured screenshot depicts a complex user interfac...
INFO:Amina.Main:🧠 MASTER CYCLE (web_voice, user=Ian): Amina, can you hear me?
INFO:Amina.Main:⏱️ Context size: ~6186 chars (~1546 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: Gemma-4-E4B-Uncensored-Q5_K_M.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 0.133s
Amina, can you hear me?INFO:Amina.Main:⏱️ Sentence processed: 0.194s
ERROR:Amina.Main:Web voice sentence synthesis error: 'NoneType' object has no attribute 'generate_audio_bytes'

INFO:Amina.Main:ℹ️ Autonomous tools disabled for user — skipping tag detection.
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (web_voice): Amina, can you hear me?...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
WARNING:llama.cpp:set_causal_attn: value = 0