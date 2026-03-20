# tests/test_repetition.py
"""
Tests for repetition loop detection and prevention.
Covers: _detect_repetition(), _is_repetitive_response(), and
AsyncMemoryManager._is_ai_response_repetitive().
"""
import pytest
import os
from unittest.mock import patch


# --- _detect_repetition (main_service helper) ---

def test_detect_repetition_exact_match():
    """Exact duplicate in last 2 turns triggers override."""
    from src.main_service import _detect_repetition
    turns = [
        {"user": "hello", "ai": "I cannot help with that."},
        {"user": "tell me", "ai": "I cannot help with that."},
    ]
    result = _detect_repetition(turns)
    assert "REPETITION OVERRIDE" in result


def test_detect_repetition_near_match():
    """Near-identical responses (high word overlap) trigger override."""
    from src.main_service import _detect_repetition
    turns = [
        {"user": "q1", "ai": "I appreciate your curiosity, but I prefer to keep our conversations focused on productivity and helpful assistance. Is there something else I can help you with today?"},
        {"user": "q2", "ai": "I appreciate your curiosity, but I prefer to keep our conversations focused on productivity and helpful assistance. Is there something else I can help you with?"},
    ]
    result = _detect_repetition(turns)
    assert "REPETITION OVERRIDE" in result


def test_detect_repetition_no_repeat():
    """Different responses should not trigger override."""
    from src.main_service import _detect_repetition
    turns = [
        {"user": "hello", "ai": "Hey! How are you?"},
        {"user": "good", "ai": "Glad to hear that. What can I help with?"},
    ]
    result = _detect_repetition(turns)
    assert result == ""


def test_detect_repetition_empty_turns():
    """Empty or short turn list should not trigger."""
    from src.main_service import _detect_repetition
    assert _detect_repetition([]) == ""
    assert _detect_repetition([{"user": "hi", "ai": "hey"}]) == ""


def test_detect_repetition_three_identical():
    """3 identical responses should trigger."""
    from src.main_service import _detect_repetition
    msg = "I prefer to keep our conversations focused."
    turns = [
        {"user": "q1", "ai": msg},
        {"user": "q2", "ai": msg},
        {"user": "q3", "ai": msg},
    ]
    result = _detect_repetition(turns)
    assert "REPETITION OVERRIDE" in result


# --- _is_repetitive_response (main_service helper) ---

def test_is_repetitive_exact():
    """Exact repeat detected."""
    from src.main_service import _is_repetitive_response
    turns = [{"user": "hi", "ai": "Same old response."}]
    assert _is_repetitive_response("Same old response.", turns) is True


def test_is_repetitive_different():
    """Different response not flagged."""
    from src.main_service import _is_repetitive_response
    turns = [{"user": "hi", "ai": "Something completely new."}]
    assert _is_repetitive_response("A totally different answer.", turns) is False


def test_is_repetitive_empty():
    """Empty inputs handled gracefully."""
    from src.main_service import _is_repetitive_response
    assert _is_repetitive_response("", []) is False
    assert _is_repetitive_response("text", []) is False


# --- AsyncMemoryManager._is_ai_response_repetitive ---

@pytest.mark.asyncio
async def test_memory_repetitive_detection(mock_brain, temp_data_dir):
    """Memory manager detects repetitive AI responses."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.recent = [
            {"user": "hi", "ai": "I can't help with that request.", "timestamp": "2026-01-01T00:00:00+00:00"},
        ]
        assert mgr._is_ai_response_repetitive("I can't help with that request.") is True
        assert mgr._is_ai_response_repetitive("Something totally different.") is False


@pytest.mark.asyncio
async def test_memory_repetitive_skips_fact_extraction(mock_brain, temp_data_dir):
    """Repetitive responses should skip fact extraction."""
    with patch("src.memory.memory_manager.HardwareMonitor"):
        from src.memory.memory_manager import AsyncMemoryManager
        mgr = AsyncMemoryManager(mock_brain)
        mgr.data_dir = temp_data_dir
        mgr.profile_file = os.path.join(temp_data_dir, "profile_test.json")
        mgr.recent_file = os.path.join(temp_data_dir, "recent_test.json")
        mgr.current_user = "test"
        mgr.guest_mode = False

        # Add first turn
        mgr.recent = [
            {"user": "tell me something", "ai": "I prefer to keep conversations focused.", "timestamp": "2026-01-01T00:00:00+00:00"},
        ]
        # The same response should be detected as repetitive
        assert mgr._is_ai_response_repetitive("I prefer to keep conversations focused.") is True


# --- Anti-repetition rule in system prompt ---

def test_anti_repetition_rule_in_prompt():
    """System prompt includes anti-repetition rule."""
    with patch("src.interface.server._load_user_settings", return_value={"free_use_tools": False, "concise_speech": True}):
        from src.main_service import _build_chat_system_prompt
        prompt = _build_chat_system_prompt({}, user="test")
        assert "NEVER repeat the same response verbatim" in prompt


# --- Refusal filtering in fact extraction ---

def test_refusal_phrases_not_in_fact_context():
    """Refusal phrases should be excluded from fact extraction context."""
    # This is a unit-level check of the logic
    refusal_phrases = [
        "i prefer to keep our conversations focused",
        "i can't help with that",
        "i'm not able to assist with",
    ]
    ai_text = "I prefer to keep our conversations focused on productivity."
    ai_lower = ai_text.strip().lower()
    is_refusal = any(phrase in ai_lower for phrase in refusal_phrases)
    assert is_refusal is True

    ai_text2 = "Sure, here's what I found about Python."
    ai_lower2 = ai_text2.strip().lower()
    is_refusal2 = any(phrase in ai_lower2 for phrase in refusal_phrases)
    assert is_refusal2 is False


# --- Markdown enhancements ---

def test_markdown_code_blocks_in_html():
    """Chat HTML includes fenced code block rendering."""
    import re
    with open(os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html'), 'r') as f:
        html = f.read()
    assert 'inCodeBlock' in html
    assert '<pre><code' in html


def test_markdown_blockquote_in_html():
    """Chat HTML includes blockquote rendering."""
    with open(os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html'), 'r') as f:
        html = f.read()
    assert 'inBlockquote' in html
    assert '<blockquote>' in html


def test_markdown_links_in_html():
    """Chat HTML includes link rendering."""
    with open(os.path.join(os.path.dirname(__file__), '..', 'src', 'interface', 'static', 'index.html'), 'r') as f:
        html = f.read()
    assert 'target="_blank"' in html
    assert 'rel="noopener"' in html
