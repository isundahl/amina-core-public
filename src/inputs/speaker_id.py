"""
Speaker verification using NVIDIA NeMo TitaNet.

Loads a pre-trained TitaNet model and compares voice embeddings
against enrolled user profiles (.npy files in data/profiles/).
Used by MicrophoneListener to gate transcription to authorized speakers.
"""
import os
import logging
import numpy as np
import torch

logger = logging.getLogger("Amina.SpeakerID")

PROFILES_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'profiles')


class SpeakerVerifier:
    def __init__(self, threshold: float = 0.4):
        self.threshold = threshold
        self.model = None
        self.enrolled = {}  # {username: np.ndarray}
        self.active_user = None  # When set, only this user's voice is accepted
        self._load_model()
        self._load_profiles()

    def _load_model(self):
        try:
            import nemo.collections.asr as nemo_asr
            logger.info("Loading TitaNet speaker model...")
            self.model = nemo_asr.models.EncDecSpeakerLabelModel.from_pretrained(
                model_name="titanet_large"
            )
            self.model.eval()
            logger.info(f"TitaNet loaded on {next(self.model.parameters()).device}")
        except Exception as e:
            logger.error(f"Failed to load TitaNet: {e}")
            self.model = None

    def _load_profiles(self):
        if not os.path.isdir(PROFILES_DIR):
            logger.warning(f"Profiles directory not found: {PROFILES_DIR}")
            return

        for fname in os.listdir(PROFILES_DIR):
            if fname.endswith('_titanet.npy'):
                username = fname.replace('_titanet.npy', '').capitalize()
                path = os.path.join(PROFILES_DIR, fname)
                try:
                    emb = np.load(path)
                    self.enrolled[username] = emb
                    logger.info(f"Loaded voice profile: {username} ({emb.shape})")
                except Exception as e:
                    logger.error(f"Failed to load profile {fname}: {e}")

    def set_active_user(self, username: str):
        """After login, restrict voice input to only this user."""
        if username in self.enrolled:
            self.active_user = username
            logger.info(f"Speaker gate active for: {username}")
        else:
            logger.warning(f"No voice profile for {username}, speaker gate disabled")
            self.active_user = None

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def _get_embedding(self, pcm16_bytes: bytes) -> np.ndarray | None:
        """Extract speaker embedding from raw PCM16 audio bytes (16kHz mono)."""
        if self.model is None:
            return None
        try:
            audio = np.frombuffer(pcm16_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            if len(audio) < 1600:  # Less than 100ms, too short
                return None
            with torch.no_grad():
                emb, _ = self.model.infer_segment(audio)
            return emb.squeeze().cpu().numpy()
        except Exception as e:
            logger.error(f"Embedding extraction failed: {e}")
            return None

    def verify(self, pcm16_bytes: bytes) -> tuple[bool, str, float]:
        """
        Verify speaker from raw PCM16 audio bytes.

        Returns:
            (is_match, matched_user, similarity_score)
            If active_user is set, only checks against that user.
            If no active_user, checks against all enrolled profiles.
        """
        if not self.enrolled or self.model is None:
            return (True, "", 0.0)  # Passthrough if no profiles or model

        emb = self._get_embedding(pcm16_bytes)
        if emb is None:
            return (True, "", 0.0)  # Passthrough on extraction failure

        if self.active_user and self.active_user in self.enrolled:
            score = self._cosine_similarity(emb, self.enrolled[self.active_user])
            is_match = score >= self.threshold
            if not is_match:
                logger.debug(f"Speaker rejected (score={score:.3f}, threshold={self.threshold})")
            return (is_match, self.active_user if is_match else "", score)

        # No active user — check all profiles, return best match
        best_user = ""
        best_score = -1.0
        for username, ref_emb in self.enrolled.items():
            score = self._cosine_similarity(emb, ref_emb)
            if score > best_score:
                best_score = score
                best_user = username

        is_match = best_score >= self.threshold
        return (is_match, best_user if is_match else "", best_score)
