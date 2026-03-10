# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

There was one bug from when I generated a playlist of songs that were already created. Two of the songs were not included in the final playlist despite no errors and the log confirmed amina thought she had added it (these two): (DONE — added file validation: pre-concat checks for missing/empty files with logging, copy verification with size check, ffmpeg stderr capture instead of DEVNULL. If this recurs the logs will show exactly which file failed and why.)

INFO:Amina.Playlist:[Workshop] Track 4/10 copied from library: Amina & The Future Beats - Electric Horizon.mp3
...
INFO:Amina.Playlist:[Workshop] Track 10/10 copied from library: Turtle Rap - Steady Wins the Race.mp3

Perhaps there was something about these songs that made our copy script break? The TTS for the song is in the playlist, but the songs aren't.

I tried testing our voice mode and then de-loading persona plex, but that still doesn't work as well. I guess this can be addressed in the brain switching ticket since it might be able to use the same method. But after loading persona plex, you still can't get back to the brain: (DONE — two fixes: (1) TTS now falls back to CPU if GPU VRAM insufficient (was crashing with "device disk is invalid" from accelerate). (2) Added 3s delay between brain and TTS reload to let VRAM settle + torch.cuda.synchronize(). (3) Added diagnostic logging to brain-not-loaded error to help debug if it recurs.)

INFO:Amina.PersonaPlex:PersonaPlex server stopped.
INFO:Amina.Router:Output Dispatch (text): PersonaPlex voice-to-voice stopped....
INFO:Amina.Router:Output Dispatch (text): Reloading brain and TTS......
✅ Injected CUDA Path: C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\maginum-cydoms-24b.gguf
INFO:Amina.Brain:   ► Context: 16384
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (16384) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:✅ Brain Loaded Successfully.
INFO:Amina.Memory:🧠 Switching memory context to: Ian
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:src.outputs.tts_engine:Loading Qwen3-TTS (Local Native)...
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET /api/service/personaplex HTTP/1.1" 200 OK
INFO:qwen_tts.core.models.configuration_qwen3_tts:speaker_encoder_config is None. Initializing talker model with default values
INFO:qwen_tts.core.models.configuration_qwen3_tts:talker_config is None. Initializing talker model with default values
INFO:qwen_tts.core.models.configuration_qwen3_tts:speaker_encoder_config is None. Initializing talker model with default values
INFO:qwen_tts.core.models.configuration_qwen3_tts:code_predictor_config is None. Initializing code_predictor model with default values
INFO:qwen_tts.core.models.configuration_qwen3_tts:code_predictor_config is None. Initializing code_predictor model with default values
INFO:accelerate.utils.modeling:Based on the current allocation process, no modules could be assigned to the following devices due to insufficient memory:
  - 0: 626524160 bytes required
  - cpu: 626524160 bytes required
These minimum requirements are specific to this allocation attempt and may vary. Consider increasing the available memory for these devices to at least the specified minimum, or adjusting the model config.
CRITICAL:src.outputs.tts_engine:Model Load Failed: device disk is invalid
ERROR:Amina.ServiceManager:TTS reload failed after PersonaPlex stop: device disk is invalid
INFO:Amina.Router:Output Dispatch (text): Brain reloaded but TTS failed to load. Voice will ...
INFO:     2601:14d:4a03:98a0::42bf:0 - "POST /api/service/personaplex HTTP/1.1" 200 OK
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET /api/service/personaplex HTTP/1.1" 200 OK
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET /api/service/personaplex HTTP/1.1" 200 OK
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET / HTTP/1.1" 200 OK
INFO:     connection closed
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     2601:14d:4a03:98a0::42bf:0 - "GET /chat HTTP/1.1" 200 OK
INFO:     2601:14d:4a03:98a0::42bf:0 - "WebSocket /ws?session_token=5618beaaa9c347c8bdf5adfc25d4f73a" [accepted]
INFO:     connection open
INFO:     2601:14d:4a03:98a0::42bf:0 - "POST /api/chat HTTP/1.1" 200 OK
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): Hi Amina!
INFO:Amina.Main:⏱️ Context size: ~4046 chars (~1011 tokens est.)

[GLM] ERROR:Amina.Main:Brain not loaded — cannot process request
INFO:Amina.Router:Output Dispatch (text): I'm still loading, give me a moment and try again....

