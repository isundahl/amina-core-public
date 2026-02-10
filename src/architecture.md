# Architecture & Coding Standards

## Core Principles
1. **Non-Blocking I/O:** The Main Loop (`execute_brain_cycle`) must never block. All File I/O (Memory/Schedule) and Network calls (Email/Ollama) must use `await` or run in a thread executor.
2. **Dependency Injection:** Tools and Memory Managers accept the `Brain` or `Router` as arguments. Do not hardcode global instances inside classes.
3. **Optimistic UI:** If the Brain generates a reply alongside a tool call, speak the reply immediately (Fast Pass) while the tool runs in the background.

## Data Flow
1. **Input Sources:**
   * **Voice:** `microphone.py` -> `listen_loop_sync` -> `execute_brain_cycle`
   * **Scheduler:** `scheduler_heartbeat` -> `execute_brain_cycle`
   * **Email:** `email_heartbeat` -> `execute_brain_cycle`
2. **Context Injection:** `memory_manager.py` builds context (Profile Facts + Journal Search + Recent History) and injects it into the System Prompt.
3. **Decision (Fast Pass):** `llm_client.py` returns a JSON plan:
   * `tool`: "none" | "schedule" | "search" | "music"
   * `reply`: Immediate text to speak.
4. **Output Routing:** `router.py` directs the `reply` to:
   * `tts_engine.py` (if Source=Voice)
   * `email_interface.py` (if Source=Email)
   * `server.py` (UI Cards)

## Memory Architecture (Tri-Store)
1.  **Short-Term:** Last 10-15 turns held in RAM/`recent.json`.
2.  **Episodic (Journal):** Old turns are summarized into narrative "Diary Entries" and appended to `journal.json`. Retrieved via keyword search.
3.  **Semantic (Profile):** Hard facts (Names, Preferences) extracted via Conflict-Resolution prompting and stored in `profile.json`.

## The "Fast Pass" Schema
The Brain (LLM) outputs JSON logic. All System Prompts must request this format:

```json
{
  "tool": "schedule",      // "search", "email", "none"
  "args": {                // Arguments for the tool
    "subject": "Meeting",
    "time": "5pm"
  },
  "reply": "I have scheduled your meeting." // Spoken immediately
}```

