"""Workspace V6 routes — extracted from server.py lines 2182-3049."""

import re
import os
import asyncio
import datetime
import logging

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()

# Active workspace sessions: {user: {"plan": [...], "task": asyncio.Task, "state": str}}
_workspace_sessions = {}


@router.get("/api/workspace/preflight")
async def api_workspace_preflight(request: Request):
    """Get workspace pre-flight info: current brain model, active services, agentic models."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    models = _srv.list_brain_models()
    agentic_models = [m for m in models if m.get("agentic")]
    settings = _srv._load_user_settings(caller)
    current_model = settings.get("brain_model", _srv._DEFAULT_SETTINGS["brain_model"])
    current_is_agentic = _srv._is_agentic(current_model)

    # List active services that could be deloaded
    active_services = []
    if _srv._deps:
        for svc_name, dep_key in [("composer", "composer"), ("image_gen", "image_gen"),
                                    ("vision", "vision"), ("personaplex", "personaplex")]:
            if _srv._deps.get(dep_key):
                active_services.append(svc_name)
        # Voice (TTS + CosyVoice server)
        router_dep = _srv._deps.get('router')
        if router_dep and router_dep.tts:
            active_services.append("voice")
        # Microphone (whisper/parakeet STT)
        mic = _srv._deps.get('mic')
        if mic:
            active_services.append("mic")

    return {
        "current_model": current_model,
        "current_is_agentic": current_is_agentic,
        "agentic_models": agentic_models,
        "active_services": active_services,
    }


@router.post("/api/workspace/deload")
async def api_workspace_deload(request: Request):
    """Deload specified services to free VRAM for workspace mode.

    Body: {"services": ["composer", "image_gen", ...]}
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}

    data = await request.json()
    services = data.get("services", [])
    svc_mgr = _srv._deps.get("service_manager")
    if not svc_mgr:
        return {"error": "Service manager not available"}

    deloaded = []
    for svc in services:
        try:
            await svc_mgr.manage_service(svc, "stop", "text")
            deloaded.append(svc)
        except Exception as e:
            logger.warning(f"Failed to deload {svc}: {e}")

    return {"deloaded": deloaded}


@router.post("/api/workspace/plan")
async def api_workspace_plan(request: Request):
    """Ask the brain to create an execution plan for a workspace task.

    Body: {"task": "description of what to build/do"}
    Returns: {"plan": [{"step": 1, "description": "...", "status": "pending"}, ...]}
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get("brain")
    if not brain:
        return {"error": "Brain not available"}

    data = await request.json()
    task_desc = data.get("task", "").strip()
    if not task_desc:
        return {"error": "Task description required"}

    plan_prompt = [{"role": "system", "content": f"""Create a numbered execution plan for this task. Output ONLY the plan steps.

Task: {task_desc}

RULES:
- 3-7 steps. Each step is a FUNCTIONAL MILESTONE with real output.
- Each step should produce working, testable code. Combine related work (e.g. layout + styling + logic in one step).
- Format: NUMBER. ACTION_VERB rest of description
- Start each step with a verb: Create, Add, Implement, Build, Design, Polish
- You can create ANY file types: HTML, CSS, JS, JSON, Python, config files, data files, etc.
- FORBIDDEN: Do NOT output preamble, analysis, persona text, thinking, or meta-commentary.

WRONG:
1. Adopt the Persona
2. Analyze the request

CORRECT:
1. Create the core game engine with HTML layout, CSS styling, and basic game loop
2. Add player controls, collision detection, and scoring system
3. Implement game state management with JSON config and save/load
4. Add UI elements: menus, score display, game over screen, and restart
5. Polish: animations, difficulty tuning, and final testing"""}]

    try:
        raw = await brain.chat_text(plan_prompt)
        steps = []
        for line in raw.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            # Parse "1. Description" or "1) Description"
            match = re.match(r'^(\d+)[.\)]\s*(.+)', line)
            if match:
                desc = match.group(2).strip()
                # Strip bold markdown (LLM wraps meta-steps in **bold**)
                desc = re.sub(r'\*\*(.+?)\*\*', r'\1', desc)
                desc = desc.strip().rstrip(':')
                # Filter out meta-steps (LLM outputs preamble like "Adopt the Persona" before the real plan)
                desc_lower = desc.lower()
                _META_STEP_KEYWORDS = [
                    "analyze the request", "determine the steps", "understand the task",
                    "review the requirements", "adopt the persona", "drafting the steps",
                    "plan the approach", "assess the situation", "identify the requirements",
                    "break down the task", "outline the approach", "think about",
                    "consider the", "evaluate the", "prepare the plan",
                ]
                if any(meta in desc_lower for meta in _META_STEP_KEYWORDS):
                    continue
                steps.append({
                    "step": len(steps) + 1,  # Sequential numbering regardless of LLM output
                    "description": desc,
                    "status": "pending",
                })
        if not steps:
            return {"error": "Could not parse plan. Raw output: " + raw[:200]}

        # Store the plan for this user's workspace session
        _workspace_sessions[caller] = {
            "task": task_desc,
            "plan": steps,
            "state": "planned",
            "agent_task": None,
        }

        return {"plan": steps, "task": task_desc}
    except Exception as e:
        return {"error": str(e)}


@router.post("/api/workspace/approve")
async def api_workspace_approve(request: Request):
    """Approve the current plan and start execution.

    Body: {"plan": [...]} (optional, to allow edits before approval)
    Returns: {"status": "executing"}
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace plan"}

    data = await request.json()
    # Allow edited plan to replace the original
    if "plan" in data and data["plan"]:
        session["plan"] = data["plan"]

    session["state"] = "executing"

    # Launch the agent execution loop
    agent_task = asyncio.create_task(
        _run_workspace_agent(caller, session)
    )
    session["agent_task"] = agent_task

    return {"status": "executing", "steps": len(session["plan"])}


@router.post("/api/workspace/stop")
async def api_workspace_stop(request: Request):
    """Stop the currently running workspace agent."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace session"}

    task = session.get("agent_task")
    if task and not task.done():
        task.cancel()
        session["state"] = "stopped"
        await _srv.push_agent_state("idle", "Agent stopped by user.", caller)

    return {"status": "stopped"}


@router.post("/api/workspace/rework")
async def api_workspace_rework(request: Request):
    """Request a rework on the current workspace result.

    Body: {"feedback": "what to change"}
    Appends a rework step and restarts the agent.
    """
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get("brain")
    if not brain:
        return {"error": "Brain not available"}

    session = _workspace_sessions.get(caller)
    if not session:
        return {"error": "No active workspace session"}

    data = await request.json()
    feedback = data.get("feedback", "").strip()
    if not feedback:
        return {"error": "Feedback required"}

    # Add rework step to plan
    next_step = max((s["step"] for s in session["plan"]), default=0) + 1
    session["plan"].append({
        "step": next_step,
        "description": f"REWORK: {feedback}",
        "status": "pending",
    })
    session["state"] = "executing"

    # Relaunch agent for the new step
    old_task = session.get("agent_task")
    if old_task and not old_task.done():
        old_task.cancel()

    agent_task = asyncio.create_task(
        _run_workspace_agent(caller, session)
    )
    session["agent_task"] = agent_task

    return {"status": "reworking", "step": next_step}


_cached_libraries: str = ""


def _dispatch_tool(cmd: str, args: str, raw_result: str, match_end: int,
                   sandbox, project_files: dict) -> str:
    """Execute a single workspace tool call. Returns a result string.

    Shared between the main tool-calling loop and the fix retry path.
    Synchronous tools only — async tools (run) return a sentinel.
    """
    if cmd == "read_file":
        content = sandbox.read_file(args)
        if content is not None:
            return f"--- RESULT: read_file {args} ---\n{content}"
        return f"--- RESULT: read_file {args} ---\nFile not found: {args}"

    elif cmd == "search":
        matches = sandbox.search_files(args)
        if matches:
            lines = [f"{r['file']}:{r['line']}: {r['text']}" for r in matches]
            return f"--- RESULT: search {args} ---\n" + "\n".join(lines)
        return f"--- RESULT: search {args} ---\nNo matches found."

    elif cmd == "append_file":
        tool_end = match_end
        next_marker = raw_result.find("\n---", tool_end)
        append_content = raw_result[tool_end:next_marker].strip() if next_marker > tool_end else raw_result[tool_end:].strip()
        fence_m = re.search(r'```(?:\w+)?\s*\n(.*?)```', append_content, re.DOTALL)
        if fence_m:
            append_content = fence_m.group(1)
        if append_content:
            sandbox.append_file(args, append_content + "\n")
            project_files[args] = (project_files.get(args, "") + append_content + "\n")
            return f"--- RESULT: append_file {args} ---\nAppended {len(append_content)} chars."
        return f"--- RESULT: append_file {args} ---\nNo content to append."

    elif cmd == "edit_file":
        tool_end = match_end
        next_marker_pos = raw_result.find("\n--- TOOL:", tool_end)
        next_file_pos = raw_result.find("\n--- FILE:", tool_end)
        boundaries = [p for p in [next_marker_pos, next_file_pos] if p > tool_end]
        edit_block = raw_result[tool_end:min(boundaries)] if boundaries else raw_result[tool_end:]
        old_match = re.search(r'<<<OLD\s*\n(.*?)>>>', edit_block, re.DOTALL)
        new_match = re.search(r'<<<NEW\s*\n(.*?)>>>', edit_block, re.DOTALL)
        if old_match and new_match:
            old_text = old_match.group(1).rstrip('\n')
            new_text = new_match.group(1).rstrip('\n')
            ok, msg = sandbox.edit_file(args, old_text, new_text)
            if ok:
                updated = sandbox.read_file(args)
                if updated is not None:
                    project_files[args] = updated
            return f"--- RESULT: edit_file {args} ---\n{msg}"
        return f"--- RESULT: edit_file {args} ---\nInvalid format. Use <<<OLD ... >>> <<<NEW ... >>> blocks."

    elif cmd == "delete_file":
        ok = sandbox.delete_file(args)
        if ok and args in project_files:
            del project_files[args]
        return f"--- RESULT: delete_file {args} ---\n{'Deleted.' if ok else 'File not found.'}"

    elif cmd == "note":
        notes_file = "AGENT_NOTES.md"
        existing = sandbox.read_file(notes_file) or ""
        timestamp = datetime.datetime.now().strftime("%H:%M")
        new_note = f"\n- [{timestamp}] {args}" if existing else f"# Agent Notes\n\n- [{timestamp}] {args}"
        sandbox.write_file(notes_file, existing + new_note)
        return f"--- RESULT: note ---\nNote saved to AGENT_NOTES.md."

    elif cmd == "diff":
        current = sandbox.read_file(args)
        if current is not None:
            prev_content = project_files.get(args, "")
            if prev_content:
                import difflib
                old_lines = prev_content.splitlines(keepends=True)
                new_lines = current.splitlines(keepends=True)
                diff_lines = list(difflib.unified_diff(old_lines, new_lines, fromfile=f"prev/{args}", tofile=f"current/{args}"))
                diff_text = "".join(diff_lines) if diff_lines else "(no changes)"
            else:
                diff_text = f"(new file — no previous version of {args})"
            return f"--- RESULT: diff {args} ---\n{diff_text}"
        return f"--- RESULT: diff {args} ---\nFile not found: {args}"

    # 'run' needs async — return sentinel
    elif cmd == "run":
        return "__ASYNC_RUN__"

    return f"--- RESULT: {cmd} ---\nUnknown tool: {cmd}"


def _get_available_libraries() -> str:
    """Return a brief summary of available Python libraries in the venv for the workspace agent prompt."""
    global _cached_libraries
    if _cached_libraries:
        return _cached_libraries
    # Key libraries the agent might want to use
    notable = [
        "numpy", "pandas", "matplotlib", "pillow", "requests", "aiohttp",
        "fastapi", "flask", "jinja2", "pydantic", "beautifulsoup4", "lxml",
        "scipy", "scikit-learn", "plotly", "seaborn", "sympy", "networkx",
        "pygame", "yt-dlp", "ffmpeg-python", "playwright",
    ]
    available = []
    for lib in notable:
        try:
            __import__(lib.replace("-", "_").split("[")[0])
            available.append(lib)
        except ImportError:
            pass
    if available:
        _cached_libraries = "\nAVAILABLE PYTHON LIBRARIES (installed in venv): " + ", ".join(available)
    else:
        _cached_libraries = ""
    return _cached_libraries


async def _run_workspace_agent(user: str, session: dict):
    """Execute workspace plan steps sequentially using the brain LLM.

    For each step:
    1. Ask the brain to generate code/content for the step
    2. Write it to the sandbox project folder
    3. Render + screenshot if HTML
    4. Push state updates to the workspace UI
    5. Update PROJECT.md with progress
    """
    brain = _srv._deps.get("brain")
    if not brain:
        await _srv.push_agent_state("idle", "Brain not available.", user)
        return

    task_desc = session.get("task", "")
    plan = session["plan"]

    # Create a project folder inside the sandbox
    # Slug the task description for the folder name
    project_slug = re.sub(r'[^\w\s-]', '', task_desc[:50]).strip().lower()
    project_slug = re.sub(r'[\s]+', '-', project_slug) or "project"
    project_dir = f"data/sandbox/{project_slug}"

    sandbox = None
    try:
        from src.tools.sandbox_manager import SandboxManager
        sandbox = SandboxManager(base_dir=project_dir)
    except Exception as e:
        logger.error(f"Workspace: sandbox init failed: {e}")
        await _srv.push_agent_state("idle", f"Sandbox error: {e}", user)
        return

    # Write PROJECT.md — the agent's context file
    plan_text_for_md = "\n".join(f"- [ ] Step {s['step']}: {s['description']}" for s in plan)
    project_md = f"""# {task_desc}

## Goal
{task_desc}

## Plan
{plan_text_for_md}

## Completed Steps
(none yet)

## Files
- (none yet — files will be created as steps are completed)
"""
    sandbox.write_file("PROJECT.md", project_md)
    session["project_dir"] = project_dir

    completed_work = []  # Track what we've done so far
    # Track ALL project file contents so each step builds on the full project
    project_files = {}  # {filename: content} — cumulative state of all project files
    project_html = ""  # Cumulative HTML content (primary HTML file)

    for step_data in plan:
        if step_data["status"] == "completed":
            completed_work.append(f"Step {step_data['step']}: {step_data['description']} (DONE)")
            continue
        if session["state"] == "stopped":
            break

        step_num = step_data["step"]
        step_desc = step_data["description"]

        # Update UI state
        step_data["status"] = "in_progress"
        await _srv.push_agent_state("active", f"Step {step_num}: {step_desc}", user)

        plan_text = "\n".join(
            f"{'[x]' if s['status'] == 'completed' else '[ ]' if s['status'] == 'pending' else '[>]'} {s['step']}. {s['description']}"
            for s in plan
        )
        await _srv.push_agent_plan(plan_text, user)

        # Read PROJECT.md + AGENT_NOTES.md for agent context
        project_md_path = sandbox.base_dir / "PROJECT.md"
        project_context = ""
        if project_md_path.exists():
            project_context = project_md_path.read_text(encoding="utf-8")
        agent_notes_path = sandbox.base_dir / "AGENT_NOTES.md"
        if agent_notes_path.exists():
            project_context += "\n\n" + agent_notes_path.read_text(encoding="utf-8")

        # Build file listing for context
        all_files = sandbox.list_files()
        file_listing = "\n".join(f"- {f}" for f in all_files) if all_files else "(no files yet)"

        # Build the execution prompt with cumulative HTML context
        context = "\n".join(completed_work) if completed_work else "(First step — no previous work)"

        # Include ALL current project files so the LLM builds on them
        html_context = ""
        if project_files:
            # Build context with all file contents
            total_chars = sum(len(v) for v in project_files.values())
            if total_chars < 24000:
                file_sections = []
                for fname, fcontent in project_files.items():
                    ext = fname.rsplit('.', 1)[-1] if '.' in fname else 'text'
                    file_sections.append(f"--- {fname} ---\n```{ext}\n{fcontent}\n```")
                all_files_text = "\n\n".join(file_sections)
                html_context = f"""

CURRENT PROJECT FILES (you MUST keep all existing code and ADD to it):
{all_files_text}

CRITICAL: When outputting files, include the ENTIRE contents of each file you modify (with your additions). Do NOT start from scratch. Do NOT remove any existing functionality. If a file does not need changes for this step, you do NOT need to output it."""
            else:
                html_context = f"""

The current project has {len(project_files)} files totaling {total_chars} characters. It contains all previous steps' work.
You MUST build on the existing code. Do NOT start from scratch. Only output files that need changes."""

        # Build error context from previous steps
        error_context = ""
        prev_errors = session.get("_last_errors", [])
        if prev_errors:
            error_context = f"\n\nERRORS FROM PREVIOUS STEP (fix these!):\n" + "\n".join(prev_errors[:10])

        exec_prompt = [{"role": "system", "content": f"""You are an autonomous coding agent with tool access. You write real, working code. You do NOT plan — that is already done.

PROJECT CONTEXT:
{project_context}

FILES IN PROJECT:
{file_listing}

CURRENT STEP: {step_num}. {step_desc}{html_context}{error_context}

TOOLS — you can call tools BEFORE writing files by outputting tool commands:
  --- TOOL: read_file <filename> ---
  Read a specific project file to inspect its current contents.

  --- TOOL: search <pattern> ---
  Search all project files for a text pattern. Returns matching lines.

  --- TOOL: delete_file <filename> ---
  Delete a file from the project.

  --- TOOL: diff <filename> ---
  Show unified diff of current file vs the version from the previous step.

  --- TOOL: note <text> ---
  Write a note to AGENT_NOTES.md (persistent across steps). Use this to track decisions, known issues, or direction changes.

  --- TOOL: append_file <filename> ---
  Append content to an existing file (content follows on next lines until next --- marker or end).
  Use this for large files — write the file in chunks instead of one massive write_file.

  --- TOOL: edit_file <filename> ---
  Make a targeted edit to an existing file using search-and-replace. Format:
  --- TOOL: edit_file <filename> ---
  <<<OLD
  exact text to find (must appear exactly once)
  >>>
  <<<NEW
  replacement text
  >>>
  Use this for small fixes (closing brackets, typos, adding a few lines) instead of rewriting entire files.

  --- TOOL: run <filename.py> ---
  Execute a Python script and get stdout/stderr output. Use this to test your code.
  You can also run inline code: --- TOOL: run python -c "print('hello')" ---

After tool commands, STOP output. You will receive the tool results and can then continue with more tools or file output.

SANDBOX & ARCHITECTURE — You have full control over directory structure.
DO NOT put all your logic into a single monolithic file (like one giant app.js). Separate concerns into distinct, focused files.
Example of a good modular structure:
  --- FILE: index.html ---
  --- FILE: style.css ---
  --- FILE: src/core/engine.js ---
  --- FILE: src/entities/guestAI.js ---
  --- FILE: src/systems/weather.js ---
Parent directories are created automatically.
{_get_available_libraries()}

FILE LINKING — when creating multi-file projects, use relative paths for links:
  <link rel="stylesheet" href="styles.css">
  <script src="app.js"></script>
  <img src="assets/logo.png">
All files live in the same sandbox directory, so relative paths work correctly.
NEVER use absolute paths (e.g. /styles.css) — they will fail. Always use relative paths.
Every CSS/JS file referenced in HTML MUST be output using --- FILE: filename --- markers.

OUTPUT RULES:
1. You may start with tool calls to inspect the project, then write files.
2. For NEW files, use file markers:
   --- FILE: index.html ---
   (file content here)
   --- FILE: styles.css ---
   (file content here)
3. You can create ANY file type: .html, .css, .js, .json, .py, .lua, .glsl, .csv, .txt, .md, config files, data files, etc.
4. {"This is step 1 — create the initial project files." if not project_files else "CRITICAL: You CANNOT overwrite existing files with --- FILE: markers. The system will REJECT any --- FILE: for a file that already exists. To modify existing files, use edit_file (for targeted changes) or delete_file then --- FILE: (for full rewrites). Prefer edit_file — it is faster and preserves working code."}
5. Write substantial, functional code — not placeholders or comments saying 'add later'.
6. Your job is to WRITE CODE for this step. Do NOT re-plan or list what you will do — just do it.
7. MODULARITY: Keep individual files under 300 lines. If a file is getting too large, break it apart into separate files.
8. TARGETED EDITS: For changes to existing files, you MUST use edit_file. The --- FILE: marker only works for NEW files. This prevents accidental loss of working code.
9. STEP DISCIPLINE: Only implement what THIS step describes. Do NOT try to implement the entire project in one step.
"""}]

        try:
            # --- Tool-calling loop: agent can invoke tools, get results, and continue ---
            MAX_TOOL_ROUNDS = 5  # Prevent infinite tool loops
            tool_round = 0
            result = ""

            while tool_round <= MAX_TOOL_ROUNDS:
                # Stream the LLM output so the user can see real-time thinking
                result_tokens = []
                in_think_block = False
                await _srv.broadcast_event({"type": "agent_thinking", "token": "", "clear": True}, user)
                try:
                    async for token in brain.stream_chat(exec_prompt, inject_persona=False, max_tokens=32768, temperature=0.6):
                        result_tokens.append(token)
                        token_lower = token.lower()
                        if '<think' in token_lower:
                            in_think_block = True
                            continue
                        if '</think' in token_lower:
                            in_think_block = False
                            continue
                        if not in_think_block:
                            await _srv.broadcast_event({"type": "agent_thinking", "token": token}, user)
                except Exception as stream_err:
                    err_msg = str(stream_err)
                    if "eval" in err_msg.lower() or "decode" in err_msg.lower() or "batch" in err_msg.lower():
                        logger.error(f"Workspace step {step_num}: KV cache exhausted — {err_msg}")
                        await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num}: Context too large for model. Reduce project complexity or use a model with larger context."}, user)
                        step_data["status"] = "pending"
                        session["state"] = "stopped"
                        await _srv.push_agent_state("idle", "Stopped: model context exhausted.", user)
                        return
                    raise

                raw_result = "".join(result_tokens).strip()

                # Strip think blocks
                raw_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', raw_result, flags=re.DOTALL | re.IGNORECASE)
                raw_result = re.sub(r'</?think(?:ing)?>', '', raw_result, flags=re.IGNORECASE)
                raw_result = raw_result.strip()

                # Check for tool calls (--- TOOL: command args ---)
                tool_pattern = re.compile(r'^---\s*TOOL:\s*(\w+)\s*(.*?)\s*---\s*$', re.MULTILINE)
                tool_matches = list(tool_pattern.finditer(raw_result))

                if not tool_matches or tool_round >= MAX_TOOL_ROUNDS:
                    # No tools — this is the final output with file content
                    result = raw_result
                    break

                # Execute tool calls and build results
                tool_results = []
                for m in tool_matches:
                    cmd = m.group(1).lower()
                    args = m.group(2).strip()

                    tr = _dispatch_tool(cmd, args, raw_result, m.end(), sandbox, project_files)
                    if tr == "__ASYNC_RUN__":
                        # Handle async 'run' tool
                        inline_match = re.match(r'^python[3]?\s+-c\s+["\'](.+)["\']$', args, re.DOTALL)
                        if inline_match:
                            inline_code = inline_match.group(1)
                            tmp_name = "_inline_exec.py"
                            sandbox.write_file(tmp_name, inline_code)
                            try:
                                output = await sandbox.run_python_script(tmp_name)
                                tool_results.append(f"--- RESULT: run {args} ---\n{output[:2000]}")
                            except Exception as run_err:
                                tool_results.append(f"--- RESULT: run {args} ---\nExecution error: {run_err}")
                            finally:
                                sandbox.delete_file(tmp_name)
                        elif args.endswith('.py'):
                            try:
                                output = await sandbox.run_python_script(args)
                                tool_results.append(f"--- RESULT: run {args} ---\n{output[:2000]}")
                            except Exception as run_err:
                                tool_results.append(f"--- RESULT: run {args} ---\nExecution error: {run_err}")
                        else:
                            tool_results.append(f"--- RESULT: run {args} ---\nOnly .py files can be executed. Use: run script.py or run python -c \"code\"")
                    else:
                        tool_results.append(tr)

                    logger.info(f"Workspace tool: {cmd} {args}")

                await _srv.broadcast_event({"type": "chat", "text": f"Agent used {len(tool_matches)} tool(s)..."}, user)

                # Feed tool results back as assistant output + tool results for next turn
                exec_prompt.append({"role": "assistant", "content": raw_result})
                exec_prompt.append({"role": "user", "content": "TOOL RESULTS:\n" + "\n\n".join(tool_results) + "\n\nNow continue with your file output (--- FILE: markers) or more tool calls."})
                tool_round += 1

            # Strip markdown fences if the LLM wraps output in them
            fence_match = re.search(r'```(?:html|css|javascript|js|python|py)?\s*\n(.*?)```', result, re.DOTALL)
            if fence_match:
                result = fence_match.group(1).strip()
            elif result.startswith("```"):
                lines = result.split("\n")
                lines = lines[1:]  # Remove first line (```html etc)
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                result = "\n".join(lines)

            # Check for multi-file output (--- FILE: path --- markers)
            file_blocks = re.split(r'^---\s*FILE:\s*(.+?)\s*---\s*$', result, flags=re.MULTILINE)
            step_errors = []  # Track console errors for PROJECT.md

            if len(file_blocks) >= 3:
                # Multi-file output: file_blocks = [preamble, name1, content1, name2, content2, ...]
                files_written = []
                html_file = None
                files_rejected = []
                for i in range(1, len(file_blocks), 2):
                    fname = file_blocks[i].strip()
                    fcontent = file_blocks[i + 1].strip() if i + 1 < len(file_blocks) else ""
                    # Strip markdown fences from individual file content
                    fence_match = re.search(r'```(?:\w+)?\s*\n(.*?)```', fcontent, re.DOTALL)
                    if fence_match:
                        fcontent = fence_match.group(1).strip()
                    # Block overwrites of existing project files — agent must use edit_file or delete_file first
                    if fname in project_files and fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                        logger.warning(f"Workspace: blocked overwrite of existing file '{fname}' — use edit_file or delete_file + write_file")
                        files_rejected.append(fname)
                        continue
                    sandbox.write_file(fname, fcontent)
                    files_written.append(fname)
                    # Track ALL files for cumulative context
                    if fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                        project_files[fname] = fcontent
                    if fname.endswith(('.html', '.htm')):
                        html_file = fname
                        project_html = fcontent

                if files_rejected:
                    reject_msg = f"BLOCKED: Tried to overwrite {', '.join(files_rejected)}. Use edit_file for modifications or delete_file before rewriting."
                    await _srv.broadcast_event({"type": "chat", "text": reject_msg}, user)

                # Render the HTML file if one was written
                if html_file:
                    try:
                        screenshot, console_errors = await sandbox.render_and_screenshot(html_file)
                        if screenshot:
                            await _srv.push_agent_vision(f"{project_slug}/{os.path.basename(screenshot)}", user)
                        if console_errors:
                            step_errors = console_errors
                            logger.warning(f"Workspace step {step_num}: {len(console_errors)} console errors")
                    except Exception as e:
                        logger.warning(f"Workspace: render failed for step {step_num}: {e}")

                    await _srv.push_render_subpage(
                        f"/sandbox/{project_slug}/{html_file}",
                        sandbox.read_file(html_file) or "",
                        user,
                    )

                    # Auto-retry: if console errors found, give agent one chance to fix them
                    if step_errors and not session.get("_retry_used"):
                        session["_retry_used"] = True
                        await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num}: {len(step_errors)} console errors detected — agent retrying fix..."}, user)
                        fix_prompt = exec_prompt.copy()
                        fix_prompt.append({"role": "assistant", "content": result})
                        error_text = "\n".join(step_errors[:10])
                        fix_prompt.append({"role": "user", "content": f"CONSOLE ERRORS after rendering:\n{error_text}\n\nDIAGNOSIS: If the error is 'Unexpected end of input', 'SyntaxError', or missing closing brackets/braces, your previous output was likely truncated mid-file. To fix this:\n1. Use --- TOOL: read_file <filename> --- to see the truncated file\n2. Use --- TOOL: edit_file <filename> --- to fix the specific issue (e.g., add missing closing brackets)\nIMPORTANT: You CANNOT use --- FILE: markers for files that already exist. The system will reject overwrites. You MUST use edit_file for all modifications."})

                        # Fix retry also supports tool calls (edit_file, read_file, etc.)
                        fix_tool_rounds = 0
                        MAX_FIX_ROUNDS = 3
                        fix_result = ""
                        while fix_tool_rounds <= MAX_FIX_ROUNDS:
                            fix_tokens = []
                            try:
                                async for token in brain.stream_chat(fix_prompt, inject_persona=False, max_tokens=32768, temperature=0.6):
                                    fix_tokens.append(token)
                            except Exception as fix_err:
                                logger.warning(f"Workspace fix retry stream error: {fix_err}")
                                break
                            fix_result = "".join(fix_tokens).strip()
                            fix_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', fix_result, flags=re.DOTALL | re.IGNORECASE)
                            fix_result = fix_result.strip()

                            # Check for tool calls
                            fix_tool_matches = list(tool_pattern.finditer(fix_result))
                            if not fix_tool_matches or fix_tool_rounds >= MAX_FIX_ROUNDS:
                                break

                            fix_tool_results = []
                            for ftm in fix_tool_matches:
                                fcmd = ftm.group(1).lower()
                                fargs = ftm.group(2).strip()
                                ftr = _dispatch_tool(fcmd, fargs, fix_result, ftm.end(), sandbox, project_files)
                                if ftr == "__ASYNC_RUN__":
                                    ftr = f"--- RESULT: run {fargs} ---\nRun not available in fix retry."
                                fix_tool_results.append(ftr)
                                logger.info(f"Workspace fix tool: {fcmd} {fargs}")

                            fix_prompt.append({"role": "assistant", "content": fix_result})
                            fix_prompt.append({"role": "user", "content": "TOOL RESULTS:\n" + "\n\n".join(fix_tool_results) + "\n\nContinue with more tool calls or file output."})
                            fix_tool_rounds += 1

                        # Process any FILE markers in fix output (new files only)
                        fix_blocks = re.split(r'^---\s*FILE:\s*(.+?)\s*---\s*$', fix_result, flags=re.MULTILINE)
                        if len(fix_blocks) >= 3:
                            for i in range(1, len(fix_blocks), 2):
                                fname = fix_blocks[i].strip()
                                fcontent = fix_blocks[i + 1].strip() if i + 1 < len(fix_blocks) else ""
                                fence_m = re.search(r'```(?:\w+)?\s*\n(.*?)```', fcontent, re.DOTALL)
                                if fence_m:
                                    fcontent = fence_m.group(1).strip()
                                if fname in project_files and fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                                    logger.warning(f"Workspace fix: blocked overwrite of '{fname}'")
                                    continue
                                sandbox.write_file(fname, fcontent)
                                if fname != "PROJECT.md" and fname != "AGENT_NOTES.md":
                                    project_files[fname] = fcontent
                                if fname.endswith(('.html', '.htm')):
                                    html_file = fname

                        # Re-render after fix (even if no FILE markers — edit_file may have changed files)
                        try:
                            screenshot2, errors2 = await sandbox.render_and_screenshot(html_file)
                            if screenshot2:
                                await _srv.push_agent_vision(f"{project_slug}/{os.path.basename(screenshot2)}", user)
                            step_errors = errors2
                        except Exception:
                            pass
                        await _srv.push_render_subpage(
                            f"/sandbox/{project_slug}/{html_file}",
                            sandbox.read_file(html_file) or "",
                            user,
                        )
                        error_after = f" ({len(step_errors)} errors remain)" if step_errors else " (errors fixed!)"
                        await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num} auto-fix applied{error_after}"}, user)
                    else:
                        session.pop("_retry_used", None)

                # Store errors so next step can see them
                session["_last_errors"] = step_errors

                completed_work.append(f"Step {step_num}: {step_desc} (DONE) — wrote {', '.join(files_written)}")
                error_summary = f" ({len(step_errors)} console errors)" if step_errors else ""
                await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num} complete: {step_desc} (wrote {len(files_written)} files: {', '.join(files_written)}){error_summary}"}, user)

            else:
                # Single-file output — original behavior
                is_html = result.strip().lower().startswith(("<!doctype", "<html", "<div", "<head", "<style"))
                is_python = result.strip().startswith(("import ", "from ", "def ", "class ", "#!"))

                if is_html:
                    # Write to a single project file
                    filename = "project.html"
                    if filename in project_files:
                        logger.warning(f"Workspace: blocked overwrite of '{filename}' via raw HTML output — agent should use edit_file")
                        await _srv.broadcast_event({"type": "chat", "text": f"BLOCKED: Cannot overwrite {filename}. Use edit_file for modifications."}, user)
                        completed_work.append(f"Step {step_num}: {step_desc} (BLOCKED — tried to overwrite {filename})")
                        step_data["status"] = "completed"
                        continue
                    sandbox.write_file(filename, result)
                    project_html = result  # Update cumulative state
                    project_files[filename] = result  # Track for context

                    # Render, screenshot, and capture console errors
                    try:
                        screenshot, console_errors = await sandbox.render_and_screenshot(filename)
                        if screenshot:
                            await _srv.push_agent_vision(f"{project_slug}/{os.path.basename(screenshot)}", user)
                        if console_errors:
                            step_errors = console_errors
                    except Exception as e:
                        logger.warning(f"Workspace: render failed for step {step_num}: {e}")

                    session["_last_errors"] = step_errors

                    # Push rendered HTML to live render tab
                    await _srv.push_render_subpage(f"/sandbox/{project_slug}/{filename}", result, user)
                    error_summary = f" ({len(step_errors)} console errors)" if step_errors else ""
                    completed_work.append(f"Step {step_num}: {step_desc} (DONE)")
                    await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num} complete: {step_desc} ({len(result)} chars written){error_summary}"}, user)

                elif is_python:
                    filename = "main.py"
                    if filename in project_files:
                        logger.warning(f"Workspace: blocked overwrite of '{filename}' via raw Python output — agent should use edit_file")
                        await _srv.broadcast_event({"type": "chat", "text": f"BLOCKED: Cannot overwrite {filename}. Use edit_file for modifications."}, user)
                        completed_work.append(f"Step {step_num}: {step_desc} (BLOCKED — tried to overwrite {filename})")
                        step_data["status"] = "completed"
                        continue
                    sandbox.write_file(filename, result)
                    project_files[filename] = result
                    # Execute the script
                    await _srv.push_agent_state("testing", f"Running {filename}...", user)
                    try:
                        output = await sandbox.run_python_script(filename)
                        await _srv.push_agent_plan(
                            plan_text + f"\n\n--- Output from {filename} ---\n{output[:1000]}",
                            user
                        )
                        completed_work.append(f"Step {step_num}: {step_desc} (DONE)\nOutput: {output[:200]}")
                    except Exception as e:
                        completed_work.append(f"Step {step_num}: {step_desc} (ERROR) -> {e}")

                else:
                    # Generic text output — clean think blocks before display
                    clean_result = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', result, flags=re.DOTALL | re.IGNORECASE)
                    clean_result = clean_result.strip()
                    completed_work.append(f"Step {step_num}: {step_desc} (DONE)\nResult: {clean_result[:200]}")
                    await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num} result: {clean_result[:500]}"}, user)

            step_data["status"] = "completed"

            # Update PROJECT.md with progress
            completed_steps_md = "\n".join(
                f"- [x] Step {s['step']}: {s['description']}" if s['status'] == 'completed'
                else f"- [ ] Step {s['step']}: {s['description']}"
                for s in plan
            )
            # List all project files (excluding step snapshots)
            current_files = sandbox.list_files()
            files_section = "\n".join(
                f"- {f}" for f in current_files
            ) or "- (no files yet)"
            # Include unresolved console errors in PROJECT.md
            errors_section = ""
            if step_errors:
                errors_section = f"\n## Known Issues\n" + "\n".join(f"- {e}" for e in step_errors[:10])

            updated_md = f"""# {task_desc}

## Goal
{task_desc}

## Plan
{completed_steps_md}

## Completed Steps
{chr(10).join(completed_work)}

## Files
{files_section}
{errors_section}
"""
            sandbox.write_file("PROJECT.md", updated_md)

        except asyncio.CancelledError:
            step_data["status"] = "pending"
            session["state"] = "stopped"
            await _srv.push_agent_state("idle", "Agent cancelled.", user)
            return
        except Exception as e:
            step_data["status"] = "pending"
            logger.error(f"Workspace step {step_num} failed: {e}")
            await _srv.push_agent_state("idle", f"Step {step_num} failed: {e}", user)
            await _srv.broadcast_event({"type": "chat", "text": f"Step {step_num} error: {e}"}, user)
            return

    # All steps completed
    session["state"] = "complete"
    plan_text = "\n".join(
        f"[x] {s['step']}. {s['description']}" for s in plan
    )
    await _srv.push_agent_plan(plan_text, user)
    await _srv.push_agent_state("complete", "All steps completed. Review the results.", user)
    await _srv.broadcast_event({"type": "chat", "text": "Execution complete. You can review the results or request reworks."}, user)
