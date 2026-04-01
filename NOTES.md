# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

## Puffin Handler / Qwen3.5-27B Vision (DONE) — Live vision updated (DONE)

You were right — Qwen3.5-27B IS natively multimodal (early-fusion ViT + LLM). I was wrong to call it text-only. The mmproj file is exactly what gives it vision. I've fixed:

1. **puffin_handler.py**: Now uses Qwen3.5-27B-HauhauCS-Aggressive + its mmproj (not the 8B VL model).
2. **find_brain_mmproj() in server.py**: Was FAILING to find mmproj files for Qwen3.5 models because the quant suffix (Q5_K_M) didn't match the mmproj filename (which uses the base name without quant). Added quant-stripped matching. This likely also affected "brain" vision mode.
3. **_find_mmproj() in vision.py**: Same quant-stripped pattern fix.

The original hallucination (puffin → golden retriever) may have been caused by a known llama.cpp batch size bug with Qwen3.5 vision (GitHub issue #19929 — token padding issue). Please test: `python scripts/puffin_handler.py`.

This did not fix anything. But I figured out that actual issue. We had to update our llama cpp fork to support qwen 3.5 vision. It's specifically supported in a handler called Qwen35ChatHandler. I re-installed the latest llama cpp version of the JamePeng fork to make use of that handler. And then I put the updated working code into puffin_handler.py and desktop_agent.py.

I'll paste the highlights below for reference for our live studio which uses vision:

from llama_cpp.llama_chat_format import Qwen35ChatHandler

	chat_handler = Qwen35ChatHandler(
        clip_model_path=MMPROJ_PATH, 
        image_min_tokens=1024,
        image_max_tokens=16384,
        verbose=False
    )

    llm = Llama(
        model_path=MODEL_PATH,
        chat_handler=chat_handler,
        n_gpu_layers=-1,
        n_ctx=8192,
        n_batch=2048,
        flash_attn=True,
        verbose=False,
    )
	
	response = llm.create_chat_completion(
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": "What animal is in this image? Describe what you see."},
                ],
            }
        ],
        max_tokens=2048,
        temperature=0.6,
        present_penalty=1.5,
        stream=True, 
    )

 And then can you just work on one or two of the other tickets.

- **VRAM deload for LTX video**: Ian wants brain deload requirement when using video gen (LTX needs ~24GB). Would need a UI prompt + service check before video generation starts.

The requirement would be similar to like the workspace when we switch to an "agent brain", we'd just make sure our brain is less than 8 GB or that our total brain + (other tools) is not more than 8 GB. We should just make a commonized function before every new tool load that checks how much VRAM we have available and if we don't have enough recommends reducing the brain model, getting rid off TTS, etc. until we do. (DONE — centralized check_vram_available() and check_vram_for_service() in main_service.py with per-service VRAM budgets. GET /api/service/vram endpoint for frontend. Suggests what to unload when VRAM is low. Next step: wire into service startup paths to auto-prompt users.)

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.
