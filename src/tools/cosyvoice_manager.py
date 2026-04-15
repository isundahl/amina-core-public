"""CosyVoice TTS Subprocess Manager.

Manages CosyVoice 3.0 as a subprocess running in a separate conda env.
Similar pattern to PersonaPlex manager — launches a FastAPI server on port 8999.

CosyVoice requires a separate env due to dependency conflicts
(torch 2.x vs nightly, transformers 4.51 vs 4.57, numpy 1.26 vs 2.3).
"""

import asyncio
import logging
import os
import socket
import time
from pathlib import Path

logger = logging.getLogger("Amina.CosyVoice")

# Paths
PROJECT_ROOT = Path(__file__).parent.parent.parent
COSYVOICE_DIR = PROJECT_ROOT / "models" / "CosyVoice"
COSYVOICE_SERVER = PROJECT_ROOT / "scripts" / "cosyvoice_server.py"

# Conda env — Ian created this via miniconda
CONDA_PYTHON = Path(os.path.expanduser("~")) / "miniconda3" / "envs" / "amina_voice" / "python.exe"

COSYVOICE_PORT = 8999
COSYVOICE_HOST = "localhost"


class CosyVoiceManager:
    """Manages the CosyVoice TTS subprocess lifecycle."""

    def __init__(self):
        self._process = None
        self._ready = False
        self._starting = False

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    @property
    def ready(self) -> bool:
        return self._ready and self.running

    @property
    def installed(self) -> bool:
        """Check if conda env and CosyVoice source are available."""
        return CONDA_PYTHON.exists() and COSYVOICE_DIR.exists()

    async def start(self, voice_id: str | None = None) -> bool:
        """Launch CosyVoice server subprocess.

        Args:
            voice_id: Optional voice to start with (e.g. "p068", "amina").
                      If provided, CosyVoice starts with this voice instead of the
                      default p014. This avoids the race condition where the default
                      voice is used for the first TTS call before preference is applied.

        Returns True if server started and is healthy, False otherwise.
        """
        if self.running:
            logger.info("CosyVoice already running.")
            return self._ready

        if not self.installed:
            logger.error(f"CosyVoice not installed. Need conda env at {CONDA_PYTHON}")
            return False

        if self._starting:
            logger.warning("CosyVoice start already in progress.")
            return False

        self._starting = True
        self._ready = False

        try:
            # Check port availability
            if self._is_port_in_use():
                logger.warning(f"Port {COSYVOICE_PORT} in use, waiting for release...")
                await self._wait_for_port_free(timeout=15)
                if self._is_port_in_use():
                    logger.error(f"Port {COSYVOICE_PORT} still in use.")
                    return False

            # Resolve voice: user preference > default p014
            if voice_id:
                ref_wav, ref_transcript = self._resolve_voice(voice_id)
                if not ref_wav:
                    logger.warning(f"Preferred voice '{voice_id}' not found, falling back to default")
                    ref_wav, ref_transcript = self._find_default_voice()
                else:
                    logger.info(f"Starting CosyVoice with user's preferred voice: {voice_id}")
            else:
                ref_wav, ref_transcript = self._find_default_voice()

            cmd = [
                str(CONDA_PYTHON),
                str(COSYVOICE_SERVER),
                "--host", COSYVOICE_HOST,
                "--port", str(COSYVOICE_PORT),
            ]
            if ref_wav and os.path.isfile(ref_wav):
                cmd.extend(["--ref-wav", ref_wav, "--ref-transcript", ref_transcript])

            env = os.environ.copy()
            env["MODELSCOPE_OFFLINE"] = "True"
            env["HF_HUB_OFFLINE"] = "1"
            env["TRANSFORMERS_OFFLINE"] = "1"
            env["PYTHONPATH"] = str(COSYVOICE_DIR)

            logger.info(f"Launching CosyVoice server...")
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )

            # Log reader tasks
            asyncio.create_task(self._read_output(self._process.stdout, "stdout"))
            asyncio.create_task(self._read_output(self._process.stderr, "stderr"))

            # Wait for health
            healthy = await self._wait_for_health(timeout=120)
            if healthy:
                await asyncio.sleep(1)
                if self._process and self._process.returncode is not None:
                    logger.error(f"CosyVoice exited with code {self._process.returncode}")
                    healthy = False

            if healthy:
                self._ready = True
                logger.info(f"CosyVoice server ready on port {COSYVOICE_PORT}")
            else:
                logger.error("CosyVoice failed to become healthy.")
                await self.stop()

            return self._ready

        except Exception as e:
            logger.error(f"Failed to start CosyVoice: {e}")
            return False
        finally:
            self._starting = False

    # Preferred default voice — p014 is female American English (Ian's choice)
    PREFERRED_DEFAULT_SPEAKER = "p014"

    @staticmethod
    def _resolve_voice(voice_id: str):
        """Resolve a voice_id (e.g. 'p068', 'amina') to a (wav_path, transcript) tuple.

        Returns (None, None) if voice not found.
        """
        import json as _json

        default_transcript = "<|endofprompt|>That wall in the living room is white."
        ears_dir = COSYVOICE_DIR / "ears_dataset"

        if voice_id == "amina":
            wav_path = str(COSYVOICE_DIR / "amina_reference.wav")
            if os.path.isfile(wav_path):
                return wav_path, default_transcript
            return None, None

        # ears_dataset voice (p001-p107)
        wav_path = str(ears_dir / voice_id / "emo_neutral_sentences.wav")
        if not os.path.isfile(wav_path):
            wav_path = str(ears_dir / voice_id / "rainbow_01_regular.wav")
        if not os.path.isfile(wav_path):
            return None, None

        # Resolve transcript
        ref_key = "emo_neutral_sentences" if "emo_neutral_sentences" in wav_path else "rainbow_01_regular"
        transcript = default_transcript
        transcripts_file = ears_dir / "transcripts.json"
        if transcripts_file.is_file():
            try:
                with open(transcripts_file, "r", encoding="utf-8") as f:
                    transcripts = _json.load(f)
                t = transcripts.get(ref_key)
                if t:
                    first_sentence = t.split(". ")[0] + "."
                    transcript = f"<|endofprompt|>{first_sentence}"
            except Exception:
                pass

        return wav_path, transcript

    @staticmethod
    def _find_default_voice():
        """Find the best default reference voice.

        Priority: preferred speaker (p014) > first available > amina_reference.wav.
        Returns (wav_path, transcript) tuple.
        """
        # CosyVoice 3.0 requires <|endofprompt|> token in prompt_text
        default_transcript = "<|endofprompt|>That wall in the living room is white."

        # Try ears_dataset
        ears_dir = COSYVOICE_DIR / "ears_dataset"
        if ears_dir.is_dir():
            # Load transcript from transcripts.json if available
            transcripts_file = ears_dir / "transcripts.json"
            transcript_text = None
            if transcripts_file.is_file():
                try:
                    import json
                    with open(transcripts_file, "r", encoding="utf-8") as f:
                        transcripts = json.load(f)
                    transcript_text = transcripts.get("emo_neutral_sentences")
                except Exception:
                    pass

            # Use only first sentence of transcript to prevent prompt text leaking
            if transcript_text:
                first_sentence = transcript_text.split(". ")[0] + "."
                transcript = f"<|endofprompt|>{first_sentence}"
            else:
                transcript = default_transcript

            # Prefer p014 (female American English) over alphabetical p001 (male German)
            preferred = ears_dir / CosyVoiceManager.PREFERRED_DEFAULT_SPEAKER
            preferred_wav = preferred / "emo_neutral_sentences.wav"
            if preferred_wav.is_file():
                logger.info(f"Default voice: ears_dataset/{CosyVoiceManager.PREFERRED_DEFAULT_SPEAKER}")
                return str(preferred_wav), transcript

            # Fall back to first available speaker
            for speaker in sorted(os.listdir(ears_dir)):
                speaker_dir = ears_dir / speaker
                ref_wav = speaker_dir / "emo_neutral_sentences.wav"
                if ref_wav.is_file():
                    logger.info(f"Default voice: ears_dataset/{speaker}")
                    return str(ref_wav), transcript

        # Fall back to amina_reference.wav
        amina_ref = str(COSYVOICE_DIR / "amina_reference.wav")
        if os.path.isfile(amina_ref):
            return amina_ref, default_transcript

        return None, default_transcript

    async def stop(self):
        """Stop the CosyVoice subprocess."""
        if self._process is None:
            return

        logger.info("Stopping CosyVoice server...")
        self._ready = False

        try:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=10)
            except asyncio.TimeoutError:
                logger.warning("CosyVoice did not exit gracefully, killing...")
                self._process.kill()
                await self._process.wait()
        except Exception as e:
            logger.error(f"Error stopping CosyVoice: {e}")
        finally:
            self._process = None
            logger.info("CosyVoice server stopped.")

        await self._wait_for_port_free(timeout=15)

    @staticmethod
    def _is_port_in_use(port: int = COSYVOICE_PORT) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(("localhost", port)) == 0

    async def _wait_for_port_free(self, timeout: int = 15):
        start = time.time()
        while time.time() - start < timeout:
            if not self._is_port_in_use():
                return
            await asyncio.sleep(0.5)
        logger.warning(f"Port {COSYVOICE_PORT} still in use after {timeout}s")

    async def _wait_for_health(self, timeout: int = 120) -> bool:
        import aiohttp
        url = f"http://{COSYVOICE_HOST}:{COSYVOICE_PORT}/tts/health"
        start = time.time()

        while time.time() - start < timeout:
            if self._process and self._process.returncode is not None:
                logger.error(f"CosyVoice process died (code {self._process.returncode})")
                return False

            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=2)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if data.get("status") == "ok":
                                return True
            except Exception:
                pass

            await asyncio.sleep(2)
        return False

    async def _read_output(self, stream, name: str):
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    # Log errors/warnings at INFO so they're visible;
                    # routine synthesis progress at DEBUG to reduce console spam.
                    if "ERROR" in text or "error" in text.lower() or "WARNING" in text:
                        logger.info(f"[CosyVoice {name}] {text}")
                    else:
                        logger.debug(f"[CosyVoice {name}] {text}")
        except Exception:
            pass

    @staticmethod
    def get_url() -> str:
        return f"http://{COSYVOICE_HOST}:{COSYVOICE_PORT}"
