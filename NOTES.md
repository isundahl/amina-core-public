# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Several bugs from my latest test run. In this run, I was trying to test the workspace mode for the new qwen3.6 model I downloaded. Qwen3.6 35B A3B.

First, when I started for some reason my user directory wasn't decrypted? Not sure why, doesn't seem like there are any error messages but it made a new directoy and default settings. I just deleted it. (DONE) — Fixed: get_user_images_dir/videos/stories were creating parent user dirs unconditionally, masking encrypted archives. Added _is_user_encrypted() guard.

Second, the workspace page gave me a warning that qwen3.6 35B A3B is not an agentic model... I think we probably have a static list for that warning, but this model obviously should be very capable agentically. (DONE) — Fixed: added "qwen3.5"/"qwen3.6" to _AGENTIC_PATTERNS + fixed preflight to use _is_agentic() instead of explicit set.

Third, and possibly many bugs are contained in this, but the test prompt I used failed for the workspace demo to produce a workable demo. I wanted to generate a ski resort tycoon type game. The first step seemed to work fine, she generated a few pages, but then the next step collapsed. She wasn't able to link the pages and get the game working. I'm not sure exactly what went wrong but I saw a cuda graph warning spamming. I'll post the entire test below: (DONE) — Fixed: added inline python -c support to run tool, improved file linking guidance, suppressed CUDA graph warmup log spam.

A couple of very important notes so you don't repeat previous mistakes. THE PROMPT I USED WAS A TEST, DO NOT OVERFIT FOR THIS SINGULAR PROMPT. The point of this workspace module is to basically work like claude code. So you can use the claude code online drop for reference if you want, but this is an agentic mode to do multi-step hard tasks. The visual analysis part of this tool is so the agent can review her work if has a visual component. It doesn't have to be used. It's just a tool, like the other tools we give the agent access to. The agent appears to have significant trouble linking the files together, I'm not sure why, like to create workable javascript. But I left the test I ran here: C:\Users\Ian\Desktop\amina-core\data\sandbox\a-ski-resort-video-game-you-manage-a-ski-resort-k\

I don't think it is but this mode should not be restricted to building specific types of files, we can make helpful suggestions, or maybe even a check-box. But it should be capable of editing existing files, making multiple types of files like python, html, css, javascript, text, etc. We just need to ensure the tools we provide it work as expected and she stays contained in the sandbox.

PS C:\Users\Ian\Desktop\amina-core> .\run.bat
Starting Amina...
pygame 2.6.1 (SDL 2.28.4, Python 3.13.11)
Hello from the pygame community. https://www.pygame.org/contribute.html
✅ Injected CUDA Path: C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin
C:\Users\Ian\Desktop\amina-core\src\main_service.py:1766: DeprecationWarning:
        on_event is deprecated, use lifespan event handlers instead.

        Read more about it in the
        [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).

  @app.on_event("startup")
INFO:     Started server process [31164]
INFO:     Waiting for application startup.
INFO:Amina.Music:🎵 Music System Online. (FFmpeg found at: C:\Users\Ian\Desktop\amina-core\ffmpeg.exe)
INFO:Amina.Music:💤 Lazy Indexer: Skipped scan. (Disk=1024 == Index=1024)
INFO:Amina.Main:STT and TTS are OFF by default (saves VRAM). Enable via Settings or API.
INFO:src.outputs.tts_engine:Initializing CosyVoice TTS client...
INFO:src.outputs.tts_engine:CosyVoice TTS client created (server not running — TTS starts on demand via Settings)
INFO:src.outputs.tts_engine:CosyVoice TTS client ready.
INFO:Amina.Main:🔑 Loaded User Registry from user_registry.json
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:Amina.Cloudflare:☁️ Cloudflare tunnel is running.
INFO:Amina.Main:☁️ External access via Cloudflare tunnel is active.
INFO:Amina.Main:Scheduler auto-started (background poll active).
INFO:Amina.ServiceManager:Wake task already scheduled — skipping auto-schedule.
INFO:Amina.Telegram:Telegram bot initialized successfully
INFO:Amina.Main:Telegram receive loop started (2-way messaging active).
INFO:Amina.Main:🌙 Amina started in BACKGROUND mode. Web UI accessible. Awaiting authorization...
INFO:Amina.Main:Mic producer not started (STT disabled). Login via web UI only.
🔒 SYSTEM LOCKED: Awaiting Authorization...
INFO:Amina.ServiceManager:Scheduler Heartbeat started.
INFO:Amina.ServiceManager:Telegram receive loop started.
INFO:     127.0.0.1:51670 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:51670 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:51670 - "POST /api/auth/login HTTP/1.1" 200 OK
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (format: harmony, n_ctx=32768, temp=0.7, repeat_penalty=1.15)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\OpenAI-20B-NEO-Uncensored2-Q5_1.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
WARNING:llama.cpp:ggml_cuda_init: found 1 CUDA devices (Total VRAM: 32606 MiB):
WARNING:llama.cpp:  Device 0: NVIDIA GeForce RTX 5090, compute capability 12.0, VMM: yes, VRAM: 32606 MiB
WARNING:llama.cpp:llama_model_load_from_file_impl: using device CUDA0 (NVIDIA GeForce RTX 5090) (0000:01:00.0) - 30991 MiB free
WARNING:llama.cpp:llama_model_loader: loaded meta data with 44 key-value pairs and 459 tensors from C:\Users\Ian\Desktop\amina-core\models\OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (version GGUF V3 (latest))
WARNING:llama.cpp:llama_model_loader: Dumping metadata keys/values. Note: KV overrides do not apply in this output.
WARNING:llama.cpp:llama_model_loader: - kv   0:                       general.architecture str              = gpt-oss
WARNING:llama.cpp:llama_model_loader: - kv   1:                               general.type str              = model
WARNING:llama.cpp:llama_model_loader: - kv   2:                               general.name str              = Huihui Gpt Oss 20b BF16 Abliterated
WARNING:llama.cpp:llama_model_loader: - kv   3:                           general.finetune str              = abliterated
WARNING:llama.cpp:llama_model_loader: - kv   4:                           general.basename str              = Huihui-gpt-oss
WARNING:llama.cpp:llama_model_loader: - kv   5:                         general.size_label str              = 20B
WARNING:llama.cpp:llama_model_loader: - kv   6:                            general.license str              = apache-2.0
WARNING:llama.cpp:llama_model_loader: - kv   7:                   general.base_model.count u32              = 1
WARNING:llama.cpp:llama_model_loader: - kv   8:                  general.base_model.0.name str              = Gpt Oss 20b BF16
WARNING:llama.cpp:llama_model_loader: - kv   9:          general.base_model.0.organization str              = Unsloth
WARNING:llama.cpp:llama_model_loader: - kv  10:              general.base_model.0.repo_url str              = https://huggingface.co/unsloth/gpt-os...
WARNING:llama.cpp:llama_model_loader: - kv  11:                               general.tags arr[str,5]       = ["vllm", "unsloth", "abliterated", "u...
WARNING:llama.cpp:llama_model_loader: - kv  12:                        gpt-oss.block_count u32              = 24
WARNING:llama.cpp:llama_model_loader: - kv  13:                     gpt-oss.context_length u32              = 131072
WARNING:llama.cpp:llama_model_loader: - kv  14:                   gpt-oss.embedding_length u32              = 2880
WARNING:llama.cpp:llama_model_loader: - kv  15:                gpt-oss.feed_forward_length u32              = 2880
WARNING:llama.cpp:llama_model_loader: - kv  16:               gpt-oss.attention.head_count u32              = 64
WARNING:llama.cpp:llama_model_loader: - kv  17:            gpt-oss.attention.head_count_kv u32              = 8
WARNING:llama.cpp:llama_model_loader: - kv  18:                     gpt-oss.rope.freq_base f32              = 150000.000000
WARNING:llama.cpp:llama_model_loader: - kv  19:   gpt-oss.attention.layer_norm_rms_epsilon f32              = 0.000010
WARNING:llama.cpp:llama_model_loader: - kv  20:                       gpt-oss.expert_count u32              = 32
WARNING:llama.cpp:llama_model_loader: - kv  21:                  gpt-oss.expert_used_count u32              = 4
WARNING:llama.cpp:llama_model_loader: - kv  22:               gpt-oss.attention.key_length u32              = 64
WARNING:llama.cpp:llama_model_loader: - kv  23:             gpt-oss.attention.value_length u32              = 64
WARNING:llama.cpp:llama_model_loader: - kv  24:           gpt-oss.attention.sliding_window u32              = 128
WARNING:llama.cpp:llama_model_loader: - kv  25:         gpt-oss.expert_feed_forward_length u32              = 2880
WARNING:llama.cpp:llama_model_loader: - kv  26:                  gpt-oss.rope.scaling.type str              = yarn
WARNING:llama.cpp:llama_model_loader: - kv  27:                gpt-oss.rope.scaling.factor f32              = 32.000000
WARNING:llama.cpp:llama_model_loader: - kv  28: gpt-oss.rope.scaling.original_context_length u32              = 4096
WARNING:llama.cpp:llama_model_loader: - kv  29:                       tokenizer.ggml.model str              = gpt2
WARNING:llama.cpp:llama_model_loader: - kv  30:                         tokenizer.ggml.pre str              = gpt-4o
WARNING:llama.cpp:llama_model_loader: - kv  31:                      tokenizer.ggml.tokens arr[str,201088]  = ["!", "\"", "#", "$", "%", "&", "'", ...
WARNING:llama.cpp:llama_model_loader: - kv  32:                  tokenizer.ggml.token_type arr[i32,201088]  = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, ...
WARNING:llama.cpp:llama_model_loader: - kv  33:                      tokenizer.ggml.merges arr[str,446189]  = ["Ġ Ġ", "Ġ ĠĠĠ", "ĠĠ ĠĠ", "...
WARNING:llama.cpp:llama_model_loader: - kv  34:                tokenizer.ggml.bos_token_id u32              = 199998
WARNING:llama.cpp:llama_model_loader: - kv  35:                tokenizer.ggml.eos_token_id u32              = 200002
WARNING:llama.cpp:llama_model_loader: - kv  36:            tokenizer.ggml.padding_token_id u32              = 199999
WARNING:llama.cpp:llama_model_loader: - kv  37:                    tokenizer.chat_template str              = {# Copyright 2025-present Unsloth. Ap...
WARNING:llama.cpp:llama_model_loader: - kv  38:               general.quantization_version u32              = 2
WARNING:llama.cpp:llama_model_loader: - kv  39:                          general.file_type u32              = 9
WARNING:llama.cpp:llama_model_loader: - kv  40:                      quantize.imatrix.file str              = E:/_imx/OpenAi-GPT-oss-20b-abliterate...
WARNING:llama.cpp:llama_model_loader: - kv  41:                   quantize.imatrix.dataset str              = f:/llamacpp/_raw_imatrix/neo1-v2.txt
WARNING:llama.cpp:llama_model_loader: - kv  42:             quantize.imatrix.entries_count u32              = 192
WARNING:llama.cpp:llama_model_loader: - kv  43:              quantize.imatrix.chunks_count u32              = 178
WARNING:llama.cpp:llama_model_loader: - type  f32:  289 tensors
WARNING:llama.cpp:llama_model_loader: - type q5_1:  169 tensors
WARNING:llama.cpp:llama_model_loader: - type bf16:    1 tensors
WARNING:llama.cpp:print_info: file format = GGUF V3 (latest)
WARNING:llama.cpp:print_info: file type   = Q5_1
WARNING:llama.cpp:print_info: file size   = 15.31 GiB (6.29 BPW)
WARNING:llama.cpp:init_tokenizer: initializing tokenizer for type 2
WARNING:llama.cpp:load: 0 unused tokens
WARNING:llama.cpp:load: control token: 200003 '<|constrain|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200008 '<|message|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200000 '<|reserved_200000|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200004 '<|reserved_200004|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200013 '<|reserved_200013|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200009 '<|reserved_200009|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 199998 '<|startoftext|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200014 '<|reserved_200014|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200011 '<|reserved_200011|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200015 '<|reserved_200015|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200001 '<|reserved_200001|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200005 '<|channel|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200006 '<|start|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200010 '<|reserved_200010|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200016 '<|reserved_200016|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200017 '<|reserved_200017|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 200018 '<|endofprompt|>' is not marked as EOG
WARNING:llama.cpp:load: setting token '<|constrain|>' (200003) attribute to USER_DEFINED (16), old attributes: 8
WARNING:llama.cpp:llama_context: constructing llama_context
WARNING:llama.cpp:llama_context: n_seq_max     = 1
WARNING:llama.cpp:llama_context: n_ctx         = 32768
WARNING:llama.cpp:llama_context: n_ctx_seq     = 32768
WARNING:llama.cpp:llama_context: n_batch       = 2048
WARNING:llama.cpp:llama_context: n_ubatch      = 512
WARNING:llama.cpp:llama_context: causal_attn   = 1
WARNING:llama.cpp:llama_context: flash_attn    = auto
WARNING:llama.cpp:llama_context: kv_unified    = false
WARNING:llama.cpp:llama_context: freq_base     = 150000.0
WARNING:llama.cpp:llama_context: freq_scale    = 0.03125
WARNING:llama.cpp:llama_context: n_ctx_seq (32768) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
WARNING:llama.cpp:set_abort_callback: call
WARNING:llama.cpp:llama_context:  CUDA_Host  output buffer size =     0.77 MiB
WARNING:llama.cpp:llama_kv_cache_iswa: using full-size SWA cache (ref: https://github.com/ggml-org/llama.cpp/pull/13194#issuecomment-2868343055)
WARNING:llama.cpp:llama_kv_cache: layer   0: filtered
WARNING:llama.cpp:llama_kv_cache: layer   1: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   2: filtered
WARNING:llama.cpp:llama_kv_cache: layer   3: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   4: filtered
WARNING:llama.cpp:llama_kv_cache: layer   5: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   6: filtered
WARNING:llama.cpp:llama_kv_cache: layer   7: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   8: filtered
WARNING:llama.cpp:llama_kv_cache: layer   9: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  10: filtered
WARNING:llama.cpp:llama_kv_cache: layer  11: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  12: filtered
WARNING:llama.cpp:llama_kv_cache: layer  13: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  14: filtered
WARNING:llama.cpp:llama_kv_cache: layer  15: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  16: filtered
WARNING:llama.cpp:llama_kv_cache: layer  17: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  18: filtered
WARNING:llama.cpp:llama_kv_cache: layer  19: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  20: filtered
WARNING:llama.cpp:llama_kv_cache: layer  21: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  22: filtered
WARNING:llama.cpp:llama_kv_cache: layer  23: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache:      CUDA0 KV buffer size =   768.00 MiB
WARNING:llama.cpp:llama_kv_cache: size =  768.00 MiB ( 32768 cells,  12 layers,  1/1 seqs), K (f16):  384.00 MiB, V (f16):  384.00 MiB
WARNING:llama.cpp:llama_kv_cache: attn_rot_k = 0
WARNING:llama.cpp:llama_kv_cache: attn_rot_v = 0
WARNING:llama.cpp:llama_kv_cache: layer   0: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   1: filtered
WARNING:llama.cpp:llama_kv_cache: layer   2: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   3: filtered
WARNING:llama.cpp:llama_kv_cache: layer   4: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   5: filtered
WARNING:llama.cpp:llama_kv_cache: layer   6: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   7: filtered
WARNING:llama.cpp:llama_kv_cache: layer   8: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   9: filtered
WARNING:llama.cpp:llama_kv_cache: layer  10: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  11: filtered
WARNING:llama.cpp:llama_kv_cache: layer  12: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  13: filtered
WARNING:llama.cpp:llama_kv_cache: layer  14: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  15: filtered
WARNING:llama.cpp:llama_kv_cache: layer  16: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  17: filtered
WARNING:llama.cpp:llama_kv_cache: layer  18: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  19: filtered
WARNING:llama.cpp:llama_kv_cache: layer  20: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  21: filtered
WARNING:llama.cpp:llama_kv_cache: layer  22: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  23: filtered
WARNING:llama.cpp:llama_kv_cache:      CUDA0 KV buffer size =   768.00 MiB
WARNING:llama.cpp:llama_kv_cache: size =  768.00 MiB ( 32768 cells,  12 layers,  1/1 seqs), K (f16):  384.00 MiB, V (f16):  384.00 MiB
WARNING:llama.cpp:llama_kv_cache: attn_rot_k = 0
WARNING:llama.cpp:llama_kv_cache: attn_rot_v = 0
WARNING:llama.cpp:llama_context: enumerating backends
WARNING:llama.cpp:llama_context: backend_ptrs.size() = 2
WARNING:llama.cpp:sched_reserve: reserving ...
WARNING:llama.cpp:sched_reserve: max_nodes = 3672
WARNING:llama.cpp:sched_reserve: reserving full memory module
WARNING:llama.cpp:sched_reserve: worst-case: n_tokens = 512, n_seqs = 1, n_outputs = 1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:sched_reserve: Flash Attention was auto, set to enabled
WARNING:llama.cpp:sched_reserve: resolving fused Gated Delta Net support:
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:sched_reserve: fused Gated Delta Net (autoregressive) enabled
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =   16, n_seqs =  1, n_outputs =   16
WARNING:llama.cpp:sched_reserve: fused Gated Delta Net (chunked) enabled
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:sched_reserve:      CUDA0 compute buffer size =   398.38 MiB
WARNING:llama.cpp:sched_reserve:  CUDA_Host compute buffer size =   139.27 MiB
WARNING:llama.cpp:sched_reserve: graph nodes  = 1352
WARNING:llama.cpp:sched_reserve: graph splits = 2
WARNING:llama.cpp:sched_reserve: reserve took 12.17 ms, sched copies = 1
INFO:Amina.Brain:Brain Loaded Successfully: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (format=harmony)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Memory:Session boundary detected (8.9h gap). Trimmed 2 stale turns to 2 for prior context.
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:     127.0.0.1:55987 - "WebSocket /ws?session_token=469824de32fc4417a1f8a3dba382d5ce" [accepted]
INFO:     connection open
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The current local time is 1:39 PM. Greet Ian naturally based on this specific time. Keep it brief (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~4193 chars (~1048 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony)
INFO:Amina.Main:⏱️ TTFT: 0.284s
Good afternoonWARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
, Ian.INFO:Amina.Main:⏱️ Sentence processed: 0.310s
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Good afternoon, Ian....
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     connection closed
INFO:Amina.Main:Main Loop Active (Voice + Text)
INFO:     127.0.0.1:63277 - "GET /settings HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/schedule HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/memory/users HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/memory/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/personality/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/settings/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/brain/models HTTP/1.1" 200 OK
INFO:     127.0.0.1:63277 - "GET /api/voices HTTP/1.1" 200 OK
WARNING:Amina.Main:BRAIN SWAP: OpenAI-20B-NEO-Uncensored2-Q5_1.gguf (harmony) --> Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf (chatml)
INFO:Amina.Main:Brain swap params: n_ctx=32768, temp=1.0, repeat_penalty=1.05
INFO:Amina.Main:VRAM before swap: 19563 MiB
WARNING:llama.cpp:~llama_context:      CUDA0 compute buffer size is 398.3750 MiB, matches expectation of 398.3750 MiB
WARNING:llama.cpp:~llama_context:  CUDA_Host compute buffer size is 139.2715 MiB, matches expectation of 139.2715 MiB
INFO:Amina.Main:Llama model.close() called — CUDA memory released.
INFO:Amina.Main:Old brain unloaded, VRAM freed.
INFO:Amina.VRAMMonitor:VRAM confirmed freed: 19563MB -> 2277MB (waited 1s)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
WARNING:llama.cpp:llama_model_load_from_file_impl: using device CUDA0 (NVIDIA GeForce RTX 5090) (0000:01:00.0) - 30925 MiB free
WARNING:llama.cpp:llama_model_loader: loaded meta data with 48 key-value pairs and 733 tensors from C:\Users\Ian\Desktop\amina-core\models\Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf (version GGUF V3 (latest))
WARNING:llama.cpp:llama_model_loader: Dumping metadata keys/values. Note: KV overrides do not apply in this output.
WARNING:llama.cpp:llama_model_loader: - kv   0:                       general.architecture str              = qwen35moe
WARNING:llama.cpp:llama_model_loader: - kv   1:                               general.type str              = model
WARNING:llama.cpp:llama_model_loader: - kv   2:                     general.sampling.top_k i32              = 20
WARNING:llama.cpp:llama_model_loader: - kv   3:                     general.sampling.top_p f32              = 0.950000
WARNING:llama.cpp:llama_model_loader: - kv   4:                      general.sampling.temp f32              = 1.000000
WARNING:llama.cpp:llama_model_loader: - kv   5:                               general.name str              = Qwen3.6 35B A3B
WARNING:llama.cpp:llama_model_loader: - kv   6:                           general.basename str              = Qwen3.6
WARNING:llama.cpp:llama_model_loader: - kv   7:                         general.size_label str              = 35B-A3B
WARNING:llama.cpp:llama_model_loader: - kv   8:                            general.license str              = apache-2.0
WARNING:llama.cpp:llama_model_loader: - kv   9:                       general.license.link str              = https://huggingface.co/Qwen/Qwen3.6-3...
WARNING:llama.cpp:llama_model_loader: - kv  10:                               general.tags arr[str,1]       = ["image-text-to-text"]
WARNING:llama.cpp:llama_model_loader: - kv  11:                      qwen35moe.block_count u32              = 40
WARNING:llama.cpp:llama_model_loader: - kv  12:                   qwen35moe.context_length u32              = 262144
WARNING:llama.cpp:llama_model_loader: - kv  13:                 qwen35moe.embedding_length u32              = 2048
WARNING:llama.cpp:llama_model_loader: - kv  14:             qwen35moe.attention.head_count u32              = 16
WARNING:llama.cpp:llama_model_loader: - kv  15:          qwen35moe.attention.head_count_kv u32              = 2
WARNING:llama.cpp:llama_model_loader: - kv  16:          qwen35moe.rope.dimension_sections arr[i32,4]       = [11, 11, 10, 0]
WARNING:llama.cpp:llama_model_loader: - kv  17:                   qwen35moe.rope.freq_base f32              = 10000000.000000
WARNING:llama.cpp:llama_model_loader: - kv  18: qwen35moe.attention.layer_norm_rms_epsilon f32              = 0.000001
WARNING:llama.cpp:llama_model_loader: - kv  19:                     qwen35moe.expert_count u32              = 256
WARNING:llama.cpp:llama_model_loader: - kv  20:                qwen35moe.expert_used_count u32              = 8
WARNING:llama.cpp:llama_model_loader: - kv  21:             qwen35moe.attention.key_length u32              = 256
WARNING:llama.cpp:llama_model_loader: - kv  22:           qwen35moe.attention.value_length u32              = 256
WARNING:llama.cpp:llama_model_loader: - kv  23:       qwen35moe.expert_feed_forward_length u32              = 512
WARNING:llama.cpp:llama_model_loader: - kv  24: qwen35moe.expert_shared_feed_forward_length u32              = 512
WARNING:llama.cpp:llama_model_loader: - kv  25:                  qwen35moe.ssm.conv_kernel u32              = 4
WARNING:llama.cpp:llama_model_loader: - kv  26:                   qwen35moe.ssm.state_size u32              = 128
WARNING:llama.cpp:llama_model_loader: - kv  27:                  qwen35moe.ssm.group_count u32              = 16
WARNING:llama.cpp:llama_model_loader: - kv  28:               qwen35moe.ssm.time_step_rank u32              = 32
WARNING:llama.cpp:llama_model_loader: - kv  29:                   qwen35moe.ssm.inner_size u32              = 4096
WARNING:llama.cpp:llama_model_loader: - kv  30:          qwen35moe.full_attention_interval u32              = 4
WARNING:llama.cpp:llama_model_loader: - kv  31:             qwen35moe.rope.dimension_count u32              = 64
WARNING:llama.cpp:llama_model_loader: - kv  32:                       tokenizer.ggml.model str              = gpt2
WARNING:llama.cpp:llama_model_loader: - kv  33:                         tokenizer.ggml.pre str              = qwen35
WARNING:llama.cpp:llama_model_loader: - kv  34:                      tokenizer.ggml.tokens arr[str,248320]  = ["!", "\"", "#", "$", "%", "&", "'", ...
WARNING:llama.cpp:llama_model_loader: - kv  35:                  tokenizer.ggml.token_type arr[i32,248320]  = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, ...
WARNING:llama.cpp:llama_model_loader: - kv  36:                      tokenizer.ggml.merges arr[str,247587]  = ["Ġ Ġ", "ĠĠ ĠĠ", "i n", "Ġ t",...
WARNING:llama.cpp:llama_model_loader: - kv  37:                tokenizer.ggml.eos_token_id u32              = 248046
WARNING:llama.cpp:llama_model_loader: - kv  38:            tokenizer.ggml.padding_token_id u32              = 248044
WARNING:llama.cpp:llama_model_loader: - kv  39:                tokenizer.ggml.bos_token_id u32              = 248044
WARNING:llama.cpp:llama_model_loader: - kv  40:               tokenizer.ggml.add_bos_token bool             = false
WARNING:llama.cpp:llama_model_loader: - kv  41:                    tokenizer.chat_template str              = {%- set image_count = namespace(value...
WARNING:llama.cpp:llama_model_loader: - kv  42:               general.quantization_version u32              = 2
WARNING:llama.cpp:llama_model_loader: - kv  43:                          general.file_type u32              = 17
WARNING:llama.cpp:llama_model_loader: - kv  44:                      quantize.imatrix.file str              = /models_out/Qwen3.6-35B-A3B-GGUF/Qwen...
WARNING:llama.cpp:llama_model_loader: - kv  45:                   quantize.imatrix.dataset str              = /training_dir/calibration_datav5.txt
WARNING:llama.cpp:llama_model_loader: - kv  46:             quantize.imatrix.entries_count u32              = 510
WARNING:llama.cpp:llama_model_loader: - kv  47:              quantize.imatrix.chunks_count u32              = 802
WARNING:llama.cpp:llama_model_loader: - type  f32:  361 tensors
WARNING:llama.cpp:llama_model_loader: - type q8_0:  184 tensors
WARNING:llama.cpp:llama_model_loader: - type q5_K:  152 tensors
WARNING:llama.cpp:llama_model_loader: - type q6_K:   36 tensors
WARNING:llama.cpp:print_info: file format = GGUF V3 (latest)
WARNING:llama.cpp:print_info: file type   = Q5_K - Medium
WARNING:llama.cpp:print_info: file size   = 23.29 GiB (5.77 BPW)
WARNING:llama.cpp:init_tokenizer: initializing tokenizer for type 2
WARNING:llama.cpp:load: 0 unused tokens
WARNING:llama.cpp:load: control token: 248062 '<|fim_suffix|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248072 '<tts_pad>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248050 '<|box_end|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248048 '<|object_ref_end|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248055 '<|vision_pad|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248060 '<|fim_prefix|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248049 '<|box_start|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248073 '<tts_text_bos>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248052 '<|quad_end|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248054 '<|vision_end|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248075 '<tts_text_bos_single>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248056 '<|image_pad|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248071 '<|audio_end|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248045 '<|im_start|>' is not marked as EOG
WARNING:llama.cpp:load: control token: 248047 '<|object_ref_start|>' is not marked as EOG
WARNING:llama.cpp:llama_context: constructing llama_context
WARNING:llama.cpp:llama_context: n_seq_max     = 1
WARNING:llama.cpp:llama_context: n_ctx         = 32768
WARNING:llama.cpp:llama_context: n_ctx_seq     = 32768
WARNING:llama.cpp:llama_context: n_batch       = 2048
WARNING:llama.cpp:llama_context: n_ubatch      = 512
WARNING:llama.cpp:llama_context: causal_attn   = 1
WARNING:llama.cpp:llama_context: flash_attn    = auto
WARNING:llama.cpp:llama_context: kv_unified    = false
WARNING:llama.cpp:llama_context: freq_base     = 10000000.0
WARNING:llama.cpp:llama_context: freq_scale    = 1
WARNING:llama.cpp:llama_context: n_ctx_seq (32768) < n_ctx_train (262144) -- the full capacity of the model will not be utilized
WARNING:llama.cpp:set_abort_callback: call
WARNING:llama.cpp:llama_context:  CUDA_Host  output buffer size =     0.95 MiB
WARNING:llama.cpp:llama_kv_cache: layer   0: filtered
WARNING:llama.cpp:llama_kv_cache: layer   1: filtered
WARNING:llama.cpp:llama_kv_cache: layer   2: filtered
WARNING:llama.cpp:llama_kv_cache: layer   3: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   4: filtered
WARNING:llama.cpp:llama_kv_cache: layer   5: filtered
WARNING:llama.cpp:llama_kv_cache: layer   6: filtered
WARNING:llama.cpp:llama_kv_cache: layer   7: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer   8: filtered
WARNING:llama.cpp:llama_kv_cache: layer   9: filtered
WARNING:llama.cpp:llama_kv_cache: layer  10: filtered
WARNING:llama.cpp:llama_kv_cache: layer  11: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  12: filtered
WARNING:llama.cpp:llama_kv_cache: layer  13: filtered
WARNING:llama.cpp:llama_kv_cache: layer  14: filtered
WARNING:llama.cpp:llama_kv_cache: layer  15: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  16: filtered
WARNING:llama.cpp:llama_kv_cache: layer  17: filtered
WARNING:llama.cpp:llama_kv_cache: layer  18: filtered
WARNING:llama.cpp:llama_kv_cache: layer  19: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  20: filtered
WARNING:llama.cpp:llama_kv_cache: layer  21: filtered
WARNING:llama.cpp:llama_kv_cache: layer  22: filtered
WARNING:llama.cpp:llama_kv_cache: layer  23: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  24: filtered
WARNING:llama.cpp:llama_kv_cache: layer  25: filtered
WARNING:llama.cpp:llama_kv_cache: layer  26: filtered
WARNING:llama.cpp:llama_kv_cache: layer  27: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  28: filtered
WARNING:llama.cpp:llama_kv_cache: layer  29: filtered
WARNING:llama.cpp:llama_kv_cache: layer  30: filtered
WARNING:llama.cpp:llama_kv_cache: layer  31: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  32: filtered
WARNING:llama.cpp:llama_kv_cache: layer  33: filtered
WARNING:llama.cpp:llama_kv_cache: layer  34: filtered
WARNING:llama.cpp:llama_kv_cache: layer  35: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache: layer  36: filtered
WARNING:llama.cpp:llama_kv_cache: layer  37: filtered
WARNING:llama.cpp:llama_kv_cache: layer  38: filtered
WARNING:llama.cpp:llama_kv_cache: layer  39: dev = CUDA0
WARNING:llama.cpp:llama_kv_cache:      CUDA0 KV buffer size =   640.00 MiB
WARNING:llama.cpp:llama_kv_cache: size =  640.00 MiB ( 32768 cells,  10 layers,  1/1 seqs), K (f16):  320.00 MiB, V (f16):  320.00 MiB
WARNING:llama.cpp:llama_kv_cache: attn_rot_k = 0
WARNING:llama.cpp:llama_kv_cache: attn_rot_v = 0
WARNING:llama.cpp:llama_memory_recurrent, layer   0: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer   1: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer   2: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer   3: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer   4: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer   5: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer   6: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer   7: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer   8: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer   9: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  10: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  11: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  12: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  13: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  14: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  15: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  16: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  17: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  18: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  19: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  20: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  21: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  22: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  23: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  24: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  25: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  26: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  27: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  28: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  29: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  30: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  31: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  32: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  33: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  34: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  35: skipped
WARNING:llama.cpp:llama_memory_recurrent, layer  36: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  37: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent, layer  38: dev = CUDA0
WARNING:llama.cpp:llama_memory_recurrent: layer  39: skipped
WARNING:llama.cpp:llama_memory_recurrent:      CUDA0 RS buffer size =    62.81 MiB
WARNING:llama.cpp:llama_memory_recurrent: size =   62.81 MiB (     1 cells,  40 layers,  1 seqs), R (f32):    2.81 MiB, S (f32):   60.00 MiB
WARNING:llama.cpp:llama_context: enumerating backends
WARNING:llama.cpp:llama_context: backend_ptrs.size() = 2
WARNING:llama.cpp:sched_reserve: reserving ...
WARNING:llama.cpp:sched_reserve: max_nodes = 23456
WARNING:llama.cpp:sched_reserve: reserving full memory module
WARNING:llama.cpp:sched_reserve: worst-case: n_tokens = 512, n_seqs = 1, n_outputs = 1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:sched_reserve: Flash Attention was auto, set to enabled
WARNING:llama.cpp:sched_reserve: resolving fused Gated Delta Net support:
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:sched_reserve: fused Gated Delta Net (autoregressive) enabled
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =   16, n_seqs =  1, n_outputs =   16
WARNING:llama.cpp:sched_reserve: fused Gated Delta Net (chunked) enabled
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =    1, n_seqs =  1, n_outputs =    1
WARNING:llama.cpp:graph_reserve: reserving a graph for ubatch with n_tokens =  512, n_seqs =  1, n_outputs =  512
WARNING:llama.cpp:sched_reserve:      CUDA0 compute buffer size =   493.00 MiB
WARNING:llama.cpp:sched_reserve:  CUDA_Host compute buffer size =    72.02 MiB
WARNING:llama.cpp:sched_reserve: graph nodes  = 3729
WARNING:llama.cpp:sched_reserve: graph splits = 2
WARNING:llama.cpp:sched_reserve: reserve took 35.89 ms, sched copies = 1
INFO:Amina.Brain:Brain Loaded Successfully: Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf (format=chatml)
INFO:     127.0.0.1:58618 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:58618 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:58618 - "GET /api/service/state HTTP/1.1" 200 OK
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Main:Brain health check PASSED (got 2 token(s))
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:Memory manager re-created for Ian with new brain instance.
WARNING:Amina.Main:BRAIN SWAP VERIFIED: Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf (chatml) is now active
INFO:     127.0.0.1:54025 - "POST /api/brain/swap HTTP/1.1" 200 OK
INFO:     127.0.0.1:55181 - "GET /workspace HTTP/1.1" 200 OK
INFO:     127.0.0.1:55181 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:55181 - "GET /api/workspace/preflight HTTP/1.1" 200 OK
INFO:     127.0.0.1:58659 - "WebSocket /ws?session_token=469824de32fc4417a1f8a3dba382d5ce" [accepted]
INFO:     connection open
INFO:Amina.Router:Output Dispatch (text): Voice engine disabled....
INFO:     127.0.0.1:65115 - "POST /api/workspace/deload HTTP/1.1" 200 OK
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:     127.0.0.1:59484 - "POST /api/workspace/plan HTTP/1.1" 200 OK
INFO:     127.0.0.1:64477 - "POST /api/workspace/approve HTTP/1.1" 200 OK
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:Amina.Server:Workspace step 1: 1 console errors
INFO:     127.0.0.1:54024 - "GET /sandbox/a-ski-resort-video-game-you-manage-a-ski-resort-k/index_render.png HTTP/1.1" 200 OK
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file styles.css
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: read_file app.js
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: read_file app.js
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: read_file index.html
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: read_file styles.css
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup reset
WARNING:llama.cpp:ggml_backend_cuda_graph_compute: CUDA graph warmup complete
INFO:Amina.Server:Workspace tool: run <python script to read full app.js>
