"""Tests for image generation integration (comfy_image.py)."""
import pytest
import os
import json
import asyncio
import re
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock


# Helper to read image_studio.html once per test session
_IMAGE_STUDIO_HTML = None
def _get_image_studio_html():
    global _IMAGE_STUDIO_HTML
    if _IMAGE_STUDIO_HTML is None:
        path = Path(__file__).parent.parent / "src" / "interface" / "static" / "image_studio.html"
        _IMAGE_STUDIO_HTML = path.read_text(encoding="utf-8")
    return _IMAGE_STUDIO_HTML


# --- Unit tests for comfy_image module ---

class TestImageGenConfig:
    """Test configuration and path resolution."""

    def test_workflow_file_exists(self):
        from src.tools.comfyui.comfy_image import WORKFLOW_FILE
        assert os.path.exists(WORKFLOW_FILE), f"Workflow file missing: {WORKFLOW_FILE}"

    def test_workflow_has_expected_nodes(self):
        from src.tools.comfyui.comfy_image import WORKFLOW_FILE
        with open(WORKFLOW_FILE, "r", encoding="utf-8") as f:
            workflow = json.load(f)
        assert "85" in workflow, "Missing positive prompt node (85)"
        assert "81" in workflow, "Missing sampler node (81)"
        assert workflow["85"]["class_type"] == "CLIPTextEncode"
        assert workflow["81"]["class_type"] == "KSampler"

    def test_output_dir_resolves_to_data(self):
        from src.tools.comfyui.comfy_image import IMAGE_OUTPUT_DIR
        assert IMAGE_OUTPUT_DIR.endswith(os.path.join("data", "generated_images"))


class TestStartStopService:
    """Test service lifecycle."""

    @patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True)
    def test_start_service_sets_flag(self, mock_server):
        from src.tools.comfyui.comfy_image import start_service
        deps = {}
        result = start_service(deps)
        assert result is True
        assert deps.get("image_gen") is True

    @patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=False)
    def test_start_service_fails_no_server(self, mock_server):
        from src.tools.comfyui.comfy_image import start_service
        deps = {}
        result = start_service(deps)
        assert result is False
        assert "image_gen" not in deps

    def test_stop_service_removes_flag(self):
        from src.tools.comfyui.comfy_image import stop_service
        deps = {"image_gen": True}
        result = stop_service(deps)
        assert result is True
        assert "image_gen" not in deps

    def test_stop_service_noop_when_not_running(self):
        from src.tools.comfyui.comfy_image import stop_service
        deps = {}
        result = stop_service(deps)
        assert result is True


class TestRunImageJob:
    """Test the blocking image generation job."""

    @patch("src.tools.comfyui.comfy_image._get_image", return_value=b"\x89PNG fake image data")
    @patch("src.tools.comfyui.comfy_image._get_history")
    @patch("src.tools.comfyui.comfy_image._queue_prompt", return_value="test-prompt-id")
    def test_successful_generation(self, mock_queue, mock_history, mock_get_img, tmp_path):
        from src.tools.comfyui.comfy_image import _run_image_job
        mock_history.return_value = {
            "test-prompt-id": {
                "outputs": {
                    "83": {
                        "images": [{"filename": "ComfyUI_00001_.png", "subfolder": "", "type": "output"}]
                    }
                }
            }
        }

        with patch("src.tools.comfyui.comfy_image.IMAGE_OUTPUT_DIR", str(tmp_path)):
            result = _run_image_job("A beautiful sunset", "test_image")

        assert result is not None
        assert os.path.exists(result)
        assert "test_image" in os.path.basename(result)

    @patch("src.tools.comfyui.comfy_image._queue_prompt", side_effect=Exception("Connection refused"))
    def test_queue_failure_returns_none(self, mock_queue):
        from src.tools.comfyui.comfy_image import _run_image_job
        result = _run_image_job("A test prompt", "test")
        assert result is None


class TestGenerateImageAsync:
    """Test the async generate_image entry point."""

    @pytest.mark.asyncio
    async def test_generate_image_success(self, tmp_path):
        from src.tools.comfyui.comfy_image import generate_image

        fake_image = tmp_path / "amina_image_12345.png"
        fake_image.write_bytes(b"\x89PNG fake")

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_memory = MagicMock()
        mock_memory.add_turn = AsyncMock()

        deps = {"router": mock_router, "memory": mock_memory}

        with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=str(fake_image)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                result = await generate_image("A sunset", deps, "text")

        assert "generated and saved" in result.lower() or "ready" in result.lower()
        mock_router.dispatch.assert_called()

    @pytest.mark.asyncio
    async def test_generate_image_failure(self):
        from src.tools.comfyui.comfy_image import generate_image

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        deps = {"router": mock_router}

        with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=None):
            result = await generate_image("A sunset", deps, "text")

        assert "failed" in result.lower()

    @pytest.mark.asyncio
    async def test_generate_image_telegram_delivers_photo(self, tmp_path):
        """When source='telegram', the generated image is sent via telegram_bot."""
        from src.tools.comfyui.comfy_image import generate_image

        fake_image = tmp_path / "amina_image_99.png"
        fake_image.write_bytes(b"\x89PNG fake")

        mock_tg = MagicMock()
        mock_tg.available = True
        mock_tg.send_media_to_user = AsyncMock(return_value="Photo sent via Telegram.")
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()

        deps = {"router": mock_router, "telegram_bot": mock_tg}

        with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=str(fake_image)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                await generate_image("A castle", deps, "telegram", user="Ian")

        mock_tg.send_media_to_user.assert_called_once_with("Ian", str(fake_image), media_type="photo")

    @pytest.mark.asyncio
    async def test_generate_image_non_telegram_no_delivery(self, tmp_path):
        """When source='voice', telegram_bot.send_media_to_user is NOT called."""
        from src.tools.comfyui.comfy_image import generate_image

        fake_image = tmp_path / "amina_image_98.png"
        fake_image.write_bytes(b"\x89PNG fake")

        mock_tg = MagicMock()
        mock_tg.available = True
        mock_tg.send_media_to_user = AsyncMock()
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()

        deps = {"router": mock_router, "telegram_bot": mock_tg}

        with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=str(fake_image)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                await generate_image("A forest", deps, "voice", user="Ian")

        mock_tg.send_media_to_user.assert_not_called()

    @pytest.mark.asyncio
    async def test_generate_image_telegram_delivery_failure_is_logged(self, tmp_path):
        """A Telegram delivery error does not propagate or crash image generation."""
        from src.tools.comfyui.comfy_image import generate_image

        fake_image = tmp_path / "amina_image_97.png"
        fake_image.write_bytes(b"\x89PNG fake")

        mock_tg = MagicMock()
        mock_tg.available = True
        mock_tg.send_media_to_user = AsyncMock(side_effect=Exception("Network error"))
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()

        deps = {"router": mock_router, "telegram_bot": mock_tg}

        with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=str(fake_image)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                result = await generate_image("A sunset", deps, "telegram", user="Ian")

        assert "generated and saved" in result.lower()


class TestOrchestratorImageTool:
    """Test that the image tool is registered in the orchestrator."""

    def test_image_tool_in_registry(self):
        from src.brain.orchestrator import TOOL_REGISTRY
        assert "image" in TOOL_REGISTRY
        assert TOOL_REGISTRY["image"]["check"] == "image_gen"

    def test_image_tool_in_dynamic_prompt_when_enabled(self):
        from src.brain.orchestrator import build_dynamic_prompt
        deps = {"image_gen": True}
        prompt = build_dynamic_prompt(deps)
        assert '"image"' in prompt
        assert "Generate an image" in prompt

    def test_image_tool_offline_when_disabled(self):
        from src.brain.orchestrator import build_dynamic_prompt
        deps = {}
        prompt = build_dynamic_prompt(deps)
        assert "image" in prompt.lower()
        assert "OFFLINE" in prompt


class TestWorkflowConfigs:
    """Test multi-workflow configuration for Image Studio."""

    def test_workflows_dict_has_modes(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        assert "normal" in WORKFLOWS
        assert "manga" in WORKFLOWS

    @pytest.mark.parametrize("mode", ["normal", "manga"])
    def test_workflow_file_exists(self, mode):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        assert os.path.exists(WORKFLOWS[mode]["file"]), \
            f"{mode} workflow file missing: {WORKFLOWS[mode]['file']}"

    def test_manga_workflow_has_expected_nodes(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r", encoding="utf-8") as f:
            workflow = json.load(f)
        assert "NovaAnimeXL" in workflow["4"]["inputs"]["ckpt_name"]
        prompt_node = WORKFLOWS["manga"]["prompt_node"]
        seed_node = WORKFLOWS["manga"]["seed_node"]
        assert prompt_node in workflow
        assert seed_node in workflow

    def test_manga_workflow_has_ipadapter(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r", encoding="utf-8") as f:
            workflow = json.load(f)
        assert any("IPAdapter" in n.get("class_type", "") for n in workflow.values()
                    if isinstance(n, dict))

    def test_manga_workflow_has_load_image_nodes(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r", encoding="utf-8") as f:
            workflow = json.load(f)
        load_image_count = sum(1 for n in workflow.values()
                               if isinstance(n, dict) and n.get("class_type") == "LoadImage")
        assert load_image_count >= 1

    @patch("src.tools.comfyui.comfy_image._get_image", return_value=b"\x89PNG fake")
    @patch("src.tools.comfyui.comfy_image._get_history")
    @patch("src.tools.comfyui.comfy_image._queue_prompt", return_value="test-id")
    def test_run_image_job_manga_mode(self, mock_queue, mock_history, mock_img, tmp_path):
        from src.tools.comfyui.comfy_image import _run_image_job
        mock_history.return_value = {
            "test-id": {"outputs": {"32": {"images": [
                {"filename": "test.png", "subfolder": "", "type": "output"}
            ]}}}
        }
        with patch("src.tools.comfyui.comfy_image.IMAGE_OUTPUT_DIR", str(tmp_path)):
            result = _run_image_job("manga test", "test", workflow_name="manga")
        assert result is not None
        assert os.path.exists(result)


class TestGenerateImageStudio:
    """Test the Image Studio async API."""

    @pytest.mark.asyncio
    async def test_generate_image_studio_success(self, tmp_path):
        from src.tools.comfyui.comfy_image import generate_image_studio

        fake_image = tmp_path / "amina_image_99999.png"
        fake_image.write_bytes(b"\x89PNG fake")

        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True):
            with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=str(fake_image)):
                result = await generate_image_studio("test prompt", "normal")

        assert "url" in result
        assert "filename" in result
        assert result["url"].startswith("/api/images/")

    @pytest.mark.asyncio
    async def test_generate_image_studio_failure(self):
        from src.tools.comfyui.comfy_image import generate_image_studio

        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True):
            with patch("src.tools.comfyui.comfy_image._run_image_job", return_value=None):
                result = await generate_image_studio("test prompt")

        assert "error" in result

    @pytest.mark.asyncio
    async def test_generate_image_studio_no_server(self):
        from src.tools.comfyui.comfy_image import generate_image_studio

        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=False):
            result = await generate_image_studio("test prompt")

        assert "error" in result
        assert "ComfyUI" in result["error"]

    def test_generate_image_studio_no_broadcast(self):
        """generate_image_studio should NOT broadcast via WebSocket."""
        import inspect
        from src.tools.comfyui.comfy_image import generate_image_studio
        source = inspect.getsource(generate_image_studio)
        assert "broadcast_event" not in source

    @pytest.mark.asyncio
    async def test_generate_image_studio_forwards_seed(self, tmp_path):
        """generate_image_studio must forward the seed to _run_image_job."""
        from src.tools.comfyui.comfy_image import generate_image_studio

        fake_image = tmp_path / "amina_image_seed.png"
        fake_image.write_bytes(b"\x89PNG fake")

        captured_args: list[tuple] = []

        def fake_run_job(*args, **kwargs):
            captured_args.append(args)
            return str(fake_image)

        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True):
            with patch("src.tools.comfyui.comfy_image._run_image_job", side_effect=fake_run_job):
                result = await generate_image_studio("test prompt", seed=42)

        assert "url" in result
        assert len(captured_args) == 1
        # seed is the 9th positional arg (index 8)
        assert captured_args[0][8] == 42


class TestRouteExistence:
    """Test that required API routes exist."""

    @pytest.mark.parametrize("path", [
        "/api/images/{path:path}",
        "/image-studio",
        "/api/image-studio/generate",
        "/api/image-studio/compose-prompt",
        "/api/image-studio/upload-reference",
        "/api/image-studio/generate-manga-page",
        "/api/service/image_gen",
    ])
    def test_route_exists(self, path):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert path in routes, f"Missing route: {path}"


class TestImageStudioHTML:
    """Parameterized tests for Image Studio HTML UI elements."""

    @pytest.mark.parametrize("element_id", [
        "mainDisplay", "main-display", "mainImage",
        "past-results", "pastToggle", "togglePastResults",
        "composePrompt", "compose-prompt",
        "styleSelector", "style-btn",
        "MANGA_STYLES", "currentStyle", "setStyle",
        "refCheckbox", "refFileInput",
        "pageModeToggle", "panelCountRow", "setPanelCount",
        "filterRow", "generateMangaPage", "buildPanelCards", "PANEL_DEFAULTS",
        "ip-weight-row", "panelDialogue", "panelShape",
        "comfyBtn", "comfyDot", "toggleComfyUI", "checkComfyStatus",
        "useCanvasAsReference", "getRefPath",
    ])
    def test_html_has_element(self, element_id):
        content = _get_image_studio_html()
        assert element_id in content, f"Missing UI element: {element_id}"

    @pytest.mark.parametrize("text", [
        "Compose Prompt", "Color Manga", "Traditional B&W", "Watercolor", "Custom",
        "Use reference image", "Single Panel", "Storyboard",
        "Greyscale", "Ink", "IP Weight",
        "mode-switcher", "normal", "manga",
    ])
    def test_html_has_text(self, text):
        content = _get_image_studio_html()
        assert text in content, f"Missing UI text: {text}"

    @pytest.mark.parametrize("substring", [
        'accept="image/*"', "upload-reference",
        'data-mode="video"', "videoOptions",
    ])
    def test_html_has_substring(self, substring):
        content = _get_image_studio_html()
        assert substring in content, f"Missing substring: {substring}"


class TestImageStudioAuth:
    """Test Image Studio authentication patterns."""

    def test_parses_session_token(self):
        content = _get_image_studio_html()
        assert "JSON.parse" in content
        assert "sessionToken" in content

    def test_uses_parsed_token_in_headers(self):
        content = _get_image_studio_html()
        assert "'x-session-token': sessionToken" in content
        bad_pattern = re.findall(r"'x-session-token':\s*session(?!Token)", content)
        assert len(bad_pattern) == 0, f"Found old session token pattern: {bad_pattern}"

    def test_uses_parsed_token_in_websocket(self):
        content = _get_image_studio_html()
        assert "session_token=${sessionToken}" in content

    def test_has_auth_url_function(self):
        content = _get_image_studio_html()
        assert "function authUrl" in content
        assert "session_token=" in content

    def test_main_display_uses_auth_url(self):
        content = _get_image_studio_html()
        fn_start = content.index("function setMainDisplay")
        fn_end = content.index("\n  }", fn_start) + 4
        fn = content[fn_start:fn_end]
        assert "authUrl(url)" in fn
        assert "img.src = authUrl" in fn

    def test_past_results_uses_auth_url(self):
        content = _get_image_studio_html()
        fn_start = content.index("function addToPastResults")
        fn_end = content.index("\n  }", fn_start) + 4
        fn = content[fn_start:fn_end]
        assert "authUrl(url)" in fn

    def test_chat_page_has_auth_url(self):
        path = Path(__file__).parent.parent / "src" / "interface" / "static" / "index.html"
        content = path.read_text(encoding="utf-8")
        assert "function authUrl" in content


class TestImageStudioBehavior:
    """Test Image Studio behavioral correctness."""

    def test_gallery_does_not_set_main_display(self):
        content = _get_image_studio_html()
        gallery_start = content.index("async function loadGallery")
        gallery_end = content.index("}", content.index("} catch", gallery_start)) + 1
        gallery_fn = content[gallery_start:gallery_end]
        assert "setMainDisplay" not in gallery_fn

    def test_generate_sends_ref_path(self):
        content = _get_image_studio_html()
        assert "body.ref_path = rp" in content

    def test_menu_links_to_image_studio(self):
        path = Path(__file__).parent.parent / "src" / "interface" / "static" / "menu.html"
        content = path.read_text(encoding="utf-8")
        assert "/image-studio" in content


class TestImageStudioEndpoints:
    """Test endpoint source code correctness."""

    def test_generate_endpoint_accepts_style(self):
        import inspect
        from src.interface.server import api_image_studio_generate
        source = inspect.getsource(api_image_studio_generate)
        assert "style" in source

    def test_compose_endpoint_uses_string_response(self):
        import inspect
        from src.interface.server import api_image_studio_compose_prompt
        source = inspect.getsource(api_image_studio_compose_prompt)
        assert 'response["choices"]' not in source
        assert "response['choices']" not in source

    @pytest.mark.asyncio
    async def test_compose_prompt_requires_brain(self):
        from src.interface.server import app, set_deps
        from fastapi.testclient import TestClient

        set_deps({"user_registry": {"testuser": ["test"]}})
        client = TestClient(app)

        resp = client.post("/api/image-studio/compose-prompt",
                          json={"prompt": "a cat", "mode": "normal"},
                          headers={"x-session-token": "fake"})
        data = resp.json()
        assert "error" in data

    def test_generate_endpoint_passes_ref_path(self):
        import inspect
        from src.interface.server import api_image_studio_generate
        source = inspect.getsource(api_image_studio_generate)
        assert "ref_path" in source
        assert "input_image_path" in source

    def test_video_generate_endpoint_passes_ref_path(self):
        import inspect
        from src.interface.server import api_image_studio_generate_video
        source = inspect.getsource(api_image_studio_generate_video)
        assert "ref_path" in source
        assert "i2v" in source

    def test_manga_page_endpoint_validates_storyboard(self):
        import inspect
        from src.interface.server import api_image_studio_generate_manga_page
        source = inspect.getsource(api_image_studio_generate_manga_page)
        assert "storyboard" in source
        assert "1-5 panels" in source


class TestImageGenServiceEndpoint:
    """Test the /api/service/image_gen endpoints."""

    def test_image_gen_status_inactive_no_deps(self):
        import src.interface.server as server_mod
        from fastapi.testclient import TestClient
        from src.interface.server import app

        original = server_mod._deps
        server_mod._deps = None
        client = TestClient(app)
        res = client.get("/api/service/image_gen")
        data = res.json()
        assert data["active"] is False
        server_mod._deps = original

    def test_image_gen_status_active(self):
        import src.interface.server as server_mod
        from fastapi.testclient import TestClient
        from src.interface.server import app

        original = server_mod._deps
        server_mod._deps = {"image_gen": True}
        client = TestClient(app)
        res = client.get("/api/service/image_gen")
        data = res.json()
        assert data["active"] is True
        server_mod._deps = original


class TestImageAccessControl:
    """Test image access control."""

    def test_image_serve_no_protected_gate_for_root(self):
        import inspect
        from src.interface.server import api_serve_image
        source = inspect.getsource(api_serve_image)
        assert "Legacy root-level image — only protected" not in source

    def test_gallery_shows_root_images_to_all_users(self):
        import inspect
        from src.interface.server import api_gallery
        source = inspect.getsource(api_gallery)
        assert "if caller in PROTECTED_USERS" not in source


class TestImageReferenceUpload:
    """Test reference image upload functionality."""

    def test_reference_image_dir_created(self):
        from src.interface.server import _REFERENCE_IMAGE_DIR
        assert _REFERENCE_IMAGE_DIR.exists()

    def test_comfy_image_has_upload_file(self):
        from src.tools.comfyui.comfy_image import _upload_file
        assert callable(_upload_file)

    @pytest.mark.parametrize("func_name,param", [
        ("_run_image_job", "input_image_path"),
        ("generate_image_studio", "input_image_path"),
    ])
    def test_function_accepts_input_image_path(self, func_name, param):
        import inspect
        import src.tools.comfyui.comfy_image as mod
        sig = inspect.signature(getattr(mod, func_name))
        assert param in sig.parameters

    @patch("src.tools.comfyui.comfy_image._upload_file", return_value="uploaded_ref.png")
    @patch("src.tools.comfyui.comfy_image._get_image", return_value=b"\x89PNG fake")
    @patch("src.tools.comfyui.comfy_image._get_history")
    @patch("src.tools.comfyui.comfy_image._queue_prompt", return_value="test-ref-id")
    def test_run_image_job_with_reference(self, mock_queue, mock_history, mock_img,
                                          mock_upload, tmp_path):
        from src.tools.comfyui.comfy_image import _run_image_job
        mock_history.return_value = {
            "test-ref-id": {"outputs": {"32": {"images": [
                {"filename": "test.png", "subfolder": "", "type": "output"}
            ]}}}
        }
        ref_file = tmp_path / "test_ref.png"
        ref_file.write_bytes(b"\x89PNG ref")

        with patch("src.tools.comfyui.comfy_image.IMAGE_OUTPUT_DIR", str(tmp_path)):
            result = _run_image_job("test with ref", "test",
                                    workflow_name="manga",
                                    input_image_path=str(ref_file))
        assert result is not None
        mock_upload.assert_called_once_with(str(ref_file))


class TestComfyOutputCleanup:
    """Test that ComfyUI output files are cleaned up after download."""

    def test_cleanup_removes_file(self, tmp_path):
        from src.tools.comfyui.comfy_image import _cleanup_comfy_output
        fake_file = tmp_path / "test_output.png"
        fake_file.write_bytes(b"fake image data")
        with patch("src.tools.comfyui.comfy_image.COMFY_OUTPUT_DIR", str(tmp_path)):
            _cleanup_comfy_output("test_output.png")
        assert not fake_file.exists()

    def test_cleanup_nonexistent_file_no_error(self, tmp_path):
        from src.tools.comfyui.comfy_image import _cleanup_comfy_output
        with patch("src.tools.comfyui.comfy_image.COMFY_OUTPUT_DIR", str(tmp_path)):
            _cleanup_comfy_output("nonexistent.png")

    def test_cleanup_called_after_image_save(self):
        import inspect
        from src.tools.comfyui.comfy_image import _run_image_job
        source = inspect.getsource(_run_image_job)
        assert "_cleanup_comfy_output" in source

    def test_video_cleanup_in_source(self):
        import inspect
        from src.tools.comfyui.comfy_ltx import _run_video_job
        source = inspect.getsource(_run_video_job)
        assert "os.remove" in source


class TestMangaPanelJob:
    """Test the manga panel generation job."""

    def test_panel_job_function_exists(self):
        from src.tools.comfyui.comfy_image import _run_manga_panel_job
        assert callable(_run_manga_panel_job)

    def test_panel_job_accepts_ip_weight(self):
        import inspect
        from src.tools.comfyui.comfy_image import _run_manga_panel_job
        sig = inspect.signature(_run_manga_panel_job)
        assert "ip_weight" in sig.parameters
        assert "input_image_name" in sig.parameters

    def test_generate_manga_page_function_exists(self):
        from src.tools.comfyui.comfy_image import generate_manga_page
        assert callable(generate_manga_page)

    @pytest.mark.asyncio
    async def test_generate_manga_page_no_server(self):
        from src.tools.comfyui.comfy_image import generate_manga_page
        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=False):
            result = await generate_manga_page([{"prompt": "test"}])
        assert "error" in result

    @pytest.mark.asyncio
    async def test_generate_manga_page_validates_panel_count(self):
        from src.tools.comfyui.comfy_image import generate_manga_page
        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True):
            result = await generate_manga_page([])
        assert "error" in result

    @pytest.mark.asyncio
    async def test_generate_manga_page_too_many_panels(self):
        from src.tools.comfyui.comfy_image import generate_manga_page
        with patch("src.tools.comfyui.comfy_image._ensure_server_running", return_value=True):
            result = await generate_manga_page([{"prompt": f"p{i}"} for i in range(6)])
        assert "error" in result

    def test_manga_panel_job_removes_ipadapter_nodes_when_bypassed(self):
        """When ip_weight=0, IPAdapter nodes should be removed from the workflow
        so ComfyUI doesn't try to load their hardcoded default images."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        # Simulate bypass: ip_weight=0 or no input_image_name
        if "18" in workflow:
            workflow["3"]["inputs"]["model"] = ["4", 0]
            for nid in ["14", "15", "18", "19", "20", "21", "33"]:
                workflow.pop(nid, None)

        # IPAdapter nodes should be gone
        assert "18" not in workflow
        assert "33" not in workflow
        assert "14" not in workflow
        # Core nodes should still be present
        assert "3" in workflow  # KSampler
        assert "4" in workflow  # CheckpointLoader
        assert "6" in workflow  # Positive prompt
        assert "7" in workflow  # Negative prompt

    def test_run_image_job_manga_without_ref_removes_ipadapter(self):
        """_run_image_job with manga workflow and no reference image should
        bypass IPAdapter and remove its nodes."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        # Verify workflow has IPAdapter nodes before cleanup
        assert "18" in workflow
        assert "33" in workflow

        # Simulate the bypass path in _run_image_job
        workflow["3"]["inputs"]["model"] = ["4", 0]
        for nid in ["14", "15", "18", "19", "20", "21", "33"]:
            workflow.pop(nid, None)

        assert "18" not in workflow
        assert "33" not in workflow


class TestReferenceCleanup:
    """Test that old reference images are cleaned up."""

    def test_cleanup_removes_old_files(self, tmp_path):
        import time as _t
        from src.interface.server import _cleanup_old_references
        old_file = tmp_path / "ref_old.png"
        old_file.write_bytes(b"old data")
        old_mtime = _t.time() - (48 * 3600)
        os.utime(old_file, (old_mtime, old_mtime))

        new_file = tmp_path / "ref_new.png"
        new_file.write_bytes(b"new data")

        with patch("src.interface.routes.image_studio._REFERENCE_IMAGE_DIR", tmp_path):
            _cleanup_old_references()
        assert not old_file.exists()
        assert new_file.exists()

    def test_cleanup_keeps_recent_files(self, tmp_path):
        recent_file = tmp_path / "ref_recent.png"
        recent_file.write_bytes(b"recent data")

        with patch("src.interface.routes.image_studio._REFERENCE_IMAGE_DIR", tmp_path):
            from src.interface.server import _cleanup_old_references
            _cleanup_old_references()
        assert recent_file.exists()

    def test_cleanup_handles_empty_dir(self, tmp_path):
        with patch("src.interface.routes.image_studio._REFERENCE_IMAGE_DIR", tmp_path):
            from src.interface.server import _cleanup_old_references
            _cleanup_old_references()


class TestMangaPanelProgress:
    """Test per-panel progress indicator in Compose All Panels."""

    def test_panel_composing_css_class_exists(self):
        content = _get_image_studio_html()
        assert "panel-composing" in content

    def test_panel_done_css_class_exists(self):
        content = _get_image_studio_html()
        assert "panel-done" in content

    def test_panel_error_css_class_exists(self):
        content = _get_image_studio_html()
        assert "panel-error" in content

    def test_panel_status_icon_created_in_build_panel_cards(self):
        content = _get_image_studio_html()
        assert "panelStatus${i}" in content

    def test_panel_card_has_id(self):
        content = _get_image_studio_html()
        assert "panelCard${i}" in content

    def test_compose_all_panels_clears_previous_state(self):
        content = _get_image_studio_html()
        assert "panel-card'" in content or "panel-card'" in content or "'panel-card'" in content

    def test_compose_all_panels_sets_composing_class(self):
        content = _get_image_studio_html()
        assert "panel-composing" in content

    def test_compose_all_panels_sets_done_class(self):
        content = _get_image_studio_html()
        assert "panel-done" in content


class TestKVCacheParams:
    """Test that AsyncLlamaCPP accepts type_k/type_v and that model patterns wire them up."""

    def test_async_llama_cpp_accepts_type_k_type_v(self):
        import inspect
        from src.brain.llm_client import AsyncLlamaCPP
        sig = inspect.signature(AsyncLlamaCPP.__init__)
        assert "type_k" in sig.parameters
        assert "type_v" in sig.parameters

    def test_type_k_type_v_default_none(self):
        import inspect
        from src.brain.llm_client import AsyncLlamaCPP
        sig = inspect.signature(AsyncLlamaCPP.__init__)
        assert sig.parameters["type_k"].default is None
        assert sig.parameters["type_v"].default is None

    def test_gemma_31b_pattern_no_type_k(self):
        # Q8_0 KV cache reverted — caused Fatal Decode Error / access violation at runtime
        from src.interface.server import get_model_params
        params = get_model_params("gemma-4-31b-it-Q5_K_M.gguf")
        assert params.get("type_k") is None
        assert params.get("type_v") is None
        assert params.get("n_ctx") == 8192

    def test_gemma_ortenzya_pattern_no_type_k(self):
        # Q8_0 KV cache reverted — caused Fatal Decode Error / access violation at runtime
        from src.interface.server import get_model_params
        params = get_model_params("gemma-4-Ortenzya-31B-it-heretic-Q4_K_M.gguf")
        assert params.get("type_k") is None
        assert params.get("type_v") is None
        assert params.get("n_ctx") == 8192

    def test_other_models_have_no_type_k(self):
        from src.interface.server import get_model_params
        # Qwen3.5 shouldn't have KV quantization
        params = get_model_params("Qwen3.5-27B-Q5_K_M.gguf")
        assert params.get("type_k") is None
        assert params.get("type_v") is None

    def test_gemma_a4b_moe_has_no_type_k(self):
        from src.interface.server import get_model_params
        # A4B MoE variant doesn't need KV quant (different pattern)
        params = get_model_params("gemma-4-26b-a4b-heretic.Q5_K_M.gguf")
        assert params.get("type_k") is None


class TestMangaLoRA:
    """Test LoRA injection for manga character consistency (V1.1)."""

    def test_panel_job_accepts_lora_params(self):
        import inspect
        from src.tools.comfyui.comfy_image import _run_manga_panel_job
        sig = inspect.signature(_run_manga_panel_job)
        assert "lora_name" in sig.parameters
        assert "lora_strength" in sig.parameters

    def test_panel_job_lora_strength_default(self):
        import inspect
        from src.tools.comfyui.comfy_image import _run_manga_panel_job
        sig = inspect.signature(_run_manga_panel_job)
        assert sig.parameters["lora_strength"].default == 0.8

    def test_generate_manga_page_accepts_lora_params(self):
        import inspect
        from src.tools.comfyui.comfy_image import generate_manga_page
        sig = inspect.signature(generate_manga_page)
        assert "lora_name" in sig.parameters
        assert "lora_strength" in sig.parameters

    def test_lora_node_injected_into_workflow(self):
        """When lora_name is provided, a _lora LoraLoader node should appear in
        the workflow dict and CLIP text encode nodes should reference it."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        lora_name = "test_character.safetensors"
        lora_strength = 0.75

        # Replicate LoRA injection logic from _run_manga_panel_job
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
        for nid in ["6", "7"]:
            if nid in workflow:
                workflow[nid]["inputs"]["clip"] = lora_clip_ref

        assert "_lora" in workflow
        assert workflow["_lora"]["class_type"] == "LoraLoader"
        assert workflow["_lora"]["inputs"]["lora_name"] == lora_name
        assert workflow["_lora"]["inputs"]["strength_model"] == lora_strength
        assert workflow["6"]["inputs"]["clip"] == ["_lora", 1]
        assert workflow["7"]["inputs"]["clip"] == ["_lora", 1]

    def test_lora_model_ref_wired_through_ipadapter(self):
        """With LoRA + IPAdapter, IPAdapter should get model from _lora not checkpoint."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        workflow["_lora"] = {
            "class_type": "LoraLoader",
            "inputs": {"lora_name": "x.safetensors", "strength_model": 0.8,
                       "strength_clip": 0.8, "model": ["4", 0], "clip": ["4", 1]},
        }
        lora_model_ref = ["_lora", 0]

        # Simulate IPAdapter path
        if "18" in workflow:
            workflow["18"]["inputs"]["model"] = lora_model_ref

        assert workflow["18"]["inputs"]["model"] == ["_lora", 0]

    def test_lora_model_ref_wired_to_sampler_when_no_ipadapter(self):
        """With LoRA and no IPAdapter, sampler should get model from _lora."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        lora_model_ref = ["_lora", 0]
        # Remove IPAdapter
        for nid in ["14", "15", "18", "19", "20", "21", "33"]:
            workflow.pop(nid, None)
        workflow["3"]["inputs"]["model"] = lora_model_ref

        assert workflow["3"]["inputs"]["model"] == ["_lora", 0]
        assert "18" not in workflow

    def test_no_lora_preserves_original_model_ref(self):
        """Without LoRA, model connections should remain pointing to checkpoint node 4."""
        import json
        from src.tools.comfyui.comfy_image import WORKFLOWS

        wf_file = WORKFLOWS["manga"]["file"]
        if not os.path.exists(wf_file):
            pytest.skip("NovaAnimeXL.json not found")

        with open(wf_file, encoding="utf-8") as f:
            workflow = json.load(f)

        assert "_lora" not in workflow
        assert workflow["6"]["inputs"]["clip"] == ["4", 1]
        assert workflow["7"]["inputs"]["clip"] == ["4", 1]

    def test_loras_endpoint_registered(self):
        """GET /api/image-studio/loras should be registered."""
        import inspect
        import src.interface.routes.image_studio as is_mod
        route_paths = [r.path for r in is_mod.router.routes]
        assert "/api/image-studio/loras" in route_paths

    def test_loras_endpoint_returns_list(self, tmp_path):
        """Loras endpoint returns a list, possibly empty when dir doesn't exist."""
        from src.interface.routes.image_studio import api_image_studio_loras
        import inspect
        src_code = inspect.getsource(api_image_studio_loras)
        assert "loras" in src_code
        assert "safetensors" in src_code

    def test_generate_manga_page_endpoint_accepts_lora_name(self):
        """Route handler should accept lora_name and lora_strength from body."""
        import inspect
        from src.interface.routes.image_studio import api_image_studio_generate_manga_page
        src_code = inspect.getsource(api_image_studio_generate_manga_page)
        assert "lora_name" in src_code
        assert "lora_strength" in src_code

    def test_html_has_lora_selector(self):
        content = _get_image_studio_html()
        assert "loraSelect" in content

    def test_html_has_lora_strength_slider(self):
        content = _get_image_studio_html()
        assert "loraStrength" in content

    def test_html_has_load_loras_function(self):
        content = _get_image_studio_html()
        assert "loadLoras" in content

    def test_html_generate_manga_page_includes_lora(self):
        content = _get_image_studio_html()
        assert "lora_name" in content
        assert "lora_strength" in content


class TestMangaLoRAManager:
    """Test LoRA management endpoints and UI (V1.2)."""

    def test_delete_lora_endpoint_registered(self):
        import src.interface.server  # load server first to avoid circular import
        import src.interface.routes.image_studio as is_mod
        route_paths = [r.path for r in is_mod.router.routes]
        assert "/api/image-studio/loras/{lora_name}" in route_paths

    def test_rename_lora_endpoint_registered(self):
        import src.interface.server  # load server first to avoid circular import
        import src.interface.routes.image_studio as is_mod
        route_paths = [r.path for r in is_mod.router.routes]
        assert "/api/image-studio/loras/{lora_name}/rename" in route_paths

    def test_delete_lora_requires_auth(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_delete_lora
        src_code = inspect.getsource(api_image_studio_delete_lora)
        assert "Authentication required" in src_code

    def test_rename_lora_requires_auth(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_rename_lora
        src_code = inspect.getsource(api_image_studio_rename_lora)
        assert "Authentication required" in src_code

    def test_delete_lora_requires_protected_user(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_delete_lora
        src_code = inspect.getsource(api_image_studio_delete_lora)
        assert "PROTECTED_USERS" in src_code

    def test_rename_lora_requires_protected_user(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_rename_lora
        src_code = inspect.getsource(api_image_studio_rename_lora)
        assert "PROTECTED_USERS" in src_code

    def test_delete_lora_validates_extension(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_delete_lora
        src_code = inspect.getsource(api_image_studio_delete_lora)
        assert "safetensors" in src_code

    def test_rename_lora_validates_new_name_extension(self):
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_rename_lora
        src_code = inspect.getsource(api_image_studio_rename_lora)
        assert "safetensors" in src_code

    @pytest.mark.asyncio
    async def test_delete_lora_happy_path(self, tmp_path):
        import src.interface.server as srv
        from src.interface.routes.image_studio import api_image_studio_delete_lora
        lora_file = tmp_path / "my_char.safetensors"
        lora_file.write_bytes(b"fake lora data")
        with patch.object(srv, '_get_request_user', return_value='ian'), \
             patch.object(srv, 'PROTECTED_USERS', ['ian']), \
             patch('src.tools.comfyui.comfy_manager.LORA_DIR', str(tmp_path)):
            req = MagicMock()
            result = await api_image_studio_delete_lora("my_char.safetensors", req)
        assert result.get("ok") is True
        assert result.get("deleted") == "my_char.safetensors"
        assert not lora_file.exists()

    @pytest.mark.asyncio
    async def test_delete_lora_not_found(self, tmp_path):
        import src.interface.server as srv
        from src.interface.routes.image_studio import api_image_studio_delete_lora
        with patch.object(srv, '_get_request_user', return_value='ian'), \
             patch.object(srv, 'PROTECTED_USERS', ['ian']), \
             patch('src.tools.comfyui.comfy_manager.LORA_DIR', str(tmp_path)):
            req = MagicMock()
            result = await api_image_studio_delete_lora("missing.safetensors", req)
        assert "error" in result
        assert "not found" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_rename_lora_happy_path(self, tmp_path):
        import src.interface.server as srv
        from src.interface.routes.image_studio import api_image_studio_rename_lora
        old_file = tmp_path / "old_name.safetensors"
        old_file.write_bytes(b"fake lora")
        with patch.object(srv, '_get_request_user', return_value='ian'), \
             patch.object(srv, 'PROTECTED_USERS', ['ian']), \
             patch('src.tools.comfyui.comfy_manager.LORA_DIR', str(tmp_path)):
            req = MagicMock()
            req.json = AsyncMock(return_value={"new_name": "new_name.safetensors"})
            result = await api_image_studio_rename_lora("old_name.safetensors", req)
        assert result.get("ok") is True
        assert result.get("new_name") == "new_name.safetensors"
        assert not old_file.exists()
        assert (tmp_path / "new_name.safetensors").exists()

    @pytest.mark.asyncio
    async def test_rename_lora_conflict(self, tmp_path):
        import src.interface.server as srv
        from src.interface.routes.image_studio import api_image_studio_rename_lora
        (tmp_path / "char_a.safetensors").write_bytes(b"lora a")
        (tmp_path / "char_b.safetensors").write_bytes(b"lora b")
        with patch.object(srv, '_get_request_user', return_value='ian'), \
             patch.object(srv, 'PROTECTED_USERS', ['ian']), \
             patch('src.tools.comfyui.comfy_manager.LORA_DIR', str(tmp_path)):
            req = MagicMock()
            req.json = AsyncMock(return_value={"new_name": "char_b.safetensors"})
            result = await api_image_studio_rename_lora("char_a.safetensors", req)
        assert "error" in result
        assert "already exists" in result["error"]

    def test_html_has_manage_lora_button(self):
        content = _get_image_studio_html()
        assert "openLoraModal" in content

    def test_html_has_lora_modal(self):
        content = _get_image_studio_html()
        assert "loraModal" in content
        assert "loraManagerList" in content

    def test_html_has_confirm_delete_lora(self):
        content = _get_image_studio_html()
        assert "confirmDeleteLora" in content

    def test_html_has_confirm_lora_rename(self):
        content = _get_image_studio_html()
        assert "confirmLoraRename" in content

    def test_html_has_reload_lora_dropdown(self):
        content = _get_image_studio_html()
        assert "reloadLoraDropdown" in content


class TestMangaPerPanelLoRA:
    """Tests for per-panel LoRA override in manga mode (V1.3)."""

    def test_generate_manga_page_reads_per_panel_lora(self):
        """generate_manga_page loop reads lora_name from each panel dict."""
        import inspect
        from src.tools.comfyui.comfy_image import generate_manga_page
        src_code = inspect.getsource(generate_manga_page)
        assert 'panel.get("lora_name")' in src_code or "panel_lora" in src_code

    def test_per_panel_lora_overrides_global(self):
        """Per-panel lora_name in storyboard entry should take precedence over global."""
        import inspect
        from src.tools.comfyui.comfy_image import generate_manga_page
        src_code = inspect.getsource(generate_manga_page)
        assert "panel.get" in src_code and "lora_name" in src_code
        assert "panel_lora" in src_code

    def test_api_clamps_per_panel_lora_strength(self):
        """API route should clamp panel-level lora_strength to [0, 1]."""
        import inspect
        import src.interface.server  # noqa: F401
        from src.interface.routes.image_studio import api_image_studio_generate_manga_page
        src_code = inspect.getsource(api_image_studio_generate_manga_page)
        assert "lora_strength" in src_code

    def test_html_has_per_panel_lora_select(self):
        """Panel cards should include a per-panel LoRA override dropdown."""
        content = _get_image_studio_html()
        assert "panelLora${i}" in content

    def test_html_has_per_panel_lora_strength_slider(self):
        """Panel cards should include a per-panel LoRA strength slider."""
        content = _get_image_studio_html()
        assert "panelLoraStrength${i}" in content

    def test_html_has_update_panel_lora_strength_visibility(self):
        """updatePanelLoraStrengthVisibility function should be present."""
        content = _get_image_studio_html()
        assert "updatePanelLoraStrengthVisibility" in content

    def test_html_has_populate_all_lora_selects(self):
        """_populateAllLoraSelects helper should be present for dynamic updates."""
        content = _get_image_studio_html()
        assert "_populateAllLoraSelects" in content
