# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Bug in initial run time. I logged in but amina caught some of what I was saying to my wife and then used prior conversations to just randomly do a tool request? My talking had nothing to do with making a playlist. (DONE — After the welcome greeting, LAST_INTERACTION is now reset to 0 so the conversation timer doesn't keep a 10-second active window open. Stray voice after login now requires a wake word. The LLM also pulled "anime-themed rock/rap playlist" from episodic memory context, making it interpret unrelated speech as a continuation. The conversation timer reset prevents the speech from being processed in the first place.)

Also a driver error that is new, it went away after a restart though. The system has a hard time restarting after being in background or on for a while, that might be what caused it since a restart fixed it. (NOTED — PaErrorCode -9999 / MME error 6 is a Windows audio driver issue. Happens when the audio subsystem becomes unavailable after prolonged idle/sleep. The TTS _playback_worker already catches and logs this without crashing. A restart of Amina refreshes the PortAudio connection. No code fix possible for this — it's a Windows driver-level transient.)

INFO:Amina.Main:🧠 MASTER CYCLE (text): System: The user Ian has just logged in. The time is morning. Greet Ian warmly but very briefly (max 1 sentence).

[GLM] INFO:Amina.Main:⏱️ TTFT: 7.065s
Good morning, Ian.INFO:Amina.Main:⏱️ Sentence processed: 7.318s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:📤 Output Dispatch (text): Good morning, Ian....
INFO:Amina.Main:🟢 Main Loop Active (Voice + Text)
INFO:Amina.Main:🧠 MASTER CYCLE (voice): Okay, it says error not logged in, so that makes sense. I wanted to see what happened if I didn't log in and then I tried to run it, but I'm not logged in. So let's just do the code.

[GLM] INFO:Amina.Main:⏱️ TTFT: 10.021s
I understand - you want me to proceed with generating the anime-themed rock/rap playlist.INFO:Amina.Main:⏱️ Sentence processed: 10.674s
 I'll create thatINFO:qwen_tts.core.models.configuration_qwen3_tts:code_predictor_config is None. Initializing code_predictor model with default values
Setting `pad_token_id` to `eos_token_id`:2150 for open-end generation.
 now.

INFO:Amina.Main:⏱️ Sentence processed: 0.256s
[PLAYLIST]INFO:Amina.Main:🎯 TRIGGER MATCHED: [playlist] (hint: playlist)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): I understand - you want me to proceed with generat...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'I understand - you want me to proceed with generating the anime-themed rock/rap playlist. I'll create that now.

[PLAYLIST]'
   ► Tool Hint: playlist
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
  "tool": "playlist",
  "args": {
    "action": "create",
    "name": "Anime Rock/Rap",
    "description": "Anime-themed rock and rap songs"
  }
}
</json>
INFO:Amina.ToolProcessor:⚙️ EXECUTING: playlist | Args: {'action': 'create', 'name': 'Anime Rock/Rap', 'description': 'Anime-themed rock and rap songs'}
INFO:Amina.ToolProcessor:🎨 PC Mood Update: neutral
INFO:Amina.Router:📤 Output Dispatch (voice): Building a playlist based on: Anime-themed rock an...
INFO:Amina.Atmosphere:🚀 OpenRGB not found. Launching server...
Connection attempt failed
Could not open PawnIO, PawnIO initialization aborted
Could not open PawnIO, PawnIO initialization aborted
Could not open PawnIO, PawnIO initialization aborted
Could not open PawnIO, PawnIO initialization aborted
WARNING:Amina.Atmosphere:⚠️ OpenRGB SDK Timeout/Failure: timed out
WARNING:Amina.Memory:Archive skipped: Expecting value: line 1 column 1 (char 0)
INFO:qwen_tts.core.models.configuration_qwen3_tts:code_predictor_config is None. Initializing code_predictor model with default values
Setting `pad_token_id` to `eos_token_id`:2150 for open-end generation.
WARNING:src.outputs.tts_engine:Playback error: Unanticipated host error [PaErrorCode -9999]: 'There is no driver installed on your system.' [MME error 6]
WARNING:src.outputs.tts_engine:Playback error: Unanticipated host error [PaErrorCode -9999]: 'There is no driver installed on your system.' [MME error 6]
INFO:qwen_tts.core.models.configuration_qwen3_tts:code_predictor_config is None. Initializing code_predictor model with default values
Setting `pad_token_id` to `eos_token_id`:2150 for open-end generation.
INFO:Amina.Playlist:Pre-filter: 918 songs -> 43 candidates for 'Anime-themed rock and rap songs'
INFO:Amina.Playlist:Created playlist 'Anime RockRap' with 9 songs
INFO:Amina.Router:📤 Output Dispatch (voice): I've created the 'Anime RockRap' playlist for you ...

I attempted to make a 5 song playlist through our playlist generator on the webui and all of the songs failed with the same error. I included one ouput from amina, but it seems like she generated the output fine, we just didn't input it into comfy ui correctly? (DONE — The ComfyUI ACE Step Audio 1.5 node was updated and now requires 6 new parameters: top_k, generate_audio_codes, temperature, min_p, cfg_scale, top_p. Our ace_workflow.json and ace_workflow_ref.json were missing these. Added the defaults from nodes_ace.py: top_k=0, generate_audio_codes=true, temperature=0.85, min_p=0.0, cfg_scale=2.0, top_p=0.9. Playlist generation should work now.)

INFO:Amina.Router:📤 Output Dispatch (text): Starting playlist generation: 'Tidal Riot' — 5 tra...
INFO:Amina.Playlist:🎶 [Workshop] Generating track 1/5: Tide Pool Spikers - Reef Rumbler...
INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 1/5 RESPONSE:
TITLE: Reef Rumbler
ARTIST: Tide Pool Spikers
STYLE: Upbeat calypso-infused beach party anthem with hand percussion, shimmering steel drums, and bubbling synth bass. The atmosphere is sun-drenched and playful, featuring bright major chords and a walking bassline that evokes both Caribbean coastlines and underwater currents. The production layers metallic percussion, congas, and clapping hands over a deep, pulsating 808 sub-bass that creates a sense of both land and sea. The vocal delivery is bright, breathy, and conversational with occasional call-and-response ad-libs.
LYRICS_START:
[Verse 1 - breezy]
Beneath the turquoise waves I glide
Watching figures move across the sand
A spike goes high, a body rides
The power in their hands
[Chorus - upbeat]
Oh, I see you from below
Hands in the air, setting high
On the shore where I can't go
But I'm watching you fly
[Verse 2 - playful]
Your serve cuts through the morning light
A perfect arc against the blue
I'm spinning round in pure delight
This beautiful view
[Chorus - energetic]
Oh, I see you from below
Hands in the air, setting high
On the shore where I can't go
But I'm watching you fly
[Bridge - whispered]
If only I could join the game
Beneath that net so free
But I'll keep watching, just the same
From my home in the sea
LYRICS_END
DURATION: 145
BPM: 128
KEY: G Major
TIME_SIGNATURE: 4/4
INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 1: Tide Pool Spikers - Reef Rumbler
ERROR:Amina.ComfyManager:Failed to queue job: HTTP Error 400: Bad Request
...
Processing interrupted
Prompt executed in 431.24 seconds
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Required input is missing: top_k
  - Required input is missing: generate_audio_codes
  - Required input is missing: temperature
  - Required input is missing: min_p
  - Required input is missing: cfg_scale
  - Required input is missing: top_p
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Required input is missing: top_k
  - Required input is missing: generate_audio_codes
  - Required input is missing: temperature
  - Required input is missing: min_p
  - Required input is missing: cfg_scale
  - Required input is missing: top_p
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Required input is missing: top_k
  - Required input is missing: generate_audio_codes
  - Required input is missing: temperature
  - Required input is missing: min_p
  - Required input is missing: cfg_scale
  - Required input is missing: top_p
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Required input is missing: top_k
  - Required input is missing: generate_audio_codes
  - Required input is missing: temperature
  - Required input is missing: min_p
  - Required input is missing: cfg_scale
  - Required input is missing: top_p
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Required input is missing: top_k
  - Required input is missing: generate_audio_codes
  - Required input is missing: temperature
  - Required input is missing: min_p
  - Required input is missing: cfg_scale
  - Required input is missing: top_p
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
