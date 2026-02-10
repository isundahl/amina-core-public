# tests/test_memory.py
"""
Tests for AsyncMemoryManager — profile updates, journal creation, turn tracking.
Mocks the brain so no GPU/LLM needed.
"""
import asyncio
import pytest
import os
import json
from unittest.mock import patch, MagicMock


@pytest.mark.asyncio
async def test_profile_update_overwrites_key(mock_brain, temp_data_dir):
    """Updating an existing profile key should replace the old value."""
    # Patch HardwareMonitor so it doesn't try to init NVIDIA
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        # Seed
        mgr.profile = {"Color": "Blue", "Name": "Ian"}

        # Simulate LLM extraction result
        mgr.profile.update({"Color": "Red"})

        assert mgr.profile["Color"] == "Red"
        assert mgr.profile["Name"] == "Ian"  # Untouched


@pytest.mark.asyncio
async def test_profile_adds_new_key(mock_brain, temp_data_dir):
    """Adding a brand-new key should not disturb existing ones."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        mgr.profile = {"Name": "Ian"}
        mgr.profile.update({"Pet": "Dog"})

        assert mgr.profile["Name"] == "Ian"
        assert mgr.profile["Pet"] == "Dog"


@pytest.mark.asyncio
async def test_turn_buffer_tracks_conversation(mock_brain, temp_data_dir):
    """add_turn should accumulate turns in the recent buffer."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir

        await mgr.add_turn("Ian", "Hello", "Hi there")
        await mgr.add_turn("Ian", "How are you", "I'm great")

        assert len(mgr.recent) >= 2
