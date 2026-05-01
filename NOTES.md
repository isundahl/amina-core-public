# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


- **`src/memory/memory_manager.py`** (lines 598-607): Admin omniscience loads `[Ian's Known Facts]` and `[Maia's Known Facts]` by name. These reference `PROTECTED_USERS = {"Ian", "Maia"}` which is still hardcoded in `routes/memory.py`. De-generalizing this requires a bigger refactor (PROTECTED_USERS would need to be config-driven). (DONE)

Yeah, let's use the user config file to dictate the references. We can just have an ID for each generated "family" user. 1-n. But when we are generating context for Amina like for the known facts, it should replace that ID with the name.

Implementation: Added `_family: []` list to user_registry.json default. At startup, `PROTECTED_USERS` (mutable set) and `AsyncMemoryManager.family_users` are both populated from `registry["_family"]`. Admin omniscience now loops over `family_users` instead of hardcoded names.

Note: "settings page for adding profiles" and "admin can change user PINs" are follow-on features — adding profiles via admin settings UI is a separate ticket.

- **`src/tools/story_manager.py`**: Default story templates have `"characters": "Amina, Ian"` — minor, low-risk for public fork since they're just example defaults. (DONE)

Let's put the default as Amina + user one, whatever the first profile made is. We need to make a way in settings to add a new profile probably. So you'd log in as admin and you can edit the profiles and settings.

Implementation: `plan_story()`, `_plan_chapters_single()`, `_plan_chapters_batched()`, and `_generate_chapter_text()` now accept `user` param. Route passes the logged-in user. All JSON examples use `f"Amina, {user}"` and the direct-mode system prompt uses `{user}` instead of "Ian".

- **Default registry fallback** (`main_service.py` lines 1502-1507): Still creates `{"Ian": ..., "Maia": ...}` on first run if no `user_registry.json` exists. The PIN codes are weak defaults visible in code. For public fork, these should probably use generic names. Left alone — changing default PINs is a security policy decision for Ian. (DONE)

The default registry should probably just create the default and admin user registry. I think if you can't login as the user, you'd have to log in as admin to change the PIN.

Implementation: Default fallback registry now only creates Admin + Default users (removed Ian/Maia). Added `"_family": []` field. Populate that list (via admin settings or manually) to grant users elevated memory access.