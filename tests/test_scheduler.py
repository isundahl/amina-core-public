# tests/test_scheduler.py
"""
Tests for AsyncScheduler — parsing, persistence, and polling.
These are pure unit tests: no GPU, no network, no hardware.
"""
import pytest
import os
import datetime
import json
from src.tools.scheduler import AsyncScheduler


def make_scheduler(temp_data_dir):
    """Helper to create a scheduler pointing at our temp dir."""
    sched = AsyncScheduler()
    sched.data_dir = temp_data_dir
    sched.schedule_file = os.path.join(temp_data_dir, "schedule.json")
    sched.cache = []
    return sched


@pytest.mark.asyncio
async def test_add_task_returns_confirmation(temp_data_dir):
    """add_task should return a string containing 'scheduled'."""
    sched = make_scheduler(temp_data_dir)
    future = datetime.datetime.now() + datetime.timedelta(minutes=5)
    time_str = future.strftime("%Y-%m-%d %H:%M:%S")

    result = await sched.add_task("Meeting", time_str, task_type="reminder")

    assert "scheduled" in result.lower()
    assert "error" not in result.lower()


@pytest.mark.asyncio
async def test_add_task_bad_time(temp_data_dir):
    """Garbage time string should return a user-friendly error, not crash."""
    sched = make_scheduler(temp_data_dir)
    result = await sched.add_task("Bad Event", "not-a-real-time")

    assert "could not understand" in result.lower()


@pytest.mark.asyncio
async def test_persistence_across_instances(temp_data_dir):
    """Data saved by one scheduler instance should be loadable by another."""
    sched1 = make_scheduler(temp_data_dir)
    await sched1.add_task("Persist Test", "2030-01-01", task_type="command")

    # Fresh instance, same file
    sched2 = make_scheduler(temp_data_dir)
    sched2._load_cache_sync()

    assert len(sched2.cache) == 1
    assert sched2.cache[0]["subject"] == "Persist Test"


@pytest.mark.asyncio
async def test_poll_returns_due_tasks(temp_data_dir):
    """Tasks in the past should be returned by poll()."""
    sched = make_scheduler(temp_data_dir)
    past = datetime.datetime.now() - datetime.timedelta(minutes=5)
    await sched.add_task("Overdue", past.strftime("%Y-%m-%d %H:%M:%S"))

    due = await sched.poll()

    assert len(due) == 1
    assert due[0]["subject"] == "Overdue"
    # After polling, the one-shot task should be removed
    assert len(sched.cache) == 0


@pytest.mark.asyncio
async def test_poll_skips_future_tasks(temp_data_dir):
    """Tasks in the future should NOT be returned by poll()."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Future", "2030-06-01", task_type="reminder")

    due = await sched.poll()
    assert len(due) == 0
    assert len(sched.cache) == 1  # Still in cache


@pytest.mark.asyncio
async def test_daily_repeat_reschedules(temp_data_dir):
    """A 'daily' task should re-appear in cache after being polled."""
    sched = make_scheduler(temp_data_dir)
    past = datetime.datetime.now() - datetime.timedelta(minutes=1)
    await sched.add_task("Daily Standup", past.strftime("%Y-%m-%d %H:%M:%S"), repeat="daily")

    due = await sched.poll()
    assert len(due) == 1
    # Task should still be in cache (rescheduled for tomorrow)
    assert len(sched.cache) == 1


@pytest.mark.asyncio
async def test_upcoming_summary(temp_data_dir):
    """get_upcoming_summary should return a readable string."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Alpha", "2030-01-01")
    await sched.add_task("Beta", "2030-02-01")

    summary = sched.get_upcoming_summary(limit=2)
    assert "Alpha" in summary
    assert "Beta" in summary
