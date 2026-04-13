# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The vision system is still completely broken, at least on desktop. Full log below, but I tried starting TTS and STT. I press vision, and nothing happens. No screenshots. And no STT or microphone listening. I just sit in the vision screen and nothing happens. It also doesn't seem to gate if I have the right models set up, like if vision, stt, or tts were not initialized. Based on the web authentications in the cmd, it seems like it is querying the settings to check, but nothing happens.

Either way, the issue is basically you start vision or screenshot mode on desktop and nothing happens.

(DONE) — Fixed 3 bugs: (1) `_authHeaders()` was never defined in vision.html — the screenshot POST silently failed with a ReferenceError, so the VisionWatcher never started. (2) `deps['vision']` (the GGUF vision model) was never auto-loaded during screenshot mode — the VisionWatcher captured screenshots but had no model to analyze them, silently returning empty strings. Fixed by auto-loading VisionSystem in the `/api/vision/screenshot` endpoint. (3) Added 2 regression tests.

PS C:\Users\Ian\Desktop\amina-core> .\run.bat
Starting Amina...
pygame 2.6.1 (SDL 2.28.4, Python 3.13.11)
Hello from the pygame community. https://www.pygame.org/contribute.html
✅ Injected CUDA Path: C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin
C:\Users\Ian\Desktop\amina-core\src\main_service.py:1669: DeprecationWarning:
        on_event is deprecated, use lifespan event handlers instead.

        Read more about it in the
        [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).

  @app.on_event("startup")
INFO:     Started server process [7612]
INFO:     Waiting for application startup.
INFO:Amina.Music:🎵 Music System Online. (FFmpeg found at: C:\Users\Ian\Desktop\amina-core\ffmpeg.exe)
INFO:Amina.Music:💤 Lazy Indexer: Skipped scan. (Disk=1033 == Index=1033)
INFO:Amina.Main:STT and TTS are OFF by default (saves VRAM). Enable via Settings or API.
INFO:src.outputs.tts_engine:Initializing CosyVoice TTS client...
INFO:src.outputs.tts_engine:CosyVoice TTS client created (server not running — TTS starts on demand via Settings)
INFO:src.outputs.tts_engine:CosyVoice TTS client ready.
INFO:Amina.Main:🔑 Loaded User Registry from user_registry.json
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     127.0.0.1:56891 - "WebSocket /ws?session_token=a23dcfbd77754bbcb882af6bcdc4e5a5" [accepted]
INFO:     connection open
INFO:Amina.Cloudflare:☁️ Cloudflare tunnel is running.
INFO:Amina.Main:☁️ External access via Cloudflare tunnel is active.
INFO:Amina.Main:Scheduler auto-started (background poll active).
INFO:Amina.Telegram:Telegram bot initialized successfully
INFO:Amina.Telegram:Telegram user map updated: 1 users registered
INFO:Amina.Main:Telegram user map: {'Ian': '8119798554'}
INFO:Amina.Main:Telegram receive loop started (2-way messaging active).
INFO:Amina.Main:🌙 Amina started in BACKGROUND mode. Web UI accessible. Awaiting authorization...
INFO:Amina.Main:Mic producer not started (STT disabled). Login via web UI only.
🔒 SYSTEM LOCKED: Awaiting Authorization...
INFO:Amina.ServiceManager:Scheduler Heartbeat started.
INFO:Amina.ServiceManager:Telegram receive loop started.
INFO:     127.0.0.1:55016 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:55016 - "POST /api/vision/screenshot?session_token=a23dcfbd77754bbcb882af6bcdc4e5a5 HTTP/1.1" 200 OK
INFO:     connection closed
INFO:     127.0.0.1:55016 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:55016 - "POST /api/auth/login HTTP/1.1" 200 OK
INFO:Amina.Main:☀️ Transitioning to ACTIVE state for Ian...
INFO:Amina.Main:   Brain model: Qwen3.5-9B-ultra-uncensored-heretic-v2-Q5_K_S.gguf (format: chatml, temp=1.0, repeat_penalty=1.05)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Qwen3.5-9B-ultra-uncensored-heretic-v2-Q5_K_S.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (262144) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:Brain Loaded Successfully: Qwen3.5-9B-ultra-uncensored-heretic-v2-Q5_K_S.gguf (format=chatml)
INFO:Amina.Memory:Switching memory context to: Ian
INFO:Amina.Main:Starting CosyVoice TTS (user setting: tts_enabled=True, voice=p068)...
INFO:Amina.CosyVoice:Starting CosyVoice with user's preferred voice: p068
INFO:Amina.CosyVoice:Launching CosyVoice server...
INFO:     127.0.0.1:56858 - "WebSocket /ws?session_token=70eb3ce47290405a8e983b3eaf885c08" [accepted]
INFO:     connection open
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:48,264 INFO Loading CosyVoice model from C:\Users\Ian\.cache\modelscope\hub\FunAudioLLM\Fun-CosyVoice3-0.5B-2512...
INFO:Amina.CosyVoice:[CosyVoice stderr] Sliding Window Attention is enabled but not implemented for `sdpa`; unexpected results may be encountered.
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:50,360 INFO input frame rate=25
INFO:Amina.CosyVoice:[CosyVoice stderr] C:\Users\Ian\miniconda3\envs\amina_voice\Lib\site-packages\torch\nn\utils\weight_norm.py:144: FutureWarning: `torch.nn.utils.weight_norm` is deprecated in favor of `torch.nn.utils.parametrizations.weight_norm`.
INFO:Amina.CosyVoice:[CosyVoice stderr]   WeightNorm.apply(module, name, dim)
INFO:Amina.CosyVoice:[CosyVoice stderr] C:\Users\Ian\miniconda3\envs\amina_voice\Lib\site-packages\onnxruntime\capi\onnxruntime_inference_collection.py:69: UserWarning: Specified provider 'CUDAExecutionProvider' is not in available provider names.Available providers: 'AzureExecutionProvider, CPUExecutionProvider'
INFO:Amina.CosyVoice:[CosyVoice stderr]   warnings.warn(
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:52,572 INFO use wetext frontend
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:54,244 INFO Model loaded in 6.0s
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:54,253 INFO Truncating reference WAV from 8.8s to 5.0s
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:54,253 INFO Reference voice loaded: C:\Users\Ian\Desktop\amina-core\models\CosyVoice\ears_dataset\p068\emo_neutral_sentences.wav (5.0s)
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:54,665 INFO Starting CosyVoice server on localhost:8999
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:54:54,666 DEBUG Using proactor: IocpProactor
INFO:Amina.CosyVoice:[CosyVoice stderr] INFO:     Started server process [25292]
INFO:Amina.CosyVoice:[CosyVoice stderr] INFO:     Waiting for application startup.
INFO:Amina.CosyVoice:[CosyVoice stderr] INFO:     Application startup complete.
INFO:Amina.CosyVoice:[CosyVoice stderr] INFO:     Uvicorn running on http://localhost:8999 (Press CTRL+C to quit)
INFO:Amina.CosyVoice:[CosyVoice stdout] INFO:     ::1:53121 - "GET /tts/health HTTP/1.1" 200 OK
INFO:Amina.CosyVoice:CosyVoice server ready on port 8999
INFO:Amina.Main:Starting STT microphone (user setting: stt_enabled=True)...
INFO:numexpr.utils:Note: NumExpr detected 24 cores but "NUMEXPR_MAX_THREADS" not set, so enforcing safe limit of 16.
INFO:numexpr.utils:NumExpr defaulting to 16 threads.
[NeMo W 2026-04-13 02:54:59 nemo_logging:405] Megatron num_microbatches_calculator not found, using Apex version.
WARNING:nv_one_logger.api.config:OneLogger: Setting error_handling_strategy to DISABLE_QUIETLY_AND_REPORT_METRIC_ERROR for rank (rank=0) with OneLogger disabled. To override: explicitly set error_handling_strategy parameter.
INFO:nv_one_logger.exporter.export_config_manager:Final configuration contains 0 exporter(s)
WARNING:nv_one_logger.training_telemetry.api.training_telemetry_provider:No exporters were provided. This means that no telemetry data will be collected.
INFO:Amina.SpeakerID:Loading TitaNet speaker model...
[NeMo I 2026-04-13 02:55:01 nemo_logging:393] Found existing object C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo.
[NeMo I 2026-04-13 02:55:01 nemo_logging:393] Re-using file from: C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo
[NeMo I 2026-04-13 02:55:01 nemo_logging:393] Instantiating model from pre-trained checkpoint
[NeMo W 2026-04-13 02:55:01 nemo_logging:405] If you intend to do training or fine-tuning, please call the ModelPT.setup_training_data() method and provide a valid configuration file to setup the train data loader.
    Train config :
    manifest_filepath: /manifests/combined_fisher_swbd_voxceleb12_librispeech/train.json
    sample_rate: 16000
    labels: null
    batch_size: 64
    shuffle: true
    is_tarred: false
    tarred_audio_filepaths: null
    tarred_shard_strategy: scatter
    augmentor:
      noise:
        manifest_path: /manifests/noise/rir_noise_manifest.json
        prob: 0.5
        min_snr_db: 0
        max_snr_db: 15
      speed:
        prob: 0.5
        sr: 16000
        resample_type: kaiser_fast
        min_speed_rate: 0.95
        max_speed_rate: 1.05
    num_workers: 15
    pin_memory: true

[NeMo W 2026-04-13 02:55:01 nemo_logging:405] If you intend to do validation, please call the ModelPT.setup_validation_data() or ModelPT.setup_multiple_validation_data() method and provide a valid configuration file to setup the validation data loader(s).
    Validation config :
    manifest_filepath: /manifests/combined_fisher_swbd_voxceleb12_librispeech/dev.json
    sample_rate: 16000
    labels: null
    batch_size: 128
    shuffle: false
    num_workers: 15
    pin_memory: true

[NeMo I 2026-04-13 02:55:01 nemo_logging:393] PADDING: 16
[NeMo I 2026-04-13 02:55:01 nemo_logging:393] Model EncDecSpeakerLabelModel was successfully restored from C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo.
INFO:Amina.SpeakerID:TitaNet loaded on cuda:0
INFO:Amina.SpeakerID:Loaded voice profile: Ian ((192,))
INFO:src.inputs.microphone:Loading Silero VAD...
Using cache found in C:\Users\Ian/.cache\torch\hub\snakers4_silero-vad_master
INFO:src.inputs.microphone:Loading Whisper model on GPU...
INFO:Amina.SpeakerID:Speaker gate active for: Ian
INFO:src.inputs.microphone:Mic active. Listening with Silero VAD...
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:55:03,239 INFO Truncating reference WAV from 8.8s to 5.0s
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-04-13 02:55:03,239 INFO Reference voice loaded: C:\Users\Ian\Desktop\amina-core\models\CosyVoice\ears_dataset\p068\emo_neutral_sentences.wav (5.0s)
INFO:Amina.CosyVoice:[CosyVoice stdout] INFO:     ::1:53124 - "POST /tts/set_voice HTTP/1.1" 200 OK
INFO:Amina.Server:Voice preference applied: p068
INFO:Amina.Main:☀️ ACTIVE state ready.
INFO:Amina.Main:🧠 MASTER CYCLE (text, user=Ian): System: The user Ian has just logged in. The current local time is 2:55 AM. Greet Ian naturally based on this specific time. Keep it brief (max 1 sentence).
INFO:Amina.Main:⏱️ Context size: ~2518 chars (~629 tokens est.)

[GLM] INFO:Amina.Main:Brain cycle using: Qwen3.5-9B-ultra-uncensored-heretic-v2-Q5_K_S.gguf (chatml)
INFO:Amina.Main:⏱️ TTFT: 0.923s
<think>

</think>

Ian, you're up early—what's the rush at 2:55 AM?INFO:Amina.Main:⏱️ Sentence processed: 1.069s
INFO:Amina.Main:ℹ️ Autonomous tools disabled for user — skipping tag detection.
INFO:Amina.Main:ℹ️ No tool tag found. Normal chat response.
INFO:Amina.Router:Output Dispatch (text): Ian, you're up early—what's the rush at 2:55 AM?...
INFO:Amina.Memory:🔁 Skipping fact extraction — repetitive AI response detected
INFO:     connection closed
INFO:Amina.Main:Main Loop Active (Voice + Text)
INFO:     127.0.0.1:59556 - "GET /live HTTP/1.1" 200 OK
INFO:     127.0.0.1:59556 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:59556 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:59556 - "GET /vision HTTP/1.1" 200 OK
INFO:     127.0.0.1:59556 - "GET /api/service/state HTTP/1.1" 200 OK
INFO:     127.0.0.1:61019 - "GET /api/auth/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:65491 - "GET /api/service/stt HTTP/1.1" 200 OK
INFO:     127.0.0.1:59556 - "GET /api/service/tts HTTP/1.1" 200 OK
INFO:     127.0.0.1:65491 - "GET /api/settings/Ian HTTP/1.1" 200 OK
INFO:     127.0.0.1:54969 - "WebSocket /ws?session_token=70eb3ce47290405a8e983b3eaf885c08" [accepted]
INFO:     connection open

After this we need to do work on our v7 and our automation. We want Amina to be able to do tasks autonomously and make her own schedule. There should be one wake-up period per day where she audits the context of the day and decides if she should schedule anything additional for me, and then for Maia. Maybe just at like midday every day. And if she does decide to, she uses telegram and can potentially send an image or song if she wants to as well.