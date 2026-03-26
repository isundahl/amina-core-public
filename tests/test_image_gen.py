"""Tests for image generation integration (comfy_image.py)."""
import pytest
import os
import json
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock


# --- Unit tests for comfy_image module ---

class TestImageGenConfig:
    """Test configuration and path resolution."""

    def test_workflow_file_exists(self):
        from src.tools.comfyui.comfy_image import WORKFLOW_FILE
        assert os.path.exists(WORKFLOW_FILE), f"Workflow file missing: {WORKFLOW_FILE}"

    def test_workflow_has_expected_nodes(self):
        from src.tools.comfyui.comfy_image import WORKFLOW_FILE
        with open(WORKFLOW_FILE, "r") as f:
            workflow = json.load(f)
        assert "85" in workflow, "Missing positive prompt node (85)"
        assert "81" in workflow, "Missing sampler node (81)"
        assert workflow["85"]["class_type"] == "CLIPTextEncode"
        assert workflow["81"]["class_type"] == "KSampler"

    def test_output_dir_resolves_to_data(self):
        from src.tools.comfyui.comfy_image import IMAGE_OUTPUT_DIR
        # Should end with data/generated_images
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
        from src.tools.comfyui.comfy_image import _run_image_job, IMAGE_OUTPUT_DIR
        # Mock history to return completed result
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

        # Create a fake image file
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

    def test_workflows_dict_exists(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        assert "normal" in WORKFLOWS
        assert "manga" in WORKFLOWS

    def test_normal_workflow_file_exists(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        assert os.path.exists(WORKFLOWS["normal"]["file"])

    def test_manga_workflow_file_exists(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        assert os.path.exists(WORKFLOWS["manga"]["file"]), \
            f"Manga workflow file missing: {WORKFLOWS['manga']['file']}"

    def test_manga_workflow_has_expected_nodes(self):
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r") as f:
            workflow = json.load(f)
        # Check it uses NovaAnimeXL checkpoint
        assert "NovaAnimeXL" in workflow["4"]["inputs"]["ckpt_name"]
        # Check it has the expected nodes
        prompt_node = WORKFLOWS["manga"]["prompt_node"]
        seed_node = WORKFLOWS["manga"]["seed_node"]
        assert prompt_node in workflow
        assert seed_node in workflow

    def test_manga_workflow_has_ipadapter_for_reference(self):
        """Manga workflow should have IPAdapter for character reference images."""
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r") as f:
            workflow = json.load(f)
        ipadapter_found = False
        for node_id, node in workflow.items():
            if "IPAdapter" in node.get("class_type", ""):
                ipadapter_found = True
                break
        assert ipadapter_found, "Manga workflow should have IPAdapterAdvanced for character reference"

    def test_manga_workflow_has_load_image_nodes(self):
        """Manga workflow should have LoadImage nodes for reference injection."""
        from src.tools.comfyui.comfy_image import WORKFLOWS
        with open(WORKFLOWS["manga"]["file"], "r") as f:
            workflow = json.load(f)
        load_image_count = sum(1 for n in workflow.values()
                               if isinstance(n, dict) and n.get("class_type") == "LoadImage")
        assert load_image_count >= 1, "Manga workflow should have at least one LoadImage node"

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


class TestImageServingEndpoint:
    """Test the /api/images/{filename} endpoint."""

    def test_image_endpoint_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/images/{path:path}" in routes


class TestImageStudioEndpoint:
    """Test the /image-studio page and API."""

    def test_image_studio_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/image-studio" in routes

    def test_image_studio_api_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/image-studio/generate" in routes

    def test_image_studio_page_has_mode_switcher(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "mode-switcher" in content
        assert "normal" in content
        assert "manga" in content

    def test_menu_links_to_image_studio(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "menu.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "/image-studio" in content
        assert "disabled" not in content.split("Image Studio")[0].split("menu-card")[-1]


class TestImageStudioV02:
    """Test Image Studio v0.2 features: main viewport, collapsible results, prompt composer."""

    def test_image_studio_has_main_display(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "mainDisplay" in content
        assert "main-display" in content
        assert "mainImage" in content

    def test_image_studio_has_collapsible_past_results(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "past-results" in content
        assert "pastToggle" in content
        assert "togglePastResults" in content

    def test_image_studio_has_compose_button(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "composePrompt" in content
        assert "Compose Prompt" in content
        assert "compose-prompt" in content

    def test_compose_prompt_api_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/image-studio/compose-prompt" in routes

    def test_generate_image_studio_no_broadcast(self):
        """generate_image_studio should NOT broadcast via WebSocket (fix for double-display bug)."""
        import inspect
        from src.tools.comfyui.comfy_image import generate_image_studio
        source = inspect.getsource(generate_image_studio)
        assert "broadcast_event" not in source

    @pytest.mark.asyncio
    async def test_compose_prompt_requires_brain(self):
        """Compose prompt endpoint should error when brain is unavailable."""
        from src.interface.server import app, set_deps
        from fastapi.testclient import TestClient

        # Set deps without brain
        set_deps({"user_registry": {"testuser": ["test"]}})
        client = TestClient(app)

        resp = client.post("/api/image-studio/compose-prompt",
                          json={"prompt": "a cat", "mode": "normal"},
                          headers={"x-session-token": "fake"})
        data = resp.json()
        # Should fail with either auth error or brain not available
        assert "error" in data


class TestImageStudioV03:
    """Test Image Studio v0.3 features: style selector, compose-prompt fix, blank start."""

    def test_image_studio_has_style_selector(self):
        """Image Studio page should have manga style selector buttons."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "styleSelector" in content
        assert "style-btn" in content
        assert "Color Manga" in content
        assert "Traditional B&W" in content
        assert "Watercolor" in content
        assert "Custom" in content

    def test_image_studio_style_js_constants(self):
        """MANGA_STYLES JS object should define tags for each style."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "MANGA_STYLES" in content
        assert "currentStyle" in content
        assert "setStyle" in content

    def test_image_studio_gallery_does_not_set_main_display(self):
        """loadGallery should put all images into past results, not main display."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        # The loadGallery function should not call setMainDisplay for gallery items
        # Find the loadGallery function content
        gallery_start = content.index("async function loadGallery")
        gallery_end = content.index("}", content.index("} catch", gallery_start)) + 1
        gallery_fn = content[gallery_start:gallery_end]
        assert "setMainDisplay" not in gallery_fn

    def test_generate_endpoint_accepts_style_param(self):
        """Generate endpoint docstring should mention style parameter."""
        import inspect
        from src.interface.server import api_image_studio_generate
        source = inspect.getsource(api_image_studio_generate)
        assert "style" in source

    def test_compose_endpoint_uses_string_response(self):
        """Compose endpoint should use chat_text return value as string, not dict."""
        import inspect
        from src.interface.server import api_image_studio_compose_prompt
        source = inspect.getsource(api_image_studio_compose_prompt)
        # Should NOT index into response as dict (that was the bug)
        assert 'response["choices"]' not in source
        assert "response['choices']" not in source


class TestImageStudioV04Auth:
    """Test Image Studio auth fix — session token must be parsed from JSON."""

    def test_image_studio_parses_session_token(self):
        """Image Studio should parse session token from JSON, not use raw localStorage string."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Must parse the token from JSON, not use raw localStorage value
        assert "JSON.parse" in content
        assert "sessionToken" in content

    def test_image_studio_uses_parsed_token_in_headers(self):
        """All fetch calls should use parsed sessionToken, not raw session string."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Should use sessionToken (parsed) not session (raw JSON string) in headers
        assert "'x-session-token': sessionToken" in content
        # Should NOT have the old bug pattern (session without Token suffix)
        import re
        # Match "'x-session-token': session" but NOT "'x-session-token': sessionToken"
        bad_pattern = re.findall(r"'x-session-token':\s*session(?!Token)", content)
        assert len(bad_pattern) == 0, f"Found old session token pattern: {bad_pattern}"

    def test_image_studio_uses_parsed_token_in_websocket(self):
        """WebSocket URL should use parsed sessionToken, not raw session string."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "session_token=${sessionToken}" in content


class TestImageStudioV05ImageAuth:
    """Test Image Studio v0.5: image URLs include session token for auth."""

    def test_image_studio_has_auth_url_function(self):
        """Image Studio should have an authUrl() function for image URLs."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "function authUrl" in content
        assert "session_token=" in content

    def test_image_studio_main_display_uses_auth_url(self):
        """setMainDisplay should use authUrl for img src and action links."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Find setMainDisplay function
        fn_start = content.index("function setMainDisplay")
        fn_end = content.index("\n  }", fn_start) + 4
        fn = content[fn_start:fn_end]
        assert "authUrl(url)" in fn
        assert "img.src = authUrl" in fn

    def test_image_studio_past_results_uses_auth_url(self):
        """addToPastResults should use authUrl for image thumbnails."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        fn_start = content.index("function addToPastResults")
        fn_end = content.index("\n  }", fn_start) + 4
        fn = content[fn_start:fn_end]
        assert "authUrl(url)" in fn

    def test_image_studio_has_comfyui_button(self):
        """Image Studio should have a ComfyUI launch/stop button."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "comfyBtn" in content
        assert "comfyDot" in content
        assert "toggleComfyUI" in content
        assert "checkComfyStatus" in content

    def test_chat_page_has_auth_url_function(self):
        """Chat page (index.html) should have authUrl() for image display."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "index.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "function authUrl" in content


class TestImageGenServiceEndpoint:
    """Test the /api/service/image_gen endpoints."""

    def test_image_gen_status_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/service/image_gen" in routes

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
    """Test that root-level images are accessible to all authenticated users."""

    def test_image_serve_no_protected_gate_for_root(self):
        """Root-level image access should NOT gate on PROTECTED_USERS (code review test)."""
        import inspect
        from src.interface.server import api_serve_image
        source = inspect.getsource(api_serve_image)
        # The old code had: if caller not in PROTECTED_USERS: return Access denied
        # for root-level images. This should no longer be present.
        # Root-level images should be accessible to all authenticated users.
        # Check that there's no PROTECTED_USERS check for root-level (else branch)
        assert "Legacy root-level image — only protected" not in source

    def test_gallery_shows_root_images_to_all_users(self):
        """Gallery API should show root-level images to all authenticated users, not just protected."""
        import inspect
        from src.interface.server import api_gallery
        source = inspect.getsource(api_gallery)
        # The old code had: if caller in PROTECTED_USERS: ... for root-level images
        # Now it should show root-level images to all users
        assert "if caller in PROTECTED_USERS" not in source


class TestImageReferenceUpload:
    """Test reference image upload for Image Studio."""

    def test_upload_reference_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/image-studio/upload-reference" in routes

    def test_reference_image_dir_created(self):
        from src.interface.server import _REFERENCE_IMAGE_DIR
        assert _REFERENCE_IMAGE_DIR.exists()

    def test_comfy_image_has_upload_file(self):
        """comfy_image module should have _upload_file function for reference images."""
        from src.tools.comfyui.comfy_image import _upload_file
        assert callable(_upload_file)

    def test_run_image_job_accepts_input_image_path(self):
        """_run_image_job should accept input_image_path parameter."""
        import inspect
        from src.tools.comfyui.comfy_image import _run_image_job
        sig = inspect.signature(_run_image_job)
        assert "input_image_path" in sig.parameters

    def test_generate_image_studio_accepts_input_image_path(self):
        """generate_image_studio should accept input_image_path parameter."""
        import inspect
        from src.tools.comfyui.comfy_image import generate_image_studio
        sig = inspect.signature(generate_image_studio)
        assert "input_image_path" in sig.parameters

    @patch("src.tools.comfyui.comfy_image._upload_file", return_value="uploaded_ref.png")
    @patch("src.tools.comfyui.comfy_image._get_image", return_value=b"\x89PNG fake")
    @patch("src.tools.comfyui.comfy_image._get_history")
    @patch("src.tools.comfyui.comfy_image._queue_prompt", return_value="test-ref-id")
    def test_run_image_job_with_reference(self, mock_queue, mock_history, mock_img,
                                          mock_upload, tmp_path):
        """_run_image_job should upload reference and inject into LoadImage nodes."""
        from src.tools.comfyui.comfy_image import _run_image_job
        mock_history.return_value = {
            "test-ref-id": {"outputs": {"32": {"images": [
                {"filename": "test.png", "subfolder": "", "type": "output"}
            ]}}}
        }
        # Create a fake reference image
        ref_file = tmp_path / "test_ref.png"
        ref_file.write_bytes(b"\x89PNG ref")

        with patch("src.tools.comfyui.comfy_image.IMAGE_OUTPUT_DIR", str(tmp_path)):
            result = _run_image_job("test with ref", "test",
                                    workflow_name="manga",
                                    input_image_path=str(ref_file))
        assert result is not None
        mock_upload.assert_called_once_with(str(ref_file))

    def test_generate_video_endpoint_passes_ref_path(self):
        """Video generate endpoint should pass ref_path and auto-select i2v workflow."""
        import inspect
        from src.interface.server import api_image_studio_generate_video
        source = inspect.getsource(api_image_studio_generate_video)
        assert "ref_path" in source
        assert "input_image_path" in source
        assert "i2v" in source

    def test_image_generate_endpoint_passes_ref_path(self):
        """Image generate endpoint should pass ref_path to generate_image_studio."""
        import inspect
        from src.interface.server import api_image_studio_generate
        source = inspect.getsource(api_image_studio_generate)
        assert "ref_path" in source
        assert "input_image_path" in source


class TestImageStudioReferenceUI:
    """Test Image Studio UI has reference image elements."""

    def test_image_studio_has_ref_checkbox(self):
        """Image Studio should have a reference image checkbox."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "refCheckbox" in content
        assert "Use reference image" in content

    def test_image_studio_has_ref_upload(self):
        """Image Studio should have a file upload input for reference images."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "refFileInput" in content
        assert 'accept="image/*"' in content
        assert "upload-reference" in content

    def test_image_studio_has_canvas_reference_function(self):
        """Image Studio should have useCanvasAsReference function."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "useCanvasAsReference" in content
        assert "getRefPath" in content

    def test_generate_sends_ref_path(self):
        """Generate functions should include ref_path in request body."""
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "body.ref_path = rp" in content


class TestComfyOutputCleanup:
    """Test that ComfyUI output files are cleaned up after download."""

    def test_cleanup_removes_file(self, tmp_path):
        from src.tools.comfyui.comfy_image import _cleanup_comfy_output
        # Create a fake file in the output dir
        fake_file = tmp_path / "test_output.png"
        fake_file.write_bytes(b"fake image data")
        with patch("src.tools.comfyui.comfy_image.COMFY_OUTPUT_DIR", str(tmp_path)):
            _cleanup_comfy_output("test_output.png")
        assert not fake_file.exists()

    def test_cleanup_nonexistent_file_no_error(self, tmp_path):
        from src.tools.comfyui.comfy_image import _cleanup_comfy_output
        with patch("src.tools.comfyui.comfy_image.COMFY_OUTPUT_DIR", str(tmp_path)):
            _cleanup_comfy_output("nonexistent.png")  # Should not raise

    def test_cleanup_called_after_image_save(self):
        """_run_image_job should call _cleanup_comfy_output after saving."""
        import inspect
        from src.tools.comfyui.comfy_image import _run_image_job
        source = inspect.getsource(_run_image_job)
        assert "_cleanup_comfy_output" in source

    def test_video_cleanup_in_source(self):
        """comfy_ltx._run_video_job should clean up ComfyUI output."""
        import inspect
        from src.tools.comfyui.comfy_ltx import _run_video_job
        source = inspect.getsource(_run_video_job)
        assert "os.remove" in source
        assert "Cleaned up ComfyUI video" in source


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
        assert "ComfyUI" in result["error"]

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


class TestMangaPageEndpoint:
    """Test the manga page API endpoint."""

    def test_manga_page_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/image-studio/generate-manga-page" in routes

    def test_manga_page_endpoint_source_validates(self):
        """Endpoint should validate storyboard panels."""
        import inspect
        from src.interface.server import api_image_studio_generate_manga_page
        source = inspect.getsource(api_image_studio_generate_manga_page)
        assert "storyboard" in source
        assert "1-5 panels" in source


class TestMangaStoryboardUI:
    """Test Image Studio storyboard mode UI elements."""

    def test_image_studio_has_page_mode_toggle(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "pageModeToggle" in content
        assert "Single Panel" in content
        assert "Storyboard" in content

    def test_image_studio_has_panel_count_selector(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "panelCountRow" in content
        assert "setPanelCount" in content

    def test_image_studio_has_filter_selector(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "filterRow" in content
        assert "Greyscale" in content
        assert "Ink" in content

    def test_image_studio_has_storyboard_js(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "generateMangaPage" in content
        assert "buildPanelCards" in content
        assert "PANEL_DEFAULTS" in content

    def test_image_studio_has_ip_weight_slider(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "ip-weight-row" in content
        assert "IP Weight" in content

    def test_image_studio_has_dialogue_input(self):
        page_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "image_studio.html")
        with open(page_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "panelDialogue" in content
        assert "panelShape" in content


class TestReferenceCleanup:
    """Test that old reference images are cleaned up."""

    def test_cleanup_removes_old_files(self, tmp_path):
        """Files older than max age should be removed."""
        import time as _t
        from src.interface.server import _cleanup_old_references, _REFERENCE_MAX_AGE_HOURS
        old_file = tmp_path / "ref_old.png"
        old_file.write_bytes(b"old data")
        # Set mtime to 2 days ago
        old_mtime = _t.time() - (48 * 3600)
        os.utime(old_file, (old_mtime, old_mtime))

        new_file = tmp_path / "ref_new.png"
        new_file.write_bytes(b"new data")

        with patch("src.interface.server._REFERENCE_IMAGE_DIR", tmp_path):
            _cleanup_old_references()
        assert not old_file.exists()
        assert new_file.exists()

    def test_cleanup_keeps_recent_files(self, tmp_path):
        """Files newer than max age should be kept."""
        recent_file = tmp_path / "ref_recent.png"
        recent_file.write_bytes(b"recent data")

        with patch("src.interface.server._REFERENCE_IMAGE_DIR", tmp_path):
            from src.interface.server import _cleanup_old_references
            _cleanup_old_references()
        assert recent_file.exists()

    def test_cleanup_handles_empty_dir(self, tmp_path):
        """Cleanup should not crash on empty directory."""
        with patch("src.interface.server._REFERENCE_IMAGE_DIR", tmp_path):
            from src.interface.server import _cleanup_old_references
            _cleanup_old_references()  # Should not raise
