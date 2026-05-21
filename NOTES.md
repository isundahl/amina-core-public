# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Amina seemed to have trouble with the journal again today? I don't what to think on this one. It seems like she went with a completely different format unless the journal is entering her thoughts. The format is fine, I guess, if it wasn't erroneously entered thinking. I'm not sure what to think about this entry. (this one was with qwen 3.6 27B NEO). (DONE — fixed 2026-05-21: three-part fix. (1) strip_llm_thinking: leading newline before "Thinking Process:" prevented ^ anchor from matching — added lstrip('\n\r ') before that regex. (2) strip_llm_thinking: JSON {…} following thinking text got stripped to \Z because lookahead only stopped at labeled headings — added \{ to the lookahead. (3) _sanitize_json: now extracts JSON by brace bounds so any remaining preamble is skipped. (4) _archive_chunk fallback removed — was storing thinking text as narrative when JSON parse failed.)

INFO:src.interface.routes.auth:Logout triggered: Executing background transition...
INFO:Amina.Main:Transitioning to BACKGROUND state...
WARNING:Amina.Memory:Journal archive JSON parse failed: Expecting value: line 1 column 1 (char 0). Raw response: Thinking Process:

1.  **Deconstruct the Transcript:**
    *   [12:42 AM] Ian: "Good evening Amina, how are you?"
    *   [12:42 AM] Amina: Notes he's late, demands straight talk ("no
INFO:Amina.Memory:New Memory Archived: Thinking Process:

1.  **Deconstruct the Transcript:**
    *   [12:42 AM] Ian: "Good evening Amina, how are you?"
    *   [12:42 AM] Amina: Notes he's late, demands straight talk ("no fluff").
    *   [12:43 AM] Ian: Planning to work on volleyball VR game before bed.
    *   [12:43 AM] Amina: Praises focus. Gives strict instructions: no doomscrolling, pick one task, complete it. Asks for report in an hour with specifics. Calls him engineer.
    *   [12:44 AM] Ia
INFO:Amina.Memory:Session consolidated: 3 turns archived to journal

Maybe we should just make the standard context 16k for all models except for when using workspace (Pi). That needs much higher context. Or once we have turboquant we can increase it. (NOTED — not implementing now; would require adding n_ctx=16384 to qwen3 and other _PARAMS_PATTERNS entries and removing it from the brain load default. Safe to do as a separate pass if you want lower VRAM usage by default. The workspace path (llama-server) is separate and already unconstrained.)