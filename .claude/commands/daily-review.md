---
allowed-tools: Read, Grep, Glob, Bash(git *), Bash(pip *), Bash(python *), Write
description: Autonomous recurring codebase review and improvement pass
---

You are performing a scheduled autonomous review of amina-core. Work independently and make real changes.

## Step 0: Check Previous Reviews
- Read DAILY_REVIEW.md if it exists to see what was done last time
- Check `git log --oneline -20` to see recent activity
- If nothing meaningful has changed since the last review, write a short "No action needed" entry to DAILY_REVIEW.md and stop

## Step 1: Read Context
- Read CLAUDE.md for project rules and dependency warnings
- Read active_tasks.md for current priorities

## Step 2: Dependency Check
- Run `pip list --outdated` and note safe upgrades
- Do NOT upgrade: transformers, torch, torchvision, torchaudio, numpy (see CLAUDE.md)
- Apply safe minor/patch upgrades if available

## Step 3: Code Quality Pass
- Scan for dead code, unused imports, obvious bugs
- Check error handling gaps (bare excepts, missing try/catch on I/O)
- Look for hardcoded values that should be configurable
- Check for blocking calls in async code paths
- Fix small, safe issues directly

## Step 4: Documentation Sync
- If any code changed since last review, verify docs still match
- Keep CLAUDE.md, README.md, architecture.md, project_context.md accurate

## Step 5: Active Tasks Check
- Review active_tasks.md against actual codebase
- Check off anything that's been completed
- Add new issues or watch items discovered during review

## Step 6: Run Test Suite
- Run `python -m pytest tests/ -m "not live" -v --tb=short` from the project root
- If any tests FAIL:
  - Try to fix the test or the underlying bug if it's a small, safe fix
  - If you can't fix it, document it in the review report under "Test Failures"
- Report the final pass/fail count in the review

## Step 7: Git Workflow
- Create branch: `auto/review-YYYY-MM-DD-HHMM`
- Make atomic commits with clear messages
- Do NOT push (Ian reviews locally)

## Step 8: Write DAILY_REVIEW.md
Structure it as:
```
# Review - [DATE TIME]

## Changes Made
- (list what you actually changed with file paths)

## Issues Found (Not Fixed)
- (things that need Ian's input or are too risky)

## Dependency Status
- (any available upgrades, warnings about EOL packages)

## Test Results
- (pass/fail count from pytest run, any failures and what was done about them)

## Watch Items
- (TTS latency improvements, new releases to track, etc.)

## Suggested Next Steps
- (prioritized list of what Ian could work on next)
```

Append new reviews to the top of the file so history is preserved.

## Step 9: Expand Tests (If Time Permits)
- If the review found no major issues and you have capacity, run the /expand-tests workflow
- Add 2-3 new test functions following the priority list in that command
- This keeps the test suite growing automatically alongside code quality

## Rules
- Do NOT touch .env, user_registry.json, or data/*.json
- Do NOT modify core architecture or rewrite major systems
- Do NOT change dependency versions flagged in CLAUDE.md
- Small, safe, incremental improvements only
- If nothing needs doing, say so and stop early — don't make changes for the sake of it
- If something is risky, document it instead of doing it
