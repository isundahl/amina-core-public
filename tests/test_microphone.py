# tests/test_microphone.py
"""
Tests for MicrophoneListener — mocks Silero VAD, Whisper, and sounddevice.
No GPU, no microphone, no network required.
"""
import pytest
import numpy as np
from unittest.mock import MagicMock, patch, PropertyMock
import queue


# We need to mock heavy imports BEFORE the class loads them.
# Patch at the module level where they're used.

@pytest.fixture
def mock_mic_deps():
    """Mock all hardware dependencies for MicrophoneListener."""
    mock_vad_model = MagicMock()
    # Default: speech detected (probability > 0.5 threshold)
    mock_vad_model.return_value = MagicMock(item=MagicMock(return_value=0.9))
    mock_vad_model.eval = MagicMock()

    mock_whisper_instance = MagicMock()
    mock_segment = MagicMock()
    mock_segment.text = "Hello world"
    mock_whisper_instance.transcribe.return_value = ([mock_segment], None)

    with patch("src.inputs.microphone.torch") as mock_torch, \
         patch("src.inputs.microphone.sd") as mock_sd, \
         patch("src.inputs.microphone.WhisperModel") as mock_whisper_cls:

        # Silero VAD mock
        mock_torch.hub.load.return_value = (mock_vad_model, None)
        mock_torch.from_numpy = lambda x: MagicMock(item=MagicMock(return_value=0.9))
        mock_torch.no_grad.return_value.__enter__ = MagicMock()
        mock_torch.no_grad.return_value.__exit__ = MagicMock()

        # Whisper mock
        mock_whisper_cls.return_value = mock_whisper_instance

        from src.inputs.microphone import MicrophoneListener
        mic = MicrophoneListener(model_name="mock-model")

        yield {
            "mic": mic,
            "vad_model": mock_vad_model,
            "whisper": mock_whisper_instance,
            "torch": mock_torch,
        }

        mic.stop()


def test_initialization(mock_mic_deps):
    """MicrophoneListener should load VAD and Whisper without crashing."""
    mic = mock_mic_deps["mic"]
    assert mic.sample_rate == 16000
    assert mic.vad_threshold == 0.5
    assert mic.running is True


def test_callback_enqueues_audio(mock_mic_deps):
    """_callback should convert float32 input to PCM16 bytes and enqueue."""
    mic = mock_mic_deps["mic"]

    # Simulate audio input: (480 samples, 1 channel) of silence
    fake_indata = np.zeros((480, 1), dtype=np.float32)
    mic._callback(fake_indata, 480, None, None)

    assert not mic.audio_queue.empty()
    item = mic.audio_queue.get()
    assert isinstance(item, bytes)
    assert len(item) == 480 * 2  # 480 samples × 2 bytes per int16


def test_callback_respects_pause(mock_mic_deps):
    """When paused, _callback should NOT enqueue audio."""
    mic = mock_mic_deps["mic"]
    mic.is_paused = True

    fake_indata = np.zeros((480, 1), dtype=np.float32)
    mic._callback(fake_indata, 480, None, None)

    assert mic.audio_queue.empty()


def test_transcribe_pcm16(mock_mic_deps):
    """_transcribe_pcm16 should return text from Whisper."""
    mic = mock_mic_deps["mic"]

    fake_audio = np.zeros(16000, dtype=np.int16).tobytes()
    result = mic._transcribe_pcm16(fake_audio)

    assert result == "Hello world"
    mock_mic_deps["whisper"].transcribe.assert_called_once()


def test_echo_cancellation(mock_mic_deps):
    """If transcribed text matches Amina's last speech, it should be filtered out."""
    mic = mock_mic_deps["mic"]
    mic.last_amina_speech = "Hello world"

    fake_audio = np.zeros(16000, dtype=np.int16).tobytes()
    result = mic._transcribe_pcm16(fake_audio)

    # Should return empty string (echo filtered)
    assert result == ""


def test_stop_sets_flag(mock_mic_deps):
    """stop() should set running to False."""
    mic = mock_mic_deps["mic"]
    mic.stop()
    assert mic.running is False


# --- Whisper hallucination filter tests ---

def test_hallucination_filter_rejects_known_patterns():
    """is_hallucinated_text should reject known Whisper phantom outputs."""
    from src.inputs.microphone import is_hallucinated_text
    # Subtitle / translation artifacts
    assert is_hallucinated_text("foreign")
    # Non-word filler sounds
    assert is_hallucinated_text("Mm-hm")
    assert is_hallucinated_text("hmm")
    assert is_hallucinated_text("um")
    # Dot patterns
    assert is_hallucinated_text(". . . . . . . . . .")
    assert is_hallucinated_text("...")
    assert is_hallucinated_text(". . .")
    # Single character
    assert is_hallucinated_text("a")
    assert is_hallucinated_text("")
    # Repetitive noise
    assert is_hallucinated_text("you you you")


def test_hallucination_filter_accepts_real_speech():
    """is_hallucinated_text should accept genuine speech — never block real words."""
    from src.inputs.microphone import is_hallucinated_text
    # Full sentences
    assert not is_hallucinated_text("Can you see what I'm doing?")
    assert not is_hallucinated_text("Amina, can you hear me?")
    assert not is_hallucinated_text("Play some music")
    assert not is_hallucinated_text("What's the weather like today?")
    # Short but real phrases that should NOT be blocked
    assert not is_hallucinated_text("Thank you")
    assert not is_hallucinated_text("Hello")
    assert not is_hallucinated_text("Hi")
    assert not is_hallucinated_text("Okay")
    assert not is_hallucinated_text("Bye")
    assert not is_hallucinated_text("Yes")
    assert not is_hallucinated_text("No")


def test_hallucination_filter_rejects_repetitive_phrases():
    """Repeated phrases like Whisper's looping outputs should be rejected."""
    from src.inputs.microphone import is_hallucinated_text
    assert is_hallucinated_text(
        "I'm going to go. I'm going to go. I'm going to go."
    )
    assert is_hallucinated_text(
        "Let's go. Let's go. Let's go."
    )
