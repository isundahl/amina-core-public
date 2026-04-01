# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

An issue with the encryption is that it seems like the old files aren't deleted after the current ones are encrypted. (DONE — root cause: _migrate_user_files() used copy2 but never deleted legacy originals in data/. Fixed both file and media migration to os.remove/shutil.rmtree after successful copy. Note: if you still see old files lingering from before this fix, they won't be auto-cleaned — you'd need to manually delete data/profile_Ian.json, data/chats_Ian.json etc. The .migrated marker prevents re-migration, so the code won't touch those old files again.)

Another issue is I tried to generate a manga panel and it failed (it just generated a blank white image). Did we update our image studio with the new comfy_manga.py methods? (DONE — root cause: NovaAnimeXL.json workflow has IPAdapter nodes (14, 15, 18, 19, 20, 21, 33) with hardcoded default image filenames like "ComfyUI_00285_ (1).png" that don't exist in ComfyUI's input directory. When ip_weight=0 or no reference image is provided, we now remove those nodes from the workflow before sending to ComfyUI. Previously, ComfyUI would try to load the missing images, fail, and produce blank output. Fixed in both _run_manga_panel_job() and _run_image_job() manga paths.)

Please continue with the public fork ticket and VRAM.

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB. We should just make a commonized function before every new tool load that checks how much VRAM we have available and if we don't have enough recommends reducing the brain model, getting rid off TTS, etc. until we do. (DONE — centralized check_vram_available() and check_vram_for_service() in main_service.py with per-service VRAM budgets. GET /api/service/vram endpoint for frontend. Suggests what to unload when VRAM is low. Next step: wire into service startup paths to auto-prompt users.)

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.
