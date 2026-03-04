# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

NOTE (Claude): Gemini's approach is correct and aligns with best practices. Here's the concrete plan for the LoRA pipeline:

**Phase 1: Training Data Generation** — Use Image Studio to generate 10-15 images of each character using a rigid trait string (e.g., "1girl, violet eyes, jet-black hair with silver highlights, golden complexion, sharp features"). Use Illustrious-XL's tag adherence for consistency. Generate multi-angle views: front, 3/4, profile, back. Vary poses/expressions but keep the physical traits identical.

**Phase 2: LoRA Training** — kohya_ss (sd-scripts) runs locally. It takes the training images + a config (rank, learning rate, steps). We'd create a simple wrapper that: (1) creates a training folder with images + caption files, (2) launches kohya_ss with preset config, (3) outputs a .safetensors LoRA file to a loras/ directory.

**Phase 3: LoRA Loading** — ComfyUI has a LoraLoader node. We'd add it to the Illustrious workflow between the checkpoint and the CLIP nodes. The Image Studio UI would get a character selector dropdown.

**For 2 characters:** Train one LoRA per character. ComfyUI supports multiple LoraLoader nodes chained together, so you can load both character LoRAs simultaneously. The prompt then references both characters by their trigger words.

**Key constraint:** LoRA training takes ~30-60 min per character on RTX 5090. It's a one-time cost per character. After that, generation with the LoRA is the same speed as without.

Let me know if you want me to start on Phase 1 (the training data generation workflow) or if you want to do a few manual test runs first to nail down the trait strings.

Ian's response:

Two issues with image studio v0.2. 1. The prompt compose button gives this error: "WARNING:Amina.Server:Prompt compose failed: string indices must be integers, not 'str'". 2. On a new user session I want the main window to start out blank, you should be able to load one of your past images into the main window. But the default state is blank unless a new image or old one has been inputted into that window. (DONE — both fixed: compose bug was treating chat_text string return as dict; main display now starts blank, gallery images load into past results only)

Okay, with Phase 1, the strings look good for now. Let's make that pipeline. The training should also be able to be used on an existing folder of characters if the user wants to input their own. Then it would populate the character drop down. I can add those LoRA loader nodes unless you can do that, but I think we want at least two, I don't want a workflow that doesn't work though. If multiple LoRAs break the picture, it's useless.
Then we need a way to polish the images with dialogue and parse them together to make a comic book / manga. I guess that can be phase 0.3.
Can we also have a dropdown or just a selector button for style, in Manga mode we'd have that traditional colorless newspaper look or the color mode, but we can also have different styles that makes sure keywords are attached to the positive and negative prompt along with our prompt handler to give us that style about a prompt. Choosing "custom" could let the llm infer the style. (DONE — style selector added: Color Manga, Traditional B&W, Watercolor, Custom. Styles inject positive/negative tags into both compose and direct generate paths.)