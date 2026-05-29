"""Image Studio, video gallery, media serving & streaming routes — extracted from server.py."""

import os
import subprocess
import time
import uuid
import json as _json
import logging
import shutil

from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

import src.interface.server as _srv
from src.utils.user_paths import (
    get_user_images_dir, get_user_videos_dir, resolve_media_path,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_video_meta(file_path: str) -> dict:
    """Return duration_seconds and fps from an mp4 via ffprobe. Returns {} on failure."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", str(file_path)],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            return {}
        info = _json.loads(result.stdout)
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


# --- Reference image temp storage for Image Studio ---
_REFERENCE_IMAGE_DIR = Path(__file__).parent.parent.parent.parent / "data" / "temp_references"
_REFERENCE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
_REFERENCE_MAX_AGE_HOURS = 24


def _cleanup_old_references():
    """Remove reference images older than _REFERENCE_MAX_AGE_HOURS."""
    try:
        cutoff = time.time() - (_REFERENCE_MAX_AGE_HOURS * 3600)
        for f in _REFERENCE_IMAGE_DIR.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
    except Exception as e:
        logger.debug("Reference image cleanup failed: %s", e)


@router.post("/api/image-studio/upload-reference")
async def api_image_studio_upload_reference(request: Request):
    """Upload a reference image for Image Studio generation.

    Accepts raw image bytes with Content-Type header indicating the image type.
    Also accepts multipart form-data with field name 'image'.
    Returns: {"ref_path": "...", "ref_id": "..."}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    content_type = request.headers.get("content-type", "")
    ref_id = uuid.uuid4().hex[:12]

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("image")
        if not upload:
            return {"error": "No image field in form data"}
        image_data = await upload.read()
        ext = Path(upload.filename).suffix if upload.filename else ".png"
    else:
        image_data = await request.body()
        if not image_data:
            return {"error": "No image data received"}
        # Detect format from content-type or default to .png
        if "jpeg" in content_type or "jpg" in content_type:
            ext = ".jpg"
        elif "webp" in content_type:
            ext = ".webp"
        else:
            ext = ".png"

    # Validate extension
    if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        ext = ".png"

    _cleanup_old_references()

    filename = f"ref_{user}_{ref_id}{ext}"
    ref_path = _REFERENCE_IMAGE_DIR / filename
    ref_path.write_bytes(image_data)

    return {"ref_path": str(ref_path), "ref_id": ref_id}


@router.post("/api/image-studio/generate-video")
async def api_image_studio_generate_video(request: Request):
    """Generate a video from the Image Studio page.

    Body: {"prompt": "...", "negative": "...", "workflow": "t2v"|"i2v",
           "width": int, "height": int, "duration": int, "ref_path": "..."}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    ref_path = body.get("ref_path")
    # Resolve workflow: explicit "t2v"/"i2v" beats auto; auto picks i2v when ref is provided
    workflow = body.get("workflow", "auto")
    if workflow == "auto" or not workflow:
        workflow = "i2v" if ref_path else "t2v"

    from src.tools.comfyui import comfy_ltx
    result = await comfy_ltx.generate_video_studio(
        prompt_text=prompt,
        neg_prompt=body.get("negative", ""),
        workflow_name=workflow,
        input_image_path=ref_path,
        use_distilled=body.get("use_distilled", True),
        width=body.get("width", 768),
        height=body.get("height", 512),
        duration_seconds=body.get("duration", 9),
        user=user,
    )
    return result


@router.get("/api/gallery/videos")
async def api_gallery_videos(request: Request):
    """List generated videos for the current user."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    results = []

    data_dir = _srv.data_dir

    # User-specific videos (new: data/users/{user}/generated_videos/)
    user_vid_dir = get_user_videos_dir(user)
    if user_vid_dir.is_dir():
        for f in sorted(user_vid_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix.lower() == ".mp4":
                entry = {"filename": f.name, "url": f"/api/videos/{user}/{f.name}"}
                entry.update(_get_video_meta(f))
                results.append(entry)

    # Legacy fallback: data/generated_videos/{user}/
    legacy_vid_dir = data_dir / "generated_videos" / user
    if legacy_vid_dir.is_dir():
        for f in sorted(legacy_vid_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix.lower() == ".mp4":
                entry = {"filename": f.name, "url": f"/api/videos/{user}/{f.name}"}
                entry.update(_get_video_meta(f))
                results.append(entry)

    # Root-level videos (legacy/default, accessible to all authenticated users)
    legacy_root = data_dir / "generated_videos"
    if legacy_root.is_dir():
        for f in sorted(legacy_root.iterdir(), key=lambda p: p.stat().st_mtime if p.is_file() else 0, reverse=True):
            if f.is_file() and f.suffix.lower() == ".mp4":
                entry = {"filename": f.name, "url": f"/api/videos/{f.name}"}
                entry.update(_get_video_meta(f))
                results.append(entry)
    return {"videos": results}


@router.post("/api/image-studio/generate")
async def api_image_studio_generate(request: Request):
    """Generate an image from the Image Studio page.

    Body: {"prompt": "...", "mode": "normal"|"manga", "negative": "...",
           "width": int, "height": int, "style": "color"|"bw"|"watercolor"|"custom"}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    mode = body.get("mode", "normal")
    if mode not in ("normal", "manga"):
        mode = "normal"

    negative = body.get("negative", "").strip() or None
    width = body.get("width")
    height = body.get("height")
    style = body.get("style", "color")

    # Auto-prepend manga style tags when not using compose (which bakes them in)
    if mode == "manga" and style != "custom":
        _style_tags = {
            "color": {"positive": "anime coloring, vibrant colors, cel shading, detailed", "negative": "monochrome, greyscale, sketch, lineart only"},
            "bw": {"positive": "monochrome, greyscale, manga, screentone, ink, traditional media, newspaper print", "negative": "color, vibrant, colorful, painting"},
            "watercolor": {"positive": "watercolor (medium), soft colors, painted, fluid brushstrokes, artistic, anime watercolor", "negative": "digital art, cel shading, flat color, screentone, monochrome"},
        }
        stags = _style_tags.get(style, _style_tags["color"])
        if stags["positive"]:
            prompt = f"{stags['positive']}, {prompt}"
        if stags["negative"]:
            if negative:
                negative = f"{stags['negative']}, {negative}"
            else:
                negative = stags["negative"]

    ref_path = body.get("ref_path")

    from src.tools.comfyui.comfy_image import generate_image_studio
    result = await generate_image_studio(
        prompt, workflow_name=mode,
        negative_text=negative, width=width, height=height,
        input_image_path=ref_path,
        user=user,
    )
    return result


@router.get("/api/image-studio/loras")
async def api_image_studio_loras(request: Request):
    """List available LoRA files for manga character consistency.

    Returns: {"loras": ["filename.safetensors", ...]}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    from src.tools.comfyui.comfy_manager import LORA_DIR
    loras = []
    if os.path.isdir(LORA_DIR):
        loras = sorted(f for f in os.listdir(LORA_DIR) if f.endswith(".safetensors"))
    return {"loras": loras}


@router.delete("/api/image-studio/loras/{lora_name}")
async def api_image_studio_delete_lora(lora_name: str, request: Request):
    """Delete a LoRA file. PROTECTED_USERS only."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if user not in _srv.PROTECTED_USERS:
        return {"error": "Only admin users can delete LoRA files"}

    safe_name = Path(lora_name).name
    if safe_name != lora_name or not safe_name.lower().endswith(".safetensors"):
        return {"error": "Invalid LoRA filename"}

    from src.tools.comfyui.comfy_manager import LORA_DIR
    lora_dir = Path(LORA_DIR).resolve()
    lora_path = (lora_dir / safe_name).resolve()
    if not str(lora_path).startswith(str(lora_dir)):
        return {"error": "Access denied"}
    if not lora_path.exists():
        return {"error": "LoRA not found"}

    try:
        lora_path.unlink()
        logger.info("LoRA deleted by %s: %s", user, safe_name)
        return {"ok": True, "deleted": safe_name}
    except Exception as e:
        logger.error("Failed to delete LoRA %s: %s", safe_name, e)
        return {"error": f"Failed to delete: {e}"}


@router.post("/api/image-studio/loras/{lora_name}/rename")
async def api_image_studio_rename_lora(lora_name: str, request: Request):
    """Rename a LoRA file. PROTECTED_USERS only.

    Body: {"new_name": "new_filename.safetensors"}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if user not in _srv.PROTECTED_USERS:
        return {"error": "Only admin users can rename LoRA files"}

    safe_old = Path(lora_name).name
    if safe_old != lora_name or not safe_old.lower().endswith(".safetensors"):
        return {"error": "Invalid LoRA filename"}

    body = await request.json()
    new_name = body.get("new_name", "").strip()
    safe_new = Path(new_name).name
    if not safe_new or not safe_new.lower().endswith(".safetensors"):
        return {"error": "New name must be a .safetensors filename"}
    if safe_new != new_name:
        return {"error": "New name must be a simple filename (no path separators)"}

    from src.tools.comfyui.comfy_manager import LORA_DIR
    lora_dir = Path(LORA_DIR).resolve()
    old_path = (lora_dir / safe_old).resolve()
    new_path = (lora_dir / safe_new).resolve()

    if not str(old_path).startswith(str(lora_dir)) or not str(new_path).startswith(str(lora_dir)):
        return {"error": "Access denied"}
    if not old_path.exists():
        return {"error": "LoRA not found"}
    if new_path.exists():
        return {"error": f"A LoRA named '{safe_new}' already exists"}

    try:
        old_path.rename(new_path)
        logger.info("LoRA renamed by %s: %s -> %s", user, safe_old, safe_new)
        return {"ok": True, "old_name": safe_old, "new_name": safe_new}
    except Exception as e:
        logger.error("Failed to rename LoRA %s -> %s: %s", safe_old, safe_new, e)
        return {"error": f"Failed to rename: {e}"}


@router.post("/api/image-studio/generate-manga-page")
async def api_image_studio_generate_manga_page(request: Request):
    """Generate a multi-panel manga page with character consistency.

    Body: {
        "storyboard": [{"prompt": "...", "negative": "...", "width": 832, "height": 1216,
                         "ip_weight": 0.65}, ...],
        "dialogues": ["Line 1", ...],
        "shapes": ["bubble", "box", ...],
        "ref_path": "...",
        "filter": "greyscale"|"ink"|"binary"|"none",
        "style": "color"|"bw"|"watercolor"|"custom",
        "lora_name": "character.safetensors",
        "lora_strength": 0.8
    }
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    body = await request.json()
    storyboard = body.get("storyboard", [])
    if not storyboard or len(storyboard) > 5:
        return {"error": "Storyboard must have 1-5 panels"}

    for i, panel in enumerate(storyboard):
        if not panel.get("prompt", "").strip():
            return {"error": f"Panel {i+1} is missing a prompt"}
        if "lora_strength" in panel:
            panel["lora_strength"] = max(0.0, min(1.0, float(panel["lora_strength"])))

    dialogues = body.get("dialogues")
    shapes = body.get("shapes")
    ref_path = body.get("ref_path")
    manga_filter = body.get("filter", "none")
    style = body.get("style", "bw")
    if style == "custom":
        style = None
    lora_name = body.get("lora_name") or None
    lora_strength = float(body.get("lora_strength", 0.8))
    lora_strength = max(0.0, min(1.0, lora_strength))

    from src.tools.comfyui.comfy_image import generate_manga_page
    result = await generate_manga_page(
        storyboard=storyboard,
        dialogues=dialogues,
        shapes=shapes,
        ref_image_path=ref_path,
        manga_filter=manga_filter,
        style=style,
        user=user,
        lora_name=lora_name,
        lora_strength=lora_strength,
    )
    return result


@router.post("/api/image-studio/compose-prompt")
async def api_image_studio_compose_prompt(request: Request):
    """Use the brain LLM to rewrite a user prompt into an optimized image generation prompt.

    Body: {"prompt": "...", "mode": "normal"|"manga"}
    Returns: {"composed_prompt": "...", "negative": "..."}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}

    if not _srv._deps:
        return {"error": "Services not ready"}
    brain = _srv._deps.get('brain')
    if not brain:
        return {"error": "Brain not available"}

    body = await request.json()
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return {"error": "Prompt is required"}

    mode = body.get("mode", "normal")
    style = body.get("style", "color")

    # Manga style keyword maps
    _manga_style_tags = {
        "color": {
            "positive": "anime coloring, vibrant colors, cel shading, detailed",
            "negative": "monochrome, greyscale, sketch, lineart only",
        },
        "bw": {
            "positive": "monochrome, greyscale, manga, screentone, ink, traditional media, newspaper print",
            "negative": "color, vibrant, colorful, painting",
        },
        "watercolor": {
            "positive": "watercolor (medium), soft colors, painted, fluid brushstrokes, artistic, anime watercolor",
            "negative": "digital art, cel shading, flat color, screentone, monochrome",
        },
        "custom": {"positive": "", "negative": ""},
    }

    if mode == "manga":
        style_info = _manga_style_tags.get(style, _manga_style_tags["color"])
        style_instruction = ""
        if style != "custom" and style_info["positive"]:
            style_instruction = f" The target style is: {style_info['positive']}. Incorporate these style tags into your prompt."
        system_msg = (
            "You are an expert Stable Diffusion prompt engineer specializing in anime/manga art with Illustrious-XL. "
            "Given a user's image request, rewrite it as an optimized prompt using danbooru-style tags and natural language. "
            "Include quality tags (masterpiece, best quality, highly detailed), character details, pose, expression, setting, "
            f"lighting, and art style tags.{style_instruction} Also provide a negative prompt to avoid common issues. "
            "Respond with ONLY a JSON object: {\"prompt\": \"...\", \"negative\": \"...\"}"
        )
    else:
        system_msg = (
            "You are an expert image prompt engineer for text-to-image AI models. "
            "Given a user's image request, rewrite it as a detailed, optimized prompt that will produce the best results. "
            "Include details about composition, lighting, style, colors, mood, and technical quality terms. "
            "Also provide a negative prompt listing things to avoid. "
            "Respond with ONLY a JSON object: {\"prompt\": \"...\", \"negative\": \"...\"}"
        )

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Rewrite this into an optimized image generation prompt: {prompt}"},
    ]

    try:
        text = await brain.chat_text(messages, inject_persona=False)
        text = text.strip()
        # Try to parse as JSON
        # Strip markdown fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        parsed = _json.loads(text)
        return {
            "composed_prompt": parsed.get("prompt", prompt),
            "negative": parsed.get("negative", ""),
        }
    except Exception as e:
        logger.warning(f"Prompt compose failed: {e}")
        return {"error": f"Failed to compose prompt: {e}"}


# --- Gallery ---

@router.get("/api/gallery")
def api_gallery(request: Request):
    """List generated playlists and images. Auth required; scoped by user."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Not logged in"}
    result = {"playlists": [], "images": []}

    data_dir = _srv.data_dir

    # --- Playlists ---
    from src.utils.user_paths import get_generations_dir
    playlists_dir = get_generations_dir()
    if playlists_dir.is_dir():
        for entry in sorted(playlists_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_dir():
                continue
            track_files = [f for f in entry.iterdir() if f.suffix.lower() == ".mp3" and "(Full Mix)" not in f.name]
            track_files.sort(key=lambda f: f.name)
            tracks = []
            for tf in track_files:
                tracks.append({
                    "name": tf.name,
                    "download_url": f"/api/playlist_download/{entry.name}/{tf.name}",
                })
            full_mix = next((f for f in entry.iterdir() if "(Full Mix)" in f.name and f.suffix.lower() == ".mp3"), None)
            playlist_info = {
                "name": entry.name,
                "track_count": len(tracks),
                "tracks": tracks,
            }
            if full_mix:
                playlist_info["download_url"] = f"/api/playlist_download/{entry.name}/{full_mix.name}"
            result["playlists"].append(playlist_info)

    # --- Images (per-user directories under data/users/{user}/generated_images/) ---
    image_exts = {".png", ".jpg", ".jpeg", ".webp"}

    def _collect_images(directory, url_prefix=""):
        imgs = []
        if directory.is_dir():
            for img_file in sorted(directory.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if img_file.is_file() and img_file.suffix.lower() in image_exts:
                    url_path = f"{url_prefix}/{img_file.name}" if url_prefix else img_file.name
                    imgs.append({"filename": img_file.name, "url": f"/api/images/{url_path}"})
        return imgs

    # User's own images (new: data/users/{user}/generated_images/)
    result["images"].extend(_collect_images(get_user_images_dir(caller), caller))

    # Legacy fallback: data/generated_images/{user}/
    legacy_user_dir = data_dir / "generated_images" / caller
    if legacy_user_dir.is_dir():
        result["images"].extend(_collect_images(legacy_user_dir, caller))

    # Root-level images are legacy/default — visible to all authenticated users
    legacy_root = data_dir / "generated_images"
    result["images"].extend(_collect_images(legacy_root))

    # Cap at 50 most recent
    result["images"] = result["images"][:50]

    return result


# --- Media Serving ---

@router.get("/api/images/{path:path}")
def api_serve_image(path: str, request: Request):
    """Serve generated images. Path is 'user/filename.png' or 'filename.png'."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}

    data_dir = _srv.data_dir
    parts = Path(path).parts

    if len(parts) >= 2:
        # path is "user/filename.png" — check ownership
        owner = parts[0]
        if caller not in _srv.PROTECTED_USERS and owner != caller:
            return {"error": "Access denied"}
        filename = parts[1]
        # Try new per-user path first, then legacy
        image_path = resolve_media_path(owner, "generated_images", filename)
        if image_path is None:
            image_path = data_dir / "generated_images" / filename  # will 404 below
    else:
        # Root-level image — legacy/default, accessible to all authenticated users
        filename = parts[0] if parts else path
        image_path = data_dir / "generated_images" / filename

    image_path = image_path.resolve()
    # Must be under data_dir
    if not str(image_path).startswith(str(data_dir.resolve())):
        return {"error": "Access denied"}
    if not image_path.exists():
        return {"error": "Image not found"}

    return FileResponse(str(image_path), media_type="image/png", filename=image_path.name)


@router.get("/api/videos/{path:path}")
def api_serve_video(path: str, request: Request):
    """Serve generated videos. Path is 'user/filename.mp4' or 'filename.mp4'."""
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}

    data_dir = _srv.data_dir
    parts = Path(path).parts

    if len(parts) >= 2:
        owner = parts[0]
        if caller not in _srv.PROTECTED_USERS and owner != caller:
            return {"error": "Access denied"}
        filename = parts[1]
        # Try new per-user path first, then legacy
        video_path = resolve_media_path(owner, "generated_videos", filename)
        if video_path is None:
            video_path = data_dir / "generated_videos" / filename  # will 404 below
    else:
        filename = parts[0] if parts else path
        video_path = data_dir / "generated_videos" / filename

    video_path = video_path.resolve()
    if not str(video_path).startswith(str(data_dir.resolve())):
        return {"error": "Access denied"}
    if not video_path.exists():
        return {"error": "Video not found"}

    return FileResponse(str(video_path), media_type="video/mp4", filename=video_path.name)


@router.post("/api/media/share")
async def api_share_media(request: Request):
    """Share a user-owned media file so all users can access it.

    Copies the file to the root-level legacy directory (data/generated_images/
    or data/generated_videos/) which is accessible to all authenticated users.
    Only PROTECTED_USERS can share media.

    Body: {"type": "image"|"video", "filename": "file.png"}
    """
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Authentication required"}
    if user not in _srv.PROTECTED_USERS:
        return {"error": "Only admin users can share media"}

    data_dir = _srv.data_dir
    body = await request.json()
    media_type = body.get("type", "")
    filename = body.get("filename", "")
    if media_type not in ("image", "video"):
        return {"error": "type must be 'image' or 'video'"}
    if not filename or "/" in filename or "\\" in filename:
        return {"error": "Invalid filename"}

    subdir = "generated_images" if media_type == "image" else "generated_videos"

    # Find the source file (new per-user path, then legacy user path)
    source = resolve_media_path(user, subdir, filename)
    if source is None:
        return {"error": f"File not found: {filename}"}

    # Destination: root-level shared directory
    shared_dir = data_dir / subdir
    shared_dir.mkdir(parents=True, exist_ok=True)
    dest = shared_dir / filename

    if dest.exists():
        return {"error": f"A shared file with name '{filename}' already exists"}

    try:
        shutil.copy2(str(source), str(dest))
        logger.info(f"Media shared: {user} shared {media_type} '{filename}' to {shared_dir}")
        return {"ok": True, "message": f"'{filename}' is now shared with all users",
                "url": f"/api/{'images' if media_type == 'image' else 'videos'}/{filename}"}
    except Exception as e:
        logger.error(f"Failed to share media: {e}")
        return {"error": f"Failed to share: {e}"}


# --- Playlist download & music streaming ---

@router.get("/api/playlist_download/{playlist_name}/{filename}")
def api_playlist_download(playlist_name: str, filename: str):
    """Serve generated playlist files (concatenated MP3) for download."""
    from src.utils.user_paths import get_generations_dir
    playlists_dir = get_generations_dir()
    # Sanitize both components to prevent path traversal
    safe_playlist = Path(playlist_name).name
    safe_filename = Path(filename).name
    file_path = (playlists_dir / safe_playlist / safe_filename).resolve()
    if not str(file_path).startswith(str(playlists_dir.resolve())):
        return {"error": "Access denied"}
    if not file_path.exists():
        return {"error": "File not found"}
    return FileResponse(
        str(file_path), media_type="audio/mpeg", filename=safe_filename,
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'}
    )

@router.get("/api/stream_music")
async def stream_music(path: str, request: Request):
    caller = _srv._get_request_user(request)
    if not caller:
        return {"error": "Authentication required"}
    # Validate path is within the music library to prevent path traversal
    from src.utils.user_paths import get_music_dir
    allowed_dir = get_music_dir().resolve()
    # Support both absolute and library-relative paths
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = allowed_dir / candidate
    resolved = candidate.resolve()
    if not str(resolved).startswith(str(allowed_dir)):
        return {"error": "Access denied"}
    if not resolved.exists():
        return {"error": "File not found"}
    return FileResponse(str(resolved), media_type="audio/mpeg", filename=resolved.name)
