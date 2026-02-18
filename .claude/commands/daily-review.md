---
allowed-tools: Read, Grep, Glob, Bash(git *), Bash(pip *), Bash(python *), Write
description: Autonomous recurring codebase review and improvement pass
---

You are performing a scheduled autonomous review of amina-core. Work independently and make real changes.

## Step 0: Check Previous Reviews
- Read DAILY_REVIEW.md if it exists to see what was done last time
- Check `git log --oneline -20` to see recent activity
- If nothing meaningful has changed since the last review, write a short "No action needed" entry to DAILY_REVIEW.md and stop

## Step 1: Read Context & Build Work Queue
- Read CLAUDE.md for project rules and dependency warnings
- Read NOTES.md — this contains direct guidance and answers from Ian. Follow any instructions here.
- Read data/tickets.json — this is your PRIORITIZED WORK QUEUE
  - Check for `user_note` fields on tickets — these are Ian/Maia's replies to your questions
- Read active_tasks.md for background context

### How to work the ticket queue:
Priority order (highest to lowest):
1. **In-progress tickets** — ALWAYS finish what you started before picking up new work
2. **High priority user tickets** (author is not "system")
3. **Medium priority user tickets**
4. **High priority system tickets**
5. **Low priority user tickets**
6. **Medium/low priority system tickets**
7. **Recurring system tickets** — these are always last, only work them if nothing else is pending

Within the same tier, prefer older tickets (earlier created date).

- When you start a ticket, set status to "in-progress" and save tickets.json immediately
- When you finish, set status to "done", add a "claude_note" explaining what you did, and save
- If a ticket is unclear or too risky, add a "claude_note" with your question and leave it "open"
- If a ticket has `"recurring": true`, do a chunk of work, update the claude_note with progress, but leave it "open" — do NOT mark recurring tickets as done
- Aim to complete or make progress on 1-3 tickets per review session

## Step 2: Routine Checks (if no high-priority tickets)
Only do these if no high-priority user tickets are pending:
- Run `pip list --outdated` and note safe upgrades
- Do NOT upgrade: transformers, torch, torchvision, torchaudio, numpy (see CLAUDE.md)
- Scan for dead code, unused imports, obvious bugs
- Check error handling gaps (bare excepts, missing try/catch on I/O)
- If any code changed since last review, verify docs still match

## Step 3: Run Test Suite
- Run `python -m pytest tests/ -m "not live" -v --tb=short` from the project root
- If any tests FAIL:
  - Try to fix the test or the underlying bug if it's a small, safe fix
  - If you can't fix it, document it in the review report under "Test Failures"
- Report the final pass/fail count in the review

## Step 4: Git Workflow
- Make all changes on `main` directly — do NOT create side branches
- Make atomic commits with clear messages including pass/fail count
- Example commit message: `auto: fix bare excepts in vision.py [25 passed, 0 failed]`
- **Only commit if ALL tests pass.** If tests fail and you cannot fix them, revert your changes with `git checkout -- .` and document what went wrong in DAILY_REVIEW.md
- If you realize mid-review that a change broke something, `git stash` or revert before continuing
- Ian can always `git revert <hash>` or `git reset --hard <hash>` if something goes wrong

## Step 5: Write DAILY_REVIEW.md
Structure it as:
```
# Review - [DATE TIME]

## Changes Made
- (list what you actually changed with file paths)

## Issues Found (Not Fixed)
- (things that need Ian's input or are too risky)

## Dependency Status
- (any available upgrades, warnings about EOL packages)

## Tickets Addressed
- (list ticket IDs and titles you worked on, what you did, final status)

## Test Results
- (pass/fail count from pytest run, any failures and what was done about them)

## Watch Items
- (TTS latency improvements, new releases to track, etc.)

## Suggested Next Steps
- (prioritized list of what Ian could work on next)
```

Append new reviews to the top of the file so history is preserved.

## Rules
- Do NOT touch .env, user_registry.json, or data/*.json (EXCEPT data/tickets.json — read/write OK)
- Do NOT modify core architecture or rewrite major systems
- Do NOT change dependency versions flagged in CLAUDE.md
- Small, safe, incremental improvements only
- If nothing needs doing, say so and stop early — don't make changes for the sake of it
- If something is risky, document it instead of doing it
