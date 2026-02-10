# tests/test_router.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.outputs.router import OutputRouter


@pytest.fixture
def router():
    return OutputRouter(tts=None, email=None, music_player=None)


class TestSetMode:
    def test_valid_modes(self, router):
        for mode in ["voice", "text", "silent"]:
            router.set_mode(mode)
            assert router.active_mode == mode

    def test_invalid_mode_ignored(self, router):
        router.set_mode("voice")
        router.set_mode("invalid")
        assert router.active_mode == "voice"


class TestDispatch:
    @pytest.mark.asyncio
    async def test_empty_text_returns_early(self, router):
        # Should not raise even with no TTS configured
        await router.dispatch("", mode="voice")
        await router.dispatch(None, mode="voice")

    @pytest.mark.asyncio
    async def test_silent_mode_no_crash(self, router):
        await router.dispatch("test message", mode="silent")

    @pytest.mark.asyncio
    @patch("src.outputs.router.push_chat_event", new_callable=AsyncMock)
    async def test_text_mode_pushes_chat(self, mock_push):
        router = OutputRouter()
        await router.dispatch("hello from phone", mode="text")
        mock_push.assert_called_once_with("hello from phone")
