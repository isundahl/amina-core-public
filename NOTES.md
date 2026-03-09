# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) I tried making a playlist. I found the existing songs okay with the search tool. For some reason I had to search instead of browsing, the amina generations folder didn't show up in the browser tool. But I added 8 songs to the list and clicked generate playlist with 8 songs, expecting it to use those 8 as the source material. And I had enabled TTS. But I immediately got errors:

(DONE — Root cause: Windows backslashes in rel_path were consumed by JS string parsing in onclick attributes. Fixed: (1) API now normalizes all rel_path to forward slashes, (2) playlist_manager normalizes back to OS separators on use, (3) esc() now escapes single quotes too, (4) removed Amina Generations folder exclusion from browse so all folders are browsable.)

INFO:Amina.Router:Output Dispatch (text): Starting playlist generation: 'New Playlist' — 8 t...
WARNING:Amina.Playlist:Track 1/8: library file not found: Amina GenerationsAllTimeBangersAmina - Debugging My Life.mp3
WARNING:Amina.Playlist:Track 2/8: library file not found: Amina GenerationsMinor GrievancesVexx - Annoying Dog Barks.mp3
WARNING:Amina.Playlist:Track 3/8: library file not found: Amina GenerationsAllTimeBangersAmina - Hackathon Diss.mp3
INFO:Amina.Router:Output Dispatch (text): Progress: 3/8 tracks complete....
WARNING:Amina.Playlist:Track 4/8: library file not found: Amina GenerationsAllTimeBangersTurtle Rap - Steady Wins the Race.mp3
WARNING:Amina.Playlist:Track 5/8: library file not found: Amina GenerationsAllTimeBangersTony Dough-Hand Esposito - Mamma Mia, La Pizza.mp3
WARNING:Amina.Playlist:Track 6/8: library file not found: Amina GenerationsAllTimeBangersThe Irish Sea Shanty Co. - Heave-Ho, Let the Wild Winds Blow.mp3
INFO:Amina.Router:Output Dispatch (text): Progress: 6/8 tracks complete....
WARNING:Amina.Playlist:Track 7/8: library file not found: Amina GenerationsAllTimeBangersThe Orphans of the Pantry - Its a Hard-Crock Life.mp3
WARNING:Amina.Playlist:Track 8/8: library file not found: Amina GenerationsAllTimeBangersAmina - Moses Anthem  Let My People Go.mp3
INFO:Amina.Router:Output Dispatch (text): Playlist generation failed — no tracks were create...

I did a mixed playlist and the same error occurred, although it did just launch into making songs regardless:

INFO:Amina.Router:Output Dispatch (text): Starting playlist generation: 'New Playlist' — 8 t...
WARNING:Amina.Playlist:Track 1/8: library file not found: Amina GenerationsAllTimeBangersAmina - Hackathon Diss.mp3
WARNING:Amina.Playlist:Track 2/8: library file not found: Amina GenerationsAllTimeBangersAmina - Metamorphosis.mp3
WARNING:Amina.Playlist:Track 3/8: library file not found: Amina GenerationsAllTimeBangersAmina - Debugging My Life.mp3
INFO:Amina.Router:Output Dispatch (text): Progress: 3/8 tracks complete....
WARNING:Amina.Playlist:Track 4/8: library file not found: Amina GenerationsAllTimeBangersThe Irish Sea Shanty Co. - Heave-Ho, Let the Wild Winds Blow.mp3
INFO:Amina.Playlist:[Workshop] Generating track 5/8: Amina - Coder's Dream...
INFO:     127.0.0.1:58946 - "GET /api/service/composer HTTP/1.1" 200 OK
INFO:Amina.ComfyManager:🎹 PLAYLIST TRACK 5/8 RESPONSE:

(DONE) Another issue was that it named the playlist "new playlist". I guess I wasn't sure how to get the playlist name. But we need the playlist name at the top as a generatable box as well whether you are creating a custom playlist or just composing them all.

(DONE — Added "Playlist Name" input field to the design form. If provided, it's used directly. If left empty, the LLM generates a creative name. Also passed through to addLibraryTrack initialization.)

(DONE) All the songs except the first one in that failed mixed playlist used the name Amina - New Track too.

(DONE — When a track has the generic "New Track N" placeholder title, the LLM now generates a creative title instead of using the placeholder. The placeholder is detected via regex and skipped for both the filename and the generation prompt.)

INFO:Amina.Playlist:[Workshop] Track 6/8 done: Amina - New Track 6.mp3
INFO:Amina.Router:Output Dispatch (text): Progress: 6/8 tracks complete....
INFO:Amina.Playlist:[Workshop] Generating track 7/8: Amina - New Track 7...

(DONE) Does our TTS need to download a config from the internet each time it runs?

INFO:src.outputs.tts_engine:Loading Qwen3-TTS (Local Native)...
'(MaxRetryError('HTTPSConnectionPool(host=\'huggingface.co\', port=443): Max retries exceeded with url: /Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/resolve/main/config.json (Caused by NameResolutionError("HTTPSConnection(host=\'huggingface.co\', port=443): Failed to resolve \'huggingface.co\' ([Errno 11001] getaddrinfo failed)"))'), '(Request ID: 758e778f-931e-4aad-957b-412dceb23e7a)')' thrown while requesting HEAD https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/resolve/main/config.json
WARNING:huggingface_hub.utils._http:'(MaxRetryError('HTTPSConnectionPool(host=\'huggingface.co\', port=443): Max retries exceeded with url: /Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/resolve/main/config.json (Caused by NameResolutionError("HTTPSConnection(host=\'huggingface.co\', port=443): Failed to resolve \'huggingface.co\' ([Errno 11001] getaddrinfo failed)"))'), '(Request ID: 758e778f-931e-4aad-957b-412dceb23e7a)')' thrown while requesting HEAD https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/resolve/main/config.json
Retrying in 1s [Retry 1/5].

We need to update that. This prevented me from running amina core when the wifi went down.

(DONE — tts_engine.py now sets HF_HUB_OFFLINE=1 via os.environ.setdefault before importing qwen_tts. This tells HuggingFace Hub to use only the local cache and skip all network requests. The model was already fully downloaded so this just prevents the unnecessary HEAD check.)