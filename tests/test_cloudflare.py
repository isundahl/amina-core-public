"""Tests for Cloudflare tunnel manager."""
import pytest
from unittest.mock import patch, MagicMock
import subprocess


@pytest.fixture(autouse=True)
def mock_subprocess():
    """Prevent real subprocess calls during testing."""
    with patch("src.tools.cloudflare.subprocess") as mock_sp:
        mock_sp.TimeoutExpired = subprocess.TimeoutExpired
        yield mock_sp


@pytest.mark.asyncio
async def test_tunnel_running(mock_subprocess):
    """When cloudflared is already running, returns True without starting."""
    from src.tools.cloudflare import ensure_tunnel_running

    result = MagicMock()
    result.stdout = "Running\n"
    result.returncode = 0
    mock_subprocess.run.return_value = result

    assert await ensure_tunnel_running() is True
    # Should only call Get-Service, not Start-Service
    assert mock_subprocess.run.call_count == 1
    call_args = mock_subprocess.run.call_args[0][0]
    assert "Get-Service" in " ".join(call_args)


@pytest.mark.asyncio
async def test_tunnel_stopped_starts_it(mock_subprocess):
    """When cloudflared is stopped, starts it and returns True."""
    from src.tools.cloudflare import ensure_tunnel_running

    get_result = MagicMock()
    get_result.stdout = "Stopped\n"
    get_result.returncode = 0

    start_result = MagicMock()
    start_result.returncode = 0
    start_result.stderr = ""

    mock_subprocess.run.side_effect = [get_result, start_result]

    assert await ensure_tunnel_running() is True
    assert mock_subprocess.run.call_count == 2


@pytest.mark.asyncio
async def test_tunnel_not_installed(mock_subprocess):
    """When cloudflared is not installed, returns False."""
    from src.tools.cloudflare import ensure_tunnel_running

    result = MagicMock()
    result.stdout = ""
    result.returncode = 0
    mock_subprocess.run.return_value = result

    assert await ensure_tunnel_running() is False


@pytest.mark.asyncio
async def test_tunnel_start_fails(mock_subprocess):
    """When Start-Service fails, returns False."""
    from src.tools.cloudflare import ensure_tunnel_running

    get_result = MagicMock()
    get_result.stdout = "Stopped\n"

    start_result = MagicMock()
    start_result.returncode = 1
    start_result.stderr = "Access denied"

    mock_subprocess.run.side_effect = [get_result, start_result]

    assert await ensure_tunnel_running() is False


@pytest.mark.asyncio
async def test_get_tunnel_status(mock_subprocess):
    """get_tunnel_status returns structured info."""
    from src.tools.cloudflare import get_tunnel_status

    result = MagicMock()
    result.stdout = "Running\n"
    result.returncode = 0
    mock_subprocess.run.return_value = result

    status = await get_tunnel_status()
    assert status["installed"] is True
    assert status["running"] is True
    assert status["status"] == "Running"


@pytest.mark.asyncio
async def test_get_tunnel_status_not_installed(mock_subprocess):
    """get_tunnel_status handles not-installed case."""
    from src.tools.cloudflare import get_tunnel_status

    result = MagicMock()
    result.stdout = ""
    result.returncode = 0
    mock_subprocess.run.return_value = result

    status = await get_tunnel_status()
    assert status["installed"] is False
    assert status["running"] is False
    assert status["status"] == "not installed"
