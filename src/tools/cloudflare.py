"""
Cloudflare Tunnel Manager
Ensures the cloudflared Windows service is running for external access.
"""
import asyncio
import logging
import subprocess

logger = logging.getLogger("Amina.Cloudflare")


async def ensure_tunnel_running() -> bool:
    """Check if cloudflared service is running; start it if stopped.

    Returns True if the tunnel is running (or was successfully started),
    False if it could not be started or cloudflared is not installed.
    """
    try:
        status = await _get_service_status()

        if status == "Running":
            logger.info("☁️ Cloudflare tunnel is running.")
            return True

        if status == "Stopped":
            logger.info("☁️ Cloudflare tunnel is stopped. Starting...")
            started = await _start_service()
            if started:
                logger.info("☁️ Cloudflare tunnel started successfully.")
                return True
            else:
                logger.warning("☁️ Failed to start cloudflared service.")
                return False

        if status is None:
            logger.warning("☁️ cloudflared service not found. External access unavailable.")
            return False

        # Other states (StartPending, StopPending, etc.)
        logger.info(f"☁️ Cloudflare tunnel status: {status}")
        return status in ("StartPending",)

    except Exception as e:
        logger.error(f"☁️ Cloudflare check failed: {e}")
        return False


async def get_tunnel_status() -> dict:
    """Return tunnel status info for the system status block."""
    status = await _get_service_status()
    return {
        "installed": status is not None,
        "running": status == "Running",
        "status": status or "not installed",
    }


async def _get_service_status() -> str | None:
    """Query the cloudflared Windows service status.

    Returns the service status string ('Running', 'Stopped', etc.)
    or None if the service is not installed.
    """
    try:
        result = await asyncio.to_thread(
            subprocess.run,
            ["powershell", "-Command",
             "(Get-Service cloudflared -ErrorAction SilentlyContinue).Status"],
            capture_output=True, text=True, timeout=10,
        )
        status = result.stdout.strip()
        if not status:
            return None
        return status
    except subprocess.TimeoutExpired:
        logger.warning("☁️ Timed out checking cloudflared service.")
        return None
    except FileNotFoundError:
        logger.warning("☁️ PowerShell not available.")
        return None


async def _start_service() -> bool:
    """Start the cloudflared Windows service."""
    try:
        result = await asyncio.to_thread(
            subprocess.run,
            ["powershell", "-Command", "Start-Service cloudflared"],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            return True
        logger.warning(f"☁️ Start-Service failed: {result.stderr.strip()}")
        return False
    except subprocess.TimeoutExpired:
        logger.warning("☁️ Timed out starting cloudflared service.")
        return False
    except Exception as e:
        logger.error(f"☁️ Error starting cloudflared: {e}")
        return False
