# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---

Okay, I ran: (DONE — llama-cpp-python 0.3.26 upgrade acknowledged, vision code already uses Qwen3VLChatHandler first)
(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade --force-reinstall "venv\llama_cpp_python-0.3.26+cu130.basic-cp313-cp313-win_amd64.whl"
Processing .\venv\llama_cpp_python-0.3.26+cu130.basic-cp313-cp313-win_amd64.whl
...
Successfully installed MarkupSafe-3.0.3 Pillow-12.1.1 diskcache-5.6.3 jinja2-3.1.6 llama-cpp-python-0.3.26 numpy-2.3.2 typing-extensions-4.15.0
and then checked the result:
(venv) C:\Users\Ian\Desktop\amina-core>python -c "from llama_cpp.llama_chat_format import Qwen3VLChatHandler; print('OK')"
OK
I didn't get a chance to check the vision mode yet though. To answer your questions about the comfyui image file: (DONE — image generation fully integrated, ticket 627d02f9 complete)
a. zimage_api.json is in the comfyui subfolder, right next to the script named comfy_image, comfy_manager is also there including my two json workflows for music generation. Now there is one for images.
b. I would prefer a seperate lifecycle, only to save memory. I think either mode might add a lot of usage.
c. The model being used in my comfyui json is z_image_turbo. The safetensors are saved at C:\Users\Ian\Desktop\amina-core\src\tools\comfyui\ComfyUI_windows_portable\ComfyUI\models\diffusion_models\z_image_turbo_b16_u_v2.safetensors. This may be upgraded when a better model becomes available. It also relies on a vae and qwen3 text encoder.