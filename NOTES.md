# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Cosy Voice still is having issues. It failed when I tried to make a playlist:

INFO:     2607:fb91:2d95:8f11:417a:a06b:50c4:8937:0 - "GET /api/service/composer HTTP/1.1" 200 OK
  0%|          | 0/1 [00:00<?, ?it/s]2026-03-15 00:07:04,602 INFO synthesis text Hold on tight, this squirrel's about to get wild.
INFO:Amina.CosyVoice:[CosyVoice stderr] C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\cli\model.py:103: FutureWarning: `torch.cuda.amp.autocast(args...)` is deprecated. Please use `torch.amp.autocast('cuda', args...)` instead.
INFO:Amina.CosyVoice:[CosyVoice stderr]   with self.llm_context, torch.cuda.amp.autocast(self.fp16 is True and hasattr(self.llm, 'vllm') is False):
INFO:Amina.CosyVoice:[CosyVoice stderr] Exception in thread Thread-2 (llm_job):
INFO:Amina.CosyVoice:[CosyVoice stderr] Traceback (most recent call last):
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\threading.py", line 1045, in _bootstrap_inner
INFO:Amina.CosyVoice:[CosyVoice stderr]     self.run()
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\threading.py", line 982, in run
INFO:Amina.CosyVoice:[CosyVoice stderr]     self._target(*self._args, **self._kwargs)
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\cli\model.py", line 121, in llm_job
INFO:Amina.CosyVoice:[CosyVoice stderr]     for i in token_generator:
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\site-packages\torch\utils\_contextlib.py", line 40, in generator_context
INFO:Amina.CosyVoice:[CosyVoice stderr]     response = gen.send(None)
INFO:Amina.CosyVoice:[CosyVoice stderr]                ^^^^^^^^^^^^^^
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\llm\llm.py", line 479, in inference
INFO:Amina.CosyVoice:[CosyVoice stderr]     assert 151646 in text, '<|endofprompt|> not detected in CosyVoice3 text or prompt_text, check your input!'
INFO:Amina.CosyVoice:[CosyVoice stderr]            ^^^^^^^^^^^^^^
INFO:Amina.CosyVoice:[CosyVoice stderr] AssertionError: <|endofprompt|> not detected in CosyVoice3 text or prompt_text, check your input!
INFO:Amina.CosyVoice:[CosyVoice stderr] C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\cli\model.py:426: FutureWarning: `torch.cuda.amp.autocast(args...)` is deprecated. Please use `torch.amp.autocast('cuda', args...)` instead.
INFO:Amina.CosyVoice:[CosyVoice stderr]   with torch.cuda.amp.autocast(self.fp16):
  0%|          | 0/1 [00:07<?, ?it/s]r]
INFO:Amina.CosyVoice:[CosyVoice stderr] 2026-03-15 00:07:06,203 ERROR Synthesis error: Calculated padded input size per channel: (3). Kernel size: (4). Kernel size can't be greater than actual input size
INFO:Amina.CosyVoice:[CosyVoice stdout] INFO:     ::1:49955 - "POST /tts/synthesize HTTP/1.1" 500 Internal Server Error
ERROR:src.outputs.tts_engine:CosyVoice synthesis failed: 500
WARNING:Amina.Playlist:DJ intro for track 1: TTS returned empty audio
  0%|          | 0/1 [00:00<?, ?it/s]2026-03-15 00:07:08,009 INFO synthesis text Time to bounce with this cute little nut-chaser.
INFO:Amina.CosyVoice:[CosyVoice stderr] Exception in thread Thread-3 (llm_job):
INFO:Amina.CosyVoice:[CosyVoice stderr] Traceback (most recent call last):
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\threading.py", line 1045, in _bootstrap_inner
INFO:Amina.CosyVoice:[CosyVoice stderr]     self.run()
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\threading.py", line 982, in run
INFO:Amina.CosyVoice:[CosyVoice stderr]     self._target(*self._args, **self._kwargs)
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\cli\model.py", line 121, in llm_job
INFO:Amina.CosyVoice:[CosyVoice stderr]     for i in token_generator:
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\miniconda3\envs\amina_voice\Lib\site-packages\torch\utils\_contextlib.py", line 40, in generator_context
INFO:Amina.CosyVoice:[CosyVoice stderr]     response = gen.send(None)
INFO:Amina.CosyVoice:[CosyVoice stderr]                ^^^^^^^^^^^^^^
INFO:Amina.CosyVoice:[CosyVoice stderr]   File "C:\Users\Ian\Desktop\amina-core\models\CosyVoice\cosyvoice\llm\llm.py", line 479, in inference
INFO:Amina.CosyVoice:[CosyVoice stderr]     assert 151646 in text, '<|endofprompt|> not detected in CosyVoice3 text or prompt_text, check your input!'
INFO:Amina.CosyVoice:[CosyVoice stderr]            ^^^^^^^^^^^^^^
INFO:Amina.CosyVoice:[CosyVoice stderr] AssertionError: <|endofprompt|> not detected in CosyVoice3 text or prompt_text, check your input!
  0%|          | 0/1 [00:02<?, ?it/s]r]

The voices for cosyvoice are inside ears_dataset inside the cosy voice folder by the way. Make sure the default voice is loaded from there and then you can pick voices from that dataset when you want to change. (DONE — manager now defaults to ears_dataset first speaker, falls back to amina_reference.wav)
  
Also, we got an error when I tried to reload the brain:


INFO:Amina.Main:   Brain model: Magidonia-24B-v4.3-Q5_K_M.gguf (format: chatml)
INFO:Amina.Brain:🧠 Initializing Llama Engine...
INFO:Amina.Brain:   ► Path: C:\Users\Ian\Desktop\amina-core\models\Magidonia-24B-v4.3-Q5_K_M.gguf
INFO:Amina.Brain:   ► Context: 32768
INFO:Amina.Brain:   ► Flash Attention: True
INFO:Amina.Brain:   ► Batch Size: 2048
llama_context: n_ctx_seq (32768) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
INFO:Amina.Brain:✅ Brain Loaded Successfully.
INFO:Amina.Memory:🧠 Switching memory context to: Ian
C:\Users\Ian\AppData\Local\Temp\pip-req-build-iygpcay3\vendor\llama.cpp\ggml\src\ggml-cuda\ggml-cuda.cu:97: CUDA error
Press any key to continue . . .