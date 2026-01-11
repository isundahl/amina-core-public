import pytest
import os
import datetime
from src.tools.scheduler import AsyncScheduler

@pytest.mark.asyncio
async def test_scheduler_parsing(temp_data_dir):
    sched = AsyncScheduler()
    sched.data_dir = temp_data_dir
    sched.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    
    # Fix: Use an absolute timestamp that dateutil guarantees to parse
    future_time = datetime.datetime.now() + datetime.timedelta(minutes=5)
    time_str = future_time.strftime("%Y-%m-%d %H:%M:%S")
    
    res = await sched.add_task("Meeting", time_str, task_type="reminder")
    
    # Assert
    assert "scheduled" in res
    assert "error" not in res.lower()

@pytest.mark.asyncio
async def test_scheduler_persistence(temp_data_dir):
    sched = AsyncScheduler()
    sched.data_dir = temp_data_dir
    sched.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    
    # Use a safe far-future date
    await sched.add_task("Test Event", "2030-01-01", task_type="command")
    
    # Reload a fresh instance to test persistence
    sched2 = AsyncScheduler()
    sched2.data_dir = temp_data_dir
    sched2.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    sched2._load_cache_sync()
    
    assert len(sched2.cache) == 1
    assert sched2.cache[0]['subject'] == "Test Event"