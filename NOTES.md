# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


Prompt workshop added to Vision page. Style input + Generate button calls /api/service/personaplex/generate-prompts endpoint, which uses brain LLM to generate 3 persona prompts. Prompts appear as clickable cards, selecting one fills the prompt textarea. User can edit, then launch PP with chosen prompt. NOTE: changing prompts after PP launch requires stop+relaunch. V3 could add prompt switching without full restart.
Audio in/out still TODO — browsers can't decode raw Opus frames without container, V3 will add server-side transcoding or WASM decoder.

Ian's response:

Okay, let's start V3 and try to implement those features. First we need the server-side transcoding or WASM decoder so we can have the audio out. Also, can you add the prompt switching without full restart if that's possible? A couple of other nice to haves is that for getting the audio in, can we have an option to either do push to talk or always on. And can we update the vision orb to be more interactive, like to breathe based on audio in / out and to change colors subtly / gently.

(DONE) PersonaPlex V3 implemented:
1. Server-side Opus transcoding — new opus_codec.py wraps libopus via ctypes (DLL from av.libs). Proxy decodes PP Opus→PCM and encodes browser PCM→Opus. Browser sends/receives raw Int16 24kHz mono PCM.
2. Prompt switching without restart — new 0x04 reconnect protocol. "Switch Prompt" button appears when connected, disconnects upstream WS and reconnects with new voice/prompt params without stopping PP server.
3. Push-to-talk / Always-on toggle — mic mode selector in voice panel. PTT shows a hold-to-talk button; Always-on streams continuously.
4. Interactive orb — voice-active (purple breathing) and voice-speaking (bright purple, scales with volume) CSS classes. AudioContext analyser drives real-time orb scale/glow based on RMS volume.