# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Issues Found (Not Fixed)

I left these first two items just in case you didn't finish on them:

- **CosyVoice takes a long time**: Ian noted CosyVoice takes ~60s for 2847 chars. This is architectural (zero-shot + instruct add overhead). Potential fixes: streaming TTS, shorter chunks, or switching to a faster model. Left for future optimization.

We can save this for an upgrade to our TTS. I'm thinking of just switching to voxtral. Any optimizations you can find should definitely be implemented because the latency is unnacceptable at this point for real time TTS. 

By the way, I think we need to be careful with the emotional cues. The dialogue was actually working really well before we added this, the cosy voice model might have been handling it naturally. This could backfire since the audio splits usually include narration and dialogue. It'll be weird if the tone is maxxed for narration for example.

- **Story mode blocks shutdown**: Ian reported story mode prevents shutting down amina-core. This is likely because CosyVoice subprocess isn't getting terminated cleanly when audio tasks are running. The `generate_story` task is fire-and-forget and doesn't have cancellation support. Would need a cancellation token or signal handler.

Yes, that seems like the issue, cancellation support would be nice. (DONE — cancellation between chapters via asyncio.Event + Cancel button in UI. Full subprocess kill during mid-TTS still TODO.)

Can you please move the story mode link from inside the main menu to inside the chat page, just make it a header link. (DONE — removed from menu.html, added as nav-link in index.html header next to Menu button)


What happened with this error during a playlist generation:

INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 8: Synapse Shift - End Process
ERROR:Amina.ComfyManager:Failed to queue job: HTTP Error 400: Bad Request
ERROR:Amina.ComfyManager:ComfyUI returned no file for track 8
WARNING:Amina.Playlist:Track 8/8 failed to generate, skipping.
INFO:Amina.Router:Output Dispatch (text): Playlist generation failed — no tracks were create...

From the comfyui terminal at the same time:

got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Value not in list: timesignature: '7' not in ['2', '3', '4', '6']
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt
Failed to validate prompt for output 104:
* TextEncodeAceStepAudio1.5 94:
  - Value not in list: timesignature: '7' not in ['2', '3', '4', '6']
Output will be ignored
invalid prompt: {'type': 'prompt_outputs_failed_validation', 'message': 'Prompt outputs failed validation', 'details': '', 'extra_info': {}}
got prompt

Also I tried to use Qwen 3.5 with the playlist manager and wasn't able to because of thinking:

This is what it put in for the title of the mix for example:

Thinking Process:1.  **Analyze the Request:**    *   **User:** Ian.    *   **Assistant:** Amina (advanced feminine android, 30yo Filipino, jet-black hair with silver highlights, violet eyes, confident, dry wit, superior air, concise, no filler).    *   **Task:** Create a short, creative playlist name (2-4 words).    *   **Music Request:** Bambara vocals, modern afro-pop, synthwave bassline, rhythmic kora arpeggios, electric ngoni lead, heavy house drums, west african percussion, high energy, futuristic traditional, polished club production. Lyrics strictly in Bambara (Bamanankan).    *   **Constraint:** Output ONLY the name, nothing else.2.  **Deconstruct the Music Style:**    *   Core elements: West African tradition (Bambara, Kora, Ngoni, Djembe) meets futuristic club sounds (Synthwave, House, Polished Production).    *   Vibe: High energy, futuristic traditional, danceable.    *   Key contrast: Ancient language/instruments + Modern/Electronic production.3.  **Brainstorming Playlist Names (2-4 words):**    *   *Futuristic Bambara Beats* (Too generic)    *   *Synthwave Kora Nights* (A bit clunky)    *   *Bambara Future Club* (Functional)    *   *Electric Mali Dreams* (Too abstract)    *   *Neon Kora Rhythms* (Visual)    *   *Bambara Synth Pulse* (Techy)    *   *Future West African* (Dry)    *   *Digital Djembe House* (Specific)    *   *Bamanankan Neon Nights* (Fits the "futuristic" vibe)    *   *Cyber Kora Sessions* (A bit anime)    *   *Violet Bambara House* (Too specific to Amina)    *   *Synthetic Mali Pulse* (Strong)    *   *Bambara Future Funk* (Maybe too funk)    *   *Neon Traditional House* (Okay)    *   *Electric Bambara Nights* (Classic)    *   *Kora Synthwave Club* (Descriptive)    *   *Futuristic Bamanankan Beats* (Too long)    *   *Neon Kora Pulse* (Short, punchy)    *   *Bambara Cyber Club* (Fits the android persona)    *   *Synthwave Mali Dreams* (Poetic)    *   *Digital Kora House* (Simple)4.  **Selecting the Best Fit:**    *   Amina would appreciate something that highlights the fusion of old and new.    *   "Neon" implies the synthwave/futuristic aspect.    *   "Kora" or "Bambara" implies the traditional aspect.    *   "Pulse" or "House" implies the rhythm.    *   *Neon Kora Pulse* (3 words) - Sounds energetic and techy.    *   *Bambara Cyber House* (3 words) - Very direct.    *   *Electric Mali Nights* (3 words) - A bit soft.    *   *Synthetic Bamanankan Beats* (3 words) - Accurate but dry.    *   *Future Kora Club* (3 words) - Simple.    Let's go with something that captures the "futuristic traditional" essence best.    "Neon Kora Pulse" feels very Amina (confident, sharp).    "Bambara Synthwave House" (3 words) - Very descriptive.    "Electric Bambara Nights" (3 words) - Classic.    Let's try to make it sound a bit more "android-like" or "club-like".    "Cyber Kora Club"    "Neon Bambara Beats"    "Futuristic Kora House"    Actually, "Neon Kora Pulse" is catchy. But maybe "Bambara" needs to be in there since the vocals are strictly in that language.    "Bambara Neon Pulse"    "Digital Kora House"    "Future Bambara Club"    Let's consider the instruction: "Short, creative playlist name".    "Neon Kora Pulse" is creative.    "Bambara Synthwave Nights" is descriptive.    "Electric Mali Pulse" is evocative.    Let's go with "Neon Bambara Pulse". It combines the futuristic (Neon), the language/culture (B

But it wasn't able to correctly fill out any of the playlist information seemingly because of the thinking. Please fix this. (DONE — centralized strip_llm_thinking() function handles both XML <think> tags AND plain-text "Thinking Process:" preambles. Applied in chat_text(), main_service.py clean_reply, parse_block_response(), and story_manager.py. Time signature validation also added — invalid values like '7' now clamped to '4'.)


Saved tickets that haven't been addressed yet:

- **7zip encryption for user data**: Ian asked if user data/images can be encrypted. Feasible with `py7zr` or `cryptography` library. Would encrypt on logout/background, decrypt on login. Moderate complexity — saved for future ticket.

Yes, that sounds good. Do this when you get a chance.

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB.

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

Yes, do that. (DONE — consolidated test_personaplex.py from ~900 to ~430 lines, parameterized. More files to do.)

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure.

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. I'd like to optimize our branch at the same time, because we wanted a microservice / containerized model. The same as the public fork. The only think we wouldn't fork over to the public repo is any personal stuff.


Brain reload error:

INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (262144) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:Brain Loaded Successfully: Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf (format=chatml)
C:\Users\Ian\AppData\Local\Temp\pip-req-build-iygpcay3\vendor\llama.cpp\ggml\src\ggml-cuda\ggml-cuda.cu:97: CUDA error