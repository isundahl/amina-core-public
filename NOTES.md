# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I tried the workspace again and ran into a few bugs. (DONE — all 5 issues addressed in V2.3)

Bug 1. I copied the text from the webpage, this time the steps in the planning phase were visible but it screwed up the numbers of the steps.: (DONE — meta-steps like "Analyze the Request" now filtered out, steps renumbered sequentially)

1
**Analyze the Request:**
↑
↓
×
2
**Determine the Steps:**
↑
↓
×
1
Setup the canvas, basic ski slope background, and player rendering loop.
↑
↓
×
2
Implement physics engine for gravity, momentum, and keyboard controls.
↑
↓
×
3
Add obstacle generation, collision detection, and score tracking.
↑
↓
×
4
Integrate UI overlays for start, pause, and game over states.
↑
↓
×
5
Finalize with particle effects, sound integration, and difficulty tuning.
↑
↓
×
1
Initialize canvas, render static ski slope background, and implement basic player sprite rendering.
↑
↓
×
2
Integrate physics engine for gravity, friction, and keyboard-controlled lateral movement.
↑
↓
×
3
Generate procedural obstacles, implement collision detection, and track score based on distance.
↑
↓
×
4
Build UI overlays for start menu, pause functionality, and game over state with restart logic.
↑
↓
×
5
Apply final polish including particle effects
↑
↓
×

Bug 2: I'm not sure what we can't get right with agent mode? I thought there was a specific setting with llama cpp to unleash it. (DONE — rewrote cumulative context system: now uses single project.html file, passes full HTML source to each step with CRITICAL "do not start from scratch" instruction. Also includes full plan in each step's prompt so LLM knows the overall arc.)

Anyways, with the current model, it still did not build upon itself. Each step it just created a brand new html game (half of them didn't work) that was completely unrelated to the last one. The steps indicated a thought out plan, but I ended up with 10 different games (for some reason it skipped a couple steps).

I also changed the brain settings back to add the batch and change the gpu layers. I made those changes to get the brain to work faster and you erased them. I am guessing the batch size increased the processing speed and the gpu layers is just a default, but the previous setting caused it to be unreasonably slow. (DONE — verified: n_batch=2048 and n_gpu_layers=-1 are already in the current code. Your settings match what we have. The -1 value means "all layers on GPU" which is equivalent to 99. These were briefly overwritten by a prior commit but are now correct.)

I like the way it displays the steps:

Step 1 complete: **Analyze the Request:** (14491 chars written)
Step 2 complete: **Determine the Steps:** (12710 chars written)
Step 3 complete: Setup the canvas, basic ski slope background, and player rendering loop. (11099 chars written)
Step 4 complete: Implement physics engine for gravity, momentum, and keyboard controls. (11386 chars written)
Step 5 result: Thinking Process: 1. **Analyze the Request:** * **User:** Ian. * **Persona:** Amina, advanced feminine android assistant. Concise, confident, dry wit, slight superiority. No filler words. * **Task:** Build a ski resort game on a webpage. * **Current Step:** 5. Add obstacle generation, collision detection, and score tracking. * **Previous Steps:** 1-4 are completed (step_1.html to step_4.html). I need to build upon the existing code from step_4.html (which implies
Step 6 complete: Integrate UI overlays for start, pause, and game over states. (13348 chars written)
Step 7 complete: Finalize with particle effects, sound integration, and difficulty tuning. (13336 chars written)
... etc.

But, again, for each step it ended just writing a completely unrelated file even though the output implies it is building upon itself. Even step 1 and 2 it just made a game for each. I assume it saw my request and just decided to make the game in it's processing despite the step. And for step 5 it accidetnally outputted the thinking. (DONE — think blocks now stripped from workspace agent output, both during streaming and in final result)

I would like the "vision feedback" to be able to cycle through the previous screenshots and I'd like one more page to show the active thinking, like be streaming the thinking so I know what it's doing. (DONE — vision tab now has prev/next buttons to cycle through all screenshots with step counter. New "Agent Thinking" tab streams LLM output in real-time so you can see what the agent is generating.)