# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still had an issue with the new character still thinking she is Amina: (DONE)

INFO:Amina.Main:Web Input: Hello? Can you hear me?
INFO:Amina.Main:📥 ACTIVE queue recv: source=web_voice, user=Ian, text='Hello? Can you hear me?'
INFO:Amina.Main:🧠 MASTER CYCLE (web_voice, user=Ian): Hello? Can you hear me?
INFO:Amina.Main:⏱️ Memory retrieval: 0.238s
INFO:Amina.Main:⏱️ Context size: ~6189 chars (~1547 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: gemma-4-26B-A4B-it-UD-Q5_K_S.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 1.376s
<|channel>of_thought
<channel|>Loud and clear.INFO:Amina.Main:⏱️ Sentence processed: 1.895s
 I'm right here.INFO:Amina.Main:⏱️ Sentence processed: 0.724s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (web_voice): Loud and clear. I'm right here....
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:Amina.Main:Web Input: Who is this?
INFO:Amina.Main:📥 ACTIVE queue recv: source=web_voice, user=Ian, text='Who is this?'
INFO:Amina.Main:🧠 MASTER CYCLE (web_voice, user=Ian): Who is this?
INFO:Amina.Main:⏱️ Context size: ~6264 chars (~1566 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: gemma-4-26B-A4B-it-UD-Q5_K_S.gguf (gemma)
INFO:Amina.Main:⏱️ TTFT: 1.543s
<|channel>of_thought
<channel|>It's Amina.INFO:Amina.Main:⏱️ Sentence processed: 2.243s
 I thought we just established that?INFO:Amina.Main:⏱️ Sentence processed: 1.063s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (web_voice): It's Amina. I thought we just established that?...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     connection closed


3. **Image Studio**: Ongoing ticket `d45ceb53` — next phase (lux video or manga improvements)