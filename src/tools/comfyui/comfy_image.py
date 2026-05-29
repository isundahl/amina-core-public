import json
import urllib.request
import urllib.parse
import urllib.error
import time
import random
import os
import asyncio
import logging
import subprocess
import uuid
from mimetypes import guess_type

logger = logging.getLogger("Amina.ImageGen")

# --- CONFIGURATION ---
COMFY_SERVER = os.environ.get("COMFYUI_SERVER", "127.0.0.1:8188")
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
WORKFLOW_FILE = os.path.join(CURRENT_DIR, "zimage_api.json")
COMFY_ROOT = os.path.join(CURRENT_DIR, "ComfyUI_windows_portable")
COMFY_OUTPUT_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "output")

from src.utils.user_paths import get_user_images_dir, get_data_dir

# Legacy path (kept for backward-compat with root-level default images)
IMAGE_OUTPUT_DIR = str(get_data_dir() / "generated_images")

# Workflow node IDs (from zimage_api.json)
POS_PROMPT_NODE = "85"
SAMPLER_NODE = "81"

# --- WORKFLOW CONFIGS ---
# Each workflow defines: file path, prompt node ID, seed node ID, negative prompt node ID (optional)
WORKFLOWS = {
    "normal": {
        "file": os.path.join(CURRENT_DIR, "zimage_api.json"),
        "prompt_node": "85",
        "seed_node": "81",
    },
    "manga": {
        "file": os.path.join(CURRENT_DIR, "NovaAnimeXL.json"),
        "prompt_node": "6",
        "seed_node": "3",
        "negative_node": "7",
        "size_node": "5",
    },
    # img2img: reuses the normal workflow but dynamically injects VAEEncode from an init image.
    # KSampler denoise < 1.0 blends the init image with the new prompt for visual continuity.
    "img2img": {
        "file": os.path.join(CURRENT_DIR, "zimage_api.json"),
        "prompt_node": "85",
        "seed_node": "81",
        "denoise": 0.65,
    },
}


def start_service(deps):
    """Called by ServiceManager. Ensures ComfyUI is running and enables the image tool."""
    logger.info("🎨 Initializing Image Generation Service...")
    if _ensure_server_running():
        deps['image_gen'] = True
        return True
    return False


def stop_service(deps):
    """Called by ServiceManager. Disables the image tool."""
    logger.info("🔻 Shutting down Image Generation Service...")
    if 'image_gen' in deps:
        del deps['image_gen']
    # Note: We don't kill ComfyUI here since the composer may be using it.
    # If composer is also off, the user can stop ComfyUI manually.
    return True


def _ensure_server_running():
    """Checks if ComfyUI is listening. If not, launches it."""
    url = f"http://{COMFY_SERVER}/system_stats"
    try:
        urllib.request.urlopen(url, timeout=2)
        return True
    except Exception:
        logger.info("💤 ComfyUI is not running. Launching...")

    launch_script = os.path.join(COMFY_ROOT, "run_nvidia_gpu.bat")
    if not os.path.exists(launch_script):
        logger.error(f"Could not find launch script: {launch_script}")
        return False

    try:
        subprocess.Popen(
            [launch_script],
            cwd=COMFY_ROOT,
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        logger.info("Waiting for ComfyUI to boot...")
        for _ in range(30):
            try:
                urllib.request.urlopen(url, timeout=2)
                logger.info("ComfyUI is ready.")
                time.sleep(2)
                return True
            except Exception:
                time.sleep(1)
        logger.error("ComfyUI launched but failed to respond in time.")
        return False
    except Exception as e:
        logger.error(f"Failed to launch ComfyUI: {e}")
        return False


def _queue_prompt(workflow):
    """Sends the workflow to ComfyUI for execution."""
    p = {"prompt": workflow}
    data = json.dumps(p).encode('utf-8')
    req = urllib.request.Request(f"http://{COMFY_SERVER}/prompt", data=data)
    response = urllib.request.urlopen(req)
    return json.loads(response.read())['prompt_id']


def _get_history(prompt_id):
    """Fetches the execution history."""
    req = urllib.request.Request(f"http://{COMFY_SERVER}/history/{prompt_id}")
    response = urllib.request.urlopen(req)
    return json.loads(response.read())


def _get_image(filename, subfolder, folder_type):
    """Downloads the raw image data from ComfyUI."""
    data = {"filename": filename, "subfolder": subfolder, "type": folder_type}
    url_values = urllib.parse.urlencode(data)
    req = urllib.request.Request(f"http://{COMFY_SERVER}/view?{url_values}")
    response = urllib.request.urlopen(req)
    return response.read()


def _cleanup_comfy_output(filename, subfolder=""):
    """Remove a file from ComfyUI's output directory after we've saved our copy."""
    source_path = os.path.join(COMFY_OUTPUT_DIR, subfolder, filename) if subfolder else os.path.join(COMFY_OUTPUT_DIR, filename)
    if os.path.exists(source_path):
        try:
            os.remove(source_path)
            logger.debug(f"Cleaned up ComfyUI output: {source_path}")
        except Exception as e:
            logger.warning(f"Failed to cleanup ComfyUI output {source_path}: {e}")


def _upload_file(file_path):
    """Upload a file to ComfyUI's input directory for use as reference."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Cannot find input file: {file_path}")

    filename = os.path.basename(file_path)
    mime_type, _ = guess_type(file_path)
    mime_type = mime_type or 'application/octet-stream'

    with open(file_path, 'rb') as f:
        file_data = f.read()

    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    body = []
    body.append(f"--{boundary}".encode('utf-8'))
    body.append(f'Content-Disposition: form-data; name="image"; filename="{filename}"'.encode('utf-8'))
    body.append(f'Content-Type: {mime_type}'.encode('utf-8'))
    body.append(b'')
    body.append(file_data)
    body.append(f"--{boundary}--".encode('utf-8'))
    body = b'\r\n'.join(body)

    headers = {
        'Content-Type': f'multipart/form-data; boundary={boundary}',
        'Content-Length': str(len(body))
    }

    req = urllib.request.Request(f"http://{COMFY_SERVER}/upload/image", data=body, headers=headers)
    try:
        with urllib.request.urlopen(req) as response:
            resp_json = json.loads(response.read())
            return resp_json['name']
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"File upload failed: {e.code} {e.reason}")


def _run_image_job(positive_text, output_name="amina_image", workflow_name="normal",
                    negative_text=None, width=None, height=None,
                    input_image_path=None, user=None, seed=None):
    """Blocking function: loads workflow, queues generation, polls for result, saves image.
    Returns the saved file path or None on failure.

    workflow_name: 'normal' (z-image turbo) or 'manga' (NovaAnimeXL via IPAdapter)
    input_image_path: optional path to a reference image (uploaded to ComfyUI, injected into LoadImage nodes)
    user: if provided, saves to per-user directory (data/users/{user}/generated_images/)
    """
    wf_config = WORKFLOWS.get(workflow_name, WORKFLOWS["normal"])
    wf_file = wf_config["file"]

    if not os.path.exists(wf_file):
        logger.error(f"Workflow file not found: {wf_file}")
        return None

    with open(wf_file, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    # Upload reference image to ComfyUI if provided
    uploaded_image_name = None
    if input_image_path and os.path.exists(input_image_path):
        try:
            uploaded_image_name = _upload_file(input_image_path)
            logger.info(f"Reference image uploaded to ComfyUI: {uploaded_image_name}")
        except Exception as e:
            logger.warning(f"Failed to upload reference image: {e}")

    # Inject prompt and seed (fixed seed for story mode consistency, random otherwise)
    workflow[wf_config["prompt_node"]]["inputs"]["text"] = positive_text
    workflow[wf_config["seed_node"]]["inputs"]["seed"] = seed if seed is not None else random.randint(1, 10000000000)

    # Inject negative prompt if provided and workflow supports it
    if negative_text and "negative_node" in wf_config:
        workflow[wf_config["negative_node"]]["inputs"]["text"] = negative_text

    # Inject dimensions if provided and workflow supports it
    if "size_node" in wf_config:
        size_node = wf_config["size_node"]
        if width:
            workflow[size_node]["inputs"]["width"] = width
        if height:
            workflow[size_node]["inputs"]["height"] = height

    # img2img mode: inject LoadImage → VAEEncode nodes and rewire KSampler
    if wf_config.get("denoise") and uploaded_image_name:
        workflow["_img2img_load"] = {
            "class_type": "LoadImage",
            "inputs": {"image": uploaded_image_name, "upload": "image"},
            "_meta": {"title": "Load Init Image"},
        }
        workflow["_img2img_enc"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["_img2img_load", 0], "vae": ["86", 0]},
            "_meta": {"title": "VAE Encode Init"},
        }
        workflow[wf_config["seed_node"]]["inputs"]["latent_image"] = ["_img2img_enc", 0]
        workflow[wf_config["seed_node"]]["inputs"]["denoise"] = wf_config["denoise"]
    elif workflow_name == "img2img":
        # img2img requested but upload failed — fall back to normal txt2img silently
        pass

    # Inject reference image into all LoadImage nodes in the workflow (IPAdapter path)
    if uploaded_image_name and not wf_config.get("denoise"):
        for node_id, node_data in workflow.items():
            if isinstance(node_data, dict) and node_data.get("class_type") == "LoadImage":
                node_data["inputs"]["image"] = uploaded_image_name
    elif workflow_name == "manga" and "18" in workflow:
        # No reference image — bypass IPAdapter and remove its nodes
        # so ComfyUI doesn't try to load hardcoded default images
        workflow[wf_config["seed_node"]]["inputs"]["model"] = ["4", 0]
        for nid in ["14", "15", "18", "19", "20", "21", "33"]:
            workflow.pop(nid, None)

    # Queue the generation
    try:
        prompt_id = _queue_prompt(workflow)
        logger.info(f"Image generation queued: {prompt_id}")
    except Exception as e:
        logger.error(f"Failed to queue image job: {e}")
        return None

    # Poll until completion (max 120s)
    for _ in range(120):
        try:
            history = _get_history(prompt_id)
            if prompt_id in history:
                outputs = history[prompt_id].get("outputs", {})
                for node_id in outputs:
                    node_output = outputs[node_id]
                    if 'images' in node_output:
                        for image in node_output['images']:
                            image_data = _get_image(
                                image['filename'],
                                image['subfolder'],
                                image['type']
                            )
                            # Save to per-user directory
                            save_dir = str(get_user_images_dir(user))
                            safe_name = "".join(
                                c for c in output_name
                                if c.isalnum() or c in (' ', '-', '_', '.')
                            ).strip()
                            if not safe_name:
                                safe_name = "amina_image"
                            filename = f"{safe_name}_{int(time.time())}.png"
                            save_path = os.path.join(save_dir, filename)
                            with open(save_path, "wb") as f:
                                f.write(image_data)
                            logger.info(f"Image saved: {save_path}")
                            _cleanup_comfy_output(image['filename'], image['subfolder'])
                            return save_path
        except Exception as e:
            logger.debug(f"Polling: {e}")
        time.sleep(1)

    logger.error("Image generation timed out.")
    return None


async def generate_image(prompt_text, deps, source="voice", user=None):
    """Async entry point for the orchestrator. Generates an image and broadcasts to web UI."""
    router = deps.get('router')

    # Announce
    if router:
        await router.dispatch("Generating your image now...", mode=source)

    # Auto-start ComfyUI if not running (needed for autonomous wake-up cycles)
    server_ok = await asyncio.to_thread(_ensure_server_running)
    if not server_ok:
        if router:
            await router.dispatch("Image generation failed — ComfyUI could not start.", mode=source)
        return "Image generation failed — ComfyUI could not start."

    # Run blocking ComfyUI job in thread
    file_path = await asyncio.to_thread(
        _run_image_job,
        prompt_text,
        "amina_image",
        "normal",
        None, None, None, None,
        user,
    )

    if file_path and os.path.exists(file_path):
        filename = os.path.basename(file_path)
        # URL includes user subfolder if applicable
        image_url = f"/api/images/{user}/{filename}" if user else f"/api/images/{filename}"

        if router:
            await router.dispatch("Your image is ready.", mode=source)

        # Broadcast to web clients
        from src.interface.server import broadcast_event
        await broadcast_event({
            "type": "image_ready",
            "url": image_url,
            "filename": filename
        })

        # Deliver image to Telegram when the request originated from Telegram
        if source == "telegram" and user:
            telegram_bot = deps.get('telegram_bot')
            if telegram_bot and getattr(telegram_bot, 'available', False):
                try:
                    await telegram_bot.send_media_to_user(user, file_path, media_type="photo")
                    logger.info(f"Telegram image delivery: {filename} → {user}")
                except Exception as e:
                    logger.error(f"Telegram image delivery failed: {e}")

        return f"Image generated and saved: {filename}"
    else:
        if router:
            await router.dispatch("Image generation failed.", mode=source)
        return "Image generation failed."


async def generate_image_studio(prompt_text, workflow_name="normal",
                                negative_text=None, width=None, height=None,
                                input_image_path=None, user=None, seed=None):
    """API entry point for the Image Studio page. Returns image info dict."""
    if not _ensure_server_running():
        return {"error": "ComfyUI is not running and could not be started"}

    file_path = await asyncio.to_thread(
        _run_image_job,
        prompt_text,
        "amina_image",
        workflow_name,
        negative_text,
        width,
        height,
        input_image_path,
        user,
        seed,
    )

    if file_path and os.path.exists(file_path):
        filename = os.path.basename(file_path)
        image_url = f"/api/images/{user}/{filename}" if user else f"/api/images/{filename}"
        # No WebSocket broadcast here — Image Studio gets the result via HTTP response.
        # The generate_image() path (voice/chat) still broadcasts via WebSocket.
        return {"url": image_url, "filename": filename}
    else:
        return {"error": "Image generation failed"}


def _run_manga_panel_job(positive_text, negative_text=None,
                         width=832, height=1216,
                         input_image_name=None, ip_weight=0.65,
                         user=None, lora_name=None, lora_strength=0.8):
    """Generate a single manga panel with IP-Adapter weight control.

    Unlike _run_image_job, this always uses the 'manga' workflow and accepts
    an already-uploaded ComfyUI image name (not a local path) plus ip_weight.
    lora_name: optional LoRA filename (e.g. "character.safetensors") for consistency.
    Returns raw image bytes or None on failure.
    """
    wf_config = WORKFLOWS["manga"]
    wf_file = wf_config["file"]

    if not os.path.exists(wf_file):
        logger.error(f"Manga workflow file not found: {wf_file}")
        return None

    with open(wf_file, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    # Inject LoRA between checkpoint and downstream nodes when requested.
    # lora_model_ref / lora_clip_ref track what model/clip source the rest
    # of the workflow should connect to (either checkpoint directly or via LoRA).
    lora_model_ref = ["4", 0]
    lora_clip_ref = ["4", 1]
    if lora_name:
        workflow["_lora"] = {
            "class_type": "LoraLoader",
            "inputs": {
                "lora_name": lora_name,
                "strength_model": lora_strength,
                "strength_clip": lora_strength,
                "model": ["4", 0],
                "clip": ["4", 1],
            },
            "_meta": {"title": "LoRA Loader"},
        }
        lora_model_ref = ["_lora", 0]
        lora_clip_ref = ["_lora", 1]
        # Redirect CLIP text encode nodes to use LoRA-modified clip
        for nid in ["6", "7"]:
            if nid in workflow:
                workflow[nid]["inputs"]["clip"] = lora_clip_ref
        logger.info(f"LoRA injected: {lora_name} (strength={lora_strength})")

    # Set prompt, seed, negative, dimensions
    workflow[wf_config["prompt_node"]]["inputs"]["text"] = positive_text
    workflow[wf_config["seed_node"]]["inputs"]["seed"] = random.randint(1, 10000000000)

    if negative_text:
        workflow[wf_config["negative_node"]]["inputs"]["text"] = negative_text

    workflow[wf_config["size_node"]]["inputs"]["width"] = width
    workflow[wf_config["size_node"]]["inputs"]["height"] = height

    # IP-Adapter weight and model wiring
    if "18" in workflow:
        if ip_weight > 0 and input_image_name:
            workflow["18"]["inputs"]["weight"] = ip_weight
            # Wire IPAdapter to use LoRA-modified model (or checkpoint directly)
            workflow["18"]["inputs"]["model"] = lora_model_ref
            # Wire sampler model through IPAdapter
            workflow["3"]["inputs"]["model"] = ["18", 0]
            # Set reference image on LoadImage nodes
            for node_id, node_data in workflow.items():
                if isinstance(node_data, dict) and node_data.get("class_type") == "LoadImage":
                    node_data["inputs"]["image"] = input_image_name
        else:
            # Bypass IPAdapter — wire sampler to LoRA output (or checkpoint directly)
            workflow["3"]["inputs"]["model"] = lora_model_ref
            # Remove IPAdapter-related nodes so ComfyUI doesn't try to
            # load their hardcoded default images (which may not exist)
            for nid in ["14", "15", "18", "19", "20", "21", "33"]:
                workflow.pop(nid, None)

    # Queue and poll
    try:
        prompt_id = _queue_prompt(workflow)
    except Exception as e:
        logger.error(f"Failed to queue manga panel: {e}")
        return None

    for _ in range(120):
        try:
            history = _get_history(prompt_id)
            if prompt_id in history:
                outputs = history[prompt_id].get("outputs", {})
                for node_id in outputs:
                    node_output = outputs[node_id]
                    if 'images' in node_output:
                        for image in node_output['images']:
                            image_data = _get_image(
                                image['filename'],
                                image['subfolder'],
                                image['type']
                            )
                            _cleanup_comfy_output(image['filename'], image['subfolder'])
                            return image_data
        except Exception as e:
            logger.debug(f"Polling panel: {e}")
        time.sleep(1)

    logger.error("Manga panel generation timed out.")
    return None


async def generate_manga_page(storyboard, dialogues=None, shapes=None,
                               ref_image_path=None, manga_filter=None,
                               style=None, user=None,
                               lora_name=None, lora_strength=0.8):
    """Generate a multi-panel manga page with character consistency.

    Args:
        storyboard: list of dicts with: prompt, negative, width, height, ip_weight
        dialogues: optional list of dialogue strings (one per panel)
        shapes: optional list of bubble shapes per panel
        ref_image_path: optional local path to character reference image
        manga_filter: optional filter ("greyscale", "ink", "binary", or None)
        style: manga style for auto-prepending tags ("color", "bw", "watercolor")
        user: user ID for per-user output directory
        lora_name: optional LoRA filename for character consistency across all panels
        lora_strength: LoRA model and clip strength (0.0-1.0, default 0.8)

    Returns:
        dict with url/filename or error
    """
    from PIL import Image as PILImage
    from src.tools.comfyui.manga_assembler import (
        apply_manga_filter,
        assemble_manga_page,
    )
    import io

    if not _ensure_server_running():
        return {"error": "ComfyUI is not running and could not be started"}

    if not storyboard or len(storyboard) > 5:
        return {"error": "Storyboard must have 1-5 panels"}

    # Style tags for auto-prepending
    _style_tags = {
        "color": "anime coloring, vibrant colors, cel shading, detailed",
        "bw": "monochrome, greyscale, manga, screentone, ink, traditional media",
        "watercolor": "watercolor (medium), soft colors, painted, fluid brushstrokes",
    }

    # Upload reference image once if provided
    uploaded_image_name = None
    if ref_image_path and os.path.exists(ref_image_path):
        try:
            uploaded_image_name = await asyncio.to_thread(_upload_file, ref_image_path)
            logger.info(f"Character reference uploaded: {uploaded_image_name}")
        except Exception as e:
            logger.warning(f"Failed to upload character reference: {e}")

    # Generate each panel
    panel_images = []
    for i, panel in enumerate(storyboard):
        prompt = panel.get("prompt", "")
        negative = panel.get("negative")
        w = panel.get("width", 832)
        h = panel.get("height", 1216)
        ip_w = panel.get("ip_weight", 0.65)

        # Per-panel LoRA overrides the global fallback (V1.3)
        panel_lora = panel.get("lora_name") or lora_name
        panel_strength = float(panel.get("lora_strength", lora_strength))

        # Auto-prepend style tags
        if style and style in _style_tags:
            prompt = f"{_style_tags[style]}, {prompt}"

        logger.info(f"Generating panel {i+1}/{len(storyboard)} ({w}x{h}, ip={ip_w})"
                    + (f" [LoRA: {panel_lora}]" if panel_lora else ""))

        image_data = await asyncio.to_thread(
            _run_manga_panel_job,
            prompt, negative, w, h,
            uploaded_image_name, ip_w, user,
            panel_lora, panel_strength,
        )

        if image_data is None:
            return {"error": f"Panel {i+1} generation failed"}

        img = PILImage.open(io.BytesIO(image_data))
        panel_images.append(img)

    # Apply manga filter to each panel if requested
    if manga_filter and manga_filter != "none":
        panel_images = [apply_manga_filter(img, manga_filter) for img in panel_images]
        # Convert filtered images back to RGB for assembly
        panel_images = [img.convert("RGB") if img.mode != "RGB" else img for img in panel_images]

    # Assemble the page
    page = assemble_manga_page(panel_images, dialogues=dialogues, shapes=shapes)
    if page is None:
        return {"error": "Page assembly failed"}

    # Save assembled page
    save_dir = str(get_user_images_dir(user))

    filename = f"manga_page_{int(time.time())}.png"
    save_path = os.path.join(save_dir, filename)
    page.save(save_path, "PNG")
    logger.info(f"Manga page assembled and saved: {save_path}")

    image_url = f"/api/images/{user}/{filename}" if user else f"/api/images/{filename}"
    return {"url": image_url, "filename": filename}
