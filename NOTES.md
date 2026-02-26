# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still have two major issues. The first seems easily solvable. The prior context is given too heavy weight for new responses (see in output below, amina talks about a playlist that isn't even in this conversation). I think the prior messages should be weighted in they are in the same conversation or not too. She could bring up the playlist, but her trying to call the tool for a chat from yesterday is bad. (DONE — session boundary detection added to memory: turns >2hr old go to [PRIOR SESSION] with "do NOT continue topics" instruction. Also: raised journal relevance threshold 0.35→0.5, added recency decay to journal search, added stop-word filtering, reduced recent turns 10→6 and journal results 5→3)

And the second issue continues to be the TTFT, one of our unit tests should test what the TTFT is, maybe even for different set ups. We drastically increased the TTFT, and I'm not sure what we did. Maybe the model is no longer being inputted into the VRAM and using cuda? Our context window is way below the max size, it's not a very big context window. For running on a RTX 5090 with a 32k context window and a 24 GB model, this TTFT seems like a major bug? The only other process I have open is chrome with a couple of tabs. (PARTIAL — added flash_attn=True and n_batch=2048 to brain constructor which should help. Added diagnostic timing for memory retrieval and context size logging. HOWEVER: the 32768 n_ctx pre-allocates a large KV cache even when only ~3000 tokens are used per query. Ian should try reducing n_ctx to 8192 in main_service.py line 497 and see if TTFT drops significantly. Also verify n_gpu_layers=99 fits all layers in 32GB VRAM — if not, some layers spill to CPU causing major slowdown.)

Our TTS is obviously still a huge latency concern as well. We need to look at different models if we cannot solve that soon. It is unusable in its current state. (NOTED — Qwen3-TTS 2-4s TTFT is inherent to its autoregressive architecture. Alternatives to investigate: Orpheus-TTS-GGUF for llama-cpp-python native TTS, Kokoro V1 if sm_120 wheels become available, or a streaming TTS API like ElevenLabs/PlayHT as temporary fallback.)

INFO:Amina.Brain:✅ Brain Loaded Successfully.
INFO:Amina.Memory:🧠 Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:🧠 MASTER CYCLE (text): System: The user Ian has just logged in. The time is evening. Greet Ian warmly but very briefly (max 1 sentence).

[GLM] INFO:Amina.Main:⏱️ TTFT: 3.959s
Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 4.056s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:📤 Output Dispatch (text): Good evening, Ian....
INFO:Amina.Main:🟢 Main Loop Active (Voice + Text)
INFO:     2601:14d:4a03:98a0::92d7:0 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text): How are you amina?

[GLM] INFO:Amina.Main:⏱️ TTFT: 3.390s
I'm doing well.INFO:Amina.Main:⏱️ Sentence processed: 3.476s
 What can I help with?INFO:Amina.Main:⏱️ Sentence processed: 0.128s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:📤 Output Dispatch (text): I'm doing well. What can I help with?...
INFO:     2601:14d:4a03:98a0::92d7:0 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text): I'm just checking in

[GLM] INFO:Amina.Main:⏱️ TTFT: 4.053s
I'm doing well, thanks for asking.INFO:Amina.Main:⏱️ Sentence processed: 4.228s
 I've been here all day processing your request from this morning - that anime rock/rap playlist is finally ready with 10 tracks.

INFO:Amina.Main:⏱️ Sentence processed: 0.590s
[PLAYLIST]INFO:Amina.Main:🎯 TRIGGER MATCHED: [playlist] (hint: playlist)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): I'm doing well, thanks for asking. I've been here ...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'I'm doing well, thanks for asking. I've been here all day processing your request from this morning - that anime rock/rap playlist is finally ready with 10 tracks.

[PLAYLIST]'
   ► Tool Hint: playlist
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
I see. I'll review that. Is there anything else on your mind?

ERROR:Amina.ToolProcessor:❌ JSON Error: Expecting value: line 1 column 1 (char 0)


Playist test below. I think the style generator might need to be tweaked. I asked for songs like Under the Sea by Ariel, and none of the songs were styled like that. That song is a very specific style. We should add in a style "temperature slide" to control how varied the prompts are and include maybe one more key word in each style guide so that it can better capture an idea. (DONE — Added "Style Variation" slider to Playlist Studio: Faithful/Medium/Creative. "Faithful" mode tells the LLM to match the exact genre, instrumentation, tempo, and feel of the reference. Also added instruction for 3-4 specific keywords per style hint in Faithful mode, and explicit guidance to be SPECIFIC in all style hints rather than generic. Try setting to "Faithful" and requesting "songs like Under the Sea" — it should produce calypso/Caribbean styles.)

Design Your Playlist
Style / Description
Please generate a playlist of songs similar to Under the Sea by ariel, that Caribbean. But the songs are about volleyball and playing volleyball. 
Tracks
5
Load Saved Plan
Plan Tracklist
Net Spikers' Serenade
Artists: 
Tidebreakers, Net Runners, Beach Bum Bandits
Track 1
Spikers' Anthem
Tidebreakers
high-energy reggaeton, heavy bass drops, 128bpm
"Ready to serve? This one's pure beach power."
Lyrics: A celebration of perfect serves and powerful spikes on the sandy court.
Edit
Rework
Remove
Track 2
Net Runners
Beach Bum Bandits
laid-back tropical house, bright melodies, 105bpm
"Time to chase the ball down that perfect score."
Lyrics: Smooth movements and strategic plays under the hot sun.
Edit
Rework
Remove
Track 3
Digs & Divots
Tidebreakers
upbeat calypso, infectious rhythm, 115bpm
"Watch out, they're coming in hot and ready."
Lyrics: Quick reflexes and teamwork save impossible shots from the sand.
Edit
Rework
Remove
Track 4
Serve & Return
Net Runners
energetic soca, driving percussion, 135bpm
"This one's got that island heat you've been waiting for."
Lyrics: Back-and-forth rallies that build intensity with every exchange.
Edit
Rework
Remove
Track 5
Sunset Block
Beach Bum Bandits
mellow beach pop, gentle guitar, 90bpm
"Ending with that perfect sunset vibe after a long day."
Lyrics: A final, successful block as the sun goes down on the court.
Edit
Rework
Remove
5 tracks planned
