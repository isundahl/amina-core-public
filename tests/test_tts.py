# tests/test_tts.py
"""Unit tests for the OmniVoice TTS HTTP client engine."""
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
    obj._server_url = "http://localhost:8998"
    obj.sample_rate = 24000
    obj.audio_queue = MagicMock()
    obj.text_queue = MagicMock()
    obj.stop_signal = False
    obj._is_generating = False
    return obj


def _make_wav_bytes(samples=100, sample_rate=24000):
    """Build valid 16-bit PCM WAV bytes for testing."""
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
        wav_bytes = _make_wav_bytes(5, 24000)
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
        wav_bytes = _make_wav_bytes(10, 24000)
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

    def test_sample_rate_is_24000(self, engine):
        """OmniVoice outputs at 24000 Hz."""
        assert engine.sample_rate == 24000

    def test_server_url_is_omnivoice_port(self, engine):
        """TTS engine must point at OmniVoice port 8998."""
        assert "8998" in engine._server_url


class TestOmniVoiceManager:
    def test_manager_import(self):
        from src.tools.omnivoice_manager import OmniVoiceManager
        mgr = OmniVoiceManager()
        assert not mgr.running
        assert not mgr.ready

    def test_manager_port(self):
        from src.tools.omnivoice_manager import OMNIVOICE_PORT
        assert OMNIVOICE_PORT == 8998

    def test_manager_url(self):
        from src.tools.omnivoice_manager import OmniVoiceManager
        mgr = OmniVoiceManager()
        assert "8998" in mgr.get_url()

    def test_manager_omnivoice_dir_exists(self):
        """OmniVoice model directory must exist."""
        from src.tools.omnivoice_manager import OMNIVOICE_DIR
        assert OMNIVOICE_DIR.is_dir(), f"OmniVoice dir missing: {OMNIVOICE_DIR}"

    def test_voices_config_exists(self):
        """voices_config.json must exist in the OmniVoice directory."""
        from src.tools.omnivoice_manager import OMNIVOICE_DIR
        config_path = OMNIVOICE_DIR / "voices_config.json"
        assert config_path.is_file(), f"voices_config.json missing: {config_path}"

    def test_voices_config_has_required_keys(self):
        """voices_config.json must have default_voice and ears_transcript keys."""
        import json
        from src.tools.omnivoice_manager import OMNIVOICE_DIR
        config_path = OMNIVOICE_DIR / "voices_config.json"
        with open(config_path) as f:
            config = json.load(f)
        assert "default_voice" in config
        assert "ears_transcript" in config
        assert "custom_voices" in config

    def test_amina_reference_wav_exists(self):
        """amina_trimmed_reference.wav must exist in the OmniVoice directory."""
        from src.tools.omnivoice_manager import OMNIVOICE_DIR
        wav_path = OMNIVOICE_DIR / "amina_trimmed_reference.wav"
        assert wav_path.is_file(), f"Amina reference WAV missing: {wav_path}"

    def test_ears_dataset_has_speakers(self):
        """ears_dataset must contain speaker directories (p001-p109)."""
        from src.tools.omnivoice_manager import OMNIVOICE_DIR
        ears_dir = OMNIVOICE_DIR / "ears_dataset"
        if ears_dir.is_dir():
            speakers = [d for d in ears_dir.iterdir() if d.is_dir() and d.name.startswith("p")]
            assert len(speakers) > 0, "ears_dataset has no speaker directories"
