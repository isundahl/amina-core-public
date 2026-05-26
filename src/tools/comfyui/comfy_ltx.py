import json
import subprocess
import urllib.request
import urllib.error
import urllib.parse
import uuid
import time
import os
import asyncio
import logging
import websocket
from mimetypes import guess_type

logger = logging.getLogger("Amina.VideoGen")

# --- CONFIGURATION ---
COMFY_SERVER = os.environ.get("COMFYUI_SERVER", "127.0.0.1:8188")
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
COMFY_ROOT = os.path.join(CURRENT_DIR, "ComfyUI_windows_portable")
COMFY_OUTPUT_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "output")
COMFY_INPUT_DIR = os.path.join(COMFY_ROOT, "ComfyUI", "input")

from src.utils.user_paths import get_user_videos_dir, get_data_dir

# Legacy path (kept for backward-compat with root-level default videos)
VIDEO_OUTPUT_DIR = str(get_data_dir() / "generated_videos")

# Workflow files
WORKFLOWS = {
    "t2v": {
        "file": os.path.join(CURRENT_DIR, "LTX2.3-API-Default.json"),
        "description": "Text-to-Video (no input image needed)",
    },
    "i2v": {
        "file": os.path.join(CURRENT_DIR, "LTX2.3-API-CustomImage.json"),
        "description": "Image-to-Video (requires input image)",
    },
    "i2v_audio": {
        "file": os.path.join(CURRENT_DIR, "LTX2.3-API-CustomAudio_I2V.json"),
        "description": "Image-to-Video with audio reactive",
    },
}


# --- SERVICE LIFECYCLE ---

def start_service(deps):
    """Called by ServiceManager. Ensures ComfyUI is running and enables the video tool."""
    logger.info("Initializing Video Generation Service...")
    if _ensure_server_running():
        deps['video_gen'] = True
        return True
    return False


def stop_service(deps):
    """Called by ServiceManager. Disables the video tool."""
    logger.info("Shutting down Video Generation Service...")
    if 'video_gen' in deps:
        del deps['video_gen']
    return True


def _ensure_server_running():
    """Checks if ComfyUI is listening. Reuses comfy_image's launcher if needed."""
    url = f"http://{COMFY_SERVER}/system_stats"
    try:
        urllib.request.urlopen(url, timeout=2)
        return True
    except Exception:
        pass

    # Delegate to comfy_image's launcher (shared ComfyUI instance)
    try:
        import src.tools.comfyui.comfy_image as comfy_image
        return comfy_image._ensure_server_running()
    except Exception as e:
        logger.error(f"Failed to launch ComfyUI: {e}")
        return False


# --- COMFYUI COMMUNICATION (BLOCKING) ---

def _upload_file(file_path):
    """Upload a file to ComfyUI's input directory."""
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


def _queue_and_wait(prompt_workflow, ws_timeout=300):
    """Queue a workflow and wait for completion via WebSocket. BLOCKING.

    ws_timeout: seconds to wait for each WebSocket message (default 5 min).
    Raises RuntimeError if ComfyUI stops responding within that window.
    """
    client_id = str(uuid.uuid4())
    ws = websocket.WebSocket()
    try:
        ws.connect(f"ws://{COMFY_SERVER}/ws?clientId={client_id}", timeout=ws_timeout)
    except Exception as e:
        raise RuntimeError(f"Cannot connect to ComfyUI WebSocket: {e}") from e

    p = {"prompt": prompt_workflow, "client_id": client_id}
    data = json.dumps(p).encode('utf-8')
    headers = {'Content-Type': 'application/json'}
    req = urllib.request.Request(f"http://{COMFY_SERVER}/prompt", data=data, headers=headers)

    try:
        try:
            response = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e:
            error_msg = e.read().decode('utf-8')
            raise RuntimeError(f"ComfyUI server error ({e.code}): {error_msg}") from e

        prompt_id = json.loads(response.read())['prompt_id']
        logger.info(f"Video generation queued: {prompt_id}")

        while True:
            try:
                out = ws.recv()
            except Exception as e:
                raise RuntimeError(f"ComfyUI WebSocket error while waiting for job {prompt_id}: {e}") from e
            if isinstance(out, str):
                message = json.loads(out)
                if message['type'] == 'executing':
                    msg_data = message['data']
                    if msg_data['node'] is None and msg_data['prompt_id'] == prompt_id:
                        break
    finally:
        ws.close()

    req = urllib.request.Request(f"http://{COMFY_SERVER}/history/{prompt_id}")
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read())[prompt_id]


def _parse_video_output(history_data):
    """Extract video filename from ComfyUI history output."""
    outputs = history_data.get('outputs', {})
    for node_id, node_output in outputs.items():
        for key, val_list in node_output.items():
            if isinstance(val_list, list):
                for item in val_list:
                    if isinstance(item, dict) and 'filename' in item:
                        fname = item['filename']
                        subfolder = item.get('subfolder', '')
                        folder_type = item.get('type', 'output')
                        return fname, subfolder, folder_type
    return None, None, None


def _download_video(filename, subfolder, folder_type):
    """Download a video file from ComfyUI output."""
    data = {"filename": filename, "subfolder": subfolder, "type": folder_type}
    url_values = urllib.parse.urlencode(data)
    req = urllib.request.Request(f"http://{COMFY_SERVER}/view?{url_values}")
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return response.read()
    except Exception as e:
        raise RuntimeError(f"Failed to download video '{filename}' from ComfyUI: {e}") from e


# --- WORKFLOW MUTATION ---

def _mutate_workflow(data, pos_prompt, neg_prompt, input_image_path=None,
                     input_audio_path=None, use_distilled=True,
                     width=768, height=512, duration_seconds=9, audio_start=0):
    """Mutate a loaded workflow JSON with the given parameters. Returns prompt_workflow dict."""
    uploaded_image_name = None
    uploaded_audio_name = None

    if input_image_path:
        uploaded_image_name = _upload_file(input_image_path)
    if input_audio_path:
        uploaded_audio_name = _upload_file(input_audio_path)

    # Auto-bypass I2V nodes if no image provided (prevents ghost-image crashes)
    if not input_image_path:
        i2v_node_ids = [nid for nid, ndata in data.items()
                        if isinstance(ndata, dict) and ndata.get("class_type") == "LTXVImgToVideoInplace"]
        for node_id, node_data in data.items():
            if not isinstance(node_data, dict):
                continue
            if node_data.get("class_type") == "Any Switch (rgthree)":
                for key, val in list(node_data.get("inputs", {}).items()):
                    if isinstance(val, list) and val[0] in i2v_node_ids:
                        del node_data["inputs"][key]

    prompt_workflow = {}
    for node_id, node_data in data.items():
        if not isinstance(node_data, dict) or "class_type" not in node_data:
            continue

        class_type = node_data["class_type"]

        # Audio handling
        audio_classes = ["VHS_LoadAudio", "LoadAudio", "AALoadAudio", "AudioLoad"]
        if class_type in audio_classes:
            if uploaded_audio_name:
                node_data["inputs"]["audio"] = uploaded_audio_name
            else:
                node_data["inputs"]["audio"] = ""

        # Prompt injection
        if class_type == "CLIPTextEncode":
            text_val = node_data.get("inputs", {}).get("text", "")
            if "blurry" in text_val.lower() or "artifacts" in text_val.lower():
                node_data["inputs"]["text"] = neg_prompt
            else:
                node_data["inputs"]["text"] = pos_prompt

        # Random seed
        if class_type == "RandomNoise":
            node_data["inputs"]["noise_seed"] = int(time.time() * 1000)

        # Dynamic parameter overrides
        if class_type == "INTConstant":
            node_title = node_data.get("_meta", {}).get("title", "")
            if node_title == "Steps":
                node_data["inputs"]["value"] = 8 if use_distilled else 30
            elif node_title == "Width":
                node_data["inputs"]["value"] = width
            elif node_title == "Height":
                node_data["inputs"]["value"] = height
            elif "Length" in node_title:
                node_data["inputs"]["value"] = duration_seconds

        # Audio trim sync
        if class_type == "TrimAudioDuration":
            node_data["inputs"]["duration"] = duration_seconds
            node_data["inputs"]["start_index"] = audio_start

        # Force image resize to match requested dimensions
        if class_type == "ResizeImagesByLongerEdge":
            node_data["inputs"]["longer_edge"] = max(width, height)

        # CFG scale
        if class_type == "PrimitiveFloat" and node_data.get("_meta", {}).get("title") == "CFG":
            node_data["inputs"]["value"] = 1.0 if use_distilled else 3.5

        # Frame-to-frame continuity for I2V
        if class_type == "LTXVImgToVideoInplace":
            node_data["inputs"]["strength"] = 0.68

        # Motion suppression
        if "motion_bucket" in node_data.get("inputs", {}):
            node_data["inputs"]["motion_bucket"] = 64
        if "noise_aug" in node_data.get("inputs", {}):
            node_data["inputs"]["noise_aug"] = 0.01

        # Compression disable for clarity
        if class_type == "LTXVPreprocess":
            node_data["inputs"]["img_compression"] = 0

        # Model selection (distilled vs dev)
        if class_type == "UNETLoader (GGUF)":
            if use_distilled:
                filename = r"distilled\ltx-2.3-22b-distilled-Q8_0.gguf"
            else:
                filename = "ltx-2.3-22b-dev-Q8_0.gguf"
            node_data["inputs"]["unet_name"] = filename

        # VAE decode quality settings
        if class_type == "LTXVSpatioTemporalTiledVAEDecode":
            node_data["inputs"]["temporal_tile_length"] = 16
            node_data["inputs"]["temporal_overlap"] = 4
            node_data["inputs"]["spatial_tiles"] = 4

        # Remove legacy VAEDecode samples
        if class_type == "VAEDecode":
            if "samples" in node_data["inputs"]:
                del node_data["inputs"]["samples"]

        # GGUF loader memory mode
        if class_type == "UnetLoaderGGUF":
            node_data["inputs"]["device_logic"] = "lowvram" if not use_distilled else "auto"

        # Image injection
        if class_type == "LoadImage" and uploaded_image_name:
            node_data["inputs"]["image"] = uploaded_image_name

        prompt_workflow[node_id] = node_data

    return prompt_workflow


# --- BLOCKING JOB ---

def _run_video_job(pos_prompt, neg_prompt="", workflow_name="t2v",
                   input_image_path=None, input_audio_path=None,
                   use_distilled=True, width=768, height=512,
                   duration_seconds=9, audio_start=0, user=None):
    """BLOCKING function: loads workflow, queues generation, waits for result, saves video.
    Returns the saved file path or None on failure.
    """
    wf_config = WORKFLOWS.get(workflow_name, WORKFLOWS["t2v"])
    wf_file = wf_config["file"]

    if not os.path.exists(wf_file):
        logger.error(f"Workflow file not found: {wf_file}")
        return None

    with open(wf_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate it's an API JSON (not visual UI JSON)
    if "nodes" in data and "links" in data:
        logger.error("Loaded visual UI JSON instead of API JSON")
        return None

    try:
        prompt_workflow = _mutate_workflow(
            data, pos_prompt, neg_prompt, input_image_path,
            input_audio_path, use_distilled, width, height,
            duration_seconds, audio_start
        )
        history_data = _queue_and_wait(prompt_workflow)
    except Exception as e:
        logger.error(f"Video generation failed: {e}")
        return None

    fname, subfolder, folder_type = _parse_video_output(history_data)
    if not fname:
        logger.error("No video output found in ComfyUI history")
        return None

    # Download and save the video
    try:
        video_data = _download_video(fname, subfolder, folder_type)
    except Exception as e:
        logger.error(f"Failed to download video from ComfyUI: {e}")
        return None

    # Save to per-user directory
    save_dir = str(get_user_videos_dir(user))

    safe_name = "".join(
        c for c in pos_prompt[:60]
        if c.isalnum() or c in (' ', '-', '_')
    ).strip()
    if not safe_name:
        safe_name = "amina_video"
    filename = f"{safe_name}_{int(time.time())}.mp4"
    save_path = os.path.join(save_dir, filename)

    with open(save_path, "wb") as f:
        f.write(video_data)
    logger.info(f"Video saved: {save_path} ({len(video_data)} bytes)")

    # Clean up ComfyUI output to avoid duplicates
    comfy_source = os.path.join(COMFY_OUTPUT_DIR, subfolder, fname) if subfolder else os.path.join(COMFY_OUTPUT_DIR, fname)
    if os.path.exists(comfy_source):
        try:
            os.remove(comfy_source)
            logger.debug(f"Cleaned up ComfyUI video output: {comfy_source}")
        except Exception as e:
            logger.warning(f"Failed to cleanup ComfyUI video output: {e}")

    return save_path


# --- ASYNC ENTRY POINTS ---

async def generate_video(prompt_text, deps, source="voice", user=None,
                         neg_prompt="", workflow_name="t2v",
                         input_image_path=None, use_distilled=True):
    """Async entry point for the orchestrator. Generates a video and broadcasts to web UI."""
    router = deps.get('router')

    if router:
        await router.dispatch("Generating your video now...", mode=source)

    # Default negative prompt for quality
    if not neg_prompt:
        neg_prompt = "blurry, low resolution, artifacts, distorted, morphing"

    file_path = await asyncio.to_thread(
        _run_video_job,
        prompt_text, neg_prompt, workflow_name,
        input_image_path, None,
        use_distilled, 768, 512, 9, 0, user,
    )

    if file_path and os.path.exists(file_path):
        filename = os.path.basename(file_path)
        video_url = f"/api/videos/{user}/{filename}" if user else f"/api/videos/{filename}"

        if router:
            await router.dispatch("Your video is ready.", mode=source)

        # Broadcast to web clients
        from src.interface.server import broadcast_event
        await broadcast_event({
            "type": "video_ready",
            "url": video_url,
            "filename": filename
        })

        # Deliver video to Telegram when the request originated from Telegram
        if source == "telegram" and user:
            telegram_bot = deps.get('telegram_bot')
            if telegram_bot and getattr(telegram_bot, 'available', False):
                try:
                    await telegram_bot.send_media_to_user(user, file_path, media_type="video")
                    logger.info(f"Telegram video delivery: {filename} → {user}")
                except Exception as e:
                    logger.error(f"Telegram video delivery failed: {e}")

        return f"Video generated and saved: {filename}"
    else:
        if router:
            await router.dispatch("Video generation failed.", mode=source)
        return "Video generation failed."


def _get_video_metadata(file_path: str) -> dict:
    """Return duration_seconds and fps for an mp4 file using ffprobe. Returns {} on failure."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", file_path],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            return {}
        info = json.loads(result.stdout)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                duration = round(float(stream.get("duration", 0)), 1)
                fps_raw = stream.get("r_frame_rate", "")
                fps = 0.0
                if "/" in fps_raw:
                    num, den = fps_raw.split("/")
                    fps = round(float(num) / float(den), 2) if float(den) else 0.0
                return {"duration": duration, "fps": fps}
    except Exception:
        pass
    return {}


async def generate_video_studio(prompt_text, neg_prompt="", workflow_name="t2v",
                                input_image_path=None, use_distilled=True,
                                width=768, height=512, duration_seconds=9,
                                user=None):
    """API entry point for Image Studio page. Returns video info dict."""
    if not _ensure_server_running():
        return {"error": "ComfyUI is not running and could not be started"}

    if not neg_prompt:
        neg_prompt = "blurry, low resolution, artifacts, distorted, morphing"

    file_path = await asyncio.to_thread(
        _run_video_job,
        prompt_text, neg_prompt, workflow_name,
        input_image_path, None,
        use_distilled, width, height, duration_seconds, 0, user,
    )

    if file_path and os.path.exists(file_path):
        filename = os.path.basename(file_path)
        video_url = f"/api/videos/{user}/{filename}" if user else f"/api/videos/{filename}"
        meta = _get_video_metadata(file_path)
        return {"url": video_url, "filename": filename, **meta}
    else:
        return {"error": "Video generation failed"}
