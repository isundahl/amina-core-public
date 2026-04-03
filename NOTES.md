# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

It looks like you went in an infinite loop or the api dropped last time you ran. All I see is a sig int. Looks like you made some changes but perhaps got stuck on a test last time? Might want to put in a try/except block for that infinite loop next time?

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.

I think we still have race conditions stuck in the methods to return from background: (DONE — added state re-check after INPUT_QUEUE.get() to drop messages that arrive during BACKGROUND transition)

INFO:Amina.Memory:Migrated 1 media dirs for user 'Ian' to data/users/Ian/
INFO:Amina.Main:⏱️ Context size: ~13419 chars (~3354 tokens est.)

[GLM] ERROR:Amina.Main:Brain not loaded — cannot process request (state=background, brain_in_deps=False, brain_val=NoneType)
INFO:Amina.Router:Output Dispatch (text): I'm still loading, give me a moment and try again....

The encryption method also doesn't seem very redundant. It matches the unreliability of the log-out and log-on mechanic. If background to active fails, it creates a new Ian directory and the previous one that's been encrypted stays there. I'm afraid that will be overwritten by this new error made one. Ensure that doesn't happen, maybe with a check to see if one already exists? If a Ian zip file still exists, that means an error must have occurred. (DONE — 3 safety checks: encrypt_user_data refuses to overwrite archive if dir has <2 content files, _cleanup_partial_dir always removes failed decrypt dirs, _raw_user_dir guards against marker-only dirs alongside archives)

Also, I think there is an error with the ears data set. I tried to change my voice, but I still get the default voice. I don't think the settings change actually uses the new voice. Maybe there is a voice cut that is always being used no matter what voice you select? (DONE — voice preference code was duplicated in 3 places and not using the tested _apply_voice_preference function from server.py. Consolidated all 3 to use the single centralized function. Now called immediately after CosyVoice starts.)

I can see in the startup prompts that it loads p014 despite me having p068 in my settings page:

INFO:Amina.Main:Starting CosyVoice TTS (user setting: tts_enabled=True)...
INFO:Amina.CosyVoice:Default voice: ears_dataset/p014