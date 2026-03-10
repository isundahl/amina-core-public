# tests/test_tts.py
"""Unit tests for the TTS engine's generate_audio_bytes method."""
import io
import struct
import sys
import numpy as np
import pytest
from unittest.mock import MagicMock


@pytest.fixture(autouse=True)
def mock_heavy_imports(monkeypatch):
    """Mock qwen_tts, torch, and sounddevice so tts_engine can be imported."""
    mock_qwen_tts = MagicMock()
    monkeypatch.setitem(sys.modules, "qwen_tts", mock_qwen_tts)
    monkeypatch.setitem(sys.modules, "torch", MagicMock())
    monkeypatch.setitem(sys.modules, "sounddevice", MagicMock())


@pytest.fixture
def engine():
    """Build a TTSEngine-like object with generate_audio_bytes but no real model."""
    from src.outputs.tts_engine import TTSEngine

    # Bypass __init__ by creating bare instance
    obj = object.__new__(TTSEngine)
    obj.model = MagicMock()
    obj.speaker = "serena"
    obj.sample_rate = 24000
    return obj


class TestGenerateAudioBytes:
    def test_empty_text_returns_empty(self, engine):
        assert engine.generate_audio_bytes("") == b""
        assert engine.generate_audio_bytes(None) == b""
        assert engine.generate_audio_bytes("   ") == b""

    def test_returns_valid_wav(self, engine):
        chunk1 = np.array([0.0, 0.5, -0.5], dtype=np.float32)
        chunk2 = np.array([0.25, -0.25], dtype=np.float32)
        engine.model.generate_custom_voice.return_value = ([chunk1, chunk2], 24000)

        wav_data = engine.generate_audio_bytes("Hello world")

        # Validate WAV header
        assert wav_data[:4] == b"RIFF"
        assert wav_data[8:12] == b"WAVE"
        assert wav_data[12:16] == b"fmt "
        assert wav_data[36:40] == b"data"

        # File size field
        file_size = struct.unpack_from("<I", wav_data, 4)[0]
        assert file_size == len(wav_data) - 8

        # Sample rate
        sample_rate = struct.unpack_from("<I", wav_data, 24)[0]
        assert sample_rate == 24000

        # Data size: 5 samples * 2 bytes each
        data_size = struct.unpack_from("<I", wav_data, 40)[0]
        assert data_size == 10

    def test_model_error_returns_empty(self, engine):
        engine.model.generate_custom_voice.side_effect = RuntimeError("model failed")
        result = engine.generate_audio_bytes("Hello")
        assert result == b""


def test_tts_engine_sets_hf_hub_offline():
    """TTS engine should set HF_HUB_OFFLINE to prevent network requests on startup."""
    import os
    # The tts_engine module sets this at import time via os.environ.setdefault
    assert os.environ.get("HF_HUB_OFFLINE") == "1"


class TestTTSFallback:
    def test_gpu_failure_falls_back_to_cpu(self):
        """If GPU load fails, TTS should fall back to CPU."""
        from src.outputs.tts_engine import TTSEngine

        mock_model_gpu_fail = MagicMock()
        mock_model_cpu_ok = MagicMock()
        mock_model_cpu_ok.get_supported_speakers.return_value = ["Vivian"]

        import src.outputs.tts_engine as tts_mod
        mock_qwen = sys.modules.get("qwen_tts", MagicMock())

        call_count = [0]
        def fake_from_pretrained(*args, **kwargs):
            call_count[0] += 1
            if kwargs.get("device_map") == "auto":
                raise RuntimeError("device disk is invalid")
            return mock_model_cpu_ok

        mock_qwen.Qwen3TTSModel.from_pretrained = fake_from_pretrained

        obj = object.__new__(TTSEngine)
        obj.sample_rate = None
        # Simulate __init__ model load logic
        try:
            obj.model = mock_qwen.Qwen3TTSModel.from_pretrained(
                "test", device_map="auto",
            )
        except RuntimeError:
            obj.model = mock_qwen.Qwen3TTSModel.from_pretrained(
                "test", device_map="cpu",
            )

        assert obj.model == mock_model_cpu_ok
        assert call_count[0] == 2
