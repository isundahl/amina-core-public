# tests/test_sandbox.py
"""
Tests for SandboxManager — file writing, path safety, and script execution.
"""
import pytest
from pathlib import Path
from src.tools.sandbox_manager import SandboxManager


@pytest.fixture
def sandbox(tmp_path):
    """Create a SandboxManager with a temp sandbox directory."""
    return SandboxManager(base_dir=str(tmp_path / "sandbox"), venv_path="venv")


def test_sandbox_creates_base_dir(tmp_path):
    """SandboxManager creates base_dir on init."""
    sb = SandboxManager(base_dir=str(tmp_path / "new_sandbox"))
    assert (tmp_path / "new_sandbox").is_dir()


def test_write_file_creates_file(sandbox):
    """write_file creates a file in the sandbox."""
    result = sandbox.write_file("hello.html", "<h1>Hello</h1>")
    assert result is True
    assert (sandbox.base_dir / "hello.html").read_text(encoding="utf-8") == "<h1>Hello</h1>"


def test_write_file_creates_subdirs(sandbox):
    """write_file creates parent directories."""
    result = sandbox.write_file("sub/dir/test.txt", "content")
    assert result is True
    assert (sandbox.base_dir / "sub" / "dir" / "test.txt").exists()


def test_write_file_blocks_traversal(sandbox):
    """write_file rejects path traversal attempts."""
    result = sandbox.write_file("../../etc/passwd", "pwned")
    assert result is False


def test_is_safe_path_blocks_parent(sandbox):
    """_is_safe_path rejects paths escaping sandbox."""
    assert sandbox._is_safe_path("../outside.txt") is False
    assert sandbox._is_safe_path("../../etc/hosts") is False
    assert sandbox._is_safe_path("inside/file.txt") is True


@pytest.mark.asyncio
async def test_run_python_script_success(sandbox):
    """run_python_script executes a simple script."""
    sandbox.write_file("test_script.py", "print('hello from sandbox')")
    output = await sandbox.run_python_script("test_script.py")
    assert "hello from sandbox" in output


@pytest.mark.asyncio
async def test_run_python_script_not_found(sandbox):
    """run_python_script returns error for missing file."""
    output = await sandbox.run_python_script("nonexistent.py")
    assert "File not found" in output


@pytest.mark.asyncio
async def test_run_python_script_blocks_traversal(sandbox):
    """run_python_script rejects path traversal."""
    output = await sandbox.run_python_script("../../evil.py")
    assert "Path violation" in output


@pytest.mark.asyncio
async def test_render_blocks_traversal(sandbox):
    """render_and_screenshot rejects path traversal."""
    screenshot, errors = await sandbox.render_and_screenshot("../../evil.html")
    assert screenshot is None


@pytest.mark.asyncio
async def test_render_missing_file(sandbox):
    """render_and_screenshot returns None for missing file."""
    screenshot, errors = await sandbox.render_and_screenshot("nonexistent.html")
    assert screenshot is None


def test_append_file_creates_and_appends(sandbox):
    """append_file creates file if new, appends if existing."""
    result = sandbox.append_file("output.js", "const a = 1;\n")
    assert result is True
    assert (sandbox.base_dir / "output.js").read_text(encoding="utf-8") == "const a = 1;\n"
    # Append more
    result2 = sandbox.append_file("output.js", "const b = 2;\n")
    assert result2 is True
    assert (sandbox.base_dir / "output.js").read_text(encoding="utf-8") == "const a = 1;\nconst b = 2;\n"


def test_append_file_blocks_traversal(sandbox):
    """append_file rejects path traversal attempts."""
    result = sandbox.append_file("../../etc/passwd", "pwned")
    assert result is False


def test_append_file_creates_subdirs(sandbox):
    """append_file creates parent directories."""
    result = sandbox.append_file("sub/dir/output.txt", "content")
    assert result is True
    assert (sandbox.base_dir / "sub" / "dir" / "output.txt").exists()


def test_workspace_page_route():
    """Workspace page is served at /workspace."""
    import sys
    from unittest.mock import MagicMock
    sys.modules.setdefault("llama_cpp", MagicMock())
    sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())
    from fastapi.testclient import TestClient
    from src.interface.server import app
    client = TestClient(app)
    res = client.get("/workspace")
    assert res.status_code == 200
    assert "Workspace" in res.text
