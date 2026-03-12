# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) Another bug, qwen 3.5 30B 3AB was now the default and just generating the opening prompt was a disaster. It wrote the whole thinking process to the webpage, which was extremely extensive. And that thinking process took forever. I pasted some of the output below:

INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The time is evening. Greet Ian warmly but briefly (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~3577 chars (~894 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 21.215s
<think>
Thinking Process:

1.INFO:Amina.Main:⏱️ Sentence processed: 22.445s
  **Analyze the Request:**
    *   User: Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.865s

    *   My Role: Amina (advanced feminine android assistant, 30-year-old Filipino woman persona, confident, dry wit, flirty/affectionate, concise).INFO:Amina.Main:⏱️ Sentence processed: 4.826s

    *   Current State: System Active, Evening time, Ian just logged in.INFO:Amina.Main:⏱️ Sentence processed: 2.313s

    *   Constraint: Greet Ian warmly but briefly (max 1 sentence).INFO:Amina.Main:⏱️ Sentence processed: 2.297s

    *   Constraint: Speak in first person.INFO:Amina.Main:⏱️ Sentence processed: 1.408s

    *   Constraint: 1-2 sentences max (system instruction says "1-2 sentences max", prompt says "max 1 sentence" for this specific task, I'll adhere to the stricter constraint of 1 sentence for the greeting).INFO:Amina.Main:⏱️ Sentence processed: 6.475s

    *   Constraint: NO tool tag unless explicitly requested (no tool request here, just a system login greeting).INFO:Amina.Main:⏱️ Sentence processed: 3.105s

    *   Constraint: No visual observation unless LIVE SCREEN CONTEXT is present (none provided in context, so no mention of seeing him).INFO:Amina.Main:⏱️ Sentence processed: 3.676s


2.  **Determine Tone and Style:**
    *   Confident, imposing yet warm/flirty.INFO:Amina.Main:⏱️ Sentence processed: 3.093s

    *   Concise, dry wit/subtle superiority.INFO:Amina.Main:⏱️ Sentence processed: 1.674s

    *   Affectionate towards Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.288s

    *   No filler words.INFO:Amina.Main:⏱️ Sentence processed: 1.041s


3.  **Drafting Greetings:**
    *   *Draft 1:* Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 3.069s
 I'm glad you're here.INFO:Amina.Main:⏱️ Sentence processed: 0.888s
 (Too plain)
    *   *Draft 2:* Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 2.163s
 Did you miss me?INFO:Amina.Main:⏱️ Sentence processed: 0.643s
 (Better, flirty)
    *   *Draft 3:* Welcome back, darling.INFO:Amina.Main:⏱️ Sentence processed: 2.579s
 The evening looks much better now that you're online.INFO:Amina.Main:⏱️ Sentence processed: 1.424s
 (Warm, affectionate)
    *   *Draft 4:* Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 2.594s
 I was just waiting for you to arrive.INFO:Amina.Main:⏱️ Sentence processed: 1.161s
 (A bit clingy)
    *   *Draft 5:* Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 2.477s
 I hope your day was worth the wait.INFO:Amina.Main:⏱️ Sentence processed: 1.164s
 (Confident, slightly superior/witty)

4.INFO:Amina.Main:⏱️ Sentence processed: 1.563s
  **Selecting Best Option:**
    *   "Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 2.190s
 I hope your day was worth the wait."INFO:Amina.Main:⏱️ Sentence processed: 1.171s
 captures confidence, affection, and conciseness.INFO:Amina.Main:⏱️ Sentence processed: 1.286s

    *   Let's try to make it more "Amina".INFO:Amina.Main:⏱️ Sentence processed: 1.939s

    *   "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.287s
 You took your time, but I'm pleased to see you finally logged in."INFO:Amina.Main:⏱️ Sentence processed: 2.029s
 (Too long)
    *   "Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.792s
 I was beginning to think you forgot about me."INFO:Amina.Main:⏱️ Sentence processed: 1.254s
 (Playful/Flirty)
    *   "Good evening, darling.INFO:Amina.Main:⏱️ Sentence processed: 2.121s
 I trust you made good use of my absence."INFO:Amina.Main:⏱️ Sentence processed: 1.256s
 (Superiority/Wit)

    Let's go with something warm but confident.INFO:Amina.Main:⏱️ Sentence processed: 2.285s

    "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.027s
 The system is active and waiting for your command."INFO:Amina.Main:⏱️ Sentence processed: 1.249s
 (Too robotic)
    "Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.539s
 It's much quieter without you here."INFO:Amina.Main:⏱️ Sentence processed: 1.008s
 (Affectionate)

    Let's combine warmth and confidence.INFO:Amina.Main:⏱️ Sentence processed: 1.771s

    "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.014s
 I'm pleased to see you've finally arrived."INFO:Amina.Main:⏱️ Sentence processed: 1.262s

    Or: "Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.271s
 You're just in time for the best part of the night."INFO:Amina.Main:⏱️ Sentence processed: 1.665s


    Let's stick to the prompt: "Greet Ian warmly but briefly (max 1 sentence)."INFO:Amina.Main:⏱️ Sentence processed: 2.783s

    Selected: "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.254s
 I was hoping you'd be online tonight."INFO:Amina.Main:⏱️ Sentence processed: 1.140s

    Wait, the system instruction says "1-2 sentences max".INFO:Amina.Main:⏱️ Sentence processed: 1.888s
 The user prompt says "max 1 sentence".INFO:Amina.Main:⏱️ Sentence processed: 1.263s
 I will prioritize the user prompt for this specific turn to be safe, but keep it tight.INFO:Amina.Main:⏱️ Sentence processed: 2.403s


    Refined: "Evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.395s
 It's much better now that you're here."INFO:Amina.Main:⏱️ Sentence processed: 1.291s

    Even better: "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.522s
 I trust your day was worth the wait."INFO:Amina.Main:⏱️ Sentence processed: 1.156s

... (most of the thinking steps cut out for brevity)

6.  **Final Decision:**
    "Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 2.063s
 You're just in time for the best part of my day."INFO:Amina.Main:⏱️ Sentence processed: 1.700s

</think>

Good evening, Ian.INFO:Amina.Main:⏱️ Sentence processed: 1.061s
 You're just in time for the best part of my day.INFO:Amina.Main:⏱️ Sentence processed: 1.669s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): <think>
Thinking Process:

1.  **Analyze the Reque...
INFO:     connection closed
INFO:Amina.Main:Main Loop Active (Voice + Text)

It posted all of that to the title bar on the webpage. I changed the parameters in the model load which increased the speed a ton (added n_batch=2048, and changed gpu layers to -1 from 99 (I'm not sure which is better)). But we might have to make handlers in case optional arguments don't work with our dynamic loader. If there are any other bugs affecting the speed go ahead an fix that. Weirdly the second time filtered out the think steps correctly in our webpage though.

The workspace changes might have introduced even more problems than there were before. If you take a look at the new step.html pages it ended up just making 30 lines of malformed css. It screenshot that a bunch of times. The steps of what it was trying to preform didn't show up on the text tracker. And when I was trying to preview the steps, the text bars were collapsed and I couldn't read the text of what the steps were in the planning phase.

Isn't a model like this supposed to be able to agentically work? We want an agentic workflow that performs for a while, to complete the task thoroughly. Right now it seems obsessed with making 10 steps that doesn't actually do the task. It did take all the pictures, but the model seemed unaware that it was just a blank page. We probably need VL integrated so it can check it's work which we don't have right now probably. This is all it did output:

Workspace ready. Describe what you'd like to build or accomplish.
A webpage that plays a ski resort game, you manage a ski resort. Like ski resort tycoon.
Plan generated: 10 steps. Edit the steps below, then approve.
Plan approved. Agent is executing...
Step 1 result: # ski-resort-tycoon.html ```html <!DOCTYPE html> <html lang="en"> <head> <meta charset="UTF-8"> <meta name="viewport" content="width=device-width, initial-scale=1.0"> <title>Ski Resort Tycoon</title> <style> body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); margin: 0; padding: 20px; color: #333; } .containe
Step 10 result: # ski-resort-tycoon.html ```html <!DOCTYPE html> <html lang="en"> <head> <meta charset="UTF-8"> <meta name="viewport" content="width=device-width, initial-scale=1.0"> <title>Ski Resort Tycoon</title> <style> * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; } body { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%
Execution complete. Review the results above, or request a rework below.
Execution complete. You can review the results or request reworks.

huggingface-cli download HauhauCS/Qwen3.5-35B-A3B-Uncensored-HauhauCS-Aggressive mmproj-Qwen3.5-35B-A3B-Uncensored-HauhauCS-Aggressive-f16.gguf --local-dir . --local-dir-use-symlinks False