# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Issues Found (Not Fixed)

- **CosyVoice takes a long time**: Ian noted CosyVoice takes ~60s for 2847 chars. This is architectural (zero-shot + instruct add overhead). Potential fixes: streaming TTS, shorter chunks, or switching to a faster model. Left for future optimization.

We can save this for an upgrade to our TTS. I'm thinking of just switching to voxtral. Any optimizations you can find should definitely be implemented because the latency is unnacceptable at this point for real time TTS. 

By the way, I think we need to be careful with the emotional cues. The dialogue was actually working really well before we added this, the cosy voice model might have been handling it naturally. This could backfire since the audio splits usually include narration and dialogue. It'll be weird if the tone is maxxed for narration for example.

- **CosyVoice ConnectionResetError**: The `_ProactorBasePipeTransport._call_connection_lost` errors in Ian's logs are Windows asyncio proactor noise — the connection is already done, the callback cleanup fails on `socket.SHUT_RDWR`. Harmless but noisy. Could suppress with a log filter if desired.

That's fine, we don't have to suppress it. 

- **Story mode blocks shutdown**: Ian reported story mode prevents shutting down amina-core. This is likely because CosyVoice subprocess isn't getting terminated cleanly when audio tasks are running. The `generate_story` task is fire-and-forget and doesn't have cancellation support. Would need a cancellation token or signal handler.

Yes, that seems like the issue, cancellation support would be nice. (DONE — cancellation between chapters via asyncio.Event + Cancel button in UI. Full subprocess kill during mid-TTS still TODO.)

- **Interweaved dialogue**: Ian asked about Amina talking to user while telling the story. This would require a fundamentally different prompt approach — the LLM would need to alternate between narration and direct dialogue. Could be a V2 perspective option.

This would be interesting but my main issue is direct dialouge. Amina still is talking in third person on direct dialogue mode. This mode should be fundamentally the same as chat mode for the text except it's generating mutiple steps for the text. She should just be explaining or telling or roleplaying with me for the entiriety like she's talking right to me for a very long response and I'm implicitly agreeing or telling her to go on. Does that make sense? (DONE — rewrote direct mode prompt to be fully conversational, not narrator-based)

- **7zip encryption for user data**: Ian asked if user data/images can be encrypted. Feasible with `py7zr` or `cryptography` library. Would encrypt on logout/background, decrypt on login. Moderate complexity — saved for future ticket.

Yes, that sounds good. Do this when you get a chance.

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB.

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

Yes, do that. (DONE — consolidated test_personaplex.py from ~900 to ~430 lines, parameterized. More files to do.)

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure.

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. I'd like to optimize our branch at the same time, because we wanted a microservice / containerized model. The same as the public fork. The only think we wouldn't fork over to the public repo is any personal stuff.