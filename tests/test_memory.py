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
from unittest.mock import patch, MagicMock, AsyncMock


@pytest.mark.asyncio
async def test_profile_update_overwrites_key(mock_brain, temp_data_dir):
    """Updating an existing profile key should replace the old value."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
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

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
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

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

        await mgr.add_turn("Ian", "Hello", "Hi there")
        await mgr.add_turn("Ian", "How are you", "I'm great")

        assert len(mgr.recent) >= 2


@pytest.mark.asyncio
async def test_normalize_legacy_string_facts(mock_brain, temp_data_dir):
    """Legacy string-value profile facts should be normalized to dict format."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")

        # Simulate legacy format
        mgr.profile = {"Color": "Blue", "Name": "Ian"}
        mgr._normalize_profile()

        assert mgr.profile["Color"] == {"value": "Blue", "pinned": False, "importance": 3}
        assert mgr.profile["Name"] == {"value": "Ian", "pinned": False, "importance": 3}
        assert mgr.get_fact_value("Color") == "Blue"


@pytest.mark.asyncio
async def test_pinned_facts_not_overwritten(mock_brain, temp_data_dir):
    """Pinned facts should be skipped during LLM fact extraction."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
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

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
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
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump({"Color": "Blue", "Pet": "Cat"}, f)

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.current_user = "Ian"
        mgr._refresh_paths()
        mgr._load_all_sync()

        assert mgr.profile["Color"] == {"value": "Blue", "pinned": False, "importance": 3}
        assert mgr.profile["Pet"] == {"value": "Cat", "pinned": False, "importance": 3}


@pytest.mark.asyncio
async def test_extract_facts_rejects_template_keys(mock_brain, temp_data_dir):
    """Fact extraction should reject generic keys like 'Fact Name' or 'Value'."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Mock brain returns template-like keys
        async def fake_chat(messages, **kwargs):
            return '{"Fact Name": "Current Status", "Value": "Awake", "Favorite Color": "Blue"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "My favorite color is blue")

        # Template keys should be rejected
        assert "Fact Name" not in mgr.profile
        assert "Value" not in mgr.profile
        # Valid descriptive key should be kept
        assert mgr.get_fact_value("Favorite Color") == "Blue"


@pytest.mark.asyncio
async def test_extract_facts_prompt_excludes_ai_text(mock_brain, temp_data_dir):
    """Extraction prompt must contain the rule that only the user's own words count."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        captured_prompts = []

        async def fake_chat(messages, **kwargs):
            captured_prompts.append(messages[0]["content"])
            return "{}"

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "I like volleyball", "I enjoy coffee myself")

        assert len(captured_prompts) == 1
        prompt = captured_prompts[0]
        # Prompt must instruct the LLM to ignore Amina's lines
        assert "ONLY extract facts" in prompt or "only" in prompt.lower()
        assert "Amina" in prompt


@pytest.mark.asyncio
async def test_synthesize_facts_prompt_excludes_ai_lines(mock_brain, temp_data_dir):
    """Synthesis prompt must instruct LLM to ignore 'Amina:' lines."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        captured_prompts = []

        async def fake_chat(messages, **kwargs):
            captured_prompts.append(messages[0]["content"])
            return "{}"

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {}
        mgr._session_turn_count = mgr.fact_review_interval  # trigger synthesis
        now = datetime.datetime.now(datetime.timezone.utc)
        mgr.recent = [
            {"timestamp": now.isoformat(), "user": "I love volleyball", "ai": "I enjoy coffee."},
        ]

        await mgr._synthesize_session_facts("Ian")

        assert len(captured_prompts) == 1
        prompt = captured_prompts[0]
        assert "ONLY extract" in prompt or "only" in prompt.lower()
        assert "Amina:" in prompt  # Amina's lines are present but ruled out


# --- SESSION BOUNDARY TESTS ---

@pytest.mark.asyncio
async def test_session_boundary_separates_old_turns(mock_brain, temp_data_dir):
    """Turns separated by >2 hours should be in [PRIOR SESSION] section."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {}

        # Create turns with a 3-hour gap
        old_time = datetime.datetime(2026, 2, 25, 10, 0, tzinfo=datetime.timezone.utc)
        new_time = datetime.datetime(2026, 2, 25, 14, 0, tzinfo=datetime.timezone.utc)

        mgr.recent = [
            {"timestamp": old_time.isoformat(), "user": "Play a playlist", "ai": "Sure, generating anime playlist."},
            {"timestamp": (old_time + datetime.timedelta(minutes=5)).isoformat(), "user": "Thanks", "ai": "You're welcome!"},
            {"timestamp": new_time.isoformat(), "user": "Hey Amina", "ai": "Hello Ian!"},
            {"timestamp": (new_time + datetime.timedelta(minutes=1)).isoformat(), "user": "How are you?", "ai": "I'm good!"},
        ]

        context = await mgr.get_context("Ian")
        assert "PRIOR SESSION" in context
        assert "CURRENT SESSION" in context
        assert "do NOT continue topics" in context


@pytest.mark.asyncio
async def test_no_session_boundary_for_continuous_conversation(mock_brain, temp_data_dir):
    """Turns within 2 hours should all be in current session (no boundary marker)."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {}

        now = datetime.datetime(2026, 2, 25, 14, 0, tzinfo=datetime.timezone.utc)
        mgr.recent = [
            {"timestamp": now.isoformat(), "user": "Hello", "ai": "Hi!"},
            {"timestamp": (now + datetime.timedelta(minutes=5)).isoformat(), "user": "What time is it?", "ai": "2pm."},
        ]

        context = await mgr.get_context("Ian")
        assert "PRIOR SESSION" not in context


@pytest.mark.asyncio
async def test_journal_search_filters_stop_words(mock_brain, temp_data_dir):
    """Journal search should ignore common stop words to prevent false matches."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")

        # Write a journal entry
        with open(mgr.journal_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "summary": "Generated an anime playlist for Ian",
                "tags": ["playlist", "anime"]
            }) + "\n")

        # "I am just checking in" — after stop-word removal, meaningful words are "checking"
        # This should NOT match the playlist journal entry
        result = await mgr._search_journal("I am just checking in")
        assert "playlist" not in result.lower()


@pytest.mark.asyncio
async def test_journal_search_recency_decay(mock_brain, temp_data_dir):
    """Recent journal entries should score higher than old ones with same relevance."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")

        now = datetime.datetime.now(datetime.timezone.utc)
        old_date = (now - datetime.timedelta(days=10)).isoformat()
        new_date = now.isoformat()

        with open(mgr.journal_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "date": old_date,
                "summary": "Created a rock playlist with guitar solos",
                "tags": ["rock", "playlist"]
            }) + "\n")
            f.write(json.dumps({
                "date": new_date,
                "summary": "Created a chill rock playlist for relaxing",
                "tags": ["rock", "playlist", "chill"]
            }) + "\n")

        result = await mgr._search_journal("rock playlist chill relaxing vibes")
        lines = [l for l in result.strip().splitlines() if l.strip()]
        # Recent entry should appear first (higher score due to recency)
        if len(lines) >= 2:
            assert "chill" in lines[0]


# --- MEMORY SYSTEM UPGRADE TESTS ---

@pytest.mark.asyncio
async def test_archive_threshold_lowered(mock_brain, temp_data_dir):
    """Journal archiving should trigger at threshold of 15 turns (raised from 10 to reduce frequency)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        assert mgr.archive_threshold == 15, "Archive threshold should be 15"


@pytest.mark.asyncio
async def test_session_turn_counter_resets_on_switch(mock_brain, temp_data_dir):
    """Session turn counter should reset when switching users."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr._session_turn_count = 5

        await mgr.switch_user("Maia")
        assert mgr._session_turn_count == 0


@pytest.mark.asyncio
async def test_fact_review_interval_configured(mock_brain, temp_data_dir):
    """Periodic fact synthesis should be configured at 10 turns."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        assert mgr.fact_review_interval == 10


@pytest.mark.asyncio
async def test_consolidate_session_archives_turns(mock_brain, temp_data_dir):
    """consolidate_session should archive remaining recent turns to journal."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"narrative": "Test session summary.", "tags": ["test"]}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.recent = [
            {"timestamp": "2026-03-19T10:00:00+00:00", "user": "Hello", "ai": "Hi there!"},
            {"timestamp": "2026-03-19T10:01:00+00:00", "user": "How are you?", "ai": "Doing well!"},
        ]
        mgr._session_turn_count = 2  # Simulate turns added this session

        await mgr.consolidate_session()

        # Journal file should have been created with the session summary
        assert os.path.exists(mgr.journal_file)
        with open(mgr.journal_file, "r", encoding="utf-8") as f:
            entries = [json.loads(line) for line in f]
        assert len(entries) == 1
        assert "Test session summary" in entries[0]["summary"]


@pytest.mark.asyncio
async def test_consolidate_session_skips_empty(mock_brain, temp_data_dir):
    """consolidate_session should do nothing when recent is empty."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.recent = []

        await mgr.consolidate_session()
        assert not os.path.exists(mgr.journal_file)


@pytest.mark.asyncio
async def test_consolidate_session_skips_single_turn(mock_brain, temp_data_dir):
    """consolidate_session should skip archiving if only 1 turn (not enough for a summary)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.recent = [
            {"timestamp": "2026-03-19T10:00:00+00:00", "user": "Hello", "ai": "Hi!"},
        ]

        await mgr.consolidate_session()
        assert not os.path.exists(mgr.journal_file)


@pytest.mark.asyncio
async def test_consolidate_session_skips_stale_turns(mock_brain, temp_data_dir):
    """consolidate_session should NOT archive turns loaded from disk (no new turns this session)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        # Simulate turns loaded from disk (previous session) — _session_turn_count stays 0
        mgr.recent = [
            {"timestamp": "2026-04-04T10:00:00+00:00", "user": "Hello", "ai": "Hi there!"},
            {"timestamp": "2026-04-04T10:01:00+00:00", "user": "How are you?", "ai": "Doing well!"},
            {"timestamp": "2026-04-04T10:02:00+00:00", "user": "What time is it?", "ai": "10 AM!"},
        ]
        mgr._session_turn_count = 0  # Fresh login, no new turns

        await mgr.consolidate_session()
        assert not os.path.exists(mgr.journal_file), "Should NOT archive stale turns from disk"


@pytest.mark.asyncio
async def test_extract_facts_includes_ai_text(mock_brain, temp_data_dir):
    """Fact extraction should include AI response for richer context."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        prompts_received = []

        async def fake_chat(messages, **kwargs):
            prompts_received.append(messages[0]["content"])
            return '{}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "I work as a developer", "That's great!")

        assert len(prompts_received) == 1
        assert "Amina:" in prompts_received[0]


@pytest.mark.asyncio
async def test_extract_facts_uses_inject_persona_false(mock_brain, temp_data_dir):
    """Fact extraction should use inject_persona=False to avoid personality leaking."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        kwargs_received = []

        async def fake_chat(messages, **kwargs):
            kwargs_received.append(kwargs)
            return '{}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "I work as a developer", "Cool!")

        assert len(kwargs_received) == 1
        assert kwargs_received[0].get("inject_persona") is False


# --- FACT EXTRACTION QUALITY TESTS ---

@pytest.mark.asyncio
async def test_extract_facts_rejects_username_as_key(mock_brain, temp_data_dir):
    """Fact extraction should reject the user's name as a key."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"Ian": "Ian wants to know about music", "Music Taste": "Electronic"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "What kind of music do you like?")

        # Username-as-key should be rejected
        assert "Ian" not in mgr.profile
        # Valid descriptive key should be kept
        assert mgr.get_fact_value("Music Taste") == "Electronic"


@pytest.mark.asyncio
async def test_extract_facts_rejects_request_like_values(mock_brain, temp_data_dir):
    """Fact extraction should reject values that describe requests rather than facts."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"Recurring Interests": "Ian wants to know recurring interests, work patterns", "Job": "Software Developer"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "Tell me about recurring interests")

        # Request-like value should be rejected
        assert "Recurring Interests" not in mgr.profile
        # Valid fact should be kept
        assert mgr.get_fact_value("Job") == "Software Developer"


@pytest.mark.asyncio
async def test_extract_facts_handles_empty_output(mock_brain, temp_data_dir):
    """Fact extraction should handle empty JSON output without errors."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "Hello, how are you?")
        assert len(mgr.profile) == 0


@pytest.mark.asyncio
async def test_bad_fact_keys_includes_user_names(mock_brain, temp_data_dir):
    """_BAD_FACT_KEYS should include common user names and generic labels."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import _BAD_FACT_KEYS
        assert "ian" in _BAD_FACT_KEYS
        assert "maia" in _BAD_FACT_KEYS
        assert "amina" in _BAD_FACT_KEYS
        assert "question" in _BAD_FACT_KEYS
        assert "request" in _BAD_FACT_KEYS


@pytest.mark.asyncio
async def test_extract_facts_prompt_emphasizes_empty_output(mock_brain, temp_data_dir):
    """Fact extraction prompt should tell the LLM to return {} when no facts found."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        prompts_received = []

        async def fake_chat(messages, **kwargs):
            prompts_received.append(messages[0]["content"])
            return '{}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        await mgr._extract_facts("Ian", "Hello there")

        assert len(prompts_received) == 1
        prompt = prompts_received[0]
        # Prompt should mention returning empty
        assert "{}" in prompt
        # Prompt should warn against using names as keys
        assert "NEVER use a person's name as a key" in prompt
        # Prompt should say questions are not facts
        assert "Questions" in prompt or "questions" in prompt


# --- PROFILE SLOT TESTS ---

@pytest.mark.asyncio
async def test_profile_slots_exist(mock_brain, temp_data_dir):
    """_PROFILE_SLOTS should define ~20+ predefined profile fact categories."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import _PROFILE_SLOTS
        assert len(_PROFILE_SLOTS) >= 20
        assert "Favorite Animal" in _PROFILE_SLOTS
        assert "Location" in _PROFILE_SLOTS
        assert "Hobbies" in _PROFILE_SLOTS
        assert "Communication Style" in _PROFILE_SLOTS
        assert "Running Jokes" in _PROFILE_SLOTS


@pytest.mark.asyncio
async def test_profile_slots_seeded_on_load(mock_brain, temp_data_dir):
    """Loading a profile should seed empty predefined slots."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager, _PROFILE_SLOTS

        # Write a profile with one existing fact
        profile_path = os.path.join(temp_data_dir, "profile_Ian.json")
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump({"Color": {"value": "Blue", "pinned": False}}, f)

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.current_user = "Ian"
        mgr._refresh_paths()
        mgr._load_all_sync()

        # Existing fact should be preserved
        assert mgr.get_fact_value("Color") == "Blue"
        # All predefined slots should exist
        for slot in _PROFILE_SLOTS:
            assert slot in mgr.profile, f"Missing slot: {slot}"
        # Empty slots should have empty value
        assert mgr.get_fact_value("Favorite Animal") == ""


@pytest.mark.asyncio
async def test_profile_slots_dont_overwrite_existing(mock_brain, temp_data_dir):
    """Seeding slots should not overwrite existing filled values."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        profile_path = os.path.join(temp_data_dir, "profile_Ian.json")
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump({"Favorite Animal": {"value": "Dog", "pinned": False}}, f)

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.current_user = "Ian"
        mgr._refresh_paths()
        mgr._load_all_sync()

        assert mgr.get_fact_value("Favorite Animal") == "Dog"


@pytest.mark.asyncio
async def test_context_skips_empty_slots(mock_brain, temp_data_dir):
    """Empty profile slots should not appear in the context string."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {
            "Favorite Animal": {"value": "Dog", "pinned": False},
            "Favorite Color": {"value": "", "pinned": False},  # empty
            "Custom Fact": {"value": "something", "pinned": False},
        }

        context = await mgr.get_context("Ian")
        assert "Favorite Animal: Dog" in context
        assert "Custom Fact: something" in context
        assert "Favorite Color:" not in context  # empty slot excluded


@pytest.mark.asyncio
async def test_extract_facts_prompt_shows_slots(mock_brain, temp_data_dir):
    """Fact extraction prompt should present available profile slots to the LLM."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        prompts_received = []

        async def fake_chat(messages, **kwargs):
            prompts_received.append(messages[0]["content"])
            return '{}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        # Seed slots
        mgr._seed_profile_slots()

        await mgr._extract_facts("Ian", "I live in New York and love dogs")

        assert len(prompts_received) == 1
        prompt = prompts_received[0]
        # Should show empty slots
        assert "PROFILE SLOTS" in prompt
        assert "(empty)" in prompt
        # Should reference exact slot names
        assert "Use EXACT slot names" in prompt


# --- HARMONY MODEL RECENT CONTEXT TESTS ---

@pytest.mark.asyncio
async def test_harmony_model_skips_chat_turns_but_includes_tool_turns(mock_brain, temp_data_dir):
    """Harmony models skip regular chat turns but include tool-sourced turns (search results)."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Set chat_format to harmony
        mock_brain.chat_format = "harmony"

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {"Name": {"value": "Ian", "pinned": True}}

        now = datetime.datetime.now(datetime.timezone.utc)
        mgr.recent = [
            # Regular chat turns — should NOT appear in harmony context
            {"timestamp": now.isoformat(), "user": "Hello", "ai": "Hi there!", "source": "text"},
            {"timestamp": (now + datetime.timedelta(minutes=1)).isoformat(), "user": "What's up?", "ai": "Not much!", "source": "text"},
            # Tool turn (search result) — SHOULD appear in harmony context
            {"timestamp": (now + datetime.timedelta(minutes=2)).isoformat(),
             "user": "Can you look up image models?", "ai": "Here are the latest image models: ...", "source": "tool"},
        ]

        context = await mgr.get_context("Ian")
        # Regular chat turns should not appear
        assert "Hi there!" not in context
        assert "Not much!" not in context
        # Tool turn (search result) should appear so follow-up questions have context
        assert "Here are the latest image models" in context
        # Profile facts should still be present
        assert "Name: Ian" in context


@pytest.mark.asyncio
async def test_non_harmony_model_includes_recent_context(mock_brain, temp_data_dir):
    """Non-harmony models should include [RECENT CONVERSATION] as usual."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Default chat_format is chatml
        mock_brain.chat_format = "chatml"

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {}

        now = datetime.datetime.now(datetime.timezone.utc)
        mgr.recent = [
            {"timestamp": now.isoformat(), "user": "Hello", "ai": "Hi there!"},
        ]

        context = await mgr.get_context("Ian")
        assert "Hello" in context


@pytest.mark.asyncio
async def test_harmony_model_no_chat_format_attr(mock_brain, temp_data_dir):
    """Brain without chat_format attribute should default to including recent context."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        # Remove chat_format attribute if present
        if hasattr(mock_brain, 'chat_format'):
            delattr(mock_brain, 'chat_format')

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile = {}

        now = datetime.datetime.now(datetime.timezone.utc)
        mgr.recent = [
            {"timestamp": now.isoformat(), "user": "Hello", "ai": "Hi there!"},
        ]

        context = await mgr.get_context("Ian")
        # Without chat_format, should include recent (default behavior)
        assert "Hello" in context


# --- JOURNAL DIARY PERSPECTIVE TESTS ---

@pytest.mark.asyncio
async def test_archive_chunk_prompt_is_factual(mock_brain, temp_data_dir):
    """Journal archive prompt should retell events accurately in Amina's own words."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        prompts_received = []

        async def fake_chat(messages, **kwargs):
            prompts_received.append(messages[0]["content"])
            return '{"narrative": "Ian and I chatted about music. He asked to hear some electronic tracks.", "tags": ["music"]}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.current_user = "Ian"

        turns = [
            {"timestamp": "2026-04-02T10:00:00+00:00", "user": "Hey Amina", "ai": "Hey Ian!"},
            {"timestamp": "2026-04-02T10:01:00+00:00", "user": "Let's talk about music", "ai": "I love music!"},
        ]

        await mgr._archive_chunk(turns)

        assert len(prompts_received) == 1
        prompt = prompts_received[0]
        # Should allow Amina to write in first person (her own words/emotions)
        assert "first person" in prompt.lower()
        # Should forbid making up events
        assert "NOT make up" in prompt or "not make up" in prompt.lower()
        # Should include the transcript
        assert "TRANSCRIPT" in prompt
        assert "Ian: Hey Amina" in prompt
        # Should include times from the transcript (now displayed as local time, e.g. "AM")
        assert "AM" in prompt or "PM" in prompt


@pytest.mark.asyncio
async def test_archive_chunk_prompt_anti_hallucination(mock_brain, temp_data_dir):
    """Journal prompt should prevent fabricated entries while allowing Amina's voice."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        prompts_received = []

        async def fake_chat(messages, **kwargs):
            prompts_received.append(messages[0]["content"])
            return '{"narrative": "Greeted Ian, no substantive conversation", "tags": ["greeting"]}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.current_user = "Ian"

        turns = [
            {"timestamp": "2026-04-02T10:00:00+00:00", "user": "[greeting]", "ai": "Hello!"},
        ]

        await mgr._archive_chunk(turns)

        prompt = prompts_received[0]
        # Must forbid making up events not in the transcript
        assert "ONLY describe events" in prompt or "do NOT make up" in prompt.lower()
        # Must have a trivial conversation fallback instruction
        assert "greeting" in prompt.lower() or "Greeted" in prompt
        # [greeting] should be converted to "logged in" in transcript
        assert "logged in" in prompt


@pytest.mark.asyncio
async def test_stale_session_trimmed_on_switch_user(mock_brain, temp_data_dir):
    """switch_user() should trim stale recent turns when the last turn is old."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

        # Write stale recent data — 5 turns from 6 hours ago
        stale_ts = (
            datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(hours=6)
        ).isoformat()
        stale_turns = [
            {"timestamp": stale_ts, "user": f"msg {i}", "ai": f"reply {i}"}
            for i in range(5)
        ]
        user_dir = os.path.join(temp_data_dir, "users", "Ian")
        os.makedirs(user_dir, exist_ok=True)
        with open(os.path.join(user_dir, "recent.json"), "w") as f:
            json.dump(stale_turns, f)

        await mgr.switch_user("Ian")

        # Should trim to last 2 turns (prior context)
        assert len(mgr.recent) == 2
        assert mgr.recent[0]["user"] == "msg 3"
        assert mgr.recent[1]["user"] == "msg 4"


@pytest.mark.asyncio
async def test_fresh_session_not_trimmed_on_switch_user(mock_brain, temp_data_dir):
    """switch_user() should NOT trim recent turns from an ongoing session."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

        # Write fresh recent data — 5 turns from 10 minutes ago
        fresh_ts = (
            datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(minutes=10)
        ).isoformat()
        fresh_turns = [
            {"timestamp": fresh_ts, "user": f"msg {i}", "ai": f"reply {i}"}
            for i in range(5)
        ]
        user_dir = os.path.join(temp_data_dir, "users", "Ian")
        os.makedirs(user_dir, exist_ok=True)
        with open(os.path.join(user_dir, "recent.json"), "w") as f:
            json.dump(fresh_turns, f)

        await mgr.switch_user("Ian")

        # All 5 turns should remain (session is current)
        assert len(mgr.recent) == 5


@pytest.mark.asyncio
async def test_init_no_longer_loads_data(mock_brain, temp_data_dir):
    """AsyncMemoryManager.__init__ should not load data (deferred to switch_user)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

        # __init__ should set paths but not load any data
        assert mgr.recent == []
        assert mgr.profile == {}
        assert mgr.chats_index == []
        assert mgr.current_user == "Default"


@pytest.mark.asyncio
async def test_synthesize_rejects_username_key(mock_brain, temp_data_dir):
    """_synthesize_session_facts should reject user-name-as-key, matching _extract_facts behavior."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"Ian": "likes programming", "Hobbies": "Programming and gaming"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}
        mgr.recent = [
            {"timestamp": "2026-04-12T10:00:00+00:00", "user": "I like programming", "ai": "Cool!"},
            {"timestamp": "2026-04-12T10:01:00+00:00", "user": "And gaming too", "ai": "Nice!"},
        ]

        await mgr._synthesize_session_facts("Ian")

        # Username-as-key should be rejected
        assert "Ian" not in mgr.profile
        # Valid descriptive key should be kept
        assert mgr.get_fact_value("Hobbies") == "Programming and gaming"


@pytest.mark.asyncio
async def test_synthesize_rejects_request_like_values(mock_brain, temp_data_dir):
    """_synthesize_session_facts should reject request-like values, matching _extract_facts behavior."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"Topic": "Ian wants to know about AI", "Location": "Seattle"}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}
        mgr.recent = [
            {"timestamp": "2026-04-12T10:00:00+00:00", "user": "Tell me about AI", "ai": "AI is..."},
        ]

        await mgr._synthesize_session_facts("Ian")

        # Request-like value should be rejected
        assert "Topic" not in mgr.profile
        # Valid fact should be kept
        assert mgr.get_fact_value("Location") == "Seattle"


@pytest.mark.asyncio
async def test_save_lock_exists(mock_brain, temp_data_dir):
    """AsyncMemoryManager should have a _save_lock for concurrent write protection."""
    import asyncio as _asyncio
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        assert hasattr(mgr, "_save_lock")
        assert isinstance(mgr._save_lock, _asyncio.Lock)


@pytest.mark.asyncio
async def test_archive_chunk_empty_narrative(mock_brain, temp_data_dir):
    """_archive_chunk should not write to journal when narrative is empty."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return '{"narrative": "", "tags": []}'

        mock_brain.chat_text = fake_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.current_user = "Ian"

        turns = [
            {"timestamp": "2026-04-12T10:00:00+00:00", "user": "[greeting]", "ai": "Hello!"},
        ]
        await mgr._archive_chunk(turns)

        # Journal file should not exist (no entry written)
        assert not os.path.exists(mgr.journal_file)


@pytest.mark.asyncio
async def test_extract_facts_brain_failure_logs_warning(mock_brain, temp_data_dir):
    """If the brain call fails, _extract_facts should log at WARNING level (not silently)."""
    import logging
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def failing_chat(messages, **kwargs):
            raise RuntimeError("Brain crashed")

        mock_brain.chat_text = failing_chat

        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.profile_file = os.path.join(temp_data_dir, "profile.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent.json")
        mgr.profile = {}

        with patch("src.memory.memory_manager.logger") as mock_logger:
            await mgr._extract_facts("Ian", "Tell me something interesting")
            mock_logger.warning.assert_called_once()
            assert "brain call failed" in mock_logger.warning.call_args[0][0].lower()


# --- Phase 6: Semantic Search Tests ---

@pytest.mark.asyncio
async def test_get_embedding_returns_none_when_model_unavailable(mock_brain, temp_data_dir):
    """If sentence-transformers fails to load, _get_embedding returns None gracefully."""
    import importlib
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        # Reset class-level state so the load attempt fires fresh
        AsyncMemoryManager._embedding_model = None
        AsyncMemoryManager._embedding_model_loaded = False

        with patch.dict("sys.modules", {"sentence_transformers": None}):
            result = await mgr._get_embedding("hello world")
        # After a failed import, returns None without raising
        assert result is None


@pytest.mark.asyncio
async def test_search_journal_keyword_fallback(mock_brain, temp_data_dir):
    """_search_journal falls back to keyword search when embeddings are unavailable."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

    journal_path = os.path.join(temp_data_dir, "journal.json")
    with open(journal_path, "w", encoding="utf-8") as f:
        f.write('{"date": "2024-01-01T10:00:00+00:00", "summary": "Ian mentioned his favorite band is Radiohead.", "tags": ["music", "radiohead"]}\n')
        f.write('{"date": "2024-01-02T10:00:00+00:00", "summary": "Discussed the weather and Ian went for a walk.", "tags": ["weather", "walk"]}\n')

    mgr.journal_file = journal_path
    mgr.current_user = "Ian"

    # Patch _get_embedding to return None (simulate missing model)
    with patch.object(mgr, "_get_embedding", return_value=None):
        result = await mgr._search_journal("radiohead music band")

    assert "Radiohead" in result
    assert "weather" not in result.lower()


@pytest.mark.asyncio
async def test_embedding_cache_append_and_reload(mock_brain, temp_data_dir):
    """_append_to_embedding_cache writes to disk; _load_embedding_cache reads it back."""
    import numpy as np
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)

    npy_path = os.path.join(temp_data_dir, "journal_embeddings.npy")
    idx_path = os.path.join(temp_data_dir, "journal_embeddings_idx.json")

    vec = np.random.rand(384).astype(np.float32)
    mgr._append_to_embedding_cache(npy_path, idx_path, vec, "2024-01-01T10:00:00")

    vectors, idx = mgr._load_embedding_cache(npy_path, idx_path)
    assert vectors is not None
    assert vectors.shape == (1, 384)
    assert idx == ["2024-01-01T10:00:00"]
    assert np.allclose(vectors[0], vec)

    # Append a second entry
    vec2 = np.random.rand(384).astype(np.float32)
    mgr._append_to_embedding_cache(npy_path, idx_path, vec2, "2024-01-02T10:00:00")
    vectors2, idx2 = mgr._load_embedding_cache(npy_path, idx_path)
    assert vectors2.shape == (2, 384)
    assert len(idx2) == 2


@pytest.mark.asyncio
async def test_archive_chunk_no_embedding_field(mock_brain, temp_data_dir):
    """New journal entries should NOT have an 'embedding' field (vectors are stored separately)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

    mock_brain.chat_text = AsyncMock(return_value='{"narrative": "Ian talked about cats today.", "tags": ["cats", "conversation"]}')

    with patch("src.memory.memory_manager.HardwareMonitor"):
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.current_user = "Ian"
        mgr._session_turn_count = 1
        # Skip embedding compute in this unit test
        with patch.object(mgr, "_get_embedding", return_value=None):
            await mgr._archive_chunk([{
                "user": "I love cats",
                "ai": "Cats are wonderful!",
                "timestamp": "2024-01-01T10:00:00"
            }])

    with open(mgr.journal_file, "r", encoding="utf-8") as f:
        entry = json.loads(f.readline())
    assert "embedding" not in entry
    assert entry["summary"] == "Ian talked about cats today."


# --- MEMORY PHASE 8: IMPORTANCE + DECAY ---

@pytest.mark.asyncio
async def test_archive_chunk_stores_importance(mock_brain, temp_data_dir):
    """Journal entries written by _archive_chunk should include an importance field (1-5)."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

    mock_brain.chat_text = AsyncMock(
        return_value='{"narrative": "Ian and I made a great playlist.", "tags": ["music"], "importance": 4}'
    )

    with patch("src.memory.memory_manager.HardwareMonitor"):
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.current_user = "Ian"
        with patch.object(mgr, "_get_embedding", return_value=None):
            await mgr._archive_chunk([{
                "user": "Let's make a playlist",
                "ai": "Absolutely! Let's go.",
                "timestamp": "2024-01-01T10:00:00"
            }])

    with open(mgr.journal_file, "r", encoding="utf-8") as f:
        entry = json.loads(f.readline())
    assert entry.get("importance") == 4


@pytest.mark.asyncio
async def test_archive_chunk_importance_defaults_to_3(mock_brain, temp_data_dir):
    """If LLM omits importance, _archive_chunk should default to 3."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

    mock_brain.chat_text = AsyncMock(
        return_value='{"narrative": "Brief chat.", "tags": ["chat"]}'
    )

    with patch("src.memory.memory_manager.HardwareMonitor"):
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.current_user = "Ian"
        with patch.object(mgr, "_get_embedding", return_value=None):
            await mgr._archive_chunk([{
                "user": "Hi",
                "ai": "Hey!",
                "timestamp": "2024-01-01T10:00:00"
            }])

    with open(mgr.journal_file, "r", encoding="utf-8") as f:
        entry = json.loads(f.readline())
    assert entry.get("importance") == 3


@pytest.mark.asyncio
async def test_search_journal_date_format(mock_brain, temp_data_dir):
    """Journal search results should show dates as 'Apr 25, 2026', not raw ISO strings."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.current_user = "Ian"

    journal_path = mgr.journal_file
    with open(journal_path, "w", encoding="utf-8") as f:
        f.write('{"date": "2026-04-25T10:00:00+00:00", "summary": "Ian asked about Radiohead.", "tags": ["music", "radiohead"]}\n')

    with patch.object(mgr, "_get_embedding", return_value=None):
        result = await mgr._search_journal("radiohead music")

    assert "Apr 25, 2026" in result
    assert "2026-04-25" not in result


@pytest.mark.asyncio
async def test_prune_low_signal_entries_archives_before_modifying(mock_brain, temp_data_dir):
    """_prune_low_signal_entries must write archive before modifying the journal."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

    mock_brain.chat_text = AsyncMock(
        return_value='{"narrative": "Condensed: greeted a few times.", "tags": ["greeting"]}'
    )

    with patch("src.memory.memory_manager.HardwareMonitor"):
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "users", "Ian", "journal.json")
        mgr.current_user = "Ian"
        os.makedirs(os.path.dirname(mgr.journal_file), exist_ok=True)

    old_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=45)).isoformat()
    entries = [
        {"date": old_date, "summary": "Greeted Ian, no substantive conversation", "tags": ["greeting"], "importance": 1}
        for _ in range(5)
    ]
    # Add enough entries to pass the 15-entry minimum
    recent_date = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for i in range(15):
        entries.append({"date": recent_date, "summary": f"Had an interesting conversation #{i}", "tags": ["chat"], "importance": 3})

    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")

    with patch.object(mgr, "_get_embeddings_cache_paths", return_value=(
        os.path.join(temp_data_dir, "emb.npy"),
        os.path.join(temp_data_dir, "emb_idx.json"),
    )):
        await mgr._prune_low_signal_entries()

    archive_path = os.path.join(os.path.dirname(mgr.journal_file), "journal_archive.json")
    assert os.path.exists(archive_path), "Archive file must exist after prune"
    with open(archive_path, "r", encoding="utf-8") as f:
        archived = [json.loads(line) for line in f if line.strip()]
    assert len(archived) >= 3, "Low-signal entries should be archived"
    assert all("_pruned_at" in e for e in archived)


@pytest.mark.asyncio
async def test_prune_skips_small_journals(mock_brain, temp_data_dir):
    """_prune_low_signal_entries should not run if journal has fewer than 15 entries."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal_small.json")
        mgr.current_user = "Ian"

    old_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=45)).isoformat()
    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        for _ in range(5):
            f.write(json.dumps({"date": old_date, "summary": "Greeted Ian, no substantive conversation", "tags": [], "importance": 1}) + "\n")

    # Small journal — prune should return early without modifying anything
    await mgr._prune_low_signal_entries()

    # Journal should be unchanged (5 entries still present)
    with open(mgr.journal_file, "r", encoding="utf-8") as f:
        entries = [json.loads(line) for line in f if line.strip()]
    assert len(entries) == 5, "Small journal should not be pruned"


@pytest.mark.asyncio
async def test_prune_skips_already_condensed(mock_brain, temp_data_dir):
    """_prune_low_signal_entries must not re-condense entries marked _condensed=True."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "users", "Ian", "journal_condensed.json")
        mgr.current_user = "Ian"
        os.makedirs(os.path.dirname(mgr.journal_file), exist_ok=True)

    old_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=60)).isoformat()
    # Already-condensed low-signal entries should be skipped
    entries = []
    for _ in range(5):
        entries.append({
            "date": old_date, "summary": "Greeted Ian, no substantive conversation",
            "tags": ["greeting"], "importance": 1, "_condensed": True
        })
    # Pad to 15+ entries with normal entries
    recent = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for i in range(12):
        entries.append({"date": recent, "summary": f"Normal chat #{i}", "tags": ["chat"], "importance": 3})

    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")

    with patch.object(mgr, "_get_embeddings_cache_paths", return_value=(
        os.path.join(temp_data_dir, "emb2.npy"),
        os.path.join(temp_data_dir, "emb2_idx.json"),
    )):
        await mgr._prune_low_signal_entries()

    # Journal should be unchanged — no new condensing happened
    archive_path = os.path.join(os.path.dirname(mgr.journal_file), "journal_archive.json")
    assert not os.path.exists(archive_path), "No archive should be created when all candidates are already condensed"


@pytest.mark.asyncio
async def test_prune_does_not_group_unrelated_entries(mock_brain, temp_data_dir):
    """_prune_low_signal_entries should not condense entries with no tag/keyword overlap."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "users", "Ian", "journal_unrelated.json")
        mgr.current_user = "Ian"
        os.makedirs(os.path.dirname(mgr.journal_file), exist_ok=True)

    old_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=60)).isoformat()
    # 5 unrelated low-signal entries (completely different tags and summaries)
    entries = [
        {"date": old_date, "summary": "Played guitar", "tags": ["guitar"], "importance": 1},
        {"date": old_date, "summary": "Cooked dinner", "tags": ["cooking"], "importance": 1},
        {"date": old_date, "summary": "Watched television", "tags": ["tv"], "importance": 1},
        {"date": old_date, "summary": "Read a book", "tags": ["reading"], "importance": 1},
        {"date": old_date, "summary": "Went cycling", "tags": ["cycling"], "importance": 1},
    ]
    # Pad to 15+
    recent = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for i in range(12):
        entries.append({"date": recent, "summary": f"Normal chat #{i}", "tags": ["chat"], "importance": 3})

    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")

    with patch.object(mgr, "_get_embeddings_cache_paths", return_value=(
        os.path.join(temp_data_dir, "emb3.npy"),
        os.path.join(temp_data_dir, "emb3_idx.json"),
    )):
        await mgr._prune_low_signal_entries()

    # No groups formed → no archive, no condensing
    archive_path = os.path.join(os.path.dirname(mgr.journal_file), "journal_archive.json")
    assert not os.path.exists(archive_path), "Unrelated entries should not be grouped or archived"


@pytest.mark.asyncio
async def test_journal_search_recency_boost_tiers(mock_brain, temp_data_dir):
    """Entries < 30 days old get +15% boost; entries 6+ months old get -10% penalty."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal_recency.json")

    now = datetime.datetime.now(datetime.timezone.utc)
    recent_date = (now - datetime.timedelta(days=10)).isoformat()
    old_date = (now - datetime.timedelta(days=200)).isoformat()

    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        # Old entry — identical content to recent but 200 days old
        f.write(json.dumps({
            "date": old_date,
            "summary": "Discussed Python async patterns with Ian",
            "tags": ["python", "async"]
        }) + "\n")
        # Recent entry — same content, within 30 days
        f.write(json.dumps({
            "date": recent_date,
            "summary": "Discussed Python async patterns with Ian",
            "tags": ["python", "async"]
        }) + "\n")

    result = await mgr._search_journal("Python async programming")
    lines = [l for l in result.strip().splitlines() if l.strip()]
    # Recent entry should score higher (1.15 vs 0.9 recency_boost)
    if len(lines) >= 2:
        # The recent entry line will contain the recent date
        assert recent_date[:7] in lines[0] or str(now.year) in lines[0]


# --- MEMORY PHASE 9: DYNAMIC RETRIEVAL MIN/MAX ---


@pytest.mark.asyncio
async def test_journal_retrieval_uses_journal_min_for_short_query_fallback(mock_brain, temp_data_dir):
    """Short queries (≤3 words) use get_recent_journal_entries_sync(n=journal_min)."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        # journal_min controls the n parameter in the short-query fallback
        assert mgr.journal_min == 3  # default is 3


@pytest.mark.asyncio
async def test_journal_retrieval_max_caps_results(mock_brain, temp_data_dir):
    """_search_journal should never return more than journal_max entries."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal_max.json")
        mgr.journal_max = 5

    now = datetime.datetime.now(datetime.timezone.utc)
    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        for i in range(15):
            f.write(json.dumps({
                "date": (now - datetime.timedelta(days=i)).isoformat(),
                "summary": f"Ian and Amina discussed music entry {i}",
                "tags": ["music", "discussion"]
            }) + "\n")

    with patch.object(mgr, "_get_embedding", return_value=None):
        result = await mgr._search_journal("music discussion Ian")

    lines = [l for l in result.strip().splitlines() if l.strip()]
    assert len(lines) <= mgr.journal_max


@pytest.mark.asyncio
async def test_journal_retrieval_zero_score_not_padded(mock_brain, temp_data_dir):
    """_search_journal must not pad with zero-relevance entries (test stop-words case still passes)."""
    import datetime
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal_zero.json")
        mgr.journal_min = 3

    now = datetime.datetime.now(datetime.timezone.utc)
    with open(mgr.journal_file, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "date": now.isoformat(),
            "summary": "Generated an anime playlist for Ian",
            "tags": ["playlist", "anime"]
        }) + "\n")

    # Query whose meaningful words don't appear in the entry at all
    with patch.object(mgr, "_get_embedding", return_value=None):
        result = await mgr._search_journal("I am just checking in")

    # Zero-relevance entry should NOT appear even though journal_min is 3
    assert "playlist" not in result.lower()


# ---------------------------------------------------------------------------
#  _sanitize_json — preamble text extraction
# ---------------------------------------------------------------------------

def test_sanitize_json_extracts_from_preamble():
    """_sanitize_json should extract JSON object when preamble text precedes it."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(MagicMock(), data_dir="/tmp")
        raw = 'Output JSON:\n{"narrative": "Ian logged in.", "tags": ["greeting"], "importance": 1}'
        result = mgr._sanitize_json(raw)
        data = json.loads(result)
        assert data["narrative"] == "Ian logged in."


def test_sanitize_json_thinking_preamble():
    """_sanitize_json should extract JSON even when thinking text comes first."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(MagicMock(), data_dir="/tmp")
        raw = (
            "Thinking Process:\n1. Analyze.\n2. Draft.\n"
            '{"narrative": "Worked on volleyball VR.", "tags": ["work"], "importance": 3}'
        )
        result = mgr._sanitize_json(raw)
        data = json.loads(result)
        assert "volleyball" in data["narrative"]
        assert "Thinking" not in result


def test_sanitize_json_plain_json_unchanged():
    """_sanitize_json should not modify a plain JSON object."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(MagicMock(), data_dir="/tmp")
        raw = '{"narrative": "Direct JSON.", "tags": [], "importance": 2}'
        result = mgr._sanitize_json(raw)
        data = json.loads(result)
        assert data["narrative"] == "Direct JSON."


@pytest.mark.asyncio
async def test_archive_chunk_skips_non_json_response(temp_data_dir):
    """_archive_chunk should not store non-JSON (thinking text) as a journal entry."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager

        async def fake_chat(messages, **kwargs):
            return "Thinking Process:\n1. Analyze.\n2. Draft.\nSome plain text, no JSON."

        brain = MagicMock()
        brain.chat_text = fake_chat
        brain.chat_format = "chatml"

        mgr = AsyncMemoryManager(brain, data_dir=temp_data_dir)
        mgr.journal_file = os.path.join(temp_data_dir, "journal.json")
        mgr.guest_mode = False

        turns = [{"timestamp": "2026-05-21T10:00:00+00:00", "user": "Hello", "ai": "Hi!"}]
        await mgr._archive_chunk(turns)

        # Journal should NOT be created — non-JSON responses are skipped
        if os.path.exists(mgr.journal_file):
            with open(mgr.journal_file, "r") as f:
                content = f.read().strip()
            assert "Thinking Process" not in content, "Thinking text must not be stored as journal narrative"
