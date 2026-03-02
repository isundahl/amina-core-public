---
allowed-tools: Read, Grep, Glob, Bash(git *), Bash(pip *), Bash(python *), Write
description: First-run task - audit and update all project documentation
---

You are performing an initial documentation audit of amina-core. The docs are significantly outdated. Your job is to make them accurate.

## Tasks

1. **Read CLAUDE.md** for current ground truth about the project.

2. **Scan the actual codebase thoroughly:**
   - Read every .py file in src/ (not __pycache__)
   - Note actual imports, class names, function signatures
   - Note actual dependencies from the installed venv (run `pip list`)
   - Map the real file structure

3. **Update README.md:**
   - Fix Python version (3.13, not 3.10+)
   - Fix TTS section (Qwen3-TTS via qwen_tts package, not the old import path)
   - Fix any references to old architecture
   - Keep the tone and style consistent with existing README
   - Remove the old "Qwen3 TTS Engine - Implementation Details" section if outdated
   - Add accurate installation steps for current setup (nightly torch cu130, etc.)

4. **Update src/architecture.md:**
   - Verify data flow matches actual code
   - Fix any wrong file paths or class names
   - Update the Fast Pass schema if it has changed

5. **Update src/project_context.md:**
   - Fix tech stack (Python 3.13, Silero VAD not webrtcvad, qwen_tts package, etc.)
   - Fix file structure to match reality
   - Fix critical implementation notes to match current TTS setup

6. **Update active_tasks.md:**
   - Check off tasks that are actually done (vision.py exists, vision_watcher.py exists)
   - Add new known issues (TTS latency, dependency fragility)
   - Add watch items (vLLM-Omni, flash-attn for Blackwell)

7. **Update src/requirements.txt:**
   - Run `pip list` and compare against what's actually needed
   - Replace kokoro-onnx with qwen-tts
   - Add missing dependencies
   - Keep the commented sections and organization style

8. **Git workflow:**
   - Create branch: `auto/docs-audit-initial`
   - Commit each file update separately with clear messages
   - Do NOT push

9. **Write DAILY_REVIEW.md** summarizing everything you changed and anything you noticed but didn't fix.

## Rules
- Do NOT touch .env, user_registry.json, or data/*.json
- Do NOT modify any Python source code in this pass (docs only)
- Be accurate - if you're unsure about something, note it rather than guessing
- Keep existing doc style/tone, just fix the facts
