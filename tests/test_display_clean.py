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
    for tag in ["[MUSIC]", "[ATMOSPHERE]", "[SEARCH]", "[SCHEDULE]", "[VISION]", "[LIGHTING]", "[WATCH]",
                "[COMPOSER]", "[PLAYLIST]", "[IMAGE]", "[EMAIL]"]:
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


def test_strips_fenced_json_code_blocks():
    from src.interface.server import _clean_display_text
    text = 'I\'ll create that for you. [TOOL]\n```json\n{\n  "tool": "image",\n  "args": {"prompt": "A sunset"}\n}\n```'
    result = _clean_display_text(text)
    assert "```" not in result
    assert '"tool"' not in result
    assert "I'll create that for you." in result


def test_strips_fenced_code_blocks_without_json_label():
    from src.interface.server import _clean_display_text
    text = 'Sure thing. [TOOL]\n```\n{"tool": "music"}\n```'
    result = _clean_display_text(text)
    assert "```" not in result
    assert '"tool"' not in result
    assert "Sure thing." in result


def test_strips_multiline_json_code_block():
    from src.interface.server import _clean_display_text
    text = (
        'Of course. I\'ll create album art for "It\'s a Hard Crock Life."\n\n'
        '[TOOL]\n```json\n{\n  "prompt": "Create album cover art for a song '
        'called \'It\'s a Hard Crock Life.\' The style should be playful.",\n'
        '  "aspect_ratio": "1:1"\n}\n```'
    )
    result = _clean_display_text(text)
    assert "```" not in result
    assert '"prompt"' not in result
    assert "album art" in result
