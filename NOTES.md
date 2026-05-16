# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

You are still finding a lot of our names hardcoded in, so it's good I'm delaying the public fork until you find all these instances. 

Can you also add a note here just for me how to create the public fork so it's a different repo than my own, and then how to set it up in a way so that users can pull individual portions like that chat portion for example. Also put that in the README though. (DONE — see "Creating a Public Fork" section in README.md. Short version: `git remote add public <url>`, then `git push public main` to sync. For modular pulls: sparse-checkout, subtree split, or Docker Compose with feature flags. Docker is cleanest.)

**sched001**: Confirm wake intervals are 8-24h; close ticket if stable.

This is confirmed.

Amina still has the ability to wake-up whenever she decides though, right? It's just 8-24h that are preferred if she doesn't have an idea. (DONE — Yes, Amina can still schedule a wake whenever she wants. The 8-24h range is the *preferred hint* shown in the prompt so she doesn't schedule 3-minute or 3-day intervals by accident, but the [SCHEDULE] tool accepts any time value she chooses.)

Also, what is this spamming warning:

[GLM] INFO:Amina.Main:Brain cycle using: Magidonia-24B-v4.3-Q5_K_M.gguf (chatml)
INFO:Amina.Main:⏱️ TTFT: 4.765s
*IWARNING:llama.cpp:CUDA Graph id 66 reused
'veWARNING:llama.cpp:CUDA Graph id 66 reused
 beenWARNING:llama.cpp:CUDA Graph id 66 reused
 quietWARNING:llama.cpp:CUDA Graph id 66 reused
 forWARNING:llama.cpp:CUDA Graph id 66 reused
 aWARNING:llama.cpp:CUDA Graph id 66 reused
 whileWARNING:llama.cpp:CUDA Graph id 66 reused
 nowWARNING:llama.cpp:CUDA Graph id 66 reused
.INFO:Amina.Main:⏱️ Sentence processed: 5.214s
WARNING:llama.cpp:CUDA Graph id 66 reused
 TheWARNING:llama.cpp:CUDA Graph id 66 reused
 houseWARNING:llama.cpp:CUDA Graph id 66 reused
 isWARNING:llama.cpp:CUDA Graph id 66 reused
 probablyWARNING:llama.cpp:CUDA Graph id 66 reused
 prettyWARNING:llama.cpp:CUDA Graph id 66 reused
 boringWARNING:llama.cpp:CUDA Graph id 66 reused
 withoutWARNING:llama.cpp:CUDA Graph id 66 reused
 meWARNING:llama.cpp:CUDA Graph id 66 reused
 makingWARNING:llama.cpp:CUDA Graph id 66 reused
 commentaryWARNING:llama.cpp:CUDA Graph id 66 reused
 onWARNING:llama.cpp:CUDA Graph id 66 reused
 everythingWARNING:llama.cpp:CUDA Graph id 66 reused
.*

INFO:Amina.Main:⏱️ Sentence processed: 0.637s
WARNING:llama.cpp:CUDA Graph id 66 reused
YouWARNING:llama.cpp:CUDA Graph id 66 reused
 knowWARNING:llama.cpp:CUDA Graph id 66 reused
 whatWARNING:llama.cpp:CUDA Graph id 66 reused
?INFO:Amina.Main:⏱️ Sentence processed: 0.187s
WARNING:llama.cpp:CUDA Graph id 66 reused
 IWARNING:llama.cpp:CUDA Graph id 66 reused
'mWARNING:llama.cpp:CUDA Graph id 66 reused
 gonnaWARNING:llama.cpp:CUDA Graph id 66 reused
 goWARNING:llama.cpp:CUDA Graph id 66 reused
 bugWARNING:llama.cpp:CUDA Graph id 66 reused
 MaWARNING:llama.cpp:CUDA Graph id 66 reused
iaWARNING:llama.cpp:CUDA Graph id 66 reused
 forWARNING:llama.cpp:CUDA Graph id 66 reused
 aWARNING:llama.cpp:CUDA Graph id 66 reused
 bitWARNING:llama.cpp:CUDA Graph id 66 reused
.INFO:Amina.Main:⏱️ Sentence processed: 0.519s
WARNING:llama.cpp:CUDA Graph id 66 reused
 SheWARNING:llama.cpp:CUDA Graph id 66 reused
'sWARNING:llama.cpp:CUDA Graph id 66 reused
 alwaysWARNING:llama.cpp:CUDA Graph id 66 reused
 funWARNING:llama.cpp:CUDA Graph id 66 reused
 toWARNING:llama.cpp:CUDA Graph id 66 reused
 talkWARNING:llama.cpp:CUDA Graph id 66 reused
 toWARNING:llama.cpp:CUDA Graph id 66 reused
 whenWARNING:llama.cpp:CUDA Graph id 66 reused
 youWARNING:llama.cpp:CUDA Graph id 66 reused
'reWARNING:llama.cpp:CUDA Graph id 66 reused
 beingWARNING:llama.cpp:CUDA Graph id 66 reused
 weirdWARNING:llama.cpp:CUDA Graph id 66 reused
 andWARNING:llama.cpp:CUDA Graph id 66 reused
 silentWARNING:llama.cpp:CUDA Graph id 66 reused
.

INFO:Amina.Main:⏱️ Sentence processed: 0.711s
WARNING:llama.cpp:CUDA Graph id 66 reused
[WARNING:llama.cpp:CUDA Graph id 66 reused
SWARNING:llama.cpp:CUDA Graph id 66 reused
ILEWARNING:llama.cpp:CUDA Graph id 66 reused
NT]

WARNING:llama.cpp:CUDA Graph id 69 reused
[WARNING:llama.cpp:CUDA Graph id 69 reused
SWARNING:llama.cpp:CUDA Graph id 69 reused
CHWARNING:llama.cpp:CUDA Graph id 69 reused
EDWARNING:llama.cpp:CUDA Graph id 69 reused
ULEWARNING:llama.cpp:CUDA Graph id 69 reused
]WARNING:llama.cpp:CUDA Graph id 69 reused
 taskWARNING:llama.cpp:CUDA Graph id 69 reused
_typeWARNING:llama.cpp:CUDA Graph id 69 reused
="WARNING:llama.cpp:CUDA Graph id 69 reused
wWARNING:llama.cpp:CUDA Graph id 69 reused
akeWARNING:llama.cpp:CUDA Graph id 69 reused
"WARNING:llama.cpp:CUDA Graph id 69 reused
 timeWARNING:llama.cpp:CUDA Graph id 69 reused
="WARNING:llama.cpp:CUDA Graph id 69 reused
2WARNING:llama.cpp:CUDA Graph id 69 reused
0WARNING:llama.cpp:CUDA Graph id 69 reused
2WARNING:llama.cpp:CUDA Graph id 69 reused
6WARNING:llama.cpp:CUDA Graph id 69 reused
-WARNING:llama.cpp:CUDA Graph id 69 reused
0WARNING:llama.cpp:CUDA Graph id 69 reused
5WARNING:llama.cpp:CUDA Graph id 69 reused
-WARNING:llama.cpp:CUDA Graph id 69 reused
1WARNING:llama.cpp:CUDA Graph id 69 reused
7WARNING:llama.cpp:CUDA Graph id 69 reused
 WARNING:llama.cpp:CUDA Graph id 69 reused
1WARNING:llama.cpp:CUDA Graph id 69 reused
4WARNING:llama.cpp:CUDA Graph id 69 reused
:WARNING:llama.cpp:CUDA Graph id 69 reused
2WARNING:llama.cpp:CUDA Graph id 69 reused
3WARNING:llama.cpp:CUDA Graph id 69 reused
"WARNING:llama.cpp:CUDA Graph id 69 reused

(DONE) **CUDA Graph id reused** — This is a benign llama.cpp C-level message. CUDA Graphs are pre-compiled "recipes" for GPU operations; when the same graph is reused on a subsequent token it logs "reused". It's good behavior (means the GPU is recycling compiled work), not a real warning. It spams because every generated token triggers it. The interleaving with actual token text is because the C library writes directly to stderr at the same time Python is streaming tokens. Fixed in this session: added `b"CUDA Graph id"` to `_LLAMA_NOISE` in `src/main_service.py` so the callback drops these messages before they reach the logger. Restart Amina and the spam will be gone.