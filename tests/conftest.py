# tests/conftest.py
import pytest
import sys
import os
import asyncio

# Add src to path so tests can find your code
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

class MockBrain:
    """A fake LLM that returns instant, deterministic responses."""
    def __init__(self):
        self.last_prompt = ""

    async def chat(self, messages, json_mode=False):
        self.last_prompt = messages[-1]['content']
        
        # Simulate different responses based on input keywords
        if "facts" in self.last_prompt:
            return '{"Name": "Ian", "Wife": "Maia"}'
        if "journal" in self.last_prompt:
            return '{"narrative": "Ian tested the code.", "tags": ["test"]}'
        if "meeting" in self.last_prompt:
            return '{"tool": "schedule", "args": {"subject": "Test", "time": "5pm"}, "reply": "Done."}'
            
        return '{"tool": "none", "reply": "Mock response."}'

@pytest.fixture
def mock_brain():
    return MockBrain()

@pytest.fixture
def temp_data_dir(tmp_path):
    """Creates a temporary folder for memory files so we don't overwrite your real data."""
    d = tmp_path / "data"
    d.mkdir()
    return str(d)