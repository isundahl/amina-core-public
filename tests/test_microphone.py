import pytest
import sys
import os
import numpy as np
from unittest.mock import MagicMock, patch

# Ensure src is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.inputs.microphone import MicrophoneListener

# 1. Mock the heavy dependencies BEFORE importing the class if possible,
# or patch them where they are used.
@pytest.fixture
def mock_external_deps():
    with patch('src.inputs.microphone.WhisperModel') as mock_whisper, \
         patch('src.inputs.microphone.sd') as mock_sd, \
         patch('src.inputs.microphone.webrtcvad') as mock_vad:
        
        # Setup Whisper Mock
        mock_model_instance = MagicMock()
        # Mock the transcribe return value (segments, info)
        mock_segment = MagicMock()
        mock_segment.text = "Hello world"
        mock_model_instance.transcribe.return_value = ([mock_segment], None)
        mock_whisper.return_value = mock_model_instance
        
        # Setup VAD Mock
        mock_vad_instance = MagicMock()
        mock_vad_instance.is_speech.return_value = True # Always detected speech for testing
        mock_vad.Vad.return_value = mock_vad_instance

        yield {
            "whisper": mock_whisper, 
            "sd": mock_sd, 
            "vad": mock_vad,
            "model_instance": mock_model_instance
        }

def test_initialization(mock_external_deps):
    """Verify the class loads the model with correct parameters."""
    mic = MicrophoneListener(model_name="test-model", device="cuda")
    
    # Did it try to load the model?
    mock_external_deps['whisper'].assert_called_with(
        "test-model", 
        device="cuda", 
        compute_type="float16"
    )
    # Did it init VAD?
    mock_external_deps['vad'].Vad.assert_called()

def test_transcription_logic(mock_external_deps):
    """Verify the _transcribe_pcm16 method formats data correctly."""
    mic = MicrophoneListener()
    
    # Create fake PCM data (16-bit integers)
    fake_audio_data = np.zeros(16000, dtype=np.int16).tobytes()
    
    # Call the private method directly to test logic
    result = mic._transcribe_pcm16(fake_audio_data)
    
    # Assertions
    assert result == "Hello world"
    # Verify it called the model with the right VAD filter settings
    mock_external_deps['model_instance'].transcribe.assert_called_once()
    
    # Check if VAD filter was enabled in the call
    call_kwargs = mock_external_deps['model_instance'].transcribe.call_args[1]
    assert call_kwargs['vad_filter'] is True

def test_callback_handling(mock_external_deps):
    """Verify the audio callback puts data into the queue."""
    mic = MicrophoneListener()
    
    # Create fake input (Numpy array representing audio chunk)
    # Shape: (Frames, Channels) -> (480, 1)
    fake_indata = np.zeros((480, 1), dtype=np.float32)
    
    # Call the callback manually
    mic._callback(fake_indata, 10, None, None)
    
    # Check queue
    assert not mic.q.empty()
    item = mic.q.get()
    assert isinstance(item, bytes)
    assert len(item) == 480 * 2 # 480 samples * 2 bytes (16-bit)