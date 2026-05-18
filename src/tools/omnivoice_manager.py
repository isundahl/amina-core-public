"""OmniVoice TTS Subprocess Manager.

Manages the OmniVoice TTS microservice (models/OmniVoice/fast_api.py) as a
subprocess running inside the omni_env virtual environment.

Replaces CosyVoiceManager. Same lifecycle pattern: always instantiated at
startup, started on-demand when TTS is first enabled.
"""

import asyncio
import logging
import os
import socket
import time
from pathlib import Path

logger = logging.getLogger("Amina.OmniVoice")

PROJECT_ROOT = Path(__file__).parent.parent.parent
OMNIVOICE_DIR = PROJECT_ROOT / "models" / "OmniVoice"
OMNIVOICE_PYTHON = OMNIVOICE_DIR / "omni_env" / "Scripts" / "python.exe"

OMNIVOICE_PORT = int(os.environ.get("OMNIVOICE_PORT", "8998"))
OMNIVOICE_HOST = os.environ.get("OMNIVOICE_HOST", "localhost")


class OmniVoiceManager:
    """Manages the OmniVoice TTS subprocess lifecycle."""

    PREFERRED_DEFAULT_VOICE = "amina"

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
        return OMNIVOICE_PYTHON.exists() and OMNIVOICE_DIR.exists()

    async def start(self, voice_id: str | None = None) -> bool:
        """Launch OmniVoice uvicorn server.

        Args:
            voice_id: Optional voice to activate after startup (e.g. "p014", "amina").
                      Applied via /set_voice after health check passes.

        Returns True if server started and is healthy, False otherwise.
        """
        if self.running:
            logger.info("OmniVoice already running.")
            return self._ready

        if not self.installed:
            logger.error(f"OmniVoice not installed. Need omni_env at {OMNIVOICE_PYTHON}")
            return False

        if self._starting:
            logger.warning("OmniVoice start already in progress.")
            return False

        self._starting = True
        self._ready = False

        try:
            if self._is_port_in_use():
                logger.warning(f"Port {OMNIVOICE_PORT} in use, waiting for release...")
                await self._wait_for_port_free(timeout=15)
                if self._is_port_in_use():
                    logger.error(f"Port {OMNIVOICE_PORT} still in use.")
                    return False

            cmd = [
                str(OMNIVOICE_PYTHON),
                "-m", "uvicorn",
                "fast_api:app",
                "--host", OMNIVOICE_HOST,
                "--port", str(OMNIVOICE_PORT),
            ]

            env = os.environ.copy()
            env["HF_HUB_OFFLINE"] = "1"
            env["TRANSFORMERS_OFFLINE"] = "1"
            # Add bundled ffmpeg to PATH so OmniVoice can find it
            ffmpeg_dir = str(OMNIVOICE_DIR / "ffmpeg")
            env["PATH"] = ffmpeg_dir + os.pathsep + env.get("PATH", "")

            logger.info("Launching OmniVoice server...")
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(OMNIVOICE_DIR),
                env=env,
            )

            asyncio.create_task(self._read_output(self._process.stdout, "stdout"))
            asyncio.create_task(self._read_output(self._process.stderr, "stderr"))

            healthy = await self._wait_for_health(timeout=180)
            if healthy:
                await asyncio.sleep(1)
                if self._process and self._process.returncode is not None:
                    logger.error(f"OmniVoice exited with code {self._process.returncode}")
                    healthy = False

            if healthy:
                self._ready = True
                logger.info(f"OmniVoice server ready on port {OMNIVOICE_PORT}")
                # Apply preferred voice if requested
                if voice_id and voice_id != self.PREFERRED_DEFAULT_VOICE:
                    await self._apply_voice(voice_id)
            else:
                logger.error("OmniVoice failed to become healthy.")
                await self.stop()

            return self._ready

        except Exception as e:
            logger.error(f"Failed to start OmniVoice: {e}")
            return False
        finally:
            self._starting = False

    async def _apply_voice(self, voice_id: str):
        """Call /set_voice on the running server to switch active voice."""
        try:
            import aiohttp
            url = f"http://{OMNIVOICE_HOST}:{OMNIVOICE_PORT}/set_voice"
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json={"voice_id": voice_id},
                                        timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status == 200:
                        logger.info(f"OmniVoice voice set to: {voice_id}")
                    else:
                        logger.warning(f"OmniVoice /set_voice returned {resp.status} for {voice_id}")
        except Exception as e:
            logger.warning(f"OmniVoice voice switch failed: {e}")

    async def stop(self):
        """Stop the OmniVoice subprocess."""
        if self._process is None:
            return

        logger.info("Stopping OmniVoice server...")
        self._ready = False

        try:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=10)
            except asyncio.TimeoutError:
                logger.warning("OmniVoice did not exit gracefully, killing...")
                self._process.kill()
                await self._process.wait()
        except Exception as e:
            logger.error(f"Error stopping OmniVoice: {e}")
        finally:
            self._process = None
            logger.info("OmniVoice server stopped.")

        await self._wait_for_port_free(timeout=15)

    @staticmethod
    def get_url() -> str:
        return f"http://{OMNIVOICE_HOST}:{OMNIVOICE_PORT}"

    @staticmethod
    def _is_port_in_use(port: int = OMNIVOICE_PORT) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(("localhost", port)) == 0

    async def _wait_for_port_free(self, timeout: int = 15):
        start = time.time()
        while time.time() - start < timeout:
            if not self._is_port_in_use():
                return
            await asyncio.sleep(0.5)
        logger.warning(f"Port {OMNIVOICE_PORT} still in use after {timeout}s")

    async def _wait_for_health(self, timeout: int = 180) -> bool:
        import aiohttp
        url = f"http://{OMNIVOICE_HOST}:{OMNIVOICE_PORT}/health"
        start = time.time()

        while time.time() - start < timeout:
            if self._process and self._process.returncode is not None:
                logger.error(f"OmniVoice process died (code {self._process.returncode})")
                return False
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=2)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if data.get("status") == "ok":
                                return True
            except Exception as e:
                logger.debug(f"OmniVoice health check pending: {e}")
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
                    if "ERROR" in text or "error" in text.lower() or "WARNING" in text:
                        logger.info(f"[OmniVoice {name}] {text}")
                    else:
                        logger.debug(f"[OmniVoice {name}] {text}")
        except Exception as e:
            logger.debug(f"OmniVoice {name} stream ended: {e}")
