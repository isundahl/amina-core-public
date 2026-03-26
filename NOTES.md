# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can you work on implementing all the functionality from my comfy_manga.py example file into our manga mode / amina core. It supports text or text + image inputs. Can you also delete the images and videos from the comfyui outputs after you copy them. Or even better, just move them. I just don't want two copies of each video or image. (DONE) — Manga page assembly integrated: manga_assembler.py (PIL filter/dialogue/layout), storyboard mode in Image Studio UI, multi-panel generation with IP-Adapter weights, POST /api/image-studio/generate-manga-page endpoint. ComfyUI output cleanup added to comfy_image.py and comfy_ltx.py (files deleted after download).

Can you use 7zip or other encryption method to leave the personal data and images encrypted so that other users couldn't have access to them? Do that if it's easy or save it for a future ticket?

We have a persistent issue with VRAM. Is it possible to dual purpose: C:\Users\Ian\Desktop\amina-core\src\tools\comfyui\ComfyUI_windows_portable\ComfyUI\models\text_encoders\gemma_3_12B_it_fp8_e4m3fn.safetensors as our brain and the text encoder for our video model when we are using the video prompt? Like we switch to that model to workshop our prompts and then we can save the VRAM of a brain when trying to do video prompts. Either that one or a low VRAM model like the 4B abliterated qwen one we have. So that we don't have VRAM issues.

I want to create a public fork of our project. I'm thinking of creating a seperate folder that we can move our most bullet proof modules in one by one with the tests to create a public fork. 