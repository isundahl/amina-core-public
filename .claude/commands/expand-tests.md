---
allowed-tools: Read, Grep, Glob, Bash(git *), Bash(pip *), Bash(python *), Write
description: Review and improve test coverage — ensure tests catch regressions for changed code
---

You are reviewing and improving amina-core's test suite. Your goal is to ensure the tests catch real bugs when code changes — not to inflate test count.

## Step 0: Understand What Changed
- Read CLAUDE.md (especially the Testing section)
- Run `git log --oneline -10` to see what source files changed recently
- Run `python -m pytest tests/ -m "not live" -v --tb=short` to see current status
- Read existing test files to understand what's already covered

## Step 1: Find Coverage Gaps
Look for source files that changed recently but whose tests don't cover the changes. Also check for:

### HIGH PRIORITY (write these first across multiple runs)
1. **Smoke / acceptance test** (`tests/test_smoke.py`) — fast sanity check that all core modules import without crashing. This should be the first test file you create if it doesn't exist.
2. **Service manager tests** (`tests/test_service_manager.py`) — mock deps/router, test enable/disable/activation parsing, test that stopping a missing service doesn't crash, test access code updates
3. **Orchestrator tests** (`tests/test_orchestrator.py`) — test `build_dynamic_prompt()` generates correct prompts based on available deps, test `sanitize_json()` with messy LLM output, test tool routing logic
4. **Output router tests** (`tests/test_router.py`) — test dispatch routes to correct output, test mode switching, test that empty text is ignored
5. **TTS engine tests** (`tests/test_tts.py`) — mock the Qwen3TTSModel, test queue mechanics, test speak_stream/flush/is_playing logic

### MEDIUM PRIORITY (after high priority has decent coverage)
6. **LLM client tests** (`tests/test_llm_client.py`) — mock llama_cpp, test streaming, test grammar loading
7. **Expand existing tests** — add edge cases to scheduler, memory, websearch, microphone tests

### LOW PRIORITY (nice to have)
8. **End-to-end flow tests** — full cycle: input → brain → tool dispatch → output
9. **Error resilience tests** — what happens when every component throws

## Step 2: Write the Tests
Rules for every test you write:
- Import patterns: `from unittest.mock import MagicMock, AsyncMock, patch`
- Mock ALL hardware: GPU, microphone, camera, speakers, network, Docker
- Mock ALL heavy models: Whisper, Silero, Qwen3-TTS, llama-cpp
- Use `@pytest.mark.asyncio` for async tests
- Use `tmp_path` or `temp_data_dir` fixture for any file I/O
- Use `@pytest.mark.live` + `AMINA_LIVE_TESTS=1` gate for anything needing real hardware
- Each test should be focused: one behavior per test function
- Test names should read as specifications: `test_stop_missing_service_doesnt_crash`
- Add a module docstring to each new test file explaining what it covers

## Step 3: Run and Verify
- Run `python -m pytest tests/ -m "not live" -v --tb=short`
- ALL tests must pass (both new and existing)
- If a new test fails, fix it before committing
- If an existing test fails, investigate and fix if safe (document if not)

## Step 4: Commit
- Create branch: `auto/tests-YYYY-MM-DD-HHMM`
- Commit message format: `test: add [file] — [what's covered]`
- Include pass/fail summary in commit message body
- Example: `test: add test_service_manager — enable/disable/activation parsing (17 passed, 0 failed)`

## Step 5: Update Coverage Notes
- Append a short entry to the top of DAILY_REVIEW.md noting what tests were added
- List any untested areas you noticed for the next run

## Rules
- 2-3 new test functions per run, no more. Quality over quantity.
- Every test must pass. Do not commit failing tests.
- Do not modify source code — only tests. If you find a bug, document it.
- Do not create tests that depend on network, GPU, or real hardware unless marked `@pytest.mark.live`
- Read the actual source file before writing tests for it — match real signatures and behavior
- Use the venv Python: the project's venv at `venv\Scripts\python.exe` has all dependencies
