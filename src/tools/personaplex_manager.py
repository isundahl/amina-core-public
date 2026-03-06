"""PersonaPlex Voice-to-Voice Manager.

Manages NVIDIA PersonaPlex as a subprocess with its own venv.
PersonaPlex is a real-time, full-duplex speech-to-speech model (7B)
that runs on port 8998. This module handles:

- Launching/stopping the PersonaPlex server subprocess
- VRAM management (unloading Amina brain/TTS before launch)
- Health checking (waiting for the server to be ready)
- Voice prompt and text prompt configuration

PersonaPlex requires a SEPARATE Python venv due to dependency conflicts
(torch <2.5, numpy <2.2, safetensors <0.5 etc. vs Amina's nightly torch).
"""

import asyncio
import logging
import os
import socket
import time
from pathlib import Path

logger = logging.getLogger("Amina.PersonaPlex")

# PersonaPlex installation paths
PERSONAPLEX_DIR = Path(__file__).parent.parent.parent / "models" / "personaplex"
PERSONAPLEX_VENV = PERSONAPLEX_DIR / "venv"
PERSONAPLEX_PYTHON = PERSONAPLEX_VENV / "Scripts" / "python.exe"
PERSONAPLEX_PORT = 8998
PERSONAPLEX_HOST = "localhost"

# Available voices (pre-packaged embeddings)
# Natural (NAT) = conversational, grounded tone
# Variety (VAR) = more expressive, wider range of styles
VOICES = {
    "natural_female": ["NATF0", "NATF1", "NATF2", "NATF3"],
    "natural_male": ["NATM0", "NATM1", "NATM2", "NATM3"],
    "variety_female": ["VARF0", "VARF1", "VARF2", "VARF3", "VARF4"],
    "variety_male": ["VARM0", "VARM1", "VARM2", "VARM3", "VARM4"],
}

VOICE_NAMES = {
    "NATF0": "Lyra",
    "NATF1": "Amina",
    "NATF2": "Elena",
    "NATF3": "Elise",
    "NATM0": "Kai",
    "NATM1": "Aadavan",
    "NATM2": "Amiri",
    "NATM3": "Arthur",
    "VARF0": "Mimi",
    "VARF1": "Devika",
    "VARF2": "Juliet",
    "VARF3": "Vesper",
    "VARF4": "Svetlana",
    "VARM0": "Dash",
    "VARM1": "Kenzo",
    "VARM2": "Dimitri",
    "VARM3": "Malo",
    "VARM4": "Vacek",
}

VOICE_DESCRIPTIONS = {
    "NATF0": "Lyra — calm, simple, robotic",
    "NATF1": "Amina — warm, friendly, casual",
    "NATF2": "Elena — clear, balanced, mature",
    "NATF3": "Elise — soft, gentle, robotic",
    "NATM0": "Kai — steady, robotic, surfer",
    "NATM1": "Aadavan — warm, grounded, indian",
    "NATM2": "Amiri — clear, neutral, deep pitch",
    "NATM3": "Arthur — calm, nasaly, lower-tone",
    "VARF0": "Mimi — robotic, animated, high-pitch",
    "VARF1": "Devika — indian, boy-ish, fast-paced",
    "VARF2": "Juliet — british, narrator, smooth",
    "VARF3": "Vesper — dramatic, monotone, robotic",
    "VARF4": "Svetlana — mature, characterful, soft",
    "VARM0": "Dash — simple, excited, younger",
    "VARM1": "Kenzo — deep, resonant, asian",
    "VARM2": "Dimitri — animated, east-europe, engaging",
    "VARM3": "Malo — smooth, robust, pacific",
    "VARM4": "Vacek — nerdy, monotone, east-europe",
}

ALL_VOICES = []
for group in VOICES.values():
    ALL_VOICES.extend(group)

DEFAULT_VOICE = "NATF1"
DEFAULT_TEXT_PROMPT = "You enjoy having a good conversation."


class PersonaPlexManager:
    """Manages the PersonaPlex subprocess lifecycle."""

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
        """Check if PersonaPlex venv and moshi package are set up."""
        return PERSONAPLEX_PYTHON.exists()

    def get_setup_instructions(self) -> str:
        """Return setup instructions for the user."""
        venv_path = str(PERSONAPLEX_VENV)
        moshi_path = str(PERSONAPLEX_DIR / "moshi")
        return (
            f"PersonaPlex venv not found at {venv_path}.\n"
            f"To set up:\n"
            f"  1. cd {PERSONAPLEX_DIR}\n"
            f"  2. py -3.12 -m venv venv\n"
            f"  3. venv\\Scripts\\activate\n"
            f"  4. pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130\n"
            f"  5. pip install -e {moshi_path}\n"
            f"  6. Set HF_TOKEN environment variable (huggingface.co token)\n"
            f"     Accept model license at https://huggingface.co/nvidia/personaplex-7b-v1"
        )

    async def start(self, device: str = "cuda") -> bool:
        """Launch PersonaPlex server subprocess.

        Returns True if server started and is healthy, False otherwise.
        """
        if self.running:
            logger.info("PersonaPlex already running.")
            return self._ready

        if not self.installed:
            logger.error("PersonaPlex venv not installed.")
            logger.error(self.get_setup_instructions())
            return False

        if self._starting:
            logger.warning("PersonaPlex start already in progress.")
            return False

        self._starting = True
        self._ready = False

        try:
            # Check if port is already in use (orphaned process or slow shutdown)
            if self._is_port_in_use():
                logger.warning(f"Port {PERSONAPLEX_PORT} already in use, waiting for release...")
                await self._wait_for_port_free(timeout=15)
                if self._is_port_in_use():
                    logger.error(f"Port {PERSONAPLEX_PORT} still in use. Cannot start PersonaPlex.")
                    return False

            # Build command
            cmd = [
                str(PERSONAPLEX_PYTHON),
                "-m", "moshi.server",
                "--host", PERSONAPLEX_HOST,
                "--port", str(PERSONAPLEX_PORT),
                "--device", device,
                "--static", "none",  # Don't serve React client, Amina proxies
            ]

            # Check for HF_TOKEN
            env = os.environ.copy()
            if "HF_TOKEN" not in env:
                logger.warning("HF_TOKEN not set. PersonaPlex may fail to download model weights.")

            # Windows bug workaround: torch.compile fails on Windows
            env["TORCH_COMPILE_DISABLE"] = "1"

            logger.info(f"Launching PersonaPlex: {' '.join(cmd)}")
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )

            # Start log reader tasks
            asyncio.create_task(self._read_output(self._process.stdout, "stdout"))
            asyncio.create_task(self._read_output(self._process.stderr, "stderr"))

            # Wait for health
            healthy = await self._wait_for_health(timeout=120)
            if healthy:
                # Verify process is still alive (not a stale listener)
                await asyncio.sleep(1)
                if self._process and self._process.returncode is not None:
                    logger.error(f"PersonaPlex process exited with code {self._process.returncode} after health check")
                    healthy = False

            if healthy:
                self._ready = True
                logger.info(f"PersonaPlex server ready on port {PERSONAPLEX_PORT}")
            else:
                logger.error("PersonaPlex failed to become healthy within timeout.")
                await self.stop()

            return self._ready

        except Exception as e:
            logger.error(f"Failed to start PersonaPlex: {e}")
            return False
        finally:
            self._starting = False

    async def stop(self):
        """Stop the PersonaPlex subprocess and free VRAM."""
        if self._process is None:
            return

        logger.info("Stopping PersonaPlex server...")
        self._ready = False

        try:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=10)
            except asyncio.TimeoutError:
                logger.warning("PersonaPlex did not exit gracefully, killing...")
                self._process.kill()
                await self._process.wait()
        except Exception as e:
            logger.error(f"Error stopping PersonaPlex: {e}")
        finally:
            self._process = None
            logger.info("PersonaPlex server stopped.")

        # Wait for port to be released (Windows TIME_WAIT)
        await self._wait_for_port_free(timeout=15)

    @staticmethod
    def _is_port_in_use(port: int = PERSONAPLEX_PORT) -> bool:
        """Check if a port is currently in use."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(("localhost", port)) == 0

    async def _wait_for_port_free(self, timeout: int = 15):
        """Wait until the PersonaPlex port is no longer in use."""
        start = time.time()
        while time.time() - start < timeout:
            if not self._is_port_in_use():
                return
            await asyncio.sleep(0.5)
        logger.warning(f"Port {PERSONAPLEX_PORT} still in use after {timeout}s wait")

    async def _wait_for_health(self, timeout: int = 120) -> bool:
        """Poll PersonaPlex server until it accepts connections."""
        import aiohttp

        url = f"http://{PERSONAPLEX_HOST}:{PERSONAPLEX_PORT}/"
        start = time.time()

        while time.time() - start < timeout:
            # Check if process died
            if self._process and self._process.returncode is not None:
                logger.error(f"PersonaPlex process exited with code {self._process.returncode}")
                return False

            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=2)):
                        return True
            except Exception:
                pass

            await asyncio.sleep(2)

        return False

    async def _read_output(self, stream, name: str):
        """Read subprocess output and forward to logger."""
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    logger.info(f"[PersonaPlex {name}] {text}")
        except Exception:
            pass

    @staticmethod
    def get_voices() -> dict:
        """Return available voice categories and names."""
        return VOICES

    @staticmethod
    def get_ws_url(voice: str = DEFAULT_VOICE,
                   text_prompt: str = DEFAULT_TEXT_PROMPT,
                   seed: int = -1) -> str:
        """Build the PersonaPlex WebSocket URL with query params."""
        import urllib.parse
        params = urllib.parse.urlencode({
            "voice_prompt": f"{voice}.pt",
            "text_prompt": text_prompt,
            "seed": str(seed),
        })
        return f"ws://{PERSONAPLEX_HOST}:{PERSONAPLEX_PORT}/api/chat?{params}"
