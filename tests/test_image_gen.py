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


class TestImageServingEndpoint:
    """Test the /api/images/{filename} endpoint."""

    def test_image_endpoint_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/images/{filename}" in routes
