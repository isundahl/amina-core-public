"""Tests for speaker verification (NeMo TitaNet)."""
import pytest
import numpy as np
from unittest.mock import MagicMock, patch
import sys


@pytest.fixture(autouse=True)
def mock_nemo():
    """Mock nemo to avoid loading the real model in tests."""
    mock_nemo_asr = MagicMock()
    mock_model = MagicMock()
    mock_nemo_asr.models.EncDecSpeakerLabelModel.from_pretrained.return_value = mock_model

    # Mock model.parameters() for device check
    param = MagicMock()
    param.device = "cpu"
    mock_model.parameters.return_value = iter([param])

    sys.modules["nemo"] = MagicMock()
    sys.modules["nemo.collections"] = MagicMock()
    sys.modules["nemo.collections.asr"] = mock_nemo_asr

    yield mock_model

    for mod in ["nemo", "nemo.collections", "nemo.collections.asr"]:
        sys.modules.pop(mod, None)


@pytest.fixture
def sample_embedding():
    """A normalized 192-dim embedding."""
    emb = np.random.randn(192).astype(np.float32)
    emb /= np.linalg.norm(emb)
    return emb


@pytest.fixture
def verifier(mock_nemo, sample_embedding, tmp_path):
    """Create a SpeakerVerifier with a mock profile."""
    # Create a fake profiles dir with one .npy file
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    np.save(str(profiles_dir / "ian_titanet.npy"), sample_embedding)

    with patch("src.inputs.speaker_id.PROFILES_DIR", str(profiles_dir)):
        # Need to reimport to pick up the patched PROFILES_DIR
        from src.inputs.speaker_id import SpeakerVerifier
        v = SpeakerVerifier(threshold=0.4)

    return v


def test_loads_profiles(verifier):
    """Verifier should load .npy profiles from the profiles directory."""
    assert "Ian" in verifier.enrolled
    assert verifier.enrolled["Ian"].shape == (192,)


def test_cosine_similarity_identical(verifier, sample_embedding):
    """Identical embeddings should have similarity ~1.0."""
    sim = verifier._cosine_similarity(sample_embedding, sample_embedding)
    assert abs(sim - 1.0) < 1e-6


def test_cosine_similarity_orthogonal(verifier):
    """Orthogonal embeddings should have similarity ~0.0."""
    a = np.zeros(192, dtype=np.float32)
    b = np.zeros(192, dtype=np.float32)
    a[0] = 1.0
    b[1] = 1.0
    sim = verifier._cosine_similarity(a, b)
    assert abs(sim) < 1e-6


def test_verify_passthrough_no_model(verifier):
    """If model is None, verify should passthrough (return True)."""
    verifier.model = None
    is_match, user, score = verifier.verify(b"\x00" * 3200)
    assert is_match is True


def test_verify_passthrough_no_profiles(mock_nemo, tmp_path):
    """If no profiles loaded, verify should passthrough."""
    profiles_dir = tmp_path / "empty_profiles"
    profiles_dir.mkdir()

    with patch("src.inputs.speaker_id.PROFILES_DIR", str(profiles_dir)):
        from src.inputs.speaker_id import SpeakerVerifier
        v = SpeakerVerifier()

    assert len(v.enrolled) == 0
    is_match, user, score = v.verify(b"\x00" * 3200)
    assert is_match is True


def test_verify_match_active_user(verifier, sample_embedding):
    """When active user is set and embedding matches, should return True."""
    import torch
    # Set infer_segment on the verifier's actual model instance
    verifier.model.infer_segment.return_value = (
        torch.tensor(sample_embedding).unsqueeze(0),
        None
    )

    verifier.set_active_user("Ian")
    # PCM16 bytes: 1600 samples (100ms at 16kHz) — minimum required
    pcm = np.zeros(1600, dtype=np.int16).tobytes()
    is_match, user, score = verifier.verify(pcm)
    assert is_match is True
    assert user == "Ian"
    assert score > 0.9


def test_verify_reject_unknown_speaker(verifier):
    """When embedding doesn't match enrolled user, should reject."""
    import torch
    # Return a very different embedding
    diff_emb = np.random.randn(192).astype(np.float32)
    diff_emb /= np.linalg.norm(diff_emb)
    # Make it orthogonal to the enrolled one
    diff_emb = diff_emb - np.dot(diff_emb, verifier.enrolled["Ian"]) * verifier.enrolled["Ian"]
    diff_emb /= np.linalg.norm(diff_emb)

    verifier.model.infer_segment.return_value = (
        torch.tensor(diff_emb).unsqueeze(0),
        None
    )

    verifier.set_active_user("Ian")
    pcm = np.zeros(1600, dtype=np.int16).tobytes()
    is_match, user, score = verifier.verify(pcm)
    assert is_match is False
    assert user == ""
    assert score < verifier.threshold


def test_set_active_user_with_profile(verifier):
    """set_active_user should work when profile exists."""
    verifier.set_active_user("Ian")
    assert verifier.active_user == "Ian"


def test_set_active_user_without_profile(verifier):
    """set_active_user should disable gate when no profile exists."""
    verifier.set_active_user("UnknownUser")
    assert verifier.active_user is None


def test_verify_short_audio_passthrough(verifier):
    """Audio shorter than 100ms should passthrough."""
    verifier.set_active_user("Ian")
    # 800 samples = 50ms at 16kHz — too short
    pcm = np.zeros(800, dtype=np.int16).tobytes()
    is_match, user, score = verifier.verify(pcm)
    assert is_match is True  # Passthrough


def test_verify_all_profiles_no_active_user(verifier, sample_embedding):
    """Without active user, should check all profiles and return best match."""
    import torch
    verifier.model.infer_segment.return_value = (
        torch.tensor(sample_embedding).unsqueeze(0),
        None
    )

    # Don't set active user
    pcm = np.zeros(1600, dtype=np.int16).tobytes()
    is_match, user, score = verifier.verify(pcm)
    assert is_match is True
    assert user == "Ian"
