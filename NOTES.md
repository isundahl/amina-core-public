# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Issues Found (Not Fixed)

- **llama-server not auto-started**: pi requires `llama-server` running on port 8080 before it can work. Ian will need to launch llama-server separately (or we could add a management endpoint later). The terminal shows pi's own error message if the server isn't up.
- **No auto-reconnect**: If the pi process dies (e.g. llama-server down), the WebSocket closes and the user sees a "session ended" message. A reconnect button would be a nice V2 addition.

Let's address these two issues. First we need a splash page. The splash page should use the saved settings for our agentic models and llama server specific settings. So in our model settings file we need agentic settings as well for llama server. So first you need to pick the model. Then you need to pick where it is working. Let's confine it to a sandbox or across our amina core files, agent md files for each directory we want to assign. Then we can have a skill assignment option or any other options pi provides. So if we have additional skills or anything else we want to add to the PI system prompt for the session. 

Then it'll launch the llama server and the pi workspace with these settings and the correct model. 

Let's also add that reconnect button. (DONE — Workspace V8 2026-04-24: splash/config page with model picker + scope + notes, llama-server auto-launch, reconnect button on disconnect)

I also want to resurrect the vision skill and the live render ability from the original workspace (could be V3 if there isn't time in V2). 

The vision skill will allow the model to look at the graphical interface if there is one to add to the information / debugging of the GUI. So if it is developing something that has a GUI, it will allow it to iterate the appearance. 

The live render will allow a demo of the the script or page live from the workspace after agent steps so I can manually test the code while in workspace mode. (V3 TODO — deferred)

I asked Gemini about the --instructions CLI flag:

The pi agent does not support an --instructions CLI flag. It relies entirely on a strict, file-based hierarchy to maintain its minimal footprint.

Here is exactly how you should pass your session notes for Amina:

1. The Context Files (AGENTS.md or CLAUDE.md)
pi automatically detects and concatenates AGENTS.md or CLAUDE.md files, starting from your current directory up to your global ~/.pi/agent/ folder. Just drop the notes directly into your existing amina-core\CLAUDE.md.

2. System Prompt Overrides
If the notes are structural directives (e.g., specific rules for Qwen 3.6), you can append them to the agent's core system prompt. Create a .pi/APPEND_SYSTEM.md or .pi/SYSTEM.md file in your project root.

3. In-Session Context Shaping
If you need to pass instructions mid-session on how the agent should summarize its memory when approaching token limits, use the TUI command /compact [your custom instructions].

It seemed like the agent was using the CLAUDE.md file you use when I tried it the first time. For sandbox mode, we probably don't want it using that one. That should be for like amina-core mode. (DONE — _resolve_scope now seeds AGENTS.md in data/sandbox/ on first use so sandbox sessions have their own context. The api/workspace/agent-md endpoint also writes to AGENTS.md now instead of AGENT.md. pi still concatenates files up the tree so root CLAUDE.md is also appended — this is an inherent pi limitation; sandbox AGENTS.md acts as the primary context.)