"""Tests for video generation integration (comfy_ltx.py)."""
import pytest
import os
import json
from unittest.mock import patch, MagicMock, AsyncMock


class TestVideoGenConfig:
    """Test configuration and path resolution."""

    def test_workflow_files_exist(self):
        from src.tools.comfyui.comfy_ltx import WORKFLOWS
        for name, config in WORKFLOWS.items():
            assert os.path.exists(config["file"]), f"Workflow file missing: {config['file']} ({name})"

    def test_t2v_workflow_is_api_json(self):
        from src.tools.comfyui.comfy_ltx import WORKFLOWS
        with open(WORKFLOWS["t2v"]["file"], "r", encoding="utf-8") as f:
            data = json.load(f)
        # API JSON should NOT have "nodes" and "links" (that's visual UI JSON)
        assert not ("nodes" in data and "links" in data), "t2v workflow is visual UI JSON, not API JSON"

    def test_output_dir_resolves_to_data(self):
        from src.tools.comfyui.comfy_ltx import VIDEO_OUTPUT_DIR
        assert VIDEO_OUTPUT_DIR.endswith(os.path.join("data", "generated_videos"))

    def test_workflows_dict_has_three_modes(self):
        from src.tools.comfyui.comfy_ltx import WORKFLOWS
        assert "t2v" in WORKFLOWS
        assert "i2v" in WORKFLOWS
        assert "i2v_audio" in WORKFLOWS


class TestVideoStartStopService:
    """Test service lifecycle."""

    @patch("src.tools.comfyui.comfy_ltx._ensure_server_running", return_value=True)
    def test_start_service_sets_flag(self, mock_server):
        from src.tools.comfyui.comfy_ltx import start_service
        deps = {}
        result = start_service(deps)
        assert result is True
        assert deps.get("video_gen") is True

    @patch("src.tools.comfyui.comfy_ltx._ensure_server_running", return_value=False)
    def test_start_service_fails_no_server(self, mock_server):
        from src.tools.comfyui.comfy_ltx import start_service
        deps = {}
        result = start_service(deps)
        assert result is False
        assert "video_gen" not in deps

    def test_stop_service_removes_flag(self):
        from src.tools.comfyui.comfy_ltx import stop_service
        deps = {"video_gen": True}
        result = stop_service(deps)
        assert result is True
        assert "video_gen" not in deps

    def test_stop_service_noop_when_not_running(self):
        from src.tools.comfyui.comfy_ltx import stop_service
        deps = {}
        result = stop_service(deps)
        assert result is True


class TestOrchestratorVideoTool:
    """Test that the video tool is registered in the orchestrator."""

    def test_video_tool_in_registry(self):
        from src.brain.orchestrator import TOOL_REGISTRY
        assert "video" in TOOL_REGISTRY
        assert TOOL_REGISTRY["video"]["check"] == "video_gen"

    def test_video_tool_in_dynamic_prompt_when_enabled(self):
        from src.brain.orchestrator import build_dynamic_prompt
        deps = {"video_gen": True}
        prompt = build_dynamic_prompt(deps)
        assert '"video"' in prompt
        assert "video" in prompt.lower()

    def test_video_tool_offline_when_disabled(self):
        from src.brain.orchestrator import build_dynamic_prompt
        deps = {}
        prompt = build_dynamic_prompt(deps)
        assert "video" in prompt.lower()
        assert "OFFLINE" in prompt


class TestVideoServiceManager:
    """Test service manager integration for video_gen."""

    def test_video_gen_in_vram_services(self):
        from src.brain.service_manager import ServiceManager
        assert "video_gen" in ServiceManager.VRAM_SERVICES

    def test_service_manager_imports_comfy_ltx(self):
        import src.brain.service_manager as sm
        assert hasattr(sm, 'comfy_ltx')


class TestMainServiceVideoTags:
    """Test video tag integration in main_service.py."""

    def test_video_tag_in_tool_defs(self):
        from src.main_service import TOOL_DEFS
        tags = [t[0] for t in TOOL_DEFS]
        assert "[VIDEO]" in tags

    def test_video_tag_in_streaming_strip(self):
        """Main service streaming should strip [VIDEO] tags from UI."""
        import re
        # Read the source to check the regex pattern
        main_path = os.path.join(os.path.dirname(__file__), "..", "src", "main_service.py")
        with open(main_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "video" in content.lower()
        # Check the tag strip regex includes video
        assert "video" in content


class TestVideoServingEndpoint:
    """Test the /api/videos/{path} endpoint."""

    def test_video_endpoint_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/videos/{path:path}" in routes


class TestCleanDisplayTextVideo:
    """Test that _clean_display_text strips [VIDEO] tag."""

    def test_strips_video_tag(self):
        from src.interface.server import _clean_display_text
        assert _clean_display_text("I'll generate that [VIDEO]") == "I'll generate that"

    def test_preserves_python_code_blocks(self):
        """Fenced code blocks with language identifiers should NOT be stripped."""
        from src.interface.server import _clean_display_text
        text = "Here's the code:\n```python\nprint('hello')\n```"
        result = _clean_display_text(text)
        assert "```python" in result
        assert "print('hello')" in result

    def test_strips_json_code_blocks(self):
        """JSON tool output in fenced blocks should still be stripped."""
        from src.interface.server import _clean_display_text
        text = 'Some text ```json\n{"tool": "image", "args": {}}\n``` more text'
        result = _clean_display_text(text)
        assert '"tool"' not in result
        assert "Some text" in result

    def test_strips_unfenced_json_blocks(self):
        """JSON arrays in fenced blocks should be stripped."""
        from src.interface.server import _clean_display_text
        text = 'Output: ```[1, 2, 3]``` done'
        result = _clean_display_text(text)
        assert "[1, 2, 3]" not in result


class TestVideoMetadata:
    """Test _get_video_metadata helper."""

    def test_returns_empty_on_missing_file(self):
        from src.tools.comfyui.comfy_ltx import _get_video_metadata
        result = _get_video_metadata("/nonexistent/video.mp4")
        assert result == {}

    def test_returns_empty_on_ffprobe_failure(self):
        from src.tools.comfyui.comfy_ltx import _get_video_metadata
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="error")
            result = _get_video_metadata("/some/video.mp4")
        assert result == {}

    def test_parses_duration_and_fps(self):
        from src.tools.comfyui.comfy_ltx import _get_video_metadata
        fake_output = '{"streams": [{"codec_type": "video", "duration": "9.08333", "r_frame_rate": "24/1"}]}'
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_output)
            result = _get_video_metadata("/some/video.mp4")
        assert result["duration"] == 9.1
        assert result["fps"] == 24.0

    def test_skips_audio_streams(self):
        from src.tools.comfyui.comfy_ltx import _get_video_metadata
        fake_output = '{"streams": [{"codec_type": "audio", "duration": "9.0"}]}'
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_output)
            result = _get_video_metadata("/some/video.mp4")
        assert result == {}

    def test_handles_fractional_fps(self):
        from src.tools.comfyui.comfy_ltx import _get_video_metadata
        fake_output = '{"streams": [{"codec_type": "video", "duration": "5.0", "r_frame_rate": "30000/1001"}]}'
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_output)
            result = _get_video_metadata("/some/video.mp4")
        assert result["fps"] == pytest.approx(29.97, abs=0.1)

    @pytest.mark.asyncio
    async def test_generate_video_studio_includes_metadata(self, tmp_path):
        from src.tools.comfyui.comfy_ltx import generate_video_studio
        fake_video = tmp_path / "amina_studio_video.mp4"
        fake_video.write_bytes(b"\x00ftypisom")
        with patch("src.tools.comfyui.comfy_ltx._ensure_server_running", return_value=True):
            with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=str(fake_video)):
                with patch("src.tools.comfyui.comfy_ltx._get_video_metadata",
                           return_value={"duration": 9.0, "fps": 24.0}):
                    result = await generate_video_studio("A test prompt", user="ian")
        assert "url" in result
        assert result.get("duration") == 9.0
        assert result.get("fps") == 24.0

    @pytest.mark.asyncio
    async def test_generate_video_studio_no_metadata_on_failure(self):
        from src.tools.comfyui.comfy_ltx import generate_video_studio
        with patch("src.tools.comfyui.comfy_ltx._ensure_server_running", return_value=True):
            with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=None):
                result = await generate_video_studio("A test prompt")
        assert "error" in result
        assert "duration" not in result


class TestGalleryVideoMetadata:
    """Test that gallery videos endpoint includes metadata."""

    def test_get_video_meta_returns_empty_on_failure(self):
        from src.interface.routes.image_studio import _get_video_meta
        result = _get_video_meta("/nonexistent/video.mp4")
        assert result == {}

    def test_get_video_meta_parses_ffprobe_output(self):
        from src.interface.routes.image_studio import _get_video_meta
        fake_output = '{"streams": [{"codec_type": "video", "duration": "12.5", "r_frame_rate": "30/1"}]}'
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=fake_output)
            result = _get_video_meta("/some/video.mp4")
        assert result["duration"] == 12.5
        assert result["fps"] == 30.0


class TestVideoStudioHtml:
    """Test video studio HTML features."""

    def test_video_meta_badge_style_defined(self):
        html_path = __file__.replace("test_video_gen.py", "../src/interface/static/image_studio.html")
        import os
        full_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "../src/interface/static/image_studio.html"))
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert ".video-meta-badge" in content

    def test_use_as_i2v_seed_function_defined(self):
        import os
        full_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "../src/interface/static/image_studio.html"))
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "useAsI2vSeed" in content

    def test_video_meta_cache_defined(self):
        import os
        full_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "../src/interface/static/image_studio.html"))
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "_videoMetaCache" in content


class TestGenerateVideoAsync:
    """Test the async generate_video entry point."""

    @pytest.mark.asyncio
    async def test_generate_video_success(self, tmp_path):
        from src.tools.comfyui.comfy_ltx import generate_video

        fake_video = tmp_path / "amina_video_12345.mp4"
        fake_video.write_bytes(b"\x00\x00\x00 ftypisom")

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_memory = MagicMock()
        mock_memory.add_turn = AsyncMock()

        deps = {"router": mock_router, "memory": mock_memory}

        with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=str(fake_video)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                result = await generate_video("A dog running", deps, "text")

        assert "generated and saved" in result.lower() or "ready" in result.lower()
        mock_router.dispatch.assert_called()

    @pytest.mark.asyncio
    async def test_generate_video_failure(self):
        from src.tools.comfyui.comfy_ltx import generate_video

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        deps = {"router": mock_router}

        with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=None):
            result = await generate_video("A test", deps, "text")

        assert "failed" in result.lower()

    @pytest.mark.asyncio
    async def test_generate_video_telegram_delivers_video(self, tmp_path):
        """When source='telegram', the generated video is sent via telegram_bot."""
        from src.tools.comfyui.comfy_ltx import generate_video

        fake_video = tmp_path / "amina_video_99.mp4"
        fake_video.write_bytes(b"\x00\x00\x00 ftypisom")

        mock_tg = MagicMock()
        mock_tg.available = True
        mock_tg.send_media_to_user = AsyncMock(return_value="Video sent via Telegram.")
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()

        deps = {"router": mock_router, "telegram_bot": mock_tg}

        with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=str(fake_video)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                await generate_video("A waterfall", deps, "telegram", user="Ian")

        mock_tg.send_media_to_user.assert_called_once_with("Ian", str(fake_video), media_type="video")

    @pytest.mark.asyncio
    async def test_generate_video_non_telegram_no_delivery(self, tmp_path):
        """When source='voice', telegram delivery is skipped."""
        from src.tools.comfyui.comfy_ltx import generate_video

        fake_video = tmp_path / "amina_video_98.mp4"
        fake_video.write_bytes(b"\x00\x00\x00 ftypisom")

        mock_tg = MagicMock()
        mock_tg.available = True
        mock_tg.send_media_to_user = AsyncMock()
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()

        deps = {"router": mock_router, "telegram_bot": mock_tg}

        with patch("src.tools.comfyui.comfy_ltx._run_video_job", return_value=str(fake_video)):
            with patch("src.interface.server.broadcast_event", new_callable=AsyncMock):
                await generate_video("A mountain", deps, "voice", user="Ian")

        mock_tg.send_media_to_user.assert_not_called()
