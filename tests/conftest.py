# tests/conftest.py
import pytest
import sys
import os
import asyncio
import json

# Add project root to path so tests can find src.*
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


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
    # Create default user subdirectory for memory manager initialization
    (d / "users" / "Ian").mkdir(parents=True)
    return str(d)
