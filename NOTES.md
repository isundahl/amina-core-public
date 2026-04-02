# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

DONE — centralized check_vram_available() and check_vram_for_service() in main_service.py with per-service VRAM budgets. GET /api/service/vram endpoint for frontend. Suggests what to unload when VRAM is low. Next step: wire into service startup paths to auto-prompt users.

Yes, let's auto prompt users. Please add that.

(DONE) — Wired check_vram_for_service() into _start_service() in service_manager.py. Before starting any VRAM-heavy service (composer, image_gen, video_gen, personaplex, vision, voice), checks VRAM availability and broadcasts a vram_warning WebSocket event + text warning with suggestions. Does NOT block the startup — just warns the user. Chat UI can listen for "vram_warning" events to show a popup.


- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.

We still have an issue with the journal entries. I feel like they are practically useless right now. They should be written like Amina writing what happened today in her own words, like to her journal. A lot of the entries she writes in my perspective about Amina. That doesn't make any sense. But I also want it to be as useful as possible. I thought if she writes journal entries in her own personality that will help enforce her personality if we use them as context. The journal entries should focus on comments she made that I enjoyed and tell it in her own words. We might need to rethink the journal idea? It's supposed to be like a "dear diary" type thing. 