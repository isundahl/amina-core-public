# tests/test_multiuser_phase2.py
"""
Tests for multi-user Phase 2: brain mutex, per-user memory context,
user identity flowing through the request pipeline.
"""
import pytest
import asyncio
import inspect
import sys
from unittest.mock import MagicMock, AsyncMock, patch

# Mock heavy imports
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


class TestExecuteBrainCycleSignature:
    """execute_brain_cycle accepts user parameter."""

    def test_has_user_param(self):
        import src.main_service as ms
        sig = inspect.signature(ms.execute_brain_cycle)
        assert "user" in sig.parameters

    def test_user_param_defaults_to_none(self):
        import src.main_service as ms
        sig = inspect.signature(ms.execute_brain_cycle)
        assert sig.parameters["user"].default is None


class TestOrchestratorUserParam:
    """background_tool_processor accepts and uses user parameter."""

    def test_has_user_param(self):
        from src.brain.orchestrator import background_tool_processor
        sig = inspect.signature(background_tool_processor)
        assert "user" in sig.parameters

    def test_user_param_defaults_to_none(self):
        from src.brain.orchestrator import background_tool_processor
        sig = inspect.signature(background_tool_processor)
        assert sig.parameters["user"].default is None


class TestInputQueueFormat:
    """INPUT_QUEUE now carries 3-tuples: (text, source, user)."""

    def test_api_chat_passes_user(self):
        """The /api/chat endpoint extracts user and includes in queue tuple."""
        import src.interface.server as server_mod
        # Check source code includes user extraction
        source = inspect.getsource(server_mod.api_chat)
        assert "_get_request_user" in source
        assert "text, \"text\", user" in source or "(text, \"text\", user)" in source

    def test_api_command_passes_user(self):
        """The /api/command endpoint extracts user and includes in queue tuple."""
        import src.interface.server as server_mod
        source = inspect.getsource(server_mod.api_handle_command)
        assert "_get_request_user" in source

    def test_api_composer_toggle_passes_user(self):
        """The /api/service/composer endpoint passes user in queue."""
        import src.interface.server as server_mod
        source = inspect.getsource(server_mod.api_composer_toggle)
        assert "_get_request_user" in source


class TestPerUserMemorySwitch:
    """execute_brain_cycle switches memory context before each call."""

    def test_memory_switch_in_cycle_source(self):
        """Brain cycle source code includes memory context switch."""
        import src.main_service as ms
        source = inspect.getsource(ms.execute_brain_cycle)
        assert "switch_user" in source
        assert "current_user" in source

    def test_memory_switch_checks_current_user(self):
        """Memory switch only happens when user differs from current."""
        import src.main_service as ms
        source = inspect.getsource(ms.execute_brain_cycle)
        assert "current_user != user" in source


class TestPerUserPersonality:
    """execute_brain_cycle injects per-user personality into chat messages."""

    def test_personality_loaded_per_cycle(self):
        """Brain cycle loads personality for the requesting user."""
        import src.main_service as ms
        source = inspect.getsource(ms.execute_brain_cycle)
        assert "_load_personality" in source
        assert "personality" in source.lower()


class TestUserScopedBroadcast:
    """Token streaming and events are scoped to the requesting user."""

    def test_stream_token_user_scoped(self):
        """stream_token events include user= parameter."""
        import src.main_service as ms
        source = inspect.getsource(ms.execute_brain_cycle)
        assert 'user=user' in source

    def test_stream_end_user_scoped(self):
        """stream_end event is user-scoped."""
        import src.main_service as ms
        source = inspect.getsource(ms.execute_brain_cycle)
        # Both stream_end and broadcast_event should have user=user
        assert 'broadcast_event({"type": "stream_end"}, user=user)' in source


class TestOrchestratorMemoryArchive:
    """Orchestrator archives memory with actual user, not hardcoded 'System'."""

    def test_no_hardcoded_system_user(self):
        """Memory add_turn calls should not use hardcoded 'System'."""
        from src.brain.orchestrator import background_tool_processor
        source = inspect.getsource(background_tool_processor)
        # Should not have add_turn("System", ...)
        assert 'add_turn("System"' not in source

    def test_uses_user_param(self):
        """Memory add_turn calls use the user parameter."""
        from src.brain.orchestrator import background_tool_processor
        source = inspect.getsource(background_tool_processor)
        assert "add_turn(user," in source


class TestVisionVRAMCheck:
    """Vision model loading includes dynamic VRAM check."""

    def test_vision_has_vram_check(self):
        """Vision system checks available VRAM before loading."""
        from src.utils.vram_monitor import get_vram_free_gb
        from src.tools.vision import VisionSystem
        source = inspect.getsource(get_vram_free_gb)
        assert "nvidia-smi" in source or "query_nvidia_smi" in source  # primary VRAM check
        assert "mem_get_info" in source  # fallback VRAM check
        model_source = inspect.getsource(VisionSystem._load_vision_model)
        assert "n_gpu_layers" in model_source

    def test_vision_refuses_on_low_vram(self):
        """Vision refuses to load (returns None) when VRAM insufficient — no CPU fallback."""
        from src.tools.vision import VisionSystem
        source = inspect.getsource(VisionSystem._load_vision_model)
        # Should NOT have CPU fallback (n_gpu_layers=0) — causes CUDA graph crashes
        assert "n_gpu_layers=0" not in source
        # Should return None when VRAM insufficient
        assert "Vision model NOT loaded" in source or "insufficient VRAM" in source


class TestMainLoopUnpacks3Tuple:
    """Main loop unpacks 3-tuples from INPUT_QUEUE."""

    def test_active_loop_unpacks_user(self):
        """Active mode unpacks (text, source, user) from queue."""
        import src.main_service as ms
        source = inspect.getsource(ms.run_amina)
        assert "text_input, source, queue_user" in source

    def test_auth_loop_unpacks_user(self):
        """Auth gate unpacks 3-tuple from queue."""
        import src.main_service as ms
        source = inspect.getsource(ms.run_amina)
        assert "text_input, source, _queue_user" in source

    def test_cycle_receives_user(self):
        """execute_brain_cycle is called with user= from queue."""
        import src.main_service as ms
        source = inspect.getsource(ms.run_amina)
        assert "user=queue_user" in source


class TestMicProducerPushes3Tuple:
    """Mic producer thread pushes 3-tuples to INPUT_QUEUE."""

    def test_mic_pushes_none_user(self):
        """Voice input from mic pushes None as user (resolved at cycle time)."""
        import src.main_service as ms
        source = inspect.getsource(ms.mic_producer_thread)
        assert "(text_chunk, \"voice\", None)" in source
