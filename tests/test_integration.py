import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
import sys
import os

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import the specific function and the global dependency container
from src.main_service import execute_brain_cycle, deps, FLAGS

@pytest.fixture
def mock_env(monkeypatch):
    """
    Sets up a sterile environment. 
    Replaces real tools with MagicMocks.
    """
    # 1. Create Mocks
    mock_brain = AsyncMock()
    mock_mem = AsyncMock()
    mock_router = AsyncMock()
    mock_sched = AsyncMock()
    mock_web = MagicMock() # WebSearch is usually sync in your code, but checking calls is easy
    mock_email = MagicMock()

    # 2. Configure Default Behaviors
    # Memory should just return empty context so the prompt doesn't crash
    mock_mem.get_context.return_value = "[CONTEXT: None]"
    
    # Scheduler should succeed by default
    mock_sched.add_task.return_value = "Task Scheduled Successfully"

    # 3. Inject into the global 'deps' container
    # We use monkeypatch.setitem to safely modify the global dictionary
    monkeypatch.setitem(deps, 'brain', mock_brain)
    monkeypatch.setitem(deps, 'memory', mock_mem)
    monkeypatch.setitem(deps, 'router', mock_router)
    monkeypatch.setitem(deps, 'scheduler', mock_sched)
    monkeypatch.setitem(deps, 'web', mock_web)
    monkeypatch.setitem(deps, 'email', mock_email)

    # Ensure services are "enabled" in flags for these tests
    FLAGS['services'] = True
    
    return {
        "brain": mock_brain,
        "router": mock_router,
        "scheduler": mock_sched
    }

@pytest.mark.asyncio
async def test_fast_pass_conversation(mock_env):
    """Test A: Simple chat response (No tools)."""
    
    # Simulate Brain Output: "tool": "none", "reply": "Hello Ian."
    mock_env['brain'].chat.return_value = '{"tool": "none", "reply": "Hello Ian."}'

    # Run the cycle
    await execute_brain_cycle("Hi Amina")

    # Assertions
    # 1. Did she speak?
    mock_env['router'].dispatch.assert_called_with("Hello Ian.", mode="voice", metadata=None)
    
    # 2. Did she verify no tools were called?
    mock_env['scheduler'].add_task.assert_not_called()

@pytest.mark.asyncio
async def test_tool_execution_scheduler(mock_env):
    """Test B: Scheduling a task."""
    
    # Simulate Brain Output: Schedule a meeting
    mock_env['brain'].chat.return_value = '{"tool": "schedule", "args": {"subject": "Gym", "time": "6pm"}, "reply": "Scheduling gym."}'

    # Run the cycle
    await execute_brain_cycle("Schedule gym for 6pm")

    # Assertions
    # 1. Did she speak the confirmation ("Scheduling gym.")?
    mock_env['router'].dispatch.assert_any_call("Scheduling gym.", mode="voice", metadata=None)
    
    # 2. Did she actually call the scheduler class?
    mock_env['scheduler'].add_task.assert_called_once()
    args = mock_env['scheduler'].add_task.call_args[0] # Get positional args
    kwargs = mock_env['scheduler'].add_task.call_args[1] # Get keyword args
    
    # Verify she extracted the right info
    assert args[0] == "Gym" # Subject
    assert args[1] == "6pm" # Time

@pytest.mark.asyncio
async def test_self_correction_logic(mock_env):
    """Test C: What happens when the tool fails?"""
    
    # 1. Brain tries to schedule
    mock_env['brain'].chat.return_value = '{"tool": "schedule", "args": {"subject": "Error", "time": "Now"}, "reply": "Done."}'
    
    # 2. But the Scheduler TOOL returns an Error string
    mock_env['scheduler'].add_task.return_value = "Error: Invalid Time Format"

    # Run the cycle
    await execute_brain_cycle("Bad schedule command")

    # Assertions
    # She should have spoken twice:
    # 1. "Done." (Optimistic)
    # 2. "Correction: Error: Invalid Time Format" (Reaction)
    calls = mock_env['router'].dispatch.call_args_list
    
    assert len(calls) >= 2
    assert "Correction" in calls[-1][0][0] # The last spoken phrase should contain "Correction"