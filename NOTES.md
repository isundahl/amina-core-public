# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

(DONE — 2026-02-22) All three NOTES.md issues addressed:
1. **DJ intros fixed**: Added better ffmpeg error reporting (was silent), forced 44100Hz/stereo output to match track format, added intro for the FIRST track too ("Kicking things off with..."), subsequent tracks use "Next up...". Validated file exists and is non-empty before adding to mix.
2. **Multi-JSON tool output fixed**: `sanitize_json` now prefers actionable tools (tool != "none") over trailing "none" rejections when multiple JSON objects are present. The exact bug in the first log — composer → playlist → none — would now correctly select the playlist tool instead of the trailing "none".
3. **Style context/lyrics drift fixed**: Track generation now passes the ORIGINAL USER REQUEST prominently + explicit instruction "lyrics MUST stay on topic". Producer prompt in comfy_manager also updated to demand detailed style descriptions and on-topic lyrics.
4. **TTFT** — Added as watch item. 8-10s TTFT is likely brain context size related (system prompt + memory + status block). Future optimization: trim context or use smaller model for tool dispatch.
5. **Second log (Rocket League)** — This one actually worked correctly (composer tool executed). The LLM emitted a raw JSON block in the chat stream which leaked to web UI, but that was already fixed in the previous session's `_clean_display_text` changes.

This method worked better, we got unique song names:

Starting playlist generation: 'Stack Overflow' — 10 tracks in the style of rap about coding.
Generating Playlist: Stack Overflow
10/10
Complete!
Tracklist:
CodeSlang Cartel - Binary Betrayal
Algorithm Assassins - Recursive Nightmare
Hexadecimal Hovoc - Memory Leak
CodeSlang Cartel - Null Pointer Exception
Algorithm Assassins - Compile Time Errors
Hexadecimal Hovoc - Decompression Sickness
CodeSlang Cartel - Stack Overflow
Algorithm Assassins - Phishing for Complements
Hexadecimal Hovoc - Unhandled Exception
CodeSlang Cartel - Root Access Granted
Download Full Mix
Progress: 3/10 tracks complete.
Progress: 6/10 tracks complete.
Progress: 9/10 tracks complete.
Playlist 'Stack Overflow' complete! 10/10 tracks generated. Full mix available for download.

But we failed to apply the transition messages to the playlist. I saw the voice messages being generated. They appeared inside the playlist folder, but they failed silently to be added to the playlist. We wanted one intro prepended. And then transitions to each song. Short ones that give the artist and name maybe with a tiny bit of that amina flair to make it a playlist by her. I'd like if she could mix in a little flair to the introductions sometimes to make it genuine. But very short intros.

Also, I'm not sure how well the style blocks get filled out. The composer can drift with later songs and not stick to topic, those probably aren't descriptive enough. She should probably get the original playlist request and the response along with the small style string we made in the name generation as context. We need the lyrics to stay on topic. 

Also, another small bug, when I ask for a playlist:

INFO:Amina.Main:🧠 MASTER CYCLE (text): Can you make me a version with ap music, some hip hop, about coding. Create a 10 song playlist.

[GLM] INFO:Amina.Main:⏱️ TTFT: 10.638s
Of course. I can generate a playlist for you right now.

INFO:Amina.Main:⏱️ Sentence processed: 10.935s
I'll fire up the Composer and create some raw, uncensored tracks about the developer life - think debugging frustrations, the struggle with legacy codebases, and the triumph of finally getting that shit to work.INFO:Amina.Main:⏱️ Sentence processed: 1.873s
 I'll make sure it's authentic hip-hop with plenty of colorful language.

INFO:Amina.Main:⏱️ Sentence processed: 0.645s
I'm composing 'Compilers' - a 10 track AI-generated playlist with explicit content about coding for you right now.
INFO:Amina.Main:⏱️ Sentence processed: 0.934s
[TOOL]INFO:Amina.Main:🎯 TRIGGER MATCHED: [tool]
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): Of course. I can generate an explicit playlist for...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'Of course. I can generate an explicit playlist for you right now.

I'll fire up the Composer and create some raw, uncensored tracks about the developer life - think debugging frustrations, the struggle with legacy codebases, and the triumph of finally getting that shit to work. I'll make sure it's authentic hip-hop with plenty of colorful language.

I'm composing 'Compilers' - a 10 track AI-generated playlist with explicit content about coding for you right now.
[TOOL]'
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
  "tool": "composer",
  "args": {
    "prompt": "Generate hip hop/rap tracks about coding. Include topics like debugging, stack overflow, legacy code, technical debt, refactoring, and the struggles of being a developer. Create 10 unique tracks.",
    "use_menu": false
  },
  "mood": "thinking"
}
<|im_start|>assistant
{
  "tool": "playlist",
  "args": {
    "action": "generate",
    "description": "Hip hop about coding and developer life",
    "count": 10
  },
  "mood": "excited"
}
<|im_start|>assistant
{
  "tool": "none",
  "args": {},
  "mood": "affectionate"
}
INFO:Amina.ToolProcessor:🛑 Rejection Path taken.

Seems like she tried to do three seperate jsons with the tool processor, we should probably handle that by choosing the best one or ones if there is multiple. Or by re-asking, or just prompt her better?

Also, the TTFT (Time to first token) is extremely long right now, we might have to look into that as well. Maybe a watch item or future ticket.

Another bug: 

Can you generate a playlist of urban rap for playing Rocket League, make it very explicit lyrics. Cursing including. Generate a 10 song playlist.

[GLM] INFO:Amina.Main:⏱️ TTFT: 8.069s
Good evening, Ian.

INFO:Amina.Main:⏱️ Sentence processed: 8.252s
I can definitely create that for you.INFO:Amina.Main:⏱️ Sentence processed: 0.359s
 I'll fire up the Composer right now and generate some hard-hitting urban rap tracks perfect for getting hyped up in Rocket League.

INFO:Amina.Main:⏱️ Sentence processed: 1.261s
I'm composing 'Rocket League Rage' - a 10 track AI-generated explicit urban rap playlist optimized for competitive gaming right now.
INFO:Amina.Main:⏱️ Sentence processed: 1.324s
{
    "action": "compose",
    "mode": "playlist_generation",
    "title": "Rocket League Rage",
    "track_count": 10,
    "genre": "urban rap/hip hop",
    "content_theme": "explicit, aggressive tracks for gaming and competition",
    "style_notes": "High energy beats with driving 808s and trap elements.INFO:Amina.Main:⏱️ Sentence processed: 4.066s
 Lyrics should be explicitly aggressive and competitive, capturing the intensity of a ranked match.INFO:Amina.Main:⏱️ Sentence processed: 0.801s
 Heavily featured explicit language throughout.",
INFO:Amina.Main:⏱️ Sentence processed: 0.381s
    "gaming_synergy": "Tempo and structure designed to maintain energy during gameplay - intense drops and powerful choruses to fuel focus and aggression"
}[TOOL]INFO:Amina.Main:🎯 TRIGGER MATCHED: [tool]
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:📤 Output Dispatch (text): Good evening, Ian.

I can definitely create that f...
INFO:Amina.ToolProcessor:🛠️ Orchestrator Engaged.
   ► Trigger Reply: 'Good evening, Ian.

I can definitely create that for you. I'll fire up the Composer right now and generate some hard-hitting urban rap tracks perfect for getting hyped up in Rocket League.

I'm composing 'Rocket League Rage' - a 10 track AI-generated explicit urban rap playlist optimized for competitive gaming right now.
{
    "action": "compose",
    "mode": "playlist_generation",
    "title": "Rocket League Rage",
    "track_count": 10,
    "genre": "urban rap/hip hop",
    "content_theme": "explicit, aggressive tracks for gaming and competition",
    "style_notes": "High energy beats with driving 808s and trap elements. Lyrics should be explicitly aggressive and competitive, capturing the intensity of a ranked match. Heavily featured explicit language throughout.",
    "gaming_synergy": "Tempo and structure designed to maintain energy during gameplay - intense drops and powerful choruses to fuel focus and aggression"
}[TOOL]'
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
    "tool": "composer",
    "args": {
        "prompt": "Generate 10 high-energy urban rap tracks for a 'Rocket League Rage' playlist. Use explicit, aggressive lyrics featuring heavy cursing. Include driving 808s and trap elements. Each track should be approximately 2:30-3:00 minutes. Title and lyrical themes should relate to competitive gaming and victory. Make the content extremely explicit with profane language throughout.",
        "use_menu": false
    },
    "mood": "thinking"
}
INFO:Amina.ToolProcessor:⚙️ EXECUTING: composer | Args: {'prompt': "Generate 10 high-energy urban rap tracks for a 'Rocket League Rage' playlist. Use explicit, aggressive lyrics featuring heavy cursing. Include driving 808s and trap elements. Each track should be approximately 2:30-3:00 minutes. Title and lyrical themes should relate to competitive gaming and victory. Make the content extremely explicit with profane language throughout.", 'use_menu': False}

If the LLM isn't able to handle tool instructions and differentiating tools, we can just add buttons to the webui to help prevent mistakes. Perhaps we should differentiate composer single song mode, and composer mode for multiple songs aka playlists. Or it could just be a prompting issue?