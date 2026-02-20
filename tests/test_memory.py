# tests/test_memory.py
"""
Tests for AsyncMemoryManager — profile updates, journal creation, turn tracking,
pinned facts, and format normalization.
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
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        mgr.profile = {
            "Color": {"value": "Blue", "pinned": False},
            "Name": {"value": "Ian", "pinned": False},
        }
        mgr.profile.update({"Color": {"value": "Red", "pinned": False}})

        assert mgr.get_fact_value("Color") == "Red"
        assert mgr.get_fact_value("Name") == "Ian"


@pytest.mark.asyncio
async def test_profile_adds_new_key(mock_brain, temp_data_dir):
    """Adding a brand-new key should not disturb existing ones."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        mgr.profile = {"Name": {"value": "Ian", "pinned": False}}
        mgr.profile.update({"Pet": {"value": "Dog", "pinned": False}})

        assert mgr.get_fact_value("Name") == "Ian"
        assert mgr.get_fact_value("Pet") == "Dog"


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


@pytest.mark.asyncio
async def test_normalize_legacy_string_facts(mock_brain, temp_data_dir):
    """Legacy string-value profile facts should be normalized to dict format."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        # Simulate legacy format
        mgr.profile = {"Color": "Blue", "Name": "Ian"}
        mgr._normalize_profile()

        assert mgr.profile["Color"] == {"value": "Blue", "pinned": False}
        assert mgr.profile["Name"] == {"value": "Ian", "pinned": False}
        assert mgr.get_fact_value("Color") == "Blue"


@pytest.mark.asyncio
async def test_pinned_facts_not_overwritten(mock_brain, temp_data_dir):
    """Pinned facts should be skipped during LLM fact extraction."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        mgr.profile = {"Color": {"value": "Blue", "pinned": True}}

        assert mgr.is_fact_pinned("Color") is True
        assert mgr.is_fact_pinned("NonExistent") is False

        # Simulate what _extract_facts does — skip pinned keys
        new_facts = {"Color": "Red", "Name": "Ian"}
        for k, v in new_facts.items():
            if mgr.is_fact_pinned(k):
                continue
            mgr.profile[k] = {"value": str(v), "pinned": False}

        assert mgr.get_fact_value("Color") == "Blue"  # Unchanged
        assert mgr.get_fact_value("Name") == "Ian"  # Added


@pytest.mark.asyncio
async def test_pinned_facts_listed_first_in_context(mock_brain, temp_data_dir):
    """Pinned facts should appear before unpinned facts in get_context."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")

        mgr.profile = {
            "Color": {"value": "Blue", "pinned": False},
            "Name": {"value": "Ian", "pinned": True},
        }

        context = await mgr.get_context("Ian")
        pinned_pos = context.find("[PINNED] Name")
        normal_pos = context.find("- Color")
        assert pinned_pos < normal_pos


@pytest.mark.asyncio
async def test_load_normalizes_legacy_file(mock_brain, temp_data_dir):
    """Loading a legacy profile file (string values) normalizes to dict format."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Write a legacy-format profile file
        profile_path = os.path.join(temp_data_dir, "profile_Ian.json")
        with open(profile_path, "w") as f:
            json.dump({"Color": "Blue", "Pet": "Cat"}, f)

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.current_user = "Ian"
        mgr._refresh_paths()
        mgr._load_all_sync()

        assert mgr.profile["Color"] == {"value": "Blue", "pinned": False}
        assert mgr.profile["Pet"] == {"value": "Cat", "pinned": False}


@pytest.mark.asyncio
async def test_extract_facts_rejects_template_keys(mock_brain, temp_data_dir):
    """Fact extraction should reject generic keys like 'Fact Name' or 'Value'."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Mock brain returns template-like keys
        async def fake_chat(messages):
            return '{"Fact Name": "Current Status", "Value": "Awake", "Favorite Color": "Blue"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "My favorite color is blue")

        # Template keys should be rejected
        assert "Fact Name" not in mgr.profile
        assert "Value" not in mgr.profile
        # Valid descriptive key should be kept
        assert mgr.get_fact_value("Favorite Color") == "Blue"
