# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I tested both modes. First bug is that when you generate an image, it displays twice. Both modes are able to generate an image, but it dispalys twice in the results. (DONE — root cause: generate_image_studio() was broadcasting WebSocket image_ready AND returning the image via HTTP, so Image Studio added it twice. Removed the WS broadcast from the studio path; voice/chat path still uses WS.)

Secondly, we should have a main display port for the image you last generated that starts out blank. This display port will be used for selecting an image to be used for image -> image generations, image editing, and also just displaying the last image you generated. It starts out blank. The past results will be displayed behind an optional dropdown at the bottom. (DONE — main viewport shows last generated image with Open/Download actions. Past results in collapsible dropdown at bottom with count badge. Clicking past results loads them into main viewport.)

Thirdly, the prompt adherence and quality is very poor. I asked for a couple well known manga characters and the model got one character right and the other completely wrong. The images are not great right now, that could just be because of the limitations of the models but it seems multiple generations behind SOTA models. I think my prompt could be part of the issue. Like the playlist module, the image module should have a composer like mode where it takes in our request and generates a prompt for the image model that it thinks will best give us the image we want and can edit the settings to help us get a better image. (DONE — "Compose Prompt" button uses brain LLM to rewrite user prompts into optimized SD prompts with proper tags, quality terms, and auto-generated negative prompts. Manga mode uses danbooru-style tags for Illustrious-XL. Composed prompt fills the fields for review before generating.)

I am intersted how you were planning on building in the LoRA pipeline. To create a LoRA, we need 10-15 images from what Gemini said. So I guess we need a baseline character that Illustrious or Z-image knows or we do a completely AI generated character. Gemini said we'd have to do this: Generate a multi-view reference sheet in a single ComfyUI pass, then you rely on Illustrious-XL's exceptional tag adherence. Define a rigid string of physical traits that never changes. And finally, you feed these 15 images into a LoRA trainer, it isolates the common denominator—the specific face and uniform—and discards the background noise.
But I'd also like this strategy to keep in mind it would be ideal if at least 2 characters could stay consistent between frames.

NOTE (Claude): Gemini's approach is correct and aligns with best practices. Here's the concrete plan for the LoRA pipeline:

**Phase 1: Training Data Generation** — Use Image Studio to generate 10-15 images of each character using a rigid trait string (e.g., "1girl, violet eyes, jet-black hair with silver highlights, golden complexion, sharp features"). Use Illustrious-XL's tag adherence for consistency. Generate multi-angle views: front, 3/4, profile, back. Vary poses/expressions but keep the physical traits identical.

**Phase 2: LoRA Training** — kohya_ss (sd-scripts) runs locally. It takes the training images + a config (rank, learning rate, steps). We'd create a simple wrapper that: (1) creates a training folder with images + caption files, (2) launches kohya_ss with preset config, (3) outputs a .safetensors LoRA file to a loras/ directory.

**Phase 3: LoRA Loading** — ComfyUI has a LoraLoader node. We'd add it to the Illustrious workflow between the checkpoint and the CLIP nodes. The Image Studio UI would get a character selector dropdown.

**For 2 characters:** Train one LoRA per character. ComfyUI supports multiple LoraLoader nodes chained together, so you can load both character LoRAs simultaneously. The prompt then references both characters by their trigger words.

**Key constraint:** LoRA training takes ~30-60 min per character on RTX 5090. It's a one-time cost per character. After that, generation with the LoRA is the same speed as without.

Let me know if you want me to start on Phase 1 (the training data generation workflow) or if you want to do a few manual test runs first to nail down the trait strings.