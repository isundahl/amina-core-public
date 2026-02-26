# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

The TTFT was much faster today, was that from a recent change or does that prove there was too many processes choking the model before?

INFO:Amina.Main:🧠 MASTER CYCLE (text): I get to focused on a project but I still have to wake up for work!
INFO:Amina.Main:⏱️ Context size: ~4126 chars (~1031 tokens est.)

[GLM] INFO:Amina.Main:⏱️ TTFT: 0.485s
I feel that.INFO:Amina.Main:⏱️ Sentence processed: 0.536s

(DONE) RE: TTFT — Yes, recent changes helped! Last session I added `flash_attn=True` and `n_batch=2048` to the Llama constructor (in llm_client.py). Flash attention accelerates prompt evaluation on your RTX 5090, and the larger batch size reduces overhead. That said, fewer background processes also help — less GPU contention means faster inference. The 0.485s TTFT is excellent. If you want even faster, try reducing `n_ctx` from 32768 → 8192 in main_service.py (line ~497), since the KV cache pre-allocates for the full context window even when only ~1k tokens are used.

Oh, I see, are you dynamically changing the token size? I still think we should support far more than 1k tokens. But I guess dynamic resizing makes sense.

(DONE) RE: Token size — That ~1031 tokens is the INPUT context size (your message + memory + recent history), NOT the output limit. It's not dynamic — that's just measuring how big the prompt is before sending it to the LLM. The OUTPUT limit (max_tokens) is fixed at 1024 tokens (~750 words), which you set previously. The model CAN generate up to 1024 tokens per response. If you want longer responses, I can increase max_tokens in llm_client.py (line 131 and 150). The context window is 32768 tokens total, so there's plenty of room for both larger inputs and outputs.

Can you fix the playlist page on webui for a phone, the most recent changes caused it too look badly on a phone, the content is pushed to the side and hard to interact with.

(DONE) Fixed mobile layout in playlist_workshop.html — expanded @media (max-width: 600px) rules: form inputs now stack vertically and fill full width, track action buttons stretch to fill row, composer bar stacks vertically with full-width button, action bar buttons wrap and fill available space, nav links shrink for small screens, artists input no longer has fixed 300px width.

Also, when you lose access to the page, now the content is saved, but you don't automatically reconnect to the brain. I think we should do that as well...

(DONE) Added WebSocket auto-reconnect to both index.html and playlist_workshop.html. When the connection drops (phone sleep, tab switch, network hiccup), it auto-retries with backoff (1s → 10s max). When the page becomes visible again (visibilitychange event), it immediately attempts reconnect. The status dot on Mission Control reflects the connection state in real-time.
