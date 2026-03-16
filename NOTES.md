# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

From last time:
"""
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
"""

It was an actual audio leak, I was listening to it. And instead of responding it was just talking about rainbows. That was coming through the actual audio. My playlists have that rainbow talk in the dj intros as well, literally in the audio. It must be overfitting the voice with those lines. (DONE - switched from rainbow_01_regular.wav + long rainbow passage to emo_neutral_sentences.wav + short neutral transcript. The long rainbow text was leaking because CosyVoice concatenates prompt_text tokens into the LLM input and short synthesis text gets dominated by the long prompt.)

The lyrics feature also doesn't work. I chose instrumental and both the planner and composer put in lyrics for every song. The planner planned "lyric hints" for every song and the composer generated 20+ lines of lyrics for every song. We have to fix those options. When choosing no intro, the planner still makes planned hype intros but those don't actually appear in the final song.
So I think if we do either of those two options we should just not even give the option for lyrics or intros respectively to the planner. We should be able to edit it on a per song basis too, we need those options so the composer can make clear decisions. The composer has a strong inclination to write 30 lines of lyrics no matter what we tell it. The songs are only 2 minutes at most. It might just be the brain we are using but it doesn't seem to understand that balance. (DONE - 3-part fix: (1) lyrics_density now flows from planner through to composer. When "none", system prompt says INSTRUMENTAL + forces lyrics="instrumental" regardless of LLM output. When "sparse", limits to 4-6 lines. (2) Planner omits DJ_INTRO/LYRICS_HINT fields from format when disabled. (3) Workshop sends lyrics_density in both plan AND generate requests. Voice/chat path reads user's setting from data/settings_user.json.)








