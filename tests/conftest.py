# tests/conftest.py
import sys
import os

# Add project root to path so tests can find src.*
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# CUDA 12.8 compatibility — disable ctranslate2's broken bundled cublas64_12.dll
# and use the CUDA 12.8 toolkit version instead. Must run before any AI imports.
from src.utils.cuda_compat import ensure_cuda_dlls
ensure_cuda_dlls()

# Mock llama_cpp before any test file imports it, so tests that don't have live
# GPU hardware available still work. setdefault is a no-op if already registered.
from unittest.mock import MagicMock
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())

import pytest
import asyncio
import json


class MockBrain:
    """A fake LLM that returns instant, deterministic responses."""
    def __init__(self):
        self.last_prompt = ""

    async def chat(self, messages, json_mode=False):
        self.last_prompt = messages[-1]['content']
        
        if "facts" in self.last_prompt:
            return '{"Name": "Ian", "Wife": "Maia"}'
        if "journal" in self.last_prompt:
            return '{"narrative": "Ian tested the code.", "tags": ["test"]}'
        if "meeting" in self.last_prompt:
            return '{"tool": "schedule", "args": {"subject": "Test", "time": "5pm"}, "reply": "Done."}'
            
        return '{"tool": "none", "reply": "Mock response."}'

    async def stream_chat(self, messages):
        """Yield tokens one at a time like the real brain."""
        response = await self.chat(messages)
        for word in response.split():
            yield word + " "


@pytest.fixture
def mock_brain():
    return MockBrain()


@pytest.fixture
def temp_data_dir(tmp_path):
    """Creates a temporary folder for memory/scheduler files.

    Also creates users/Ian/ subdirectory so AsyncMemoryManager constructor
    doesn't fail when Ian's real data is encrypted (archive exists).
    """
    d = tmp_path / "data"
    d.mkdir()
    # Create user subdirectories for memory manager initialization
    (d / "users" / "Default").mkdir(parents=True)
    (d / "users" / "Ian").mkdir(parents=True)
    return str(d)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_user_dirs():
    """Remove test user directories created as side-effects of the test suite.

    Some functions (e.g. find_brain_mmproj, get_brain_model_path) call
    get_user_dir() which creates the directory on disk as a side-effect.
    This fixture snapshots what's in data/users/ before the session and
    removes anything added during the run, leaving only the real user dirs.
    """
    import shutil
    from pathlib import Path as _Path
    users_dir = _Path(__file__).parent.parent / "data" / "users"
    before = set()
    if users_dir.exists():
        before = {p.name for p in users_dir.iterdir()}
    yield
    if not users_dir.exists():
        return
    for entry in list(users_dir.iterdir()):
        if entry.name not in before:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                try:
                    entry.unlink()
                except Exception:
                    pass
