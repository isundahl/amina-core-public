# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

From you notes:

1. **Test Image Studio images** — Open Image Studio, verify past images load correctly (no auth error), verify ComfyUI button shows green/red status

This works. It even seems to prevent seeing my folder on different authentication levels so that's perfect. I put an ian folder with images and was only able to access it with my profile.

2. **Test chat image generation** — Generate an image via chat, verify it displays in the chat window

This works too. I was able to generate an image via chat and it displayed in the chat window. 


(DONE) One issue is that Amina seems to be heavily weighted to try to use tools in the chat, and even tries to use tools that aren't available. Perhaps we need to make the tool string add only when the tool is available like with the tool orchestrator:

INFO:Amina.Memory:🧠 Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The time is evening. Greet Ian warmly but briefly (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~3623 chars (~905 tokens est.)

[GLM] INFO:     127.0.0.1:49982 - "WebSocket /ws?session_token=e65e7593ecb94941b1b8371686867fff" [accepted]
INFO:     connection open
INFO:Amina.Main:⏱️ TTFT: 0.425s
Hello, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.477s
 [WATCH]INFO:Amina.Main:🎯 TRIGGER MATCHED: [watch] (hint: watch)
INFO:Amina.Main:🚀 Orchestrator task dispatched to background.
INFO:Amina.Router:Output Dispatch (text): Hello, Ian....
INFO:Amina.ToolProcessor:Orchestrator Engaged.
   > Trigger Reply: 'Hello, Ian. [WATCH]'
   > Tool Hint: watch
INFO:     connection closed
INFO:Amina.ToolProcessor:RAW TOOL OUTPUT:
Welcome back, Ian. How can I help you this evening?
ERROR:Amina.ToolProcessor:JSON Error: Expecting value: line 1 column 1 (char 0)

(DONE — dynamic prompt + settings toggle) As you can see above, she tries to call watch immediately even though vision isn't active and the prompt was just asking for a greeting. I'd like it if she could call tools autonomously, like she can start vision mode all on her own, but right now she's way too tool happy. Maybe we should make a setting that allows her to start tools or not autonomously, like a free use checkbox in our memory/settings page.

I tested the playlist studio too. It works. I kind of want dj intros for the library songs, but I guess amina would only have access to the titles and artists. I guess we can edit them after if they are bad? Can we generate the custom intros for the added library songs too? We should have the creative slider also affect the intros but allow for the regeneration of intros. So with faithful one, she'd just make default intros, then up to creative she'd make interesting intros.