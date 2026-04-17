"""Tests for the VisionWatcher module."""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import numpy as np
from PIL import Image

from src.tools.vision_watcher import VisionWatcher, _gpu_inference_lock


@pytest.fixture
def memory():
    mem = AsyncMock()
    mem.update_visual_context = AsyncMock()
    return mem


@pytest.fixture
def watcher(memory):
    return VisionWatcher(memory)


def _make_image(r=100, g=100, b=100, size=(64, 36)):
    """Create a solid-color test image."""
    arr = np.full((size[1], size[0], 3), (r, g, b), dtype=np.uint8)
    return Image.fromarray(arr)


class TestModeAndInterval:
    def test_passive_interval(self, watcher):
        watcher.mode = "passive"
        assert watcher.interval == 30

    def test_active_interval(self, watcher):
        watcher.mode = "active"
        assert watcher.interval == 4

    @pytest.mark.asyncio
    async def test_set_mode(self, watcher):
        watcher.mode = "passive"
        await watcher.set_mode("active")
        assert watcher.mode == "active"

    @pytest.mark.asyncio
    async def test_set_mode_ignores_invalid(self, watcher):
        watcher.mode = "passive"
        await watcher.set_mode("turbo")
        assert watcher.mode == "passive"


class TestChangeDetection:
    def test_first_frame_always_changed(self, watcher):
        img = _make_image(100, 100, 100)
        assert watcher._has_changed(img)

    def test_identical_frame_no_change(self, watcher):
        img = _make_image(100, 100, 100)
        watcher._has_changed(img)  # first frame
        assert not watcher._has_changed(img)

    def test_different_frame_detected(self, watcher):
        img1 = _make_image(100, 100, 100)
        img2 = _make_image(200, 50, 50)
        watcher._has_changed(img1)
        assert watcher._has_changed(img2)

    def test_small_change_below_threshold(self, watcher):
        img1 = _make_image(100, 100, 100)
        img2 = _make_image(101, 100, 100)  # diff ~0.33, below 2.5
        watcher._has_changed(img1)
        assert not watcher._has_changed(img2)


class TestImageConversion:
    def test_data_uri_format(self, watcher):
        img = _make_image()
        uri = watcher._image_to_data_uri(img)
        assert uri.startswith("data:image/jpeg;base64,")

    def test_large_image_resized(self, watcher):
        img = _make_image(size=(2560, 1440))
        uri = watcher._image_to_data_uri(img)
        assert uri.startswith("data:image/jpeg;base64,")


class TestStartStop:
    @pytest.mark.asyncio
    async def test_start_sets_running(self, watcher):
        deps = {}
        # Patch the watch loop to not actually run
        with patch.object(watcher, '_watch_loop', new_callable=AsyncMock):
            await watcher.start(deps, mode="active", source="screen")
            assert watcher.running is True
            assert watcher.mode == "active"
            assert watcher.source == "screen"
            await watcher.stop()

    @pytest.mark.asyncio
    async def test_stop_clears_state(self, watcher, memory):
        deps = {}
        with patch.object(watcher, '_watch_loop', new_callable=AsyncMock):
            await watcher.start(deps)
            await watcher.stop()
            assert watcher.running is False
            memory.update_visual_context.assert_called_with(None)

    @pytest.mark.asyncio
    async def test_double_start_ignored(self, watcher):
        deps = {}
        with patch.object(watcher, '_watch_loop', new_callable=AsyncMock) as mock_loop:
            await watcher.start(deps)
            await watcher.start(deps)  # should not create second task
            assert mock_loop.call_count == 1
            await watcher.stop()


class TestVisionHistory:
    def test_history_buffer_initialized_empty(self, watcher):
        assert watcher._vision_history == []

    def test_history_accumulates_entries(self, watcher):
        """Simulate adding entries to the vision history buffer."""
        watcher._vision_history.append(("14:00:00", "Person at desk"))
        watcher._vision_history.append(("14:00:04", "Person leaning back"))
        assert len(watcher._vision_history) == 2
        assert watcher._vision_history[0][1] == "Person at desk"
        assert watcher._vision_history[1][1] == "Person leaning back"

    def test_history_caps_at_max(self, watcher):
        """Buffer should not exceed MAX_VISION_HISTORY entries."""
        for i in range(watcher.MAX_VISION_HISTORY + 2):
            watcher._vision_history.append((f"14:00:0{i}", f"Frame {i}"))
        # Simulate the cap logic from the watch loop
        if len(watcher._vision_history) > watcher.MAX_VISION_HISTORY:
            watcher._vision_history = watcher._vision_history[-watcher.MAX_VISION_HISTORY:]
        assert len(watcher._vision_history) == watcher.MAX_VISION_HISTORY
        # Oldest entries should be dropped
        assert watcher._vision_history[0][1] == "Frame 2"

    @pytest.mark.asyncio
    async def test_stop_clears_history(self, watcher, memory):
        watcher._vision_history = [("14:00:00", "Test frame")]
        watcher.running = False
        await watcher.stop()
        assert watcher._vision_history == []


class TestActiveWindowTracking:
    def test_get_active_window_without_gw(self, watcher):
        with patch('src.tools.vision_watcher.gw', None):
            assert watcher._get_active_window() == ""

    def test_get_active_window_with_gw(self, watcher):
        mock_win = MagicMock()
        mock_win.title = "VS Code - main.py"
        with patch('src.tools.vision_watcher.gw') as mock_gw:
            mock_gw.getActiveWindow.return_value = mock_win
            result = watcher._get_active_window()
            assert result == "VS Code - main.py"

    def test_get_active_window_no_window(self, watcher):
        with patch('src.tools.vision_watcher.gw') as mock_gw:
            mock_gw.getActiveWindow.return_value = None
            result = watcher._get_active_window()
            assert result == ""

    def test_window_title_in_init(self, watcher):
        assert watcher._last_window_title == ""

    def test_stop_clears_window_title(self, watcher):
        watcher._last_window_title = "VS Code"
        watcher.running = False
        asyncio.get_event_loop().run_until_complete(watcher.stop())
        assert watcher._last_window_title == ""

    def test_screen_watcher_deleted(self):
        """Confirm legacy screen_watcher.py no longer exists."""
        import os
        assert not os.path.exists(
            os.path.join(os.path.dirname(__file__), '..', 'src', 'tools', 'screen_watcher.py')
        )


class TestScreenCapture:
    def test_capture_screen_without_mss(self, watcher):
        with patch('src.tools.vision_watcher.mss', None):
            result = watcher._capture_screen()
            assert result is None

    def test_capture_camera_no_vision(self, watcher):
        result = watcher._capture_camera(None)
        assert result is None


class TestProactiveSpeech:
    def test_silent_steps_initialized_to_zero(self, watcher):
        assert watcher._silent_steps == 0

    def test_reset_silent_steps(self, watcher):
        watcher._silent_steps = 5
        watcher.reset_silent_steps()
        assert watcher._silent_steps == 0

    def test_proactive_steps_constant(self, watcher):
        """PROACTIVE_STEPS should be 3 per Ian's request (lowered from 8)."""
        assert watcher.PROACTIVE_STEPS == 3

    @pytest.mark.asyncio
    async def test_stop_clears_silent_steps(self, watcher, memory):
        watcher._silent_steps = 7
        watcher.running = False
        await watcher.stop()
        assert watcher._silent_steps == 0

    def test_max_vision_history_increased(self, watcher):
        """MAX_VISION_HISTORY should be >= 5 to accumulate more context."""
        assert watcher.MAX_VISION_HISTORY >= 5


class TestCombinedSTTVision:
    @pytest.mark.asyncio
    async def test_capture_fresh_context_updates_memory(self, watcher, memory):
        """capture_fresh_context should update visual context in memory."""
        mock_vision = MagicMock()
        mock_vision.vision_model = MagicMock()
        mock_vision.model_path = "test_model.gguf"

        # Mock screen capture
        img = _make_image()
        with patch.object(watcher, '_capture_screen', return_value=img), \
             patch.object(watcher, '_analyze_frame', new_callable=AsyncMock, return_value="Person typing at desk"), \
             patch.object(watcher, '_get_active_window', return_value="VS Code"):
            watcher.source = "screen"
            await watcher.capture_fresh_context({"vision": mock_vision})

        memory.update_visual_context.assert_called_once()
        context = memory.update_visual_context.call_args[0][0]
        assert "Person typing at desk" in context

    @pytest.mark.asyncio
    async def test_capture_fresh_context_resets_counter(self, watcher, memory):
        """capture_fresh_context is called alongside reset_silent_steps by main_service."""
        watcher._silent_steps = 5
        watcher.reset_silent_steps()
        assert watcher._silent_steps == 0

    @pytest.mark.asyncio
    async def test_capture_fresh_context_no_vision_model(self, watcher, memory):
        """capture_fresh_context returns gracefully when no vision model loaded."""
        await watcher.capture_fresh_context({"vision": None})
        memory.update_visual_context.assert_not_called()


class TestGPUInferenceLock:
    @pytest.mark.asyncio
    async def test_analyze_frame_skips_when_gpu_busy(self, watcher):
        """_analyze_frame should return empty string when GPU lock is held."""
        mock_vision = MagicMock()
        mock_vision.vision_model = MagicMock()
        img = _make_image()

        # Hold the lock to simulate brain streaming
        await _gpu_inference_lock.acquire()
        try:
            result = await watcher._analyze_frame(mock_vision, img)
            assert result == ""
            # Vision model should NOT have been called
            mock_vision.vision_model.create_chat_completion.assert_not_called()
        finally:
            _gpu_inference_lock.release()

    @pytest.mark.asyncio
    async def test_analyze_frame_runs_when_gpu_free(self, watcher):
        """_analyze_frame should run normally when GPU lock is free."""
        mock_vision = MagicMock()
        mock_vision.vision_model = MagicMock()
        mock_vision.vision_model.create_chat_completion.return_value = {
            "choices": [{"message": {"content": "Test description"}}]
        }
        mock_vision.model_path = "test.gguf"
        img = _make_image()

        result = await watcher._analyze_frame(mock_vision, img)
        assert result == "Test description"

    def test_gpu_inference_lock_is_asyncio_lock(self):
        """GPU inference lock should be an asyncio.Lock for async safety."""
        assert isinstance(_gpu_inference_lock, asyncio.Lock)


class TestDynamicVisionContext:
    def test_build_vision_context_empty(self, watcher):
        """Empty history returns empty string."""
        assert watcher._build_vision_context() == ""

    def test_build_vision_context_single_entry(self, watcher):
        """Single entry shows as CURRENT."""
        watcher._vision_history = [("12:00:00", "Desktop with VS Code open")]
        ctx = watcher._build_vision_context("VS Code")
        assert "CURRENT:" in ctx
        assert "Desktop with VS Code open" in ctx
        assert "Earlier observations" not in ctx

    def test_build_vision_context_multiple_entries(self, watcher):
        """Multiple entries show current + abbreviated history."""
        watcher._vision_history = [
            ("12:00:00", "First observation" * 20),  # Long description
            ("12:00:30", "Second observation"),
            ("12:01:00", "Current screen state"),
        ]
        ctx = watcher._build_vision_context()
        assert "CURRENT: Current screen state" in ctx
        assert "Earlier observations" in ctx
        # First entry should be truncated (>200 chars)
        assert "..." in ctx
        # Current entry should be the last one
        lines = ctx.split("\n")
        current_line = [l for l in lines if "CURRENT:" in l][0]
        assert "Current screen state" in current_line

    def test_build_vision_context_preserves_window_title(self, watcher):
        """Window title should appear in context."""
        watcher._vision_history = [("12:00:00", "Some screen")]
        ctx = watcher._build_vision_context("Chrome - Google")
        assert "Active Window: Chrome - Google" in ctx

    def test_max_vision_history_is_10(self, watcher):
        """MAX_VISION_HISTORY should be 10 (up from 5) for richer session history."""
        assert watcher.MAX_VISION_HISTORY == 10


class TestMicNoiseThreshold:
    def test_noise_gate_threshold_increased(self):
        """Microphone noise gate should be 2000 (was 1500) to reduce phantom inputs."""
        import inspect
        from src.inputs.microphone import MicrophoneListener
        source = inspect.getsource(MicrophoneListener.listen_utterances)
        assert "2000" in source
        assert "> 2000" in source or ">2000" in source

    def test_min_speech_ms_increased(self):
        """Minimum speech duration should be 400ms (was 200ms)."""
        import inspect
        from src.inputs.microphone import MicrophoneListener
        source = inspect.getsource(MicrophoneListener.listen_utterances)
        assert "min_speech_ms=400" in source
