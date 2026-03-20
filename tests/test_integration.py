# tests/test_integration.py
"""
Integration tests for the brain cycle.
Mocks all heavy dependencies (LLM, TTS, memory, router).
Tests that execute_brain_cycle correctly:
  - Streams from the brain
  - Dispatches output through the router
  - Archives to memory
  - Detects [TOOL] tags and fires the orchestrator
"""
import pytest
import asyncio
import re
from unittest.mock import AsyncMock, MagicMock, patch

# We need to mock heavy imports BEFORE importing main_service
# because main_service imports MicrophoneListener, TTSEngine, etc. at module level.


@pytest.fixture
def mock_amina_env(monkeypatch):
    """
    Builds a fully mocked Amina environment so execute_brain_cycle
    can run without GPU, mic, TTS, or a real LLM.
    """
    # --- 1. Pre-patch heavy module-level imports ---
    # These run when main_service.py is imported, so we patch their sources.
    import sys

    # Fake out modules that require hardware
    llama_mock = MagicMock()
    mock_modules = {
        "llama_cpp": llama_mock,
        "llama_cpp.llama_chat_format": llama_mock.llama_chat_format,
        "sounddevice": MagicMock(),
        "pynvml": MagicMock(),
    }
    for mod_name, mock_mod in mock_modules.items():
        if mod_name not in sys.modules:
            sys.modules[mod_name] = mock_mod

    # --- 2. Import after patching ---
    from src.main_service import execute_brain_cycle, deps, FLAGS

    # --- 3. Build mock components ---
    mock_brain = AsyncMock()
    mock_memory = AsyncMock()
    mock_router = AsyncMock()
    mock_tts = MagicMock()
    mock_scheduler = AsyncMock()

    # Memory returns empty context
    mock_memory.get_context = AsyncMock(return_value="[CONTEXT: None]")
    mock_memory.add_turn = AsyncMock()

    # TTS stubs
    mock_tts.speak_stream = MagicMock()
    mock_tts.is_playing = False
    mock_tts.audio_queue = MagicMock()
    mock_tts.audio_queue.empty.return_value = True
    mock_tts.flush = MagicMock()

    # Router has a tts attribute
    mock_router.tts = mock_tts
    mock_router.set_mode = MagicMock()
    mock_router.dispatch = AsyncMock()

    # Scheduler
    mock_scheduler.add_task = AsyncMock(return_value="Task scheduled.")

    # --- 4. Inject into deps ---
    deps['brain'] = mock_brain
    deps['memory'] = mock_memory
    deps['router'] = mock_router
    deps['scheduler'] = mock_scheduler
    deps['web'] = MagicMock()
    deps['music'] = MagicMock()

    FLAGS['services'] = True

    return {
        "execute": execute_brain_cycle,
        "brain": mock_brain,
        "memory": mock_memory,
        "router": mock_router,
        "tts": mock_tts,
        "scheduler": mock_scheduler,
        "deps": deps,
    }


def make_streaming_brain(response_text: str):
    """
    Configures a mock brain that yields tokens via stream_chat,
    matching the real AsyncLlamaCPP streaming interface.
    """
    async def fake_stream(messages):
        # Yield word by word like the real LLM
        for word in response_text.split():
            yield word + " "

    return fake_stream


@pytest.mark.asyncio
async def test_simple_conversation(mock_amina_env):
    """A response with no [TOOL] tag should speak and archive, but not trigger tools."""
    mock_amina_env["brain"].stream_chat = make_streaming_brain(
        "Hello Ian, how are you today."
    )

    with patch("src.main_service.push_card", new_callable=AsyncMock):
        await mock_amina_env["execute"]("Hi Amina", source="text")

    # Router should have dispatched the response
    mock_amina_env["router"].dispatch.assert_called()
    dispatch_text = mock_amina_env["router"].dispatch.call_args[0][0]
    assert "Hello Ian" in dispatch_text

    # Memory should have archived the turn
    mock_amina_env["memory"].add_turn.assert_called_once()

    # Scheduler should NOT have been called
    mock_amina_env["scheduler"].add_task.assert_not_called()


@pytest.mark.asyncio
async def test_tool_tag_triggers_orchestrator(mock_amina_env):
    """A response containing [TOOL] should dispatch the background orchestrator."""
    mock_amina_env["brain"].stream_chat = make_streaming_brain(
        "Let me play that for you. [TOOL]"
    )

    with patch("src.main_service.push_card", new_callable=AsyncMock), \
         patch("src.main_service.background_tool_processor", new_callable=AsyncMock) as mock_orch, \
         patch("src.interface.server._load_user_settings", return_value={"free_use_tools": True}):
        await mock_amina_env["execute"]("Play some music", source="text")
        # Let event loop process the asyncio.ensure_future background task
        await asyncio.sleep(0.1)

    # Orchestrator should have been invoked
    mock_orch.assert_called_once()


@pytest.mark.asyncio
async def test_stop_command_shortcircuits(mock_amina_env):
    """'stop listening' should dispatch a message and return early, no LLM call."""
    mock_amina_env["deps"]["mic"] = MagicMock()

    with patch("src.main_service.push_card", new_callable=AsyncMock):
        await mock_amina_env["execute"]("stop listening", source="text")

    # Brain should NOT have been called (short-circuit)
    mock_amina_env["brain"].stream_chat.assert_not_called()

    # Router should have said something about deactivating
    mock_amina_env["router"].dispatch.assert_called()
    msg = mock_amina_env["router"].dispatch.call_args[0][0]
    assert "deactivat" in msg.lower()


@pytest.mark.asyncio
async def test_memory_timeout_doesnt_crash(mock_amina_env):
    """If memory retrieval times out, the cycle should still complete."""
    # Make memory hang forever
    async def slow_memory(*args, **kwargs):
        await asyncio.sleep(10)
        return "late context"

    mock_amina_env["memory"].get_context = slow_memory
    mock_amina_env["brain"].stream_chat = make_streaming_brain("Still working.")

    with patch("src.main_service.push_card", new_callable=AsyncMock):
        # Should not hang — execute_brain_cycle has a 2s timeout on memory
        await asyncio.wait_for(
            mock_amina_env["execute"]("test timeout", source="text"),
            timeout=10.0,
        )

    # Should still have responded
    mock_amina_env["router"].dispatch.assert_called()


@pytest.mark.asyncio
async def test_brain_guard_when_brain_not_loaded(mock_amina_env):
    """If brain is not in deps, the cycle should not crash — it should notify the user."""
    # Remove brain from deps to simulate post-PersonaPlex state
    from src.main_service import deps
    if 'brain' in deps:
        del deps['brain']

    with patch("src.main_service.push_card", new_callable=AsyncMock):
        await mock_amina_env["execute"]("test brain guard", source="text")

    # Should have dispatched a "still loading" message, not crashed
    mock_amina_env["router"].dispatch.assert_called()
    # Verify the dispatch message indicates loading
    last_call_args = mock_amina_env["router"].dispatch.call_args_list[-1]
    assert "loading" in last_call_args[0][0].lower() or "moment" in last_call_args[0][0].lower()


@pytest.mark.asyncio
async def test_brain_guard_when_brain_is_none(mock_amina_env):
    """If brain is None in deps, the cycle should not crash."""
    from src.main_service import deps
    deps['brain'] = None

    with patch("src.main_service.push_card", new_callable=AsyncMock):
        await mock_amina_env["execute"]("test brain none", source="text")

    mock_amina_env["router"].dispatch.assert_called()
