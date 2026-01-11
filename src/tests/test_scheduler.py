import pytest
import os
from src.tools.scheduler import AsyncScheduler

@pytest.mark.asyncio
async def test_scheduler_parsing(temp_data_dir):
    sched = AsyncScheduler()
    sched.data_dir = temp_data_dir
    sched.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    
    # Test Natural Language
    res = await sched.add_task("Meeting", "in 5 minutes", task_type="reminder")
    assert "Scheduled" in res
    
    # Test Past Date (Should ideally still schedule or warn, depending on logic)
    res = await sched.add_task("Past", "2020-01-01")
    # Verify it handles parsing without crashing
    assert "Scheduled" in res or "error" in res.lower()

@pytest.mark.asyncio
async def test_scheduler_persistence(temp_data_dir):
    sched = AsyncScheduler()
    sched.data_dir = temp_data_dir
    sched.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    
    await sched.add_task("Test Event", "2030-01-01", task_type="command")
    
    # Reload a fresh instance
    sched2 = AsyncScheduler()
    sched2.data_dir = temp_data_dir
    sched2.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    sched2._load_cache_sync()
    
    assert len(sched2.cache) == 1
    assert sched2.cache[0]['subject'] == "Test Event"