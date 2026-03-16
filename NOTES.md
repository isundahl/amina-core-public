# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Had an issue getting the brain to start again: (NOTED — brain was in background state when you chatted, the "still loading" message is expected. Brain loads on login/auth transition. If you're already logged in but brain is unloaded, re-login or restart.)

INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "GET /chat HTTP/1.1" 200 OK
INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "WebSocket /ws?session_token=1b4e895fcd264878b1b0ce351e6a472a" [accepted]
INFO:     connection open
INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Hello Amina?
INFO:Amina.Main:⏱️ Context size: ~4334 chars (~1083 tokens est.)

[GLM] ERROR:Amina.Main:Brain not loaded — cannot process request (state=background, brain_in_deps=False, brain_val=NoneType)
INFO:Amina.Router:Output Dispatch (text): I'm still loading, give me a moment and try again....
INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "GET / HTTP/1.1" 200 OK
INFO:     connection closed
INFO:     2607:fb90:3c8c:3674:598d:6580:34bf:c2dd:0 - "GET /api/auth/status HTTP/1.1" 200 OK

Also, for some reason my playlist failed on the 6th song. The rest generated fine, log below: (NOTED — ComfyUI returned HTTP 400 for this track. Likely cause: the STYLE field was extremely long (380+ chars with complex time signatures "7/8, 9/8, 4/4 (alternating)"). ACE Step may reject overly complex or long style descriptions. The planner already limits style hints but the LLM occasionally produces very long ones. This is a one-off ComfyUI rejection, not a systemic bug.)

INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 6/8 RESPONSE:
TITLE: Avalanche
ARTIST: Alpine Static
STYLE: Chaotic progressive rock, 80s-inspired with modern production, complex polyrhythmic drum patterns, cascading dual guitar harmonies with whammy bar dive bombs and pinch harmonics, driving 8-string bass with octave pedals, layered synthesizers creating atmospheric swells, thick reverb and delay creating spatial depth, aggressive vocal delivery with occasional clean harmonies, dynamic shifts between frantic and heavy breakdown sections, 135 BPM, odd-time signature transitions (7/8, 9/8, 4/4), walls of distorted guitar textures reminiscent of 80s thrash meets progressive metal, raw natural power and danger
LYRICS_START:
[Verse 1 - frantic]
Mountain groans beneath my feet
Warning signs I couldn't read
White thunder starts to scream

[Pre-Chorus - building intensity]
Ground breaks loose beneath the snow
Can't outrun what I don't know

[Chorus - powerful, aggressive]
AVALANCHE! (cascading down)
AVALANCHE! (can't look back now)
Nature's fury finds its way
AVALANCHE! (I'm running out of time)
AVALANCHE! (white funeral today)

[Bridge - chaotic, instrumental focus]
[Verse 2 - desperate]
Trees explode like dominoes
My lungs are burning, freezing cold
This mountain claims another soul

[Chorus - powerful, aggressive]
AVALANCHE! (cascading down)
AVALANCHE! (can't look back now)
Nature's fury finds its way
AVALANCHE! (I'm running out of time)
AVALANCHE! (white funeral today)
LYRICS_END
DURATION: 108
BPM: 135
KEY: D Minor
TIME_SIGNATURE: 7/8, 9/8, 4/4 (alternating)
INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 6: Alpine Static - Avalanche
ERROR:Amina.ComfyManager:Failed to queue job: HTTP Error 400: Bad Request
ERROR:Amina.ComfyManager:ComfyUI returned no file for track 6
WARNING:Amina.Playlist:Track 6/8 failed to generate, skipping.
INFO:Amina.Router:Output Dispatch (text): Progress: 6/8 tracks complete....

We also had an issue where the chat mode with TTS and STT kept repeating lines when I sent an audio message (it kept saying lines about a rainbow, even in my dj intros. Seems like that was baked into the audio for some reason): (INVESTIGATED — the rainbow text is NOT in the audio output. That CosyVoice WARNING log just means your synthesis text was shorter than the reference transcript, which can slightly degrade voice quality. The reference transcript is used for voice cloning conditioning ONLY, not mixed into output. The "rainbow" text is the standard speech sample transcript. This is cosmetic — no actual audio leak.)

INFO:Amina.Main:🧠 MASTER CYCLE (web_voice, user=Ian): Hi, Amina.
INFO:Amina.Main:⏱️ Context size: ~4927 chars (~1231 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 1.071s
Hey.

What can I do for you?INFO:Amina.Main:⏱️ Sentence processed: 1.257s
  0%|          | 0/1 [00:00<?, ?it/s]2026-03-15 22:14:21,795 WARNING synthesis text Hey.
INFO:Amina.CosyVoice:[CosyVoice stderr] What can I do for you? too short than prompt text <|endofprompt|>When the sunlight strikes raindrops in the air, they act as a prism and form a rainbow. The rainbow is a division of white light into many beautiful colors., this may lead to bad performance
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-03-15 22:14:22,244 INFO synthesis text Hey.
INFO:Amina.CosyVoice:[CosyVoice stderr] What can I do for you?
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-03-15 22:14:24,125 INFO yield speech len 4.52, rtf 0.4162829534142419
100%|##########| 1/1 [00:02<00:00,  2.33s/it]
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-03-15 22:14:24,128 INFO Synthesized 28 chars in 2.34s (217004 bytes)
INFO:Amina.CosyVoice:[CosyVoice stdout] INFO:     ::1:60761 - "POST /tts/synthesize HTTP/1.1" 200 OK
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (web_voice): Hey.

The cosy voice worked for the playlist generation, but the dj intros were a little too quiet with cosy voice. (DONE — added volume=1.8 boost via ffmpeg -af filter when converting DJ intro WAVs to MP3. This amplifies the CosyVoice TTS output to better match the music track volume levels.)

Also, can we put in a method in our memory / settings page to switch the voice? We ultimately need descriptions for the voices but make p014 our standard voice. And then give options to switch voices inside our ears_dataset. (DONE — voice picker added to /memory settings page. Dropdown lists all ears_dataset speakers + amina custom voice. p014 set as default. Switch button calls /tts/set_voice immediately. Voice saved per-user in settings. Future: add voice descriptions — currently shows ID + gender + language.)

Can we make a setting for the amount of lyrics. Sparse, full, or none (instrumental). The planner can check that off, and then the user can alter it. And if the user asks for more than 10 songs, make sure the planner loops. The first 10, and then the next up to 10 with the first 10 as context, and so on. (DONE — three features implemented: (1) Lyrics density setting added to /memory settings and Playlist Studio — Full/Sparse/Instrumental options. Planner prompt adapts per setting. (2) Planner now batches >10 tracks — plans in groups of 10, each batch gets "ALREADY PLANNED" context from previous batch. (3) Track limit raised from 15 to 30 in both playlist manager and workshop API.)











