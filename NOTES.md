# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Issues Found (Not Fixed)

The encryption step on log out + decryption on log in never happens. I set the setting to do it too. Logging in and out doesn't seem to active or deactivate anything besides putting the password screen back on (the main page only though). You can still reach subpages even if it's supposed to be locked. (DONE — 3 bugs fixed: 1. encryption key was looking for wrong registry format, 2. logout endpoint wasn't calling transition_to_background, 3. tickets.html and story_studio.html were missing state redirect. See daily review for details.)

Also we want all the user data in the user folder. Like an images, videos, stories, and profile information all in different folders inside the users folder. And then that entire folder is encrypted upon shutdown or logout. (IN-PROGRESS — encryption fixed, user media consolidation still TODO)

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB.

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

Yes, do that. (DONE — consolidated test_personaplex.py from ~900 to ~430 lines, parameterized. More files to do.)

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure.

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.


By the way Gemini said I should do this: (DONE — grammar and response_format are now mutually exclusive in chat_json)

The Grammar Fix (llm_client.py)
In your chat_json method, explicitly use the grammar and drop the JSON object fallback to prevent engine conflicts.

        def _run():
            kwargs = {
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": 1024,
            }
            if GRAMMAR is not None:
                kwargs["grammar"] = GRAMMAR

            return self.model.create_chat_completion(**kwargs)