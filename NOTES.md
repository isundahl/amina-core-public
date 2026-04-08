# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Let's just close the turboquant ticket for now. I'll maybe re-open it later. (DONE)

I made some fixes to the desktop agent inside of my desktop_agent.py script you might want to take. Including that we can't even load the 31B gemma model + the vision without reducing the context. I ran into that issue. I had to reduce context down to 16k to get it to load. (DONE — integrated: normalized 0-1000 coords, resize-before-draw, magenta grid, larger crosshair, presence/frequency penalty, maximize_window/zoom actions)

I am kind of interested in making a gemma 4 31B fine tune specifically for amina, can you help me create one if you think it is a good idea. I basically want it to be Cortana with the added knowledge of running our amina core. Unsloth released documentation saying how to do it and gemini gave me a rundown.

I think we can omit the thinking and just do non-thinking and conversational to decrease the latency. I specifically need help with that step 2. I need you to help me generate those training pairs we need in the correct format. You can make a script that uses our local gemma model to generate the training data if you want. But we need the highest quality data. We want an uncensored loyal Cortana-ish family member personality with the full knowledge of amina core. If she could know me and Maia specifically as family members, that'd be great.

(DONE — Created two scripts:
1. scripts/generate_finetune_data.py — 73 hand-crafted training conversations (ShareGPT format) covering: greetings, personality/identity, family interactions with Ian & Maia, tool tag dispatch for all 13 tools, no-tag conversations, Amina Core technical knowledge, humor/wit, uncensored responses, multi-turn conversations. Optional --use-model flag to generate 50+ more with the local Gemma model. Dataset validated: 22% tool-tagged (good ratio to prevent hallucination), 78% pure conversation.
2. scripts/train_amina_gemma4.py — Full Unsloth QLoRA training pipeline: loads gemma-4-31B-it in 4-bit, LoRA r=16/alpha=32 on all attention+MLP, gradient checkpointing, non-thinking standard template, exports to GGUF. Run generate_finetune_data.py first, then train_amina_gemma4.py.

Next steps for Ian: pip install unsloth peft bitsandbytes trl, then run both scripts. May want to review/edit the 73 hand-crafted conversations in generate_finetune_data.py to refine Amina's voice before training.)

1. The Environment Setup
You will need to install the core unsloth library along with its dependencies: peft for parameter-efficient fine-tuning, bitsandbytes for quantization, and trl.

You can execute the training loop locally on your machine using Unsloth Studio, which natively supports RTX 50 series cards.

2. Generating & Formatting the Dataset

You must strictly maintain the 75% reasoning threshold in your dataset; if you fall below this ratio, you must omit reasoning examples entirely.

You must apply the correct chat templates to your tokenizer before initializing the training run.

Use the gemma-4-thinking template for her internal logic, and the standard gemma-4 template for her non-thinking, conversational variants.

3. The Fine-Tuning Process
You will use Quantized Low-Rank Adaptation (QLoRA) to fine-tune the 31B model.

This method quantizes the pre-trained model weights to 4-bit, drastically reducing the VRAM requirement so it fits comfortably on your hardware.

Watch the loss curve carefully during training. For the 31B model, a loss between 1 and 3 is the normal baseline.

If the loss inflates to 100 or 300, Unsloth's gradient accumulation is not being accounted for properly, meaning you need to update the library.

4. Exporting the Core
You do not need to deal with complex external conversion scripts to get the model running in your main Python service.

You can export the fine-tuned weights directly to a GGUF file using Unsloth's native save methods.

Execute model.save_pretrained_gguf("amina_core", tokenizer, quantization_method = "q4_k_m") at the end of your training script.

This single command creates the exact artifact your local server needs to run her inference.

