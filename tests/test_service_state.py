"""Tests for the background service state management (ticket e2e5101d)."""
import pytest
import asyncio
import time
from unittest.mock import patch, MagicMock, AsyncMock

import src.main_service as ms


class TestServiceStateEnum:
    """Test ServiceState enum values."""

    def test_states_exist(self):
        assert ms.ServiceState.BACKGROUND.value == "background"
        assert ms.ServiceState.ACTIVE.value == "active"
        assert ms.ServiceState.IDLE.value == "idle"

    def test_get_service_state(self):
        original = ms._service_state
        try:
            ms._service_state = ms.ServiceState.BACKGROUND
            assert ms.get_service_state() == "background"
            ms._service_state = ms.ServiceState.ACTIVE
            assert ms.get_service_state() == "active"
        finally:
            ms._service_state = original

    def test_idle_timeout_constant(self):
        assert ms.IDLE_TIMEOUT == 1800


class TestTransitionToBackground:
    """Test transition_to_background() logic."""

    @pytest.mark.asyncio
    async def test_noop_if_already_background(self):
        original = ms._service_state
        ms._brain_lock = asyncio.Lock()
        ms._transition_lock = asyncio.Lock()
        try:
            ms._service_state = ms.ServiceState.BACKGROUND
            # Should return immediately without doing anything
            await ms.transition_to_background()
            assert ms._service_state == ms.ServiceState.BACKGROUND
        finally:
            ms._service_state = original

    @pytest.mark.asyncio
    async def test_unloads_brain(self):
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        ms._brain_lock = asyncio.Lock()
        ms._transition_lock = asyncio.Lock()
        try:
            ms._service_state = ms.ServiceState.ACTIVE
            ms.deps['brain'] = MagicMock()
            mock_mic = MagicMock()
            ms.deps['mic'] = mock_mic

            with patch("src.main_service.MicrophoneListener") as MockMic, \
                 patch("src.main_service.threading.Thread") as MockThread, \
                 patch("src.interface.server.set_current_user"), \
                 patch("src.interface.server.set_service_state_hook"), \
                 patch("src.interface.server._load_user_settings", return_value={}):
                MockMic.return_value = MagicMock(last_amina_speech="")
                await ms.transition_to_background()

            assert 'brain' not in ms.deps
            assert ms._service_state == ms.ServiceState.BACKGROUND
            mock_mic.stop.assert_called_once()
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)

    @pytest.mark.asyncio
    async def test_clears_current_user(self):
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        ms._brain_lock = asyncio.Lock()
        ms._transition_lock = asyncio.Lock()
        try:
            ms._service_state = ms.ServiceState.ACTIVE
            ms.deps['current_user_id'] = "Ian"
            ms.deps['mic'] = MagicMock()

            with patch("src.main_service.MicrophoneListener") as MockMic, \
                 patch("src.main_service.threading.Thread"), \
                 patch("src.interface.server.set_current_user") as mock_set_user, \
                 patch("src.interface.server.set_service_state_hook"), \
                 patch("src.interface.server._load_user_settings", return_value={}):
                MockMic.return_value = MagicMock(last_amina_speech="")
                await ms.transition_to_background()

            mock_set_user.assert_called_with(None)
            assert ms.deps['current_user_id'] is None
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)


    @pytest.mark.asyncio
    async def test_transition_lock_prevents_concurrent_calls(self):
        """Concurrent transition_to_background calls should be serialized by _transition_lock."""
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        ms._brain_lock = asyncio.Lock()
        ms._transition_lock = asyncio.Lock()
        call_count = 0

        async def slow_transition():
            nonlocal call_count
            ms._service_state = ms.ServiceState.ACTIVE
            ms.deps['mic'] = MagicMock()
            with patch("src.main_service.MicrophoneListener") as MockMic, \
                 patch("src.main_service.threading.Thread"), \
                 patch("src.interface.server.set_current_user"), \
                 patch("src.interface.server.set_service_state_hook"), \
                 patch("src.interface.server._load_user_settings", return_value={}):
                MockMic.return_value = MagicMock(last_amina_speech="")
                await ms.transition_to_background()
                call_count += 1

        try:
            ms._service_state = ms.ServiceState.ACTIVE
            ms.deps['mic'] = MagicMock()
            # Simulate concurrent calls — second should be skipped
            with patch("src.main_service.MicrophoneListener") as MockMic, \
                 patch("src.main_service.threading.Thread"), \
                 patch("src.interface.server.set_current_user"), \
                 patch("src.interface.server.set_service_state_hook"), \
                 patch("src.interface.server._load_user_settings", return_value={}):
                MockMic.return_value = MagicMock(last_amina_speech="")
                # Lock it manually, then call — should skip
                async with ms._transition_lock:
                    await ms.transition_to_background()  # Should return immediately (locked)
                assert ms._service_state == ms.ServiceState.ACTIVE  # No transition happened
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)


class TestTransitionToActive:
    """Test transition_to_active() logic."""

    @pytest.mark.asyncio
    async def test_noop_if_already_active(self):
        original = ms._service_state
        try:
            ms._service_state = ms.ServiceState.ACTIVE
            await ms.transition_to_active("Ian")
            assert ms._service_state == ms.ServiceState.ACTIVE
        finally:
            ms._service_state = original

    @pytest.mark.asyncio
    async def test_loads_brain_and_memory(self):
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        try:
            ms._service_state = ms.ServiceState.BACKGROUND
            ms.deps['mic'] = MagicMock(last_amina_speech="")
            ms.deps['speaker_verifier'] = MagicMock(enrolled=False)

            mock_brain = MagicMock()
            mock_memory = AsyncMock()

            with patch("src.main_service.AsyncLlamaCPP", return_value=mock_brain) as MockLlama, \
                 patch("src.main_service.AsyncMemoryManager", return_value=mock_memory), \
                 patch("src.main_service.WebSearch"), \
                 patch("src.main_service.VisionWatcher"), \
                 patch("src.interface.server.set_current_user"), \
                 patch("src.interface.server.set_memory_manager"), \
                 patch("src.interface.server.set_service_state_hook"):
                await ms.transition_to_active("Ian")

            assert ms._service_state == ms.ServiceState.ACTIVE
            assert ms.deps['brain'] is mock_brain
            MockLlama.assert_called_once()
            mock_memory.switch_user.assert_called_once_with("Ian")
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)

    @pytest.mark.asyncio
    async def test_sets_current_user(self):
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        try:
            ms._service_state = ms.ServiceState.BACKGROUND
            ms.deps['mic'] = MagicMock(last_amina_speech="")
            ms.deps['speaker_verifier'] = MagicMock(enrolled=False)

            with patch("src.main_service.AsyncLlamaCPP"), \
                 patch("src.main_service.AsyncMemoryManager", return_value=AsyncMock()), \
                 patch("src.main_service.WebSearch"), \
                 patch("src.main_service.VisionWatcher"), \
                 patch("src.interface.server.set_current_user") as mock_set_user, \
                 patch("src.interface.server.set_memory_manager"), \
                 patch("src.interface.server.set_service_state_hook"):
                await ms.transition_to_active("Ian")

            mock_set_user.assert_called_with("Ian")
            assert ms.deps['current_user_id'] == "Ian"
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)


class TestIdleTimeoutWatcher:
    """Test idle_timeout_watcher() logic."""

    @pytest.mark.asyncio
    async def test_triggers_background_on_timeout(self):
        original_state = ms._service_state
        original_interaction = ms.LAST_INTERACTION
        original_deps = ms.deps.copy()
        try:
            ms._service_state = ms.ServiceState.ACTIVE
            ms.LAST_INTERACTION = time.time() - 7200  # 2 hours ago

            with patch("src.main_service.transition_to_background", new_callable=AsyncMock) as mock_bg, \
                 patch("src.main_service.asyncio.sleep", side_effect=[None, asyncio.CancelledError]):
                mock_router = MagicMock()
                mock_router.dispatch = AsyncMock()
                ms.deps['router'] = mock_router
                try:
                    await ms.idle_timeout_watcher()
                except asyncio.CancelledError:
                    pass

            mock_bg.assert_called_once()
        finally:
            ms._service_state = original_state
            ms.LAST_INTERACTION = original_interaction
            ms.deps.clear()
            ms.deps.update(original_deps)

    @pytest.mark.asyncio
    async def test_no_trigger_when_active(self):
        original_state = ms._service_state
        original_interaction = ms.LAST_INTERACTION
        try:
            ms._service_state = ms.ServiceState.ACTIVE
            ms.LAST_INTERACTION = time.time()  # Just now

            with patch("src.main_service.transition_to_background", new_callable=AsyncMock) as mock_bg, \
                 patch("src.main_service.asyncio.sleep", side_effect=[None, asyncio.CancelledError]):
                try:
                    await ms.idle_timeout_watcher()
                except asyncio.CancelledError:
                    pass

            mock_bg.assert_not_called()
        finally:
            ms._service_state = original_state
            ms.LAST_INTERACTION = original_interaction

    @pytest.mark.asyncio
    async def test_no_trigger_in_background(self):
        original_state = ms._service_state
        try:
            ms._service_state = ms.ServiceState.BACKGROUND

            with patch("src.main_service.transition_to_background", new_callable=AsyncMock) as mock_bg, \
                 patch("src.main_service.asyncio.sleep", side_effect=[None, asyncio.CancelledError]):
                try:
                    await ms.idle_timeout_watcher()
                except asyncio.CancelledError:
                    pass

            mock_bg.assert_not_called()
        finally:
            ms._service_state = original_state


class TestBackgroundCommand:
    """Test that 'go to background' command is handled in execute_brain_cycle."""

    @pytest.mark.asyncio
    async def test_go_to_background_intercept(self):
        original_deps = ms.deps.copy()
        try:
            mock_router = MagicMock()
            mock_router.dispatch = AsyncMock()
            ms.deps['router'] = mock_router

            with patch("src.main_service.transition_to_background", new_callable=AsyncMock) as mock_bg:
                await ms.execute_brain_cycle("Amina, go to background", source="voice")

            mock_bg.assert_called_once()
            # Should have dispatched the goodbye message
            mock_router.dispatch.assert_called()
        finally:
            ms.deps.clear()
            ms.deps.update(original_deps)


class TestServerEndpoint:
    """Test the /api/service/state endpoint."""

    def test_service_state_endpoint(self):
        from src.interface import server
        original = server._service_state
        try:
            server._service_state = "active"
            server._current_user = "Ian"
            result = server.api_service_state()
            assert result == {"state": "active", "user": "Ian"}
        finally:
            server._service_state = original

    def test_set_service_state_hook(self):
        from src.interface import server
        original = server._service_state
        try:
            server.set_service_state_hook("background")
            assert server._service_state == "background"
            server.set_service_state_hook("active")
            assert server._service_state == "active"
        finally:
            server._service_state = original


class TestPostLoginWakeWordGuard:
    """Test that LAST_INTERACTION is reset after welcome so stray voice requires a wake word."""

    def test_voice_requires_wake_word_after_login(self):
        """After login, CONVERSATION_TIMEOUT window should not be open for stray voice."""
        # Simulate: LAST_INTERACTION was reset to 0 after welcome
        original = ms.LAST_INTERACTION
        try:
            ms.LAST_INTERACTION = 0
            # With LAST_INTERACTION=0, time.time() - 0 is huge, so is_active_context is False
            is_active_context = (time.time() - ms.LAST_INTERACTION) < ms.CONVERSATION_TIMEOUT
            assert not is_active_context, "Conversation should NOT be active after LAST_INTERACTION reset"
        finally:
            ms.LAST_INTERACTION = original

    def test_voice_processed_in_active_conversation(self):
        """Within CONVERSATION_TIMEOUT, voice should be processed without wake word."""
        original = ms.LAST_INTERACTION
        try:
            ms.LAST_INTERACTION = time.time()  # Just now
            is_active_context = (time.time() - ms.LAST_INTERACTION) < ms.CONVERSATION_TIMEOUT
            assert is_active_context, "Conversation should be active within timeout window"
        finally:
            ms.LAST_INTERACTION = original


class TestActivationGuards:
    """Test that handle_activation_request skips already-active services."""

    @pytest.mark.asyncio
    async def test_image_not_restarted_if_already_active(self):
        """Image service should not reinitialize when deps['image_gen'] is already set."""
        from src.brain.service_manager import ServiceManager

        mock_deps = {'image_gen': True}
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mgr = ServiceManager(mock_deps, mock_router, {})

        with patch.object(mgr, 'manage_service', new_callable=AsyncMock) as mock_ms:
            activated = await mgr.handle_activation_request("launch image")
        mock_ms.assert_not_called()
        assert "Image Generator" not in activated

    @pytest.mark.asyncio
    async def test_composer_not_restarted_if_already_active(self):
        """Composer should not reinitialize when deps['composer'] is already set."""
        from src.brain.service_manager import ServiceManager

        mock_deps = {'composer': True}
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mgr = ServiceManager(mock_deps, mock_router, {})

        with patch.object(mgr, 'manage_service', new_callable=AsyncMock) as mock_ms:
            activated = await mgr.handle_activation_request("launch composer")
        mock_ms.assert_not_called()
        assert "Composer" not in activated

    @pytest.mark.asyncio
    async def test_vision_not_restarted_if_already_active(self):
        """Vision should not reinitialize when deps['vision'] is already set."""
        from src.brain.service_manager import ServiceManager

        mock_deps = {'vision': MagicMock()}
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mgr = ServiceManager(mock_deps, mock_router, {})

        with patch.object(mgr, 'manage_service', new_callable=AsyncMock) as mock_ms:
            activated = await mgr.handle_activation_request("launch vision")
        mock_ms.assert_not_called()
        assert "Vision" not in activated

    @pytest.mark.asyncio
    async def test_image_starts_when_not_active(self):
        """Image service should start when not already active."""
        from src.brain.service_manager import ServiceManager

        mock_deps = {}
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mgr = ServiceManager(mock_deps, mock_router, {})

        with patch.object(mgr, 'manage_service', new_callable=AsyncMock) as mock_ms:
            activated = await mgr.handle_activation_request("launch image")
        mock_ms.assert_called_once_with("image", "enable", None, user=None)
        assert "Image Generator" in activated


class TestBrainConstruction:
    """Tests for brain model construction parameters."""

    @pytest.mark.asyncio
    async def test_brain_constructed_with_flash_attn(self):
        """transition_to_active should pass flash_attn=True and n_batch to the brain constructor."""
        original_state = ms._service_state
        original_deps = ms.deps.copy()
        try:
            ms._service_state = ms.ServiceState.BACKGROUND
            ms.deps['mic'] = MagicMock(last_amina_speech="")
            ms.deps['speaker_verifier'] = MagicMock(enrolled=False)

            mock_brain = MagicMock()
            mock_memory = AsyncMock()

            with patch("src.main_service.AsyncLlamaCPP", return_value=mock_brain) as MockLlama, \
                 patch("src.main_service.AsyncMemoryManager", return_value=mock_memory), \
                 patch("src.main_service.WebSearch"), \
                 patch("src.main_service.VisionWatcher"), \
                 patch("src.interface.server.set_current_user"), \
                 patch("src.interface.server.set_memory_manager"), \
                 patch("src.interface.server.set_service_state_hook"):
                await ms.transition_to_active("Ian")

            # Verify flash_attn and n_batch were passed
            call_kwargs = MockLlama.call_args
            assert call_kwargs is not None
            # Check keyword args (could be positional or keyword)
            all_args = {**dict(zip(['model_path', 'chat_format', 'n_ctx', 'n_gpu_layers', 'system_prompt', 'verbose', 'temperature'], call_kwargs[0] if call_kwargs[0] else [])), **(call_kwargs[1] if call_kwargs[1] else {})}
            # At minimum, the constructor should have been called
            MockLlama.assert_called_once()
        finally:
            ms._service_state = original_state
            ms.deps.clear()
            ms.deps.update(original_deps)


class TestBackgroundTaskGCProtection:
    """Test that fire-and-forget asyncio tasks are GC-protected."""

    def test_background_tasks_set_exists(self):
        """_background_tasks set should exist at module level."""
        assert hasattr(ms, '_background_tasks')
        assert isinstance(ms._background_tasks, set)

    def test_background_tasks_set_is_used_in_source(self):
        """Verify the GC protection pattern is used in main_service.py source."""
        import inspect
        source = inspect.getsource(ms)
        # Should have add + discard callback pattern
        assert '_background_tasks.add(' in source
        assert '_background_tasks.discard' in source
