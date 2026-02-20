# tests/test_display_clean.py
"""
Tests for _clean_display_text() — stripping internal tags before web display.
"""
import pytest


def test_strips_thinking_tags():
    from src.interface.server import _clean_display_text
    text = "<thinking> I'll greet Ian warmly. </thinking> Good morning, Ian."
    result = _clean_display_text(text)
    assert "thinking" not in result
    assert "Good morning, Ian." in result


def test_strips_multiline_thinking():
    from src.interface.server import _clean_display_text
    text = "<thinking>\nI need to consider this.\nLet me think step by step.\n</thinking>\nHere is my answer."
    result = _clean_display_text(text)
    assert "consider" not in result
    assert "Here is my answer." in result


def test_strips_tool_tags():
    from src.interface.server import _clean_display_text
    text = "Let me play that for you. [TOOL]"
    result = _clean_display_text(text)
    assert "[TOOL]" not in result
    assert "Let me play that for you." in result


def test_strips_various_tool_tags():
    from src.interface.server import _clean_display_text
    for tag in ["[MUSIC]", "[ATMOSPHERE]", "[SEARCH]", "[SCHEDULE]", "[VISION]", "[LIGHTING]", "[WATCH]"]:
        text = f"Doing something. {tag}"
        result = _clean_display_text(text)
        assert tag not in result


def test_strips_chat_template_tokens():
    from src.interface.server import _clean_display_text
    text = "Hello there.<|im_end|>"
    result = _clean_display_text(text)
    assert "<|im_end|>" not in result
    assert "Hello" in result


def test_preserves_paragraph_breaks():
    from src.interface.server import _clean_display_text
    text = "First paragraph.\n\nSecond paragraph."
    result = _clean_display_text(text)
    assert "\n\n" in result


def test_collapses_excess_whitespace():
    from src.interface.server import _clean_display_text
    text = "Hello    there     friend."
    result = _clean_display_text(text)
    assert "Hello there friend." == result


def test_returns_empty_for_only_tags():
    from src.interface.server import _clean_display_text
    text = "<thinking>Just thinking.</thinking>[TOOL]"
    result = _clean_display_text(text)
    assert result == ""


def test_preserves_emojis():
    from src.interface.server import _clean_display_text
    text = "Good morning! 🌅 How are you?"
    result = _clean_display_text(text)
    assert "🌅" in result
