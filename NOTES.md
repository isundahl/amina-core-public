# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I tried the workspace agent and it crashed. Here is the log:

ggml_cuda_init: found 1 CUDA devices (Total VRAM: 32606 MiB):
  Device 0: NVIDIA GeForce RTX 5090, compute capability 12.0, VMM: yes, VRAM: 32606 MiB
load_backend: loaded CUDA backend from C:\Users\Ian\.unsloth\llama.cpp\build\bin\Release\ggml-cuda.dll
load_backend: loaded RPC backend from C:\Users\Ian\.unsloth\llama.cpp\build\bin\Release\ggml-rpc.dll
load_backend: loaded CPU backend from C:\Users\Ian\.unsloth\llama.cpp\build\bin\Release\ggml-cpu-zen4.dll
error while handling argument "--flash-attn": error: unknown value for --flash-attn: '--host'


usage:
-fa,   --flash-attn [on|off|auto]       set Flash Attention use ('on', 'off', or 'auto', default: 'auto')
                                        (env: LLAMA_ARG_FLASH_ATTN)


to show complete usage, run with -h

The "menu" tab on the workspace page also doesn't work. When I press it nothing happens in the console or in the UI. I want it to go to the same place the other menu buttons go along with reloading the original brain. 

Also, I don't want the "memory page" to be a menu page. It's supposed to be a subpage of "settings" available as a tab. Can we also get rid of the "chat" tab on memory. I only want the <- menu one like the settings page has. 

(DONE) -- --flash-attn fixed (now passes "on" as explicit value). Menu button fixed (was not exported to window scope). Memory merged as tab in Settings — Profile Facts + Journal tabs inside Settings page, Memory card removed from main menu.

For memory you had these notes:

1. **Embedding-based profile fact retrieval** — semantic search over profile facts, not just journal

This sounds good, but we want at minimum like half the high important profile facts and a few journal entries.

3. **Cross-session topic clustering** — group related journal entries for richer context summaries

That's fine, but make sure the date is clear by the journal entry.

4. **Proactive memory recall** — when Amina autonomously messages, search for related memories to make messages more personal

Sounds good, the semantic search should bring the high importance messages forward though? 

5. **Memory decay + pruning** — summarize or archive very old / low-signal journal entries

Yes, old and low signal, but let's be very careful with this. When it is summarizing to make it more concise and then archiving we need to not lose any important content. 

