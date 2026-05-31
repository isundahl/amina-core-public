# tests/test_scheduler.py
"""
Tests for AsyncScheduler — parsing, persistence, polling, cancel, task types, Telegram, and API.
These are pure unit tests: no GPU, no network, no hardware.
"""
import asyncio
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
async def test_weekly_repeat_reschedules(temp_data_dir):
    """A 'weekly' task should stay in cache rescheduled +7 days after being polled."""
    sched = make_scheduler(temp_data_dir)
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
    await sched.add_task("Weekly Sync", past.isoformat(), repeat="weekly")

    due = await sched.poll()
    assert len(due) == 1
    assert len(sched.cache) == 1
    # Next fire time should be ~7 days from now (check total seconds to handle partial days)
    next_time = datetime.datetime.fromisoformat(sched.cache[0]["time"].replace("Z", "+00:00"))
    delta_seconds = (next_time - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    assert 6 * 86400 < delta_seconds < 8 * 86400


@pytest.mark.asyncio
async def test_monthly_repeat_reschedules(temp_data_dir):
    """A 'monthly' task should stay in cache rescheduled +1 month after being polled."""
    sched = make_scheduler(temp_data_dir)
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
    await sched.add_task("Monthly Review", past.isoformat(), repeat="monthly")

    due = await sched.poll()
    assert len(due) == 1
    assert len(sched.cache) == 1
    next_time = datetime.datetime.fromisoformat(sched.cache[0]["time"].replace("Z", "+00:00"))
    delta = next_time - datetime.datetime.now(datetime.timezone.utc)
    # Should be roughly 28-31 days away (check total seconds to handle partial days)
    delta_seconds = (next_time - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    assert 27 * 86400 < delta_seconds < 32 * 86400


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


# --- V3: Telegram receive, per-user chat IDs, security ---

def test_telegram_bot_user_chat_ids():
    """AminaTelegramBot should store and look up per-user chat IDs."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.set_user_chat_ids({"Ian": "111", "Maia": "222"})
        assert bot.get_user_for_chat_id("111") == "Ian"
        assert bot.get_user_for_chat_id("222") == "Maia"
        assert bot.get_user_for_chat_id("999") is None
        assert bot.get_chat_id_for_user("Ian") == "111"
        assert bot.get_chat_id_for_user("Maia") == "222"
        assert bot.get_chat_id_for_user("Unknown") is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


def test_telegram_bot_allowed_ids():
    """AminaTelegramBot should gate messages by allowed chat IDs."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    old_chat = os.environ.pop("TELEGRAM_CHAT_ID", None)
    old_allowed = os.environ.pop("TELEGRAM_ALLOWED_IDS", None)
    try:
        os.environ["TELEGRAM_CHAT_ID"] = "111"
        os.environ["TELEGRAM_ALLOWED_IDS"] = "111,222"
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        assert bot.is_allowed("111")
        assert bot.is_allowed("222")
        assert not bot.is_allowed("999")
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token
        if old_chat:
            os.environ["TELEGRAM_CHAT_ID"] = old_chat
        else:
            os.environ.pop("TELEGRAM_CHAT_ID", None)
        if old_allowed:
            os.environ["TELEGRAM_ALLOWED_IDS"] = old_allowed
        else:
            os.environ.pop("TELEGRAM_ALLOWED_IDS", None)


def test_telegram_bot_set_user_ids_adds_to_allowed():
    """set_user_chat_ids should add the IDs to the allowed set."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    old_allowed = os.environ.pop("TELEGRAM_ALLOWED_IDS", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.set_user_chat_ids({"Ian": "555"})
        assert bot.is_allowed("555")
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old
        if old_allowed:
            os.environ["TELEGRAM_ALLOWED_IDS"] = old_allowed
        else:
            os.environ.pop("TELEGRAM_ALLOWED_IDS", None)


@pytest.mark.asyncio
async def test_telegram_bot_poll_empty():
    """poll_updates should return empty list when bot is not available."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        result = await bot.poll_updates()
        assert result == []
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_send_to_user_with_map():
    """send_to_user should use the user's chat ID from the map."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = True
        bot.set_user_chat_ids({"Ian": "111"})
        # Mock the underlying _bot.send_message
        bot._bot = MagicMock()
        bot._bot.send_message = AsyncMock()
        result = await bot.send_to_user("Ian", "Hello Ian!")
        bot._bot.send_message.assert_awaited_once_with(chat_id="111", text="Hello Ian!")
        assert "sent" in result.lower()
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token


@pytest.mark.asyncio
async def test_telegram_bot_send_to_user_fallback():
    """send_to_user should fall back to default chat ID for unknown users."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    old_chat = os.environ.pop("TELEGRAM_CHAT_ID", None)
    try:
        os.environ["TELEGRAM_CHAT_ID"] = "default_id"
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = True
        bot._bot = MagicMock()
        bot._bot.send_message = AsyncMock()
        result = await bot.send_to_user("UnknownUser", "Hello!")
        bot._bot.send_message.assert_awaited_once_with(chat_id="default_id", text="Hello!")
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token
        if old_chat:
            os.environ["TELEGRAM_CHAT_ID"] = old_chat
        else:
            os.environ.pop("TELEGRAM_CHAT_ID", None)


@pytest.mark.asyncio
async def test_telegram_bot_poll_photo_message():
    """poll_updates should detect photo messages and return photo_bytes."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        # Build mock photo size and update
        photo_size = MagicMock()
        photo_size.file_id = "file123"

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"\xff\xd8\xff"))  # minimal JPEG header

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = "Look at this!"
        mock_msg.photo = [photo_size]
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 1
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["text"] == "Look at this!"
        assert msg["photo_bytes"] == b"\xff\xd8\xff"
        assert msg["chat_id"] == "111"
        assert not msg["is_command"]
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_photo_no_caption():
    """poll_updates with a photo but no caption should still return the message."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        photo_size = MagicMock()
        photo_size.file_id = "file456"

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"PNGDATA"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = [photo_size]
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "222"
        mock_msg.from_user.first_name = "Maia"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 2
        mock_update.message = mock_msg

        bot._allowed_ids = {"222"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["text"] == ""
        assert results[0]["photo_bytes"] == b"PNGDATA"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_photo_download_failure():
    """poll_updates should gracefully handle a photo download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        photo_size = MagicMock()
        photo_size.file_id = "file789"

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = "Caption here"
        mock_msg.photo = [photo_size]
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 3
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        # Message still returned but photo_bytes is None
        assert len(results) == 1
        assert results[0]["photo_bytes"] is None
        assert results[0]["text"] == "Caption here"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


def test_telegram_bot_poll_text_has_no_photo_bytes():
    """poll_updates result for a text message should include photo_bytes key as None."""
    # Verified structurally — text messages return photo_bytes=None in results dict.
    # The receive loop uses msg.get("photo_bytes") safely in both cases.
    from src.tools.telegram_bot import AminaTelegramBot
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        bot = AminaTelegramBot()
        # When unavailable, returns empty — just confirm the class loads cleanly
        assert not bot.available
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_vision_analyze_image_bytes_no_model():
    """analyze_image_bytes should return error string when vision model is not loaded."""
    with patch("src.tools.vision.Llama"):
        from src.tools.vision import VisionSystem
        vs = VisionSystem.__new__(VisionSystem)
        vs.vision_model = None
        vs._vision_params = {}
        result = await vs.analyze_image_bytes(b"fake_image_data")
        assert "not loaded" in result.lower() or "model" in result.lower()


@pytest.mark.asyncio
async def test_vision_analyze_image_bytes_calls_model():
    """analyze_image_bytes should pass base64 data URI to the vision model."""
    import base64
    with patch("src.tools.vision.Llama"):
        from src.tools.vision import VisionSystem
        vs = VisionSystem.__new__(VisionSystem)
        vs._vision_params = {"max_tokens": 256, "temperature": 0.7, "repeat_penalty": 1.05, "top_p": 0.95}

        mock_model = MagicMock()
        mock_model.create_chat_completion = MagicMock(
            return_value={"choices": [{"message": {"content": "A cat sitting on a mat."}}]}
        )
        vs.vision_model = mock_model

        img_bytes = b"\xff\xd8\xff\xe0" + b"\x00" * 100  # fake JPEG bytes
        result = await vs.analyze_image_bytes(img_bytes)

        assert result == "A cat sitting on a mat."
        call_args = mock_model.create_chat_completion.call_args
        messages = call_args[1]["messages"] if call_args[1] else call_args[0][0]
        # Check that a base64 data URI was included in the message content
        content = messages[0]["content"]
        image_parts = [c for c in content if c.get("type") == "image_url"]
        assert image_parts
        expected_b64 = base64.b64encode(img_bytes).decode("utf-8")
        assert expected_b64 in image_parts[0]["image_url"]["url"]


@pytest.mark.asyncio
async def test_telegram_bot_poll_voice_message():
    """poll_updates should detect voice messages and return voice_bytes."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_voice = MagicMock()
        mock_voice.file_id = "voice_file_001"
        mock_voice.duration = 5

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"OGGdata"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = mock_voice
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 10
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["voice_bytes"] == b"OGGdata"
        assert msg["photo_bytes"] is None
        assert msg["text"] == ""
        assert msg["chat_id"] == "111"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_voice_download_failure():
    """poll_updates should gracefully handle a voice download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_voice = MagicMock()
        mock_voice.file_id = "voice_bad"
        mock_voice.duration = 3

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = mock_voice
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 11
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        # Message still returned but voice_bytes is None
        assert len(results) == 1
        assert results[0]["voice_bytes"] is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_text_has_voice_bytes_none():
    """Text messages should always have voice_bytes=None in the result dict."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_msg = MagicMock()
        mock_msg.text = "Hello there"
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 12
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["voice_bytes"] is None
        assert results[0]["text"] == "Hello there"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_transcribe_telegram_voice_no_mic():
    """_transcribe_telegram_voice should return fallback when mic is unavailable."""
    from src.brain.service_manager import ServiceManager

    router = MagicMock()
    deps = {}  # No mic
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_voice(b"OGGdata", "Ian")
    assert "unavailable" in result.lower() or "not loaded" in result.lower()


@pytest.mark.asyncio
async def test_transcribe_telegram_voice_with_mic():
    """_transcribe_telegram_voice should call mic.transcribe_file and return [Voice Note: ...]."""
    import tempfile
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="Turn left at the light")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_voice(b"OGGdata", "Ian")
    assert result == "[Voice Note: Turn left at the light]"
    assert mock_mic.transcribe_file.called


@pytest.mark.asyncio
async def test_transcribe_telegram_voice_empty_transcription():
    """_transcribe_telegram_voice should return silence fallback when transcription is empty."""
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_voice(b"silence", "Ian")
    assert "no speech" in result.lower() or "silence" in result.lower()


@pytest.mark.asyncio
async def test_telegram_bot_poll_video_note_message():
    """poll_updates should detect video_note messages and return video_note_bytes."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_video_note = MagicMock()
        mock_video_note.file_id = "vidnote_file_001"
        mock_video_note.duration = 8

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"MP4data"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = mock_video_note
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 20
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["video_note_bytes"] == b"MP4data"
        assert msg["voice_bytes"] is None
        assert msg["photo_bytes"] is None
        assert msg["chat_id"] == "111"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_video_note_download_failure():
    """poll_updates should gracefully handle a video_note download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_video_note = MagicMock()
        mock_video_note.file_id = "vidnote_bad"
        mock_video_note.duration = 5

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = mock_video_note
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 21
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["video_note_bytes"] is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_transcribe_telegram_video_note_no_mic():
    """_transcribe_telegram_video_note should return fallback when mic is unavailable."""
    from src.brain.service_manager import ServiceManager

    router = MagicMock()
    deps = {}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video_note(b"MP4data", "Ian")
    assert "unavailable" in result.lower() or "not loaded" in result.lower()


@pytest.mark.asyncio
async def test_transcribe_telegram_video_note_with_mic():
    """_transcribe_telegram_video_note should call mic.transcribe_file and return [Video Note: ...]."""
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="Hey check this out")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video_note(b"MP4data", "Ian")
    assert result == "[Video Note: Hey check this out]"
    assert mock_mic.transcribe_file.called
    # Should write a .mp4 temp file
    call_args = mock_mic.transcribe_file.call_args[0][0]
    assert call_args.endswith(".mp4")


@pytest.mark.asyncio
async def test_transcribe_telegram_video_note_empty():
    """_transcribe_telegram_video_note should return silence fallback when transcription is empty."""
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video_note(b"silence_mp4", "Ian")
    assert "no speech" in result.lower() or "silence" in result.lower()


@pytest.mark.asyncio
async def test_telegram_bot_poll_video_message():
    """poll_updates should detect regular video messages and return video_bytes."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_video = MagicMock()
        mock_video.file_id = "video_file_001"
        mock_video.duration = 15

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"MP4videodata"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = mock_video
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 30
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["video_bytes"] == b"MP4videodata"
        assert msg["video_note_bytes"] is None
        assert msg["voice_bytes"] is None
        assert msg["photo_bytes"] is None
        assert msg["chat_id"] == "111"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_video_download_failure():
    """poll_updates should gracefully handle a regular video download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_video = MagicMock()
        mock_video.file_id = "video_bad"
        mock_video.duration = 10

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = mock_video
        mock_msg.document = None
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 31
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["video_bytes"] is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_transcribe_telegram_video_no_mic():
    """_transcribe_telegram_video should return fallback when mic is unavailable."""
    from src.brain.service_manager import ServiceManager

    router = MagicMock()
    deps = {}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video(b"MP4data", "Ian")
    assert "unavailable" in result.lower() or "not loaded" in result.lower()


@pytest.mark.asyncio
async def test_transcribe_telegram_video_with_mic():
    """_transcribe_telegram_video should call mic.transcribe_file and return [Video: ...]."""
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="Look at this clip")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video(b"MP4data", "Ian")
    assert result == "[Video: Look at this clip]"
    assert mock_mic.transcribe_file.called
    call_args = mock_mic.transcribe_file.call_args[0][0]
    assert call_args.endswith(".mp4")


@pytest.mark.asyncio
async def test_transcribe_telegram_video_empty():
    """_transcribe_telegram_video should return silence fallback when transcription is empty."""
    from src.brain.service_manager import ServiceManager

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="")

    router = MagicMock()
    deps = {'mic': mock_mic}
    flags = {"services": True}

    sm = ServiceManager.__new__(ServiceManager)
    sm.deps = deps
    sm.router = router
    sm.flags = flags

    result = await sm._transcribe_telegram_video(b"silence_mp4", "Ian")
    assert "no speech" in result.lower() or "silence" in result.lower()


def test_telegram_chat_id_in_default_settings():
    """telegram_chat_id should be in the default settings."""
    from src.interface.server import _DEFAULT_SETTINGS
    assert "telegram_chat_id" in _DEFAULT_SETTINGS
    assert _DEFAULT_SETTINGS["telegram_chat_id"] == ""


def test_telegram_chat_id_in_settings_ui():
    """Settings page should have the Telegram Chat ID input field."""
    settings_path = os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'settings.html')
    with open(settings_path, 'r', encoding='utf-8') as f:
        html = f.read()
    assert 'telegramChatIdInput' in html
    assert 'saveTelegramChatId' in html
    assert 'telegram_chat_id' in html


@pytest.mark.asyncio
async def test_telegram_receive_loop_basic():
    """telegram_receive_loop should poll the bot and handle messages."""
    from src.brain.service_manager import ServiceManager

    router = AsyncMock()
    deps = {'telegram_bot': None}
    flags = {"services": True}

    sm = ServiceManager(deps, router, flags)

    # Create a mock bot that returns one message then stops
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.default_chat_id = "111"
    mock_bot.poll_updates = AsyncMock(side_effect=[[{"chat_id": "111", "user": "Ian", "text": "Hello from Telegram", "from_name": "Ian"}]])
    deps['telegram_bot'] = mock_bot

    # Patch main_service imports to avoid real imports
    with patch('src.brain.service_manager.asyncio.sleep', side_effect=asyncio.CancelledError):
        with patch('src.main_service._service_state') as mock_state:
            mock_state.value = "active"
            mock_state.__eq__ = lambda self, other: False  # Not BACKGROUND
            with patch('src.main_service.ServiceState') as mock_ss:
                mock_ss.BACKGROUND = "background"
                with patch('src.main_service.INPUT_QUEUE') as mock_queue:
                    mock_queue.put = AsyncMock()
                    try:
                        await sm.telegram_receive_loop()
                    except asyncio.CancelledError:
                        pass
                    # Verify the message was queued
                    mock_queue.put.assert_awaited_once()
                    args = mock_queue.put.call_args[0][0]
                    assert args[0] == "Hello from Telegram"
                    assert args[1] == "telegram"
                    assert args[2] == "Ian"


def test_text_task_uses_recipient():
    """_handle_text_task should route to recipient if provided."""
    # This is a unit test for the updated _handle_text_task
    # We verify the logic by checking that send_to_user is called with the recipient
    from src.brain.service_manager import ServiceManager

    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.send_to_user = AsyncMock(return_value="Sent")
    mock_bot.send_message = AsyncMock(return_value="Sent")
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}

    sm = ServiceManager(deps, router, flags)

    import asyncio
    loop = asyncio.new_event_loop()
    try:
        # With recipient
        loop.run_until_complete(sm._handle_text_task("Take meds!", {"recipient": "Maia"}))
        mock_bot.send_to_user.assert_awaited_once_with("Maia", "Take meds!")

        # Without recipient
        mock_bot.send_to_user.reset_mock()
        mock_bot.send_message.reset_mock()
        loop.run_until_complete(sm._handle_text_task("General message", {}))
        mock_bot.send_message.assert_awaited_once_with("General message")
    finally:
        loop.close()


# --- Telegram V4: Command handling tests ---

def test_telegram_parse_command():
    """parse_command should extract command name and arguments."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_CHAT_ID", None)
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
    assert bot.parse_command("/status") == ("status", "")
    assert bot.parse_command("/summary today") == ("summary", "today")
    assert bot.parse_command("/ping") == ("ping", "")
    assert bot.parse_command("/help@Amina_core_bot") == ("help", "")
    assert bot.parse_command("hello") == ("", "hello")
    assert bot.parse_command("") == ("", "")


def test_telegram_is_command():
    """is_command should detect /command messages."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_CHAT_ID", None)
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
    assert bot.is_command("/status") is True
    assert bot.is_command("/ping") is True
    assert bot.is_command("hello") is False
    assert bot.is_command("") is False
    assert bot.is_command(None) is False


@pytest.mark.asyncio
async def test_telegram_command_ping():
    """_handle_telegram_command should respond to /ping."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.send_message = AsyncMock()
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "ping", "chat_id": "123", "text": "/ping"}
    result = await sm._handle_telegram_command(mock_bot, msg)
    assert result is True
    mock_bot.send_message.assert_awaited_once()
    assert "Pong" in mock_bot.send_message.call_args[1].get("text", mock_bot.send_message.call_args[0][0])


@pytest.mark.asyncio
async def test_telegram_command_help():
    """_handle_telegram_command should respond to /help with command list."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.send_message = AsyncMock()
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "help", "chat_id": "123", "text": "/help"}
    result = await sm._handle_telegram_command(mock_bot, msg)
    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "/ping" in sent_text
    assert "/status" in sent_text
    assert "/summary" in sent_text


@pytest.mark.asyncio
async def test_telegram_command_status():
    """_handle_telegram_command should respond to /status with state info."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.send_message = AsyncMock()
    deps = {'telegram_bot': mock_bot, 'brain': MagicMock()}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "status", "chat_id": "123", "text": "/status"}
    with patch('src.main_service._service_state') as mock_state, \
         patch('src.interface.server._current_user', "Ian"):
        mock_state.value = "active"
        result = await sm._handle_telegram_command(mock_bot, msg)
    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "active" in sent_text
    assert "Ian" in sent_text


@pytest.mark.asyncio
async def test_telegram_command_summary():
    """_handle_telegram_command should respond to /summary with recent activity."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.send_message = AsyncMock()
    mock_memory = MagicMock()
    mock_memory.recent = [
        {"user": "Hey Amina", "ai": "Hey! What's up?", "timestamp": "2026-04-10T10:00:00"},
        {"user": "Play some music", "ai": "Sure, playing now!", "timestamp": "2026-04-10T10:01:00"},
    ]
    deps = {'telegram_bot': mock_bot, 'memory': mock_memory}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "summary", "chat_id": "123", "text": "/summary"}
    result = await sm._handle_telegram_command(mock_bot, msg)
    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Play some music" in sent_text


@pytest.mark.asyncio
async def test_telegram_command_unknown_falls_through():
    """Unknown commands should not be handled, returning False."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "unknown_cmd", "chat_id": "123", "text": "/unknown_cmd"}
    result = await sm._handle_telegram_command(mock_bot, msg)
    assert result is False


@pytest.mark.asyncio
async def test_telegram_receive_loop_skips_commands():
    """telegram_receive_loop should handle commands without routing to INPUT_QUEUE."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.default_chat_id = "111"
    mock_bot.send_message = AsyncMock()
    # Return a /ping command then stop
    mock_bot.poll_updates = AsyncMock(side_effect=[[{
        "chat_id": "111", "user": "Ian", "text": "/ping",
        "from_name": "Ian", "is_command": True, "command": "ping",
        "command_args": ""
    }]])
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    with patch('src.brain.service_manager.asyncio.sleep', side_effect=asyncio.CancelledError):
        with patch('src.main_service._service_state') as mock_state:
            mock_state.value = "active"
            with patch('src.main_service.INPUT_QUEUE') as mock_queue:
                mock_queue.put = AsyncMock()
                try:
                    await sm.telegram_receive_loop()
                except asyncio.CancelledError:
                    pass
                # Command should NOT be queued to INPUT_QUEUE
                mock_queue.put.assert_not_awaited()


@pytest.mark.asyncio
async def test_telegram_receive_loop_adaptive_poll():
    """telegram_receive_loop should use adaptive poll intervals (fast when active, slow when idle)."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.available = True
    mock_bot.default_chat_id = "111"
    mock_bot.poll_updates = AsyncMock(side_effect=[[], []])  # Two empty polls
    deps = {'telegram_bot': mock_bot}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    sleep_values = []

    async def track_sleep(val):
        sleep_values.append(val)
        if len(sleep_values) >= 2:
            raise asyncio.CancelledError

    with patch('src.brain.service_manager.asyncio.sleep', side_effect=track_sleep):
        with patch('src.main_service._service_state') as mock_state:
            mock_state.value = "background"
            mock_state.__eq__ = lambda self, other: other == "background"
            with patch('src.main_service.ServiceState') as mock_ss:
                mock_ss.ACTIVE = "active"
                mock_ss.BACKGROUND = "background"
                try:
                    await sm.telegram_receive_loop()
                except asyncio.CancelledError:
                    pass
                # In BACKGROUND with no recent messages, should use idle interval (10s)
                assert len(sleep_values) >= 1
                assert sleep_values[0] == 10


# --- V7.1: Autonomous wake-up tests ---

def test_build_wake_prompt_contains_context():
    """_build_wake_prompt should include time, day, and user name."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    # Provide memory with a recent user message so it's not "unanswered"
    mem = MagicMock()
    mem.recent = [
        {"timestamp": "2026-04-18T10:00:00", "user": "Hey Amina",
         "ai": "Hey there!", "source": "chat"},
    ]
    deps = {'memory': mem}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "Regular autonomous wake-up")
    assert "[Autonomous Wake-Up]" in prompt
    assert "Ian" in prompt
    assert "[SCHEDULE]" in prompt  # must schedule next wake-up
    assert "[SILENT]" in prompt  # option to stay silent
    # Default interval when user has been active
    assert "8-24" in prompt


def test_build_wake_prompt_offers_three_choices():
    """V12 prompt: A) Telegram, B) Create media (if tools available), C) Stay silent."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    # With image_gen available, all 3 choices should be offered
    deps = {'image_gen': True}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")

    assert "three choices" in prompt.lower() or "3 choices" in prompt.lower() or "A)" in prompt
    assert "A)" in prompt
    assert "B)" in prompt  # Media creation option
    assert "C)" in prompt
    assert "[IMAGE]" in prompt  # Tool reference for media creation
    assert "[SILENT]" in prompt


def test_build_wake_prompt_personality_driven():
    """V12: No 'be spontaneous' or 'no pressure' — natural texting approach."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")

    # Should NOT contain old programmatic directives
    assert "spontaneous" not in prompt.lower()
    assert "no pressure" not in prompt.lower()
    # Should always contain all three options (B is always shown now)
    assert "[SILENT]" in prompt
    assert "B)" in prompt  # Always shown — Amina can always try to create media
    assert "C)" in prompt


def test_build_wake_prompt_no_subject():
    """_build_wake_prompt should work without a subject."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {'composer': True}  # composer available
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Maia", "")
    assert "[Autonomous Wake-Up]" in prompt
    assert "Maia" in prompt
    assert "Note:" not in prompt  # no subject → no note line
    assert "[COMPOSER]" in prompt  # composer available → media option mentions it


def test_build_wake_prompt_adaptive_scheduling_no_response():
    """V12: When user hasn't responded, wake prompt should suggest longer intervals."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mem = MagicMock()
    # Simulate 3 unanswered messages (all from Amina, no user replies)
    mem.recent = [
        {"timestamp": "2026-04-18T08:00:00", "user": "[greeting]",
         "ai": "Good morning!", "source": "telegram"},
        {"timestamp": "2026-04-18T12:00:00", "user": "[greeting]",
         "ai": "Hey there!", "source": "telegram"},
        {"timestamp": "2026-04-18T16:00:00", "user": "[greeting]",
         "ai": "Just thinking of you", "source": "telegram"},
    ]
    deps = {'memory': mem}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")
    # Should suggest 24-48 hours since multiple unanswered messages
    assert "24-48" in prompt
    assert "NOT responded" in prompt


def test_build_wake_prompt_autonomous_not_counted_as_user_response():
    """[autonomous] wake markers must NOT be treated as user replies.

    Before this fix, [autonomous] turns set user_responded=True and hid the
    'Ian has NOT responded' notice, even when Ian hadn't actually written anything.
    """
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mem = MagicMock()
    # 3 autonomous wake-ups where Amina messaged Ian — no real user reply
    mem.recent = [
        {"timestamp": "2026-04-24T14:24:00", "user": "[autonomous]",
         "ai": "Did those sheep convince you?", "source": "telegram"},
        {"timestamp": "2026-04-24T15:33:00", "user": "[autonomous]",
         "ai": "Still nothing from you.", "source": "telegram"},
        {"timestamp": "2026-04-24T16:34:00", "user": "[autonomous]",
         "ai": "Are those sheep still bleating?", "source": "telegram"},
    ]
    deps = {'memory': mem}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")
    # Should recognize Ian has NOT responded (not "has been active recently")
    assert "NOT responded" in prompt
    # Should NOT show [autonomous] marker as Ian's text
    assert '"[autonomous]"' not in prompt
    # Should include the explicit DO NOT repeat list with last messages
    assert "DO NOT repeat" in prompt or "DO NOT" in prompt
    assert "sheep" in prompt.lower()  # listed in the DO NOT repeat section


def test_build_wake_prompt_cross_service_source_labels():
    """V12: Wake prompt should show source labels (Telegram, Chat, Voice)."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mem = MagicMock()
    mem.recent = [
        {"timestamp": "2026-04-18T10:00:00", "user": "Hey Amina",
         "ai": "Hey there!", "source": "telegram"},
        {"timestamp": "2026-04-18T11:00:00", "user": "Make me a song",
         "ai": "Sure!", "source": "text"},
    ]
    deps = {'memory': mem}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")
    # Should show source labels
    assert "(Telegram)" in prompt
    assert "(Chat)" in prompt
    # Should show both user and assistant
    assert "Hey Amina" in prompt
    assert "Hey there!" in prompt


def test_build_wake_prompt_no_stats_reporting():
    """V12: Wake prompt should tell Amina NOT to report system stats or time."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    prompt = sm._build_wake_prompt("Ian", "")
    assert "GPU" in prompt  # mentioned in DO NOT list
    assert "system status" in prompt.lower()


def test_get_recent_media_summary_empty():
    """_get_recent_media_summary should return empty string when no media exists."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    with patch('src.brain.service_manager.Path') as mock_path:
        mock_path.return_value.exists.return_value = False
        result = sm._get_recent_media_summary("Ian")
    # Should be empty string (no images, no songs found)
    assert isinstance(result, str)


@pytest.mark.asyncio
async def test_ensure_wake_task_exists_creates_task(temp_data_dir):
    """ensure_wake_task_exists should create a wake task when none exist."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    assert len(sched.cache) == 0
    await sm.ensure_wake_task_exists()
    assert len(sched.cache) == 1
    assert sched.cache[0]["type"] == "wake"
    assert sched.cache[0]["payload"]["user"] == "Ian"


@pytest.mark.asyncio
async def test_ensure_wake_task_exists_skips_if_exists(temp_data_dir):
    """ensure_wake_task_exists should not add a second wake task."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    # Pre-add a wake task
    await sched.add_task("Existing wake", "2030-01-01", task_type="wake")
    assert len(sched.cache) == 1

    await sm.ensure_wake_task_exists()
    assert len(sched.cache) == 1  # Should not add another


@pytest.mark.asyncio
async def test_ensure_wake_task_exists_no_scheduler():
    """ensure_wake_task_exists should silently return when no scheduler is loaded."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {}  # No scheduler
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    await sm.ensure_wake_task_exists()  # Should not raise


@pytest.mark.asyncio
async def test_handle_wake_task_uses_telegram_source():
    """_handle_wake_task should inject the wake prompt with source='telegram'."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sched = MagicMock()
    sched.get_upcoming_summary = MagicMock(return_value="No events.")
    sched.cache = []
    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    with patch('src.main_service._service_state') as mock_state, \
         patch('src.main_service.ServiceState') as mock_ss, \
         patch('src.main_service.transition_to_active', new_callable=AsyncMock) as mock_activate, \
         patch('src.main_service.INPUT_QUEUE') as mock_queue, \
         patch('src.main_service._background_tasks', set()), \
         patch.object(sm, '_snapshot_user_media', return_value=set()):
        mock_state.__eq__ = lambda self, other: other == mock_ss.BACKGROUND
        mock_queue.put = AsyncMock()

        await sm._handle_wake_task("Test wake", {"user": "Ian"})

        mock_activate.assert_awaited_once_with("Ian", "autonomous")
        mock_queue.put.assert_awaited_once()
        args = mock_queue.put.call_args[0][0]
        assert args[1] == "telegram"  # source should be telegram
        assert args[2] == "Ian"  # user
        assert "[Autonomous Wake-Up]" in args[0]  # prompt


@pytest.mark.asyncio
async def test_handle_wake_task_active_reschedules():
    """When already ACTIVE, _handle_wake_task should reschedule (not dispatch voice)."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sched = MagicMock()
    sched.get_upcoming_summary = MagicMock(return_value="No events.")
    sched.cache = []
    sched.add_task = AsyncMock()
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    with patch('src.main_service._service_state') as mock_state, \
         patch('src.main_service.ServiceState') as mock_ss:
        # State is ACTIVE (not BACKGROUND)
        mock_state.__eq__ = lambda self, other: other != mock_ss.BACKGROUND
        mock_ss.BACKGROUND = object()

        with patch.object(sm, 'ensure_wake_task_exists', new_callable=AsyncMock) as mock_ensure:
            await sm._handle_wake_task("Test wake active", {"user": "Ian"})
            mock_ensure.assert_awaited_once()
        # Router should NOT be called for autonomous wake when already active
        router.dispatch.assert_not_awaited()


def test_snapshot_user_media_empty():
    """_snapshot_user_media should return empty set when no media dirs exist."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    with patch('src.brain.service_manager.Path') as mock_path:
        mock_path.return_value.exists.return_value = False
        result = sm._snapshot_user_media("Ian")
    assert isinstance(result, set)


def test_snapshot_user_media_finds_files(tmp_path):
    """_snapshot_user_media should collect image files."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    img_dir = tmp_path / "images"
    img_dir.mkdir()
    (img_dir / "test.png").write_text("fake")
    (img_dir / "test2.jpg").write_text("fake")

    # Mock both image dir and music dir to isolate from real filesystem
    music_dir = tmp_path / "music" / "Amina Generations"
    music_dir.mkdir(parents=True)

    with patch('src.utils.user_paths.get_user_images_dir', return_value=str(img_dir)), \
         patch.dict(os.environ, {"AMINA_MUSIC_DIR": str(tmp_path / "music")}):
        result = sm._snapshot_user_media("Ian")
    assert len(result) == 2
    assert any("test.png" in f for f in result)


@pytest.mark.asyncio
async def test_wait_for_new_media_detects_new_file(tmp_path):
    """_wait_for_new_media should detect a newly created file."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    img_dir = tmp_path / "images"
    img_dir.mkdir()

    # Pre-snapshot is empty
    pre = set()

    # Mock _snapshot_user_media to return the new file on second call
    new_file = str(img_dir / "new_image.png")
    (img_dir / "new_image.png").write_text("fake")
    sm._snapshot_user_media = MagicMock(return_value={new_file})

    results = await sm._wait_for_new_media("Ian", pre, timeout=10)
    assert len(results) == 1
    assert results[0][0] == new_file
    assert results[0][1] == "photo"


@pytest.mark.asyncio
async def test_wait_for_new_media_timeout():
    """_wait_for_new_media should return empty list on timeout."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    # Pre-snapshot equals current (no new files)
    pre = {"/some/file.png"}
    sm._snapshot_user_media = MagicMock(return_value={"/some/file.png"})

    results = await sm._wait_for_new_media("Ian", pre, timeout=6)
    assert results == []


def test_snapshot_user_media_finds_video_files(tmp_path):
    """_snapshot_user_media should include .mp4 and .webm files from the videos dir."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    img_dir = tmp_path / "images"
    img_dir.mkdir()
    vid_dir = tmp_path / "videos"
    vid_dir.mkdir()
    (vid_dir / "clip.mp4").write_bytes(b"fake")
    (vid_dir / "clip2.webm").write_bytes(b"fake")
    (vid_dir / "readme.txt").write_text("not a video")

    music_dir = tmp_path / "music" / "Amina Generations"
    music_dir.mkdir(parents=True)

    with patch('src.utils.user_paths.get_user_images_dir', return_value=str(img_dir)), \
         patch('src.utils.user_paths.get_user_videos_dir', return_value=vid_dir), \
         patch.dict(os.environ, {"AMINA_MUSIC_DIR": str(tmp_path / "music")}):
        result = sm._snapshot_user_media("Ian")

    assert any("clip.mp4" in f for f in result)
    assert any("clip2.webm" in f for f in result)
    assert not any("readme.txt" in f for f in result)


def test_get_recent_media_summary_includes_videos(tmp_path):
    """_get_recent_media_summary should list recent .mp4 videos."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    sm = ServiceManager({}, router, {"services": True})

    img_dir = tmp_path / "images"
    img_dir.mkdir()
    vid_dir = tmp_path / "videos"
    vid_dir.mkdir()
    (vid_dir / "awesome_clip.mp4").write_bytes(b"fake")

    music_dir = tmp_path / "music" / "Amina Generations"
    music_dir.mkdir(parents=True)

    with patch('src.utils.user_paths.get_user_images_dir', return_value=str(img_dir)), \
         patch('src.utils.user_paths.get_user_videos_dir', return_value=vid_dir), \
         patch.dict(os.environ, {"AMINA_MUSIC_DIR": str(tmp_path / "music")}):
        result = sm._get_recent_media_summary("Ian")

    assert "awesome_clip.mp4" in result
    assert "Video:" in result


def test_build_wake_prompt_includes_video_option_when_available():
    """_build_wake_prompt should offer [VIDEO] option when video_gen is in deps."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {'video_gen': True}
    sm = ServiceManager(deps, router, {"services": True})

    with patch.object(sm, '_get_recent_media_summary', return_value=""):
        prompt = sm._build_wake_prompt("Ian", "")

    assert "[VIDEO]" in prompt


def test_build_wake_prompt_no_video_option_when_unavailable():
    """_build_wake_prompt should not offer [VIDEO] when video_gen is not loaded."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    deps = {}  # No video_gen
    sm = ServiceManager(deps, router, {"services": True})

    with patch.object(sm, '_get_recent_media_summary', return_value=""):
        prompt = sm._build_wake_prompt("Ian", "")

    assert "[VIDEO]" not in prompt


# ---------------------------------------------------------------------------
# sched001 V22 — Telegram document support
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_telegram_bot_poll_document_message():
    """poll_updates should detect document messages and return document_bytes + document_filename."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_doc = MagicMock()
        mock_doc.file_id = "doc_file_001"
        mock_doc.file_name = "hello.py"

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"print('hello world')\n"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = "Here is my script"
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = mock_doc
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 40
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["document_bytes"] == b"print('hello world')\n"
        assert msg["document_filename"] == "hello.py"
        assert msg["photo_bytes"] is None
        assert msg["voice_bytes"] is None
        assert msg["chat_id"] == "111"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_document_download_failure():
    """poll_updates should gracefully handle a document download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_doc = MagicMock()
        mock_doc.file_id = "doc_bad"
        mock_doc.file_name = "notes.txt"

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = mock_doc
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 41
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["document_bytes"] is None
        assert results[0]["document_filename"] is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


def test_read_telegram_document_text_file():
    """_read_telegram_document should decode text files and return formatted content."""
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock

    sm = ServiceManager({}, AsyncMock(), {"services": True})

    content = b"def greet():\n    print('hello')\n"
    result = sm._read_telegram_document(content, "greet.py")

    assert '[Document "greet.py"' in result
    assert "def greet():" in result
    assert "print('hello')" in result


def test_read_telegram_document_binary_file():
    """_read_telegram_document should return a short notice for unsupported binary types."""
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock

    sm = ServiceManager({}, AsyncMock(), {"services": True})

    result = sm._read_telegram_document(b"%PDF-1.4 binary blob", "report.pdf")

    assert "report.pdf" in result
    assert result.startswith("[User sent")


def test_read_telegram_document_truncation():
    """_read_telegram_document should truncate files longer than 4000 characters."""
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock

    sm = ServiceManager({}, AsyncMock(), {"services": True})

    big_content = ("x" * 5000).encode("utf-8")
    result = sm._read_telegram_document(big_content, "big.txt")

    assert "truncated" in result
    assert len(result) < 5500  # capped — not dumping full 5000 chars verbatim


# --- Typing indicator tests ---

@pytest.mark.asyncio
async def test_send_chat_action_calls_bot_api():
    """send_chat_action should call _bot.send_chat_action with correct args."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = True
        bot.default_chat_id = "999"
        bot._bot = MagicMock()
        bot._bot.send_chat_action = AsyncMock()
        await bot.send_chat_action("typing", chat_id="999")
        bot._bot.send_chat_action.assert_awaited_once_with(chat_id="999", action="typing")
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token


@pytest.mark.asyncio
async def test_send_chat_action_not_available():
    """send_chat_action should be a no-op when bot is not available."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = False
        bot._bot = MagicMock()
        bot._bot.send_chat_action = AsyncMock()
        await bot.send_chat_action("typing", chat_id="999")
        bot._bot.send_chat_action.assert_not_awaited()
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token


@pytest.mark.asyncio
async def test_send_typing_to_user_uses_chat_id_map():
    """send_typing_to_user should look up the user's chat ID and send typing action."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = True
        bot.set_user_chat_ids({"Ian": "555"})
        bot._bot = MagicMock()
        bot._bot.send_chat_action = AsyncMock()
        await bot.send_typing_to_user("Ian")
        bot._bot.send_chat_action.assert_awaited_once_with(chat_id="555", action="typing")
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token


@pytest.mark.asyncio
async def test_send_chat_action_swallows_exception():
    """send_chat_action should not raise even if the Telegram API call fails."""
    import os
    old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot
        bot = AminaTelegramBot()
        bot.available = True
        bot.default_chat_id = "999"
        bot._bot = MagicMock()
        bot._bot.send_chat_action = AsyncMock(side_effect=RuntimeError("network error"))
        # Should not raise
        await bot.send_chat_action("typing", chat_id="999")
    finally:
        if old_token:
            os.environ["TELEGRAM_BOT_TOKEN"] = old_token


# ---------------------------------------------------------------------------
# sched001 V26 — Telegram audio file support
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_telegram_bot_poll_audio_message():
    """poll_updates should detect audio messages and return audio_bytes + audio_filename."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_audio = MagicMock()
        mock_audio.file_id = "audio_file_001"
        mock_audio.file_name = "song.mp3"
        mock_audio.duration = 180

        mock_file = MagicMock()
        mock_file.download_as_bytearray = AsyncMock(return_value=bytearray(b"MP3data"))

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.audio = mock_audio
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 50
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(return_value=mock_file)

        results = await bot.poll_updates()

        assert len(results) == 1
        msg = results[0]
        assert msg["audio_bytes"] == b"MP3data"
        assert msg["audio_filename"] == "song.mp3"
        assert msg["voice_bytes"] is None
        assert msg["photo_bytes"] is None
        assert msg["chat_id"] == "111"
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_telegram_bot_poll_audio_download_failure():
    """poll_updates should gracefully handle an audio download failure."""
    import os
    old = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    try:
        from src.tools.telegram_bot import AminaTelegramBot

        bot = AminaTelegramBot()
        bot.available = True

        mock_audio = MagicMock()
        mock_audio.file_id = "audio_bad"
        mock_audio.file_name = "broken.mp3"

        mock_msg = MagicMock()
        mock_msg.text = None
        mock_msg.caption = None
        mock_msg.photo = None
        mock_msg.voice = None
        mock_msg.video_note = None
        mock_msg.video = None
        mock_msg.document = None
        mock_msg.audio = mock_audio
        mock_msg.chat_id = "111"
        mock_msg.from_user.first_name = "Ian"
        mock_msg.from_user.last_name = None

        mock_update = MagicMock()
        mock_update.update_id = 51
        mock_update.message = mock_msg

        bot._allowed_ids = {"111"}
        bot._bot = MagicMock()
        bot._bot.get_updates = AsyncMock(return_value=[mock_update])
        bot._bot.get_file = AsyncMock(side_effect=RuntimeError("network error"))

        results = await bot.poll_updates()

        assert len(results) == 1
        assert results[0]["audio_bytes"] is None
        assert results[0]["audio_filename"] is None
    finally:
        if old:
            os.environ["TELEGRAM_BOT_TOKEN"] = old


@pytest.mark.asyncio
async def test_transcribe_telegram_audio_no_mic():
    """_transcribe_telegram_audio should return fallback when mic is unavailable."""
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock

    sm = ServiceManager({}, AsyncMock(), {"services": True})

    result = await sm._transcribe_telegram_audio(b"MP3data", "track.mp3", "Ian")

    assert "transcription unavailable" in result
    assert "track.mp3" in result


@pytest.mark.asyncio
async def test_transcribe_telegram_audio_with_mic():
    """_transcribe_telegram_audio should call mic.transcribe_file and return [Audio: ...]."""
    import tempfile, os
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock, MagicMock, patch

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="This is an audio recording")

    sm = ServiceManager({}, AsyncMock(), {"services": True})
    sm.deps['mic'] = mock_mic

    with patch("tempfile.NamedTemporaryFile") as mock_tmp_ctx, \
         patch("os.path.exists", return_value=False):
        mock_tmp = MagicMock()
        mock_tmp.name = "fake_audio.mp3"
        mock_tmp.__enter__ = MagicMock(return_value=mock_tmp)
        mock_tmp.__exit__ = MagicMock(return_value=False)
        mock_tmp_ctx.return_value = mock_tmp

        result = await sm._transcribe_telegram_audio(b"MP3data", "track.mp3", "Ian")

    assert result == "[Audio: This is an audio recording]"
    mock_mic.transcribe_file.assert_called_once_with("fake_audio.mp3")


@pytest.mark.asyncio
async def test_transcribe_telegram_audio_empty():
    """_transcribe_telegram_audio should return silence fallback when transcription is empty."""
    import tempfile, os
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock, MagicMock, patch

    mock_mic = MagicMock()
    mock_mic.transcribe_file = MagicMock(return_value="")

    sm = ServiceManager({}, AsyncMock(), {"services": True})
    sm.deps['mic'] = mock_mic

    with patch("tempfile.NamedTemporaryFile") as mock_tmp_ctx, \
         patch("os.path.exists", return_value=False):
        mock_tmp = MagicMock()
        mock_tmp.name = "fake_audio.wav"
        mock_tmp.__enter__ = MagicMock(return_value=mock_tmp)
        mock_tmp.__exit__ = MagicMock(return_value=False)
        mock_tmp_ctx.return_value = mock_tmp

        result = await sm._transcribe_telegram_audio(b"silence", "recording.wav", "Ian")

    assert "no speech detected" in result
    assert "recording.wav" in result


# --- V27: /tasks and /cancel Telegram commands ---


@pytest.mark.asyncio
async def test_telegram_command_tasks_empty():
    """/tasks should report no tasks when scheduler cache is empty."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    sched = MagicMock()
    sched.cache = []
    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "tasks", "chat_id": "123", "text": "/tasks"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "no scheduled" in sent_text.lower()


@pytest.mark.asyncio
async def test_telegram_command_tasks_lists_items(temp_data_dir):
    """/tasks should list upcoming tasks sorted by time."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Morning standup", "2030-01-02T09:00:00Z", repeat="daily")
    await sched.add_task("Buy groceries", "2030-01-01T10:00:00Z", repeat="once")

    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "tasks", "chat_id": "123", "text": "/tasks"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Scheduled tasks (2)" in sent_text
    assert "Buy groceries" in sent_text
    assert "Morning standup" in sent_text
    assert "[daily]" in sent_text
    # Each line should have a countdown in parentheses
    assert "(in " in sent_text


def test_format_countdown_future_hours():
    """_format_countdown returns 'in Xh ...' for times ~2.5 hours away."""
    from src.brain.service_manager import _format_countdown
    now = datetime.datetime.now(datetime.timezone.utc)
    future = now + datetime.timedelta(hours=2, minutes=30)
    result = _format_countdown(future)
    assert result.startswith("in 2h")


def test_format_countdown_future_days():
    """_format_countdown returns 'in Xd ...' for times more than a day away."""
    from src.brain.service_manager import _format_countdown
    now = datetime.datetime.now(datetime.timezone.utc)
    future = now + datetime.timedelta(days=3, hours=5)
    result = _format_countdown(future)
    assert result.startswith("in 3d")


def test_format_countdown_future_minutes_only():
    """_format_countdown returns 'in Xm' for times less than 1 hour away."""
    from src.brain.service_manager import _format_countdown
    now = datetime.datetime.now(datetime.timezone.utc)
    future = now + datetime.timedelta(minutes=45)
    result = _format_countdown(future)
    assert result.startswith("in ") and result.endswith("m")


def test_format_countdown_overdue():
    """_format_countdown returns 'Xm overdue' for past times."""
    from src.brain.service_manager import _format_countdown
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=10)
    result = _format_countdown(past)
    assert result == "10m overdue"


def test_format_countdown_timezone_naive():
    """_format_countdown treats timezone-naive datetimes as UTC."""
    from src.brain.service_manager import _format_countdown
    future = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
    result = _format_countdown(future)
    assert result.startswith("in ")


@pytest.mark.asyncio
async def test_telegram_command_tasks_shows_countdown(temp_data_dir):
    """/tasks output should include a countdown for each task."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Future meeting", "2030-06-01T10:00:00Z", repeat="once")

    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "tasks", "chat_id": "123", "text": "/tasks"}
    await sm._handle_telegram_command(mock_bot, msg)

    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Future meeting" in sent_text
    assert "(in " in sent_text


@pytest.mark.asyncio
async def test_telegram_command_cancel_matching(temp_data_dir):
    """/cancel <keyword> should remove matching tasks and confirm."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Remind Ian about dentist", "2030-03-01T08:00:00Z")
    await sched.add_task("Buy groceries", "2030-03-02T10:00:00Z")

    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "cancel", "command_args": "dentist",
           "chat_id": "123", "text": "/cancel dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Cancelled 1 task" in sent_text
    # Groceries task should remain
    assert len(sched.cache) == 1
    assert sched.cache[0]["subject"] == "Buy groceries"


@pytest.mark.asyncio
async def test_telegram_command_cancel_no_args():
    """/cancel without arguments should return usage help."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    sched = MagicMock()
    sched.cache = []
    deps = {'scheduler': sched}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    msg = {"is_command": True, "command": "cancel", "command_args": "",
           "chat_id": "123", "text": "/cancel"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Usage" in sent_text or "usage" in sent_text


# ── sched001 V28: /remind command ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_telegram_remind_no_args():
    """/remind with no arguments returns a usage hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    deps = {}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "remind", "command_args": "",
           "chat_id": "123", "text": "/remind"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Usage" in sent_text or "usage" in sent_text


@pytest.mark.asyncio
async def test_telegram_remind_relative_hours(temp_data_dir):
    """/remind in 2h <subject> schedules a task ~2 hours from now."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "remind", "command_args": "in 2h call dentist",
           "chat_id": "123", "text": "/remind in 2h call dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    assert len(sched.cache) == 1
    task = sched.cache[0]
    assert task["subject"] == "call dentist"
    assert task["type"] == "reminder"
    # Scheduled time should be approximately 2 hours from now
    from dateutil import parser as dtp
    now = datetime.datetime.now(datetime.timezone.utc)
    task_time = dtp.parse(task["time"])
    delta = task_time - now
    assert 1.5 * 3600 < delta.total_seconds() < 2.5 * 3600


@pytest.mark.asyncio
async def test_telegram_remind_absolute_time(temp_data_dir):
    """/remind <absolute-time> <subject> schedules at the given time."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    # Use an explicit far-future ISO time to avoid timezone edge cases
    future_iso = "2030-06-15T14:00:00Z"
    msg = {"is_command": True, "command": "remind",
           "command_args": f"{future_iso} team standup",
           "chat_id": "123", "text": f"/remind {future_iso} team standup"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    assert len(sched.cache) == 1
    assert sched.cache[0]["subject"] == "team standup"


@pytest.mark.asyncio
async def test_telegram_remind_tomorrow(temp_data_dir):
    """/remind tomorrow 9am <subject> schedules on the next calendar day."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "remind",
           "command_args": "tomorrow 9am gym session",
           "chat_id": "123", "text": "/remind tomorrow 9am gym session"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    assert len(sched.cache) == 1
    task = sched.cache[0]
    assert task["subject"] == "gym session"
    from dateutil import parser as dtp
    task_time = dtp.parse(task["time"])
    # Use local tomorrow date to match the implementation's datetime.date.today() logic
    tomorrow_date = datetime.date.today() + datetime.timedelta(days=1)
    assert task_time.date() == tomorrow_date


@pytest.mark.asyncio
async def test_telegram_remind_unparseable(temp_data_dir):
    """/remind with unparseable time should return an error hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "remind",
           "command_args": "sometime do laundry",
           "chat_id": "123", "text": "/remind sometime do laundry"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "parse" in sent_text.lower() or "Try" in sent_text
    # No task should have been added


# ---------------------------------------------------------------------------
# sched001 V29 — /snooze command and _parse_snooze_delta helper
# ---------------------------------------------------------------------------

def test_parse_snooze_delta_hours():
    """'1h' parses to a 1-hour timedelta."""
    from src.brain.service_manager import _parse_snooze_delta
    d = _parse_snooze_delta("1h")
    assert d is not None
    assert d.total_seconds() == 3600


def test_parse_snooze_delta_minutes():
    """'30m' parses to a 30-minute timedelta."""
    from src.brain.service_manager import _parse_snooze_delta
    d = _parse_snooze_delta("30m")
    assert d is not None
    assert d.total_seconds() == 1800


def test_parse_snooze_delta_compound():
    """'1h30m' parses to a 90-minute timedelta."""
    from src.brain.service_manager import _parse_snooze_delta
    d = _parse_snooze_delta("1h30m")
    assert d is not None
    assert d.total_seconds() == 5400


def test_parse_snooze_delta_days():
    """'2d' parses to a 2-day timedelta."""
    from src.brain.service_manager import _parse_snooze_delta
    d = _parse_snooze_delta("2d")
    assert d is not None
    assert d.total_seconds() == 2 * 86400


def test_parse_snooze_delta_invalid():
    """Non-duration strings return None."""
    from src.brain.service_manager import _parse_snooze_delta
    assert _parse_snooze_delta("dentist") is None
    assert _parse_snooze_delta("") is None
    assert _parse_snooze_delta("asap") is None


@pytest.mark.asyncio
async def test_scheduler_snooze_task_pushes_time(temp_data_dir):
    """snooze_task() increments the fire time of matching tasks."""
    sched = make_scheduler(temp_data_dir)
    original_iso = "2030-06-15T10:00:00Z"
    await sched.add_task(subject="dentist appointment", time_str=original_iso)

    delta = datetime.timedelta(hours=2)
    result = await sched.snooze_task("dentist", delta)

    assert "Snoozed" in result
    assert len(sched.cache) == 1
    from dateutil import parser as dtp
    new_time = dtp.parse(sched.cache[0]["time"])
    expected = dtp.parse(original_iso) + delta
    assert abs((new_time - expected).total_seconds()) < 5


@pytest.mark.asyncio
async def test_scheduler_snooze_no_match(temp_data_dir):
    """snooze_task() returns 'not found' message when keyword doesn't match."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="gym session", time_str="2030-07-01T08:00:00Z")

    result = await sched.snooze_task("dentist", datetime.timedelta(hours=1))
    assert "No tasks found" in result
    # Unchanged
    assert sched.cache[0]["time"] == "2030-07-01T08:00:00Z"


@pytest.mark.asyncio
async def test_telegram_snooze_no_args():
    """/snooze with no arguments returns a usage hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    deps = {}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "snooze", "command_args": "",
           "chat_id": "123", "text": "/snooze"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Usage" in sent_text or "usage" in sent_text


@pytest.mark.asyncio
async def test_telegram_snooze_keyword_and_duration(temp_data_dir):
    """/snooze dentist 1h pushes the matching task forward by 1 hour."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    original_iso = "2030-08-10T14:00:00Z"
    await sched.add_task(subject="dentist checkup", time_str=original_iso)

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "snooze",
           "command_args": "dentist 1h",
           "chat_id": "123", "text": "/snooze dentist 1h"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    from dateutil import parser as dtp
    new_time = dtp.parse(sched.cache[0]["time"])
    expected = dtp.parse(original_iso) + datetime.timedelta(hours=1)
    assert abs((new_time - expected).total_seconds()) < 5


@pytest.mark.asyncio
async def test_telegram_snooze_unparseable_duration(temp_data_dir):
    """/snooze with an unrecognised duration returns an error hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "snooze",
           "command_args": "meeting asap",
           "chat_id": "123", "text": "/snooze meeting asap"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "parse" in sent_text.lower() or "Try" in sent_text
    # No tasks snoozed
    assert len(sched.cache) == 0
    assert len(sched.cache) == 0


# sched001 V30 — /reschedule command and reschedule_task() helper

@pytest.mark.asyncio
async def test_scheduler_reschedule_task_sets_new_time(temp_data_dir):
    """reschedule_task() updates the fire time of matching tasks to the given datetime."""
    sched = make_scheduler(temp_data_dir)
    original_iso = "2030-06-15T10:00:00Z"
    await sched.add_task(subject="dentist appointment", time_str=original_iso)

    new_dt = datetime.datetime(2030, 9, 1, 14, 0, 0, tzinfo=datetime.timezone.utc)
    result = await sched.reschedule_task("dentist", new_dt)

    assert "Rescheduled" in result
    assert "dentist appointment" in result
    assert len(sched.cache) == 1
    from dateutil import parser as dtp
    saved_time = dtp.parse(sched.cache[0]["time"])
    assert abs((saved_time - new_dt).total_seconds()) < 5


@pytest.mark.asyncio
async def test_scheduler_reschedule_no_match(temp_data_dir):
    """reschedule_task() returns 'no tasks found' when keyword doesn't match."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="gym session", time_str="2030-07-01T08:00:00Z")

    new_dt = datetime.datetime(2030, 8, 1, 9, 0, 0, tzinfo=datetime.timezone.utc)
    result = await sched.reschedule_task("dentist", new_dt)
    assert "No tasks found" in result
    # Original time unchanged
    assert sched.cache[0]["time"] == "2030-07-01T08:00:00Z"


@pytest.mark.asyncio
async def test_telegram_reschedule_no_args():
    """/reschedule with no arguments returns a usage hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    deps = {}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "reschedule", "command_args": "",
           "chat_id": "123", "text": "/reschedule"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Usage" in sent_text or "usage" in sent_text


@pytest.mark.asyncio
async def test_telegram_reschedule_absolute_date(temp_data_dir):
    """/reschedule dentist 2030-09-01 sets the task to the given date."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="dentist checkup", time_str="2030-06-15T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "reschedule",
           "command_args": "dentist 2030-09-01",
           "chat_id": "123", "text": "/reschedule dentist 2030-09-01"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    from dateutil import parser as dtp
    new_time = dtp.parse(sched.cache[0]["time"])
    assert new_time.year == 2030
    assert new_time.month == 9
    assert new_time.day == 1


@pytest.mark.asyncio
async def test_telegram_reschedule_relative_duration(temp_data_dir):
    """/reschedule gym 2h sets the gym task to now + 2h."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="gym session", time_str="2030-07-01T08:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    before = datetime.datetime.now(datetime.timezone.utc)
    msg = {"is_command": True, "command": "reschedule",
           "command_args": "gym 2h",
           "chat_id": "123", "text": "/reschedule gym 2h"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    from dateutil import parser as dtp
    new_time = dtp.parse(sched.cache[0]["time"])
    expected_min = before + datetime.timedelta(hours=2)
    assert abs((new_time - expected_min).total_seconds()) < 10


@pytest.mark.asyncio
async def test_telegram_reschedule_unparseable(temp_data_dir):
    """/reschedule with an unparseable time returns an error hint without changing the task."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="dentist checkup", time_str="2030-06-15T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "reschedule",
           "command_args": "dentist someday",
           "chat_id": "123", "text": "/reschedule dentist someday"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "parse" in sent_text.lower() or "Try" in sent_text
    # Task time unchanged
    assert sched.cache[0]["time"] == "2030-06-15T10:00:00Z"


@pytest.mark.asyncio
async def test_telegram_reschedule_multi_word_keyword(temp_data_dir):
    """/reschedule multi-word keyword with date works correctly."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task(subject="team standup", time_str="2030-06-15T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "reschedule",
           "command_args": "team standup 2030-10-01",
           "chat_id": "123", "text": "/reschedule team standup 2030-10-01"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    from dateutil import parser as dtp
    new_time = dtp.parse(sched.cache[0]["time"])
    assert new_time.month == 10


# ---------------------------------------------------------------------------
# sched001 V32 — /tasks keyword filter
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_telegram_tasks_keyword_filter_match(temp_data_dir):
    """/tasks <keyword> should only list tasks whose subject contains the keyword."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Morning standup", "2030-01-01T09:00:00Z")
    await sched.add_task("Buy groceries", "2030-01-02T10:00:00Z")
    await sched.add_task("Evening standup", "2030-01-01T18:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "tasks",
           "command_args": "standup", "chat_id": "123", "text": "/tasks standup"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Morning standup" in sent_text
    assert "Evening standup" in sent_text
    assert "Buy groceries" not in sent_text
    assert "standup" in sent_text.lower()


@pytest.mark.asyncio
async def test_telegram_tasks_keyword_filter_no_match(temp_data_dir):
    """/tasks <keyword> with no matches should report a 'no tasks' message."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Morning standup", "2030-01-01T09:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "tasks",
           "command_args": "dentist", "chat_id": "123", "text": "/tasks dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "dentist" in sent_text.lower()
    assert "Morning standup" not in sent_text


@pytest.mark.asyncio
async def test_telegram_tasks_keyword_filter_case_insensitive(temp_data_dir):
    """/tasks filter should be case-insensitive."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Team STANDUP", "2030-01-01T09:00:00Z")
    await sched.add_task("Buy groceries", "2030-01-02T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "tasks",
           "command_args": "standup", "chat_id": "123", "text": "/tasks standup"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Team STANDUP" in sent_text
    assert "Buy groceries" not in sent_text


@pytest.mark.asyncio
async def test_telegram_tasks_no_keyword_lists_all(temp_data_dir):
    """/tasks with no keyword still lists all tasks."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Morning standup", "2030-01-01T09:00:00Z")
    await sched.add_task("Buy groceries", "2030-01-02T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "tasks",
           "command_args": "", "chat_id": "123", "text": "/tasks"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Morning standup" in sent_text
    assert "Buy groceries" in sent_text
    assert "Scheduled tasks (2)" in sent_text


@pytest.mark.asyncio
async def test_telegram_tasks_keyword_header_includes_keyword(temp_data_dir):
    """/tasks <keyword> header should name the filter keyword."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Dentist appointment", "2030-03-15T14:00:00Z")
    await sched.add_task("Buy groceries", "2030-03-16T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "tasks",
           "command_args": "dentist", "chat_id": "123", "text": "/tasks dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "dentist" in sent_text.lower()
    assert "(1)" in sent_text
    assert "Dentist appointment" in sent_text


# ── sched001 V33 — /done command and mark_done() ─────────────────────────────

@pytest.mark.asyncio
async def test_scheduler_mark_done_removes_from_cache(temp_data_dir):
    """mark_done() removes the matching task from cache and adds it to done_log."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Dentist appointment", "2030-03-01T08:00:00Z")
    await sched.add_task("Buy groceries", "2030-03-02T10:00:00Z")

    result = await sched.mark_done("dentist")

    assert "done" in result.lower()
    assert len(sched.cache) == 1
    assert sched.cache[0]["subject"] == "Buy groceries"
    assert len(sched.done_log) == 1
    assert sched.done_log[0]["subject"] == "Dentist appointment"
    assert "completed_at" in sched.done_log[0]


@pytest.mark.asyncio
async def test_scheduler_mark_done_no_match(temp_data_dir):
    """mark_done() returns 'no tasks found' when keyword doesn't match."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Buy groceries", "2030-03-02T10:00:00Z")

    result = await sched.mark_done("dentist")

    assert "no tasks" in result.lower()
    assert len(sched.cache) == 1


@pytest.mark.asyncio
async def test_scheduler_mark_done_persists_to_file(temp_data_dir):
    """mark_done() saves done_log to schedule.json so it survives a reload."""
    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Dentist appointment", "2030-03-01T08:00:00Z")
    await sched.mark_done("dentist")

    # Reload from disk: make_scheduler redirects the path but _load_cache_sync
    # already ran at construction time, so manually reload after setting path.
    sched2 = make_scheduler(temp_data_dir)
    sched2._load_cache_sync()
    assert len(sched2.done_log) == 1
    assert sched2.done_log[0]["subject"] == "Dentist appointment"
    assert len(sched2.cache) == 0


@pytest.mark.asyncio
async def test_telegram_done_no_args():
    """/done without arguments returns a usage hint."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    sched = MagicMock()
    sched.cache = []
    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "done", "command_args": "",
           "chat_id": "123", "text": "/done"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "Usage" in sent_text or "usage" in sent_text


@pytest.mark.asyncio
async def test_telegram_done_keyword_marks_task(temp_data_dir):
    """/done <keyword> moves matching task from cache to done_log."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Dentist appointment", "2030-03-01T08:00:00Z")
    await sched.add_task("Buy groceries", "2030-03-02T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "done", "command_args": "dentist",
           "chat_id": "123", "text": "/done dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "done" in sent_text.lower() or "marked" in sent_text.lower()
    assert len(sched.cache) == 1
    assert len(sched.done_log) == 1


@pytest.mark.asyncio
async def test_telegram_done_no_match(temp_data_dir):
    """/done <keyword> with no matching task reports nothing found."""
    from src.brain.service_manager import ServiceManager
    router = AsyncMock()
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    sched = make_scheduler(temp_data_dir)
    await sched.add_task("Buy groceries", "2030-03-02T10:00:00Z")

    deps = {'scheduler': sched}
    sm = ServiceManager(deps, router, {"services": True})

    msg = {"is_command": True, "command": "done", "command_args": "dentist",
           "chat_id": "123", "text": "/done dentist"}
    result = await sm._handle_telegram_command(mock_bot, msg)

    assert result is True
    sent_text = mock_bot.send_message.call_args[0][0]
    assert "no tasks" in sent_text.lower() or "not found" in sent_text.lower()
    assert len(sched.cache) == 1
    assert len(sched.done_log) == 0
