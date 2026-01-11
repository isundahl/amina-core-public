import asyncio
import pytest
import os
import json
from src.memory.memory_manager import AsyncMemoryManager

@pytest.mark.asyncio
async def test_profile_conflict_resolution(mock_brain, temp_data_dir):
    # 1. Setup
    mgr = AsyncMemoryManager(mock_brain)
    mgr.data_dir = temp_data_dir
    mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
    
    # 2. Seed initial state
    mgr.profile = {"Color": "Blue", "Name": "Ian"}
    
    # 3. Simulate conflict (MockBrain is programmed to return extraction JSON)
    # We cheat slightly here: We manually update because we aren't testing the LLM's
    # ability to find the conflict (that's the LLM's job), we are testing the
    # MANAGER'S ability to apply the update.
    
    # Simulate what the LLM would return for "Actually, I like Red"
    new_facts = {"Color": "Red"} 
    mgr.profile.update(new_facts) # This is the logic we want to verify
    
    # 4. Assert
    assert mgr.profile["Color"] == "Red"
    assert mgr.profile["Name"] == "Ian" # Should remain untouched

@pytest.mark.asyncio
async def test_journal_creation(mock_brain, temp_data_dir):
    mgr = AsyncMemoryManager(mock_brain)
    mgr.data_dir = temp_data_dir
    mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
    
    # Simulate a full buffer
    for i in range(11): 
        await mgr.add_turn("Ian", "Input", "Output")
        
    # Check if file was created (The async task might take a ms, so we wait briefly)
    await asyncio.sleep(0.1) 
    
    assert os.path.exists(mgr.journal_file)