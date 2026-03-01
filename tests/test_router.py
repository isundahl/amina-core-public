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


class TestLoggingSafety:
    def test_router_log_line_no_emoji(self):
        """router.py dispatch log line must not contain emoji (Windows cp1252 crash)."""
        from pathlib import Path
        code = (Path(__file__).parent.parent / "src" / "outputs" / "router.py").read_text(encoding="utf-8")
        # Find the dispatch log line
        for line in code.splitlines():
            if "Output Dispatch" in line and "logger" in line:
                # Check it can be encoded to cp1252 without error
                line.encode("cp1252")  # Raises UnicodeEncodeError if emoji present

    def test_unicode_safe_logging_configured(self):
        """main_service.py should configure logging with errors='replace' for Unicode safety."""
        from pathlib import Path
        code = (Path(__file__).parent.parent / "src" / "main_service.py").read_text(encoding="utf-8")
        assert "errors='replace'" in code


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
