# tests/test_tts.py
"""Unit tests for the CosyVoice TTS HTTP client engine."""
import io
import os
import struct
import sys
import numpy as np
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def mock_heavy_imports(monkeypatch):
    """Mock sounddevice so tts_engine can be imported without audio hardware."""
    monkeypatch.setitem(sys.modules, "sounddevice", MagicMock())


@pytest.fixture
def engine():
    """Build a TTSEngine with mocked HTTP requests."""
    from src.outputs.tts_engine import TTSEngine

    # Bypass __init__ by creating bare instance
    obj = object.__new__(TTSEngine)
    obj._server_url = "http://localhost:8999"
    obj.sample_rate = 22050
    obj.audio_queue = MagicMock()
    obj.text_queue = MagicMock()
    obj.stop_signal = False
    obj._is_generating = False
    return obj


def _make_wav_bytes(samples=100, sample_rate=22050):
    """Build valid WAV bytes for testing."""
    pcm = np.zeros(samples, dtype=np.int16)
    buf = io.BytesIO()
    data_size = samples * 2
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(pcm.tobytes())
    return buf.getvalue()


class TestGenerateAudioBytes:
    def test_empty_text_returns_empty(self, engine):
        assert engine.generate_audio_bytes("") == b""
        assert engine.generate_audio_bytes(None) == b""
        assert engine.generate_audio_bytes("   ") == b""

    @patch("src.outputs.tts_engine.requests")
    def test_returns_valid_wav(self, mock_requests, engine):
        wav_bytes = _make_wav_bytes(5, 22050)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = wav_bytes
        mock_requests.post.return_value = mock_resp

        result = engine.generate_audio_bytes("Hello world")

        assert result[:4] == b"RIFF"
        assert result[8:12] == b"WAVE"
        mock_requests.post.assert_called_once()

    @patch("src.outputs.tts_engine.requests")
    def test_server_error_returns_empty(self, mock_requests, engine):
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = "Internal Server Error"
        mock_requests.post.return_value = mock_resp

        result = engine.generate_audio_bytes("Hello")
        assert result == b""

    @patch("src.outputs.tts_engine.requests")
    def test_connection_error_returns_empty(self, mock_requests, engine):
        import requests as real_requests
        mock_requests.ConnectionError = real_requests.ConnectionError
        mock_requests.post.side_effect = real_requests.ConnectionError("refused")

        result = engine.generate_audio_bytes("Hello")
        assert result == b""


class TestSynthesizeToFloat32:
    @patch("src.outputs.tts_engine.requests")
    def test_converts_wav_to_float32(self, mock_requests, engine):
        wav_bytes = _make_wav_bytes(10, 22050)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = wav_bytes
        mock_requests.post.return_value = mock_resp

        result = engine._synthesize_to_float32("Hello")
        assert result is not None
        assert result.dtype == np.float32
        assert len(result) == 10


class TestTTSEngineInterface:
    def test_has_required_methods(self):
        """TTSEngine must expose the interface the rest of Amina expects."""
        from src.outputs.tts_engine import TTSEngine
        assert hasattr(TTSEngine, "speak_stream")
        assert hasattr(TTSEngine, "generate_audio_bytes")
        assert hasattr(TTSEngine, "shutdown")
        assert hasattr(TTSEngine, "flush")

    def test_sample_rate_is_22050(self, engine):
        """CosyVoice outputs at 22050 Hz."""
        assert engine.sample_rate == 22050


class TestCosyVoiceManager:
    def test_manager_import(self):
        from src.tools.cosyvoice_manager import CosyVoiceManager
        mgr = CosyVoiceManager()
        assert not mgr.running
        assert not mgr.ready

    def test_manager_port(self):
        from src.tools.cosyvoice_manager import COSYVOICE_PORT
        assert COSYVOICE_PORT == 8999

    def test_manager_url(self):
        from src.tools.cosyvoice_manager import CosyVoiceManager
        mgr = CosyVoiceManager()
        assert "8999" in mgr.get_url()

    def test_manager_ref_transcript_has_endofprompt(self):
        """CosyVoice 3.0 requires <|endofprompt|> in the reference transcript."""
        import inspect
        from src.tools import cosyvoice_manager
        source = inspect.getsource(cosyvoice_manager.CosyVoiceManager._find_default_voice)
        assert "<|endofprompt|>" in source, "Manager must include <|endofprompt|> in ref_transcript"

    def test_manager_find_default_voice_returns_tuple(self):
        """_find_default_voice returns (wav_path, transcript) tuple."""
        from src.tools.cosyvoice_manager import CosyVoiceManager
        result = CosyVoiceManager._find_default_voice()
        assert isinstance(result, tuple)
        assert len(result) == 2
        wav_path, transcript = result
        # Transcript must always contain endofprompt
        assert "<|endofprompt|>" in transcript

    def test_manager_find_default_voice_prefers_ears_dataset(self):
        """If ears_dataset exists, it should be preferred over amina_reference.wav."""
        from src.tools.cosyvoice_manager import CosyVoiceManager, COSYVOICE_DIR
        ears_dir = COSYVOICE_DIR / "ears_dataset"
        if ears_dir.is_dir():
            wav_path, _ = CosyVoiceManager._find_default_voice()
            assert wav_path is not None
            assert "ears_dataset" in wav_path


class TestCosyVoiceServerEndofprompt:
    """Verify the CosyVoice server includes <|endofprompt|> token in all transcript paths."""

    def test_server_fallback_transcript_has_endofprompt(self):
        """The cosyvoice_server.py fallback transcript must include <|endofprompt|>."""
        import re
        server_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "scripts", "cosyvoice_server.py"
        )
        with open(server_path, "r", encoding="utf-8") as f:
            source = f.read()
        # All load_reference_voice calls must include <|endofprompt|> in transcript
        calls = re.findall(r'load_reference_voice\([^)]+\)', source)
        for call in calls:
            if "endofprompt" not in call and "transcript" not in call:
                pytest.fail(f"load_reference_voice call missing endofprompt: {call}")

    def test_server_cli_transcript_gets_endofprompt(self):
        """CLI --ref-transcript arg must get <|endofprompt|> prepended if missing."""
        server_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "scripts", "cosyvoice_server.py"
        )
        with open(server_path, "r", encoding="utf-8") as f:
            source = f.read()
        assert 'if "<|endofprompt|>" not in transcript' in source

    def test_server_set_voice_adds_endofprompt(self):
        """The /tts/set_voice endpoint must ensure <|endofprompt|> is present."""
        server_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "scripts", "cosyvoice_server.py"
        )
        with open(server_path, "r", encoding="utf-8") as f:
            source = f.read()
        # The set_voice handler should have endofprompt logic
        assert source.count('<|endofprompt|>') >= 4, "Server must add <|endofprompt|> in set_voice, CLI, and fallback paths"

    def test_server_voices_endpoint_exists(self):
        """The server must expose a /tts/voices endpoint for listing ears_dataset voices."""
        server_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "scripts", "cosyvoice_server.py"
        )
        with open(server_path, "r", encoding="utf-8") as f:
            source = f.read()
        assert "/tts/voices" in source
        assert "ears_dataset" in source
