# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Let's make sure to keep refining agent mode. It should work like you. It can make multiple files inside a project folder inside the sandbox and recursively write and read files. We put the previous work, context, and md file into the context as it recursively work and the tests. (DONE — V2.5: multi-file output, read_file/list_files in SandboxManager, file listing in context)

Let's connect the mmproj file to the 27B version so that it can have vision too with the screenshots and just in general. (DONE — VisionSystem now uses brain model's mmproj if available. When starting vision, it checks if the current brain model has a matching mmproj file and uses the brain model for vision instead of the 4B default.)

I think this is the issue with the cosy voice module: (DONE — Docker import removed entirely, it was dead code. Also added HF_HUB_OFFLINE + TRANSFORMERS_OFFLINE env vars to suppress modelscope network calls.)

Is it attempting to use docker? Do we need to use that? My script didn't need that when I was testing. (DONE — No, Docker was dead code from an old iteration. The docker import, docker.from_env() call, and docker_client attribute have all been removed. Also removed the legacy _wait_for_voice_health() that polled a vLLM server. CosyVoice uses subprocess + HTTP, not Docker.)

NOTE for Ian: The CosyVoice "wetext" frontend dependency (pengzhendong/wetext) still makes network calls to modelscope.cn despite MODELSCOPE_OFFLINE=True. I added HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1 which may help. If the network calls persist, the wetext package may need to be patched to use local-only mode, or run CosyVoice without internet to test if the cached copy works offline.

NOTE for Ian: The mmproj connection means your 27B brain model will now be used for vision when you start vision. However, running the 27B model for BOTH brain and vision requires loading it twice, which won't fit in GPU VRAM — vision will fall back to CPU. For shared-model vision (single copy, zero extra VRAM), a deeper architectural change is needed. The current approach works but with CPU-speed vision inference.