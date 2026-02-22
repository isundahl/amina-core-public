# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

CRITICAL BUG: The new dj intros in the playlist overwrote all the music. Now instead of concatantaed music with no intros, the playlist is just intros on repeat with no music. The music and intros were generated fine, no errors. **(DONE)** — Root cause: `_concatenate_tracks` used `ffmpeg -c copy` (stream copy) which breaks when the DJ intro MP3s (44100Hz/stereo/192k) and ComfyUI-generated tracks have different codec parameters. Fixed by replacing `-c copy` with re-encoding (`-ar 44100 -ac 2 -ab 192k`) to normalize all segments during concatenation.

We still had the same issue in my test today. Amina's chat component keeps trying to make the json itself instead of leaving it to the tool component. I think for the initial chat component, inside main service, we need to let it know what tools it has access too. AKA, the composer, atmosphere, music player, etc. And tell it to just the tag at the end of responses, either [TOOL] or [COMPOSER], [ATMOSPHERE], etc. That's it, that information we will pass to the tool run, but we need to make sure it doesn't try to "run" a tool itself. It is a chat and pass to tool mode only. It can't turn on and off lights, it can't construct music, it can only pass a command if it's available. If not, it says I can't do that. **(DONE)** — Rewrote CHAT_SYSTEM_PROMPT to use specific tool tags: [MUSIC], [COMPOSER], [PLAYLIST], [IMAGE], [ATMOSPHERE], [SEARCH], [VISION], [WATCH], [SCHEDULE], [EMAIL]. Prompt now explicitly says "NEVER output JSON. NEVER describe tool parameters. Just chat + tag." The chat LLM's tag is detected by a TOOL_TAG_MAP and passed as `tool_hint` to the orchestrator, which uses the hint to guide the tool-selection LLM call. Examples show the expected concise format: "On it. [MUSIC]"

That'll help her to stay a little more concise / faster too if she's not writing giant json structures. Also, let's keep those extra ui buttons in mind to reduce hallucinations, they could appear only when the tool is activated for example. The TTFT is still way too long. We should also investigate streaming the tokens to the web app as they appear if that's possible. **(DONE — streaming)** — Added real-time token streaming to web UI via WebSocket. For `text` and `web_voice` sources, each token from the LLM is broadcast as a `stream_token` event, followed by `stream_end` when complete. Tool tags are filtered out of the stream. Web UI can now render tokens as they arrive instead of waiting for the full response. RE: TTFT — still long (8-11s), likely dominated by context size + model inference startup. RE: UI buttons — noted as future work item.

INFO:Amina.Main:🧠 MASTER CYCLE (text): Generate playlist with songs that have an anime Japanese theme, some japanese, mostly english. Some cursing. Alternative songs with some rap crossover. Tool: Playlist, action: generate. 10 songs.

[GLM] INFO:Amina.Main:⏱️ TTFT: 11.433s
Good morning, Ian.

INFO:Amina.Main:⏱️ Sentence processed: 11.657s
I can create that playlist for you.INFO:Amina.Main:⏱️ Sentence processed: 0.456s
 I'll generate a mix of anime-themed tracks with English and some Japanese lyrics, incorporating alternative rock and rap elements along with some edgy content.INFO:Amina.Main:⏱️ Sentence processed: 1.691s
 This sounds like an interesting combination - I'll make sure to capture that specific vibe.

INFO:Amina.Main:⏱️ Sentence processed: 1.017s
I'm composing 'Shibuya Subculture' - a 10 track AI-generated playlist blending anime themes with alternative rock and rap crossover right now.
INFO:Amina.Main:⏱️ Sentence processed: 1.809s
{
    "action": "compose",
    "mode": "playlist_generation",
    "title": "Shibuya Subculture",
    "track_count": 10,
    "genre_mix": ["alternative rock", "rap/hip hop crossover", "anison"],
    "content_theme": "Anime and Japanese urban culture",
    "lyric_language": "Mostly English with some Japanese phrases",
    "style_notes": "Alternative rock tracks featuring edgy guitar work, with rap verses interspersed throughout.INFO:Amina.Main:⏱️ Sentence processed: 6.672s
 Incorporate Japanese cultural references and aesthetic elements.INFO:Amina.Main:⏱️ Sentence processed: 0.590s
 Some tracks should feature mature language and attitude to match the alternative/underground vibe.",
INFO:Amina.Main:⏱️ Sentence processed: 1.058s
    "vibe": "Late night in a neon-lit district - energetic yet introspective"
}INFO:Amina.Main:🔧 Explicit Intent Detected: Forcing [TOOL] tag.
INFO:Amina.Main:🎯 TRIGGER MATCHED: [tool]
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): Good morning, Ian.

I can create that playlist for...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'Good morning, Ian.

I can create that playlist for you. I'll generate a mix of anime-themed tracks with English and some Japanese lyrics, incorporating alternative rock and rap elements along with some edgy content. This sounds like an interesting combination - I'll make sure to capture that specific vibe.

I'm composing 'Shibuya Subculture' - a 10 track AI-generated playlist blending anime themes with alternative rock and rap crossover right now.
{
    "action": "compose",
    "mode": "playlist_generation",
    "title": "Shibuya Subculture",
    "track_count": 10,
    "genre_mix": ["alternative rock", "rap/hip hop crossover", "anison"],
    "content_theme": "Anime and Japanese urban culture",
    "lyric_language": "Mostly English with some Japanese phrases",
    "style_notes": "Alternative rock tracks featuring edgy guitar work, with rap verses interspersed throughout. Incorporate Japanese cultural references and aesthetic elements. Some tracks should feature mature language and attitude to match the alternative/underground vibe.",
    "vibe": "Late night in a neon-lit district - energetic yet introspective"
} [TOOL]'
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
  "tool": "composer",
  "args": {
    "prompt": "Generate a 10-song anime-themed playlist. Mix of English and Japanese lyrics. Incorporate alternative rock and rap crossover elements. Some tracks should feature mature language. Track titles: 'Neon Rain', 'Tokyo Drift', 'Kizuna', 'Cursed Love', 'Midnight Run', 'Koi no Uta', 'Shattered Glass', 'Digital Ghost', 'Under the Streetlights', 'Final Boss'.",
    "use_menu": false
  },
  "mood": "excited"
}
INFO:Amina.ToolProcessor:⚙️ EXECUTING: composer | Args: {'prompt': "Generate a 10-song anime-themed playlist. Mix of English and Japanese lyrics. Incorporate alternative rock and rap crossover elements. Some tracks should feature mature language. Track titles: 'Neon Rain', 'Tokyo Drift', 'Kizuna', 'Cursed Love', 'Midnight Run', 'Koi no Uta', 'Shattered Glass', 'Digital Ghost', 'Under the Streetlights', 'Final Boss'.", 'use_menu': False}

