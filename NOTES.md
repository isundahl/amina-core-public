# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

**Root cause**: NVIDIA driver updated to CUDA 13.2 (nvidia-smi shows "CUDA Version: 13.2"). The `ctranslate2` package (v4.7.1, latest) bundles `cublas64_12.dll` which depends on CUDA 12 runtime libraries that are no longer in the DLL search path.

**Fix options** (for Ian):
1. Install CUDA 12 Toolkit alongside CUDA 13 and add `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.x\bin` to PATH
2. Wait for ctranslate2 to release a CUDA 13 build
3. Switch to `faster-whisper` v2+ which may not need ctranslate2
4. Set `os.add_dll_directory()` with path to CUDA 12 libs before importing ctranslate2

I just installed the 12.8 toolkits right besides the 13.2:

C:\Users\Ian>nvcc --version
nvcc: NVIDIA (R) Cuda compiler driver
Copyright (c) 2005-2025 NVIDIA Corporation
Built on Wed_Jan_15_19:38:46_Pacific_Standard_Time_2025
Cuda compilation tools, release 12.8, V12.8.61
Build cuda_12.8.r12.8/compiler.35404655_0

(DONE) One of the pytests still fails but gemini said we need to do this:

Starting in Python 3.8, Windows Python completely ignores the system PATH variable when loading C-extensions and DLLs to prevent hijacking attacks. Your system knows exactly where CUDA is, but Python 3.13 is deliberately blinding itself.

Notice the specific phrasing in the traceback: (or one of its dependencies). Python is finding the base cublas file, but it refuses to look in your system PATH to find the rest of the CUDA runtime DLLs it relies on.

We are going to use Option 4 from our original list to bridge this gap.

The Fix
You must explicitly map the DLL directory directly inside your Python code before any AI libraries are imported.

Open src/main_service.py and tests/test_service_state.py (or wherever your central imports begin) and add these two lines at the absolute top of the file, before import faster_whisper or anything else:

Python
import os
os.add_dll_directory(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin")
This acts as a VIP pass, forcing Python to recognize the CUDA 12.8 binaries for Amina's runtime.

A Quick Warning
Run your tests again after adding those lines. If the cublas64_12.dll error vanishes but is immediately replaced by an error complaining about cuDNN, let me know.

The CUDA toolkit we just installed provides the core runtime, but it does not include the deep learning neural network libraries (cuDNN) that ctranslate2 sometimes requires. If that happens, we will drop the cuDNN binaries into your new v12.8 folder.


Also, I downloaded the matching mmproj file for our Gemma4 (gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf) model, I put it in the models folder:

C:\Users\Ian\Desktop\amina-core\models\gemma-4-26B-A4B-it-heretic-mmproj.f16.gguf

(DONE) — Verified: _find_mmproj() wildcard scan picks it up. Gemma3ChatHandler already handles Gemma 4 models via `r"gemma"` regex. Vision params tuned for Gemma 4 in _VISION_MODEL_PARAMS.


- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.

