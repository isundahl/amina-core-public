# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Okay, but we shouldn't be starting up titanet / nemo if there is no microphone, should we? Those should be tied together, since I feel like it's useless without the microphone: (DONE — TitaNet now deferred until STT is enabled)

[NeMo W 2026-03-25 10:18:57 nemo_logging:405] Megatron num_microbatches_calculator not found, using Apex version.
W0325 10:18:57.848000 31340 Lib\site-packages\torch\distributed\elastic\multiprocessing\redirects.py:29] NOTE: Redirects are currently not supported in Windows or MacOs.
WARNING:nv_one_logger.api.config:OneLogger: Setting error_handling_strategy to DISABLE_QUIETLY_AND_REPORT_METRIC_ERROR for rank (rank=0) with OneLogger disabled. To override: explicitly set error_handling_strategy parameter.
INFO:nv_one_logger.exporter.export_config_manager:Final configuration contains 0 exporter(s)
WARNING:nv_one_logger.training_telemetry.api.training_telemetry_provider:No exporters were provided. This means that no telemetry data will be collected.
INFO:Amina.SpeakerID:Loading TitaNet speaker model...
[NeMo I 2026-03-25 10:19:00 nemo_logging:393] Found existing object C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo.
[NeMo I 2026-03-25 10:19:00 nemo_logging:393] Re-using file from: C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo
[NeMo I 2026-03-25 10:19:00 nemo_logging:393] Instantiating model from pre-trained checkpoint
[NeMo W 2026-03-25 10:19:00 nemo_logging:405] If you intend to do training or fine-tuning, please call the ModelPT.setup_training_data() method and provide a valid configuration file to setup the train data loader.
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

[NeMo W 2026-03-25 10:19:00 nemo_logging:405] If you intend to do validation, please call the ModelPT.setup_validation_data() or ModelPT.setup_multiple_validation_data() method and provide a valid configuration file to setup the validation data loader(s).
    Validation config :
    manifest_filepath: /manifests/combined_fisher_swbd_voxceleb12_librispeech/dev.json
    sample_rate: 16000
    labels: null
    batch_size: 128
    shuffle: false
    num_workers: 15
    pin_memory: true

[NeMo I 2026-03-25 10:19:00 nemo_logging:393] PADDING: 16
[NeMo I 2026-03-25 10:19:00 nemo_logging:393] Model EncDecSpeakerLabelModel was successfully restored from C:\Users\Ian\.cache\torch\NeMo\NeMo_2.6.2\titanet-l\11ba0924fdf87c049e339adbf6899d48\titanet-l.nemo.
INFO:Amina.SpeakerID:TitaNet loaded on cuda:0
INFO:Amina.SpeakerID:Loaded voice profile: Ian ((192,))
INFO:Amina.Main:STT and TTS are OFF by default (saves VRAM). Enable via Settings or API.
INFO:src.outputs.tts_engine:Initializing CosyVoice TTS client...
INFO:src.outputs.tts_engine:CosyVoice TTS client created (server not running — TTS starts on demand via Settings)
INFO:src.outputs.tts_engine:CosyVoice TTS client ready.

Please also work on the user data ticket. (DONE — Phase 1: per-user directories with auto-migration)

Also you can update the Manga ticket to reflect the integration work of the new NovaAnimeXL workflow. Use the example file I put in \tools\comfyui\comfy_manga.py as a starting point for what I want. You can start work on that if you have enough time or save it till next time. (DONE — ticket updated with comfy_manga.py integration plan)