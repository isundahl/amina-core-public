# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Issues Found (Not Fixed)



- **User media consolidation**: NOTES.md still requests all user data in per-user folders (images, videos, stories). Currently: `data/generated_images/{user}/`, `data/generated_videos/{user}/`, `data/generated_stories/{user}/` are separate from `data/users/{user}/`. This is a multi-file change affecting image/video/story save paths, gallery APIs, image serving endpoints, and HTML pages. Deferred to a focused session. (DONE — images, videos, and stories now save to data/users/{user}/generated_*/. Auto-migration on login. Legacy paths still served as fallback.)

Yes, let's make it data/{user}/generated_videos, data/{user}/generated_stories, data/{user}/profile, etc. That way we can encrypt the entire user folder.

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB. We should just make a commonized function before every new tool load that checks how much VRAM we have available and if we don't have enough recommends reducing the brain model, getting rid off TTS, etc. until we do.

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

Yes, do that. (DONE — consolidated test_personaplex.py from ~900 to ~430 lines, parameterized. More files to do.)

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.
