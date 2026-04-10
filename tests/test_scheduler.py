# tests/test_scheduler.py
"""
Tests for AsyncScheduler — parsing, persistence, polling, cancel, task types, Telegram, and API.
These are pure unit tests: no GPU, no network, no hardware.
"""
import pytest
import os
import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch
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


# --- V1: cancel_task, task types, Telegram bot ---

@pytest.mark.asyncio
async def test_cancel_task_by_subject(temp_data_dir):
    """cancel_task should remove tasks matching a subject keyword."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Dentist appointment", "2030-01-01")
    await sched.add_task("Gym session", "2030-01-02")
    assert len(sched.cache) == 2

    result = await sched.cancel_task("Dentist")
    assert "1" in result  # "Cancelled 1 task(s)"
    assert len(sched.cache) == 1
    assert sched.cache[0]["subject"] == "Gym session"


@pytest.mark.asyncio
async def test_cancel_all_tasks(temp_data_dir):
    """cancel_task with cancel_all=True should clear everything."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("A", "2030-01-01")
    await sched.add_task("B", "2030-01-02")
    await sched.add_task("C", "2030-01-03")

    result = await sched.cancel_task(cancel_all=True)
    assert "3" in result
    assert len(sched.cache) == 0


@pytest.mark.asyncio
async def test_cancel_nonexistent(temp_data_dir):
    """cancel_task should report when nothing matches."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Real task", "2030-01-01")

    result = await sched.cancel_task("nonexistent")
    assert "no tasks found" in result.lower()
    assert len(sched.cache) == 1


@pytest.mark.asyncio
async def test_add_wake_task(temp_data_dir):
    """Should be able to add a wake-type task."""
    sched = make_scheduler(temp_data_dir)
    result = await sched.add_task(
        "Morning check-in", "2030-06-01 06:00",
        task_type="wake", repeat="daily"
    )
    assert "scheduled" in result.lower()
    assert sched.cache[0]["type"] == "wake"
    assert sched.cache[0]["repeat"] == "daily"


@pytest.mark.asyncio
async def test_add_text_task(temp_data_dir):
    """Should be able to add a text-type task."""
    sched = make_scheduler(temp_data_dir)
    result = await sched.add_task(
        "Take your meds!", "2030-06-01 12:00",
        task_type="text"
    )
    assert "scheduled" in result.lower()
    assert sched.cache[0]["type"] == "text"


@pytest.mark.asyncio
async def test_poll_preserves_task_type(temp_data_dir):
    """poll() should return due tasks with their original task_type."""
    sched = make_scheduler(temp_data_dir)
    past = datetime.datetime.now() - datetime.timedelta(minutes=1)
    await sched.add_task("Wake up", past.strftime("%Y-%m-%d %H:%M:%S"), task_type="wake")

    due = await sched.poll()
    assert len(due) == 1
    assert due[0]["type"] == "wake"


def test_telegram_bot_no_token():
    """AminaTelegramBot should be unavailable when no token is set."""
    import os
    # Clear any existing token
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        assert not bot.available
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_send_without_config():
    """send_message should return an error message when not configured."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        result = await bot.send_message("test")
        assert "not configured" in result.lower() or "not set" in result.lower()
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_cancel_by_id(temp_data_dir):
    """cancel_task should remove a task matching by exact ID."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Task A", "2030-01-01")
    task_id = sched.cache[0]["id"]

    result = await sched.cancel_task(subject_or_id=task_id)
    assert "1" in result
    assert len(sched.cache) == 0


# --- Schedule API endpoint tests ---

@pytest.fixture
def schedule_api_client(temp_data_dir):
    """TestClient with scheduler wired into deps."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    original_sessions = server_mod._sessions.copy()

    sched = make_scheduler(temp_data_dir)
    server_mod._deps = {
        "user_registry": {"Ian": ["code"]},
        "scheduler": sched,
    }
    server_mod._sessions.clear()

    token = server_mod.create_session("Ian")

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, token, sched

    server_mod._deps = original_deps
    server_mod._sessions.clear()
    server_mod._sessions.update(original_sessions)


def test_api_schedule_list(schedule_api_client):
    """GET /api/schedule should return events list."""
    client, token, sched = schedule_api_client
    resp = client.get("/api/schedule", headers={"x-session-token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert "events" in data
    assert "summary" in data


def test_api_schedule_add(schedule_api_client):
    """POST /api/schedule should add an event."""
    client, token, sched = schedule_api_client
    resp = client.post("/api/schedule", json={
        "subject": "Test event",
        "time": "2030-06-15 14:00",
        "task_type": "reminder",
    }, headers={"x-session-token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert "scheduled" in data["result"].lower()
    assert len(data["events"]) == 1


def test_api_schedule_delete(schedule_api_client):
    """DELETE /api/schedule/{id} should remove an event."""
    client, token, sched = schedule_api_client
    # Add an event first
    client.post("/api/schedule", json={
        "subject": "To delete", "time": "2030-01-01",
    }, headers={"x-session-token": token})
    event_id = sched.cache[0]["id"]

    resp = client.delete(f"/api/schedule/{event_id}", headers={"x-session-token": token})
    assert resp.status_code == 200
    assert len(resp.json()["events"]) == 0


def test_api_schedule_no_auth(schedule_api_client):
    """Schedule API should require authentication."""
    client, token, sched = schedule_api_client
    resp = client.get("/api/schedule")
    data = resp.json()
    assert "error" in data


def test_schedule_ui_in_settings():
    """Settings page should have the schedule management section."""
    settings_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'settings.html')
    with open(settings_path, 'r', encoding='utf-8') as f:
        html = f.read()
    assert 'scheduleSection' in html
    assert 'loadSchedule' in html
    assert '/api/schedule' in html
    assert 'schedSubject' in html
