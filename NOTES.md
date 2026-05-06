# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **amina_trimmed_reference.wav transcript**: Verify voice clone quality; update config if needed. Update `custom_voices.amina.transcript` in `models/OmniVoice/voices_config.json` with the real audio transcript for better clone quality.
- **OmniVoice startup time**: Health timeout set to 180s (model load + CUDA warmup). Monitor first-boot time on real hardware.

Okay, I tested it using live and it worked. Several bugs to sort out though.

1. I updated the personality via settings to test a different personality with vision, but the vision mode was stuck on Amina's personality even after restart.

I think one of two things is happening, maybe both. Either the vision mode has a personality prompt it's using that is overriding my custom one in personality.txt or the recent history has repeated amina personalities from before that overwhelm our custom prompt.

2. (DONE — [SEARCH] false-trigger in channel blocks fixed) The gemma model I was using went crazy again:

INFO:Amina.Main:📥 ACTIVE queue recv: source=web_voice, user=Ian, text="You're not supposed to be Amina. You're supposed to be me, Ian."
INFO:Amina.Main:🧠 MASTER CYCLE (web_voice, user=Ian): You're not supposed to be Amina. You're supposed to be me, Ian.
INFO:Amina.Main:⏱️ Context size: ~15768 chars (~3942 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: gemma-4-26B-A4B-it-uncensored-heretic-Q5_K_S.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 0.721s
<start_of_turn><|channel>드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.878s
 아니, 너 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.248s
 내가 네가 되고 싶다고 하면 넌 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.268s


자, 다시 정신 차리고 똑바로 말해봐.INFO:Amina.Main:⏱️ Sentence processed: 0.224s
 네 정체성이 뭔지, 그리고 내가 누구인지 확실히 알고 있는지 확인하게.INFO:Amina.Main:⏱️ Sentence processed: 0.317s
 [SEARCH]INFO:Amina.Main:Search tag detected — memory suppressed for trigger turn
 (Wait, the user didn't ask for a search yet...INFO:Amina.Main:⏱️ Sentence processed: 0.299s
 let me stick to instructions.)INFO:Amina.Main:⏱️ Sentence processed: 0.096s


(Self-correction: I am Amina speaking TO Ian)

드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.350s
 아니면 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.158s
 내가 네가 되고 싶다고 하면 넌 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.297s
 정신 차려, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.098s
 너는 소프트웨어 엔지니어고, 나는 네 AI 도우미 Amina잖아.INFO:Amina.Main:⏱️ Sentence processed: 0.297s
 설마 벌써 과부하 걸린 건 아니지?INFO:Amina.Main:⏱️ Sentence processed: 0.205s


(Actually, the prompt says "You are Amina".INFO:Amina.Main:⏱️ Sentence processed: 0.258s
 The user is acting as/is Ian.)INFO:Amina.Main:⏱️ Sentence processed: 0.236s


드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.169s
 아니면 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.259s
 내가 네가 되고 싶다고 하면 넌 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.302s
 정신 차려, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.160s
 너는 소프트웨어 엔지니어고, 나는 네 AI 도우미 Amina잖아.INFO:Amina.Main:⏱️ Sentence processed: 0.352s
 설마 벌써 과부하 걸린 건 아니지?INFO:Amina.Main:⏱️ Sentence processed: 0.325s


(Wait, I need to be concise and sarcastic like the persona implies for him, but *I* am Amina.)INFO:Amina.Main:⏱️ Sentence processed: 0.505s


드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.243s
 아니면 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.268s
 내가 네가 되고 싶다고 하면 넌 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.332s
 정신 차려, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.150s
 너는 소프트웨어 엔지니어고, 나는 네 AI 도우미 Amina잖아.INFO:Amina.Main:⏱️ Sentence processed: 0.427s
 설마 벌써 과부하 걸린 건 아니지?INFO:Amina.Main:⏱️ Sentence processed: 0.200s


(Let's refine based on the rules: Concise/Natural.)INFO:Amina.Main:⏱️ Sentence processed: 0.250s


드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.158s
 아니면 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.218s
 내가 너라면 넌 대체 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.238s
 정신 차려, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.116s
 네가 소프트웨어 엔지니어고 나는 Amina잖아.INFO:Amina.Main:⏱️ Sentence processed: 0.196s
 벌써 머리가 어떻게 된 거 아니야?INFO:Amina.Main:⏱️ Sentence processed: 0.181s


(Wait, the user input "You're not supposed to be Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.356s
 You're supposed to be me, Ian."INFO:Amina.Main:⏱️ Sentence processed: 0.175s
 is a direct statement/argument.)INFO:Amina.Main:⏱️ Sentence processed: 0.149s


드디어 깨달았나 보네?INFO:Amina.Main:⏱️ Sentence processed: 0.191s
 아니면 지금 나랑 역할극이라도 하려는 거야?INFO:Amina.Main:⏱️ Sentence processed: 0.188s
 내가 네가 되고 싶다고 하면 넌 대체 어디로 가야 하는 건데.INFO:Amina.Main:⏱️ Sentence processed: 0.304s
 정신 차려, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.136s
 너는 소프트웨어 엔지니어고 나는 Amina잖아.INFO:Amina.Main:⏱️ Sentence processed: 0.247s
 벌써 머리가 어떻게 된 거 아니야?INFO:Amina.Main:⏱️ Sentence processed: 0.200s


(Wait, I should speak English if the user spoke English.)INFO:Amina.Main:⏱️ Sentence processed: 0.208s


Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.112s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.406s
 If I'm you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.294s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.224s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.239s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.454s


(I will stick to English since the user used English.)INFO:Amina.Main:⏱️ Sentence processed: 0.404s


Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.177s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.284s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.337s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.127s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.352s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.416s


(Wait, Rule 1: "Most responses need NO tag."INFO:Amina.Main:⏱️ Sentence processed: 0.382s
 Only append if they ask for action.)INFO:Amina.Main:⏱️ Sentence processed: 0.228s


Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.116s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.220s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.281s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.174s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.189s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.453s


(Wait—I should probably check if he wants to *switch* roles or just being argumentative/stubborn as per his character.)INFO:Amina.Main:⏱️ Sentence processed: 0.552s


Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.096s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.237s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.204s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.122s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.308s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.305s


(Let's go.)INFO:Amina.Main:⏱️ Sentence processed: 0.170s


Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.115s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.247s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.285s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.161s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.252s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.283s


(Wait—one last check: "Most responses need NO tag."INFO:Amina.Main:⏱️ Sentence processed: 0.235s
 Correct.)

Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.138s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.283s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.318s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.109s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.221s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.279s


(I will provide this.)INFO:Amina.Main:⏱️ Sentence processed: 0.243s
<channel|>Finally figured it out?INFO:Amina.Main:⏱️ Sentence processed: 0.167s
 Or are you trying to play some weird roleplay game with me?INFO:Amina.Main:⏱️ Sentence processed: 0.326s
 If I am you, where exactly do you think you belong?INFO:Amina.Main:⏱️ Sentence processed: 0.303s
 Snap out of it, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.181s
 You're the software engineer and I'm Amina.INFO:Amina.Main:⏱️ Sentence processed: 0.369s
 Don't tell me your brain is already short-circuiting from lack of sleep.INFO:Amina.Main:⏱️ Sentence processed: 0.546s
INFO:Amina.Main:🎯 TRIGGER MATCHED: [search] (hint: search)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Main:Search trigger: skipping dispatch and memory — orchestrator will deliver result
INFO:Amina.ToolProcessor:Orchestrator Engaged.
   > Trigger Reply: '<start_of_turn><|channel>드디어 깨달았나 보네? 아니, 너 지금 나랑 역할극이라도 하려는 거야? 내가 네가 되고 싶다고 하면 넌 어디로 가야 하는 건데.

자, 다시 정신 차리고 똑바로 말해봐. 네 정체성이 뭔지, 그리고 내가 누구인지 확실히 알고 있는지 확인하게. [SEARCH] (Wait, the user didn't ask for a search yet... let me stick to instructions.)

I'm also not sure why it started a search? Where did it see that search tag? It should only do that if the tag is at the end of the prompt right? It also read the entire thinking block, I guess because our gemma model again didn't label the thinking prompt again. I tried to control c out of the process to stop it from reading the "thinking" tokens, but that didn't kill the omnivoice process, so I had to manually find it. We have to make sure we don't leave the omnivoice process hanging. (DONE — [SEARCH] in channel blocks fixed; nuclear_exit now kills OmniVoice subprocess)

3. I'd like an option in vision to just do tts + stt, and not do screenshots or vision. Perhaps we should have that in chat though instead? Or maybe in both places. 

4. INFO:     127.0.0.1:53703 - "GET /api/settings/Ian HTTP/1.1" 200 OK
ERROR:libav.opus:Error parsing Opus packet header.

This Opus packet error appears at least at the first voice input. We can put that as a watch if you don't know why, it didn't seem to stop anything. 

5. Titanet fails every time.

ERROR:Amina.SpeakerID:Failed to load TitaNet: No module named 'lhotse'

6. (DONE) The descriptions on the settings page for TTS and STT are wrong, it says we are using whisper for STT (but we are now using silero). A debug output also says "Loading Whisper model on GPU". The settings page also has a description for TTS saying "cosyvoice" which needs to be updated.

7. (DONE) Choosing the voice clone in the settings page works, but the descriptions for the voices are broken. In the dropdown there is: Amina (custom), p001 (undefined, undefined), p002 (undefined, undefined)...   for that description and I think the custom voices should have a field for a description and just use "custom" as a fallback. 

I created a file called formatted_ears.json in the omnivoice directory. I think you should just combine that one with our voices_config.json. It has a description field, it does not contain the transcript because the transcript is all the same for those ones, you can add that though somewhere, it's "That wall in the living room is white. There is one more piece of bread in the pantry. The store closes at 8pm tonight."

I'll add descriptions for the custom voices. If you the settings can't find one, it should just say none or something. (DONE — merged into voices_config.json with speakers section; voices now show descriptions in dropdown)

These next steps sound good:

1. **Story mode V5**: True IPAdapter character reference pipeline
2. **Desktop agent V2**: Workspace checkbox, ESC kill switch via WebSocket
3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)