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


def test_strips_think_tags():
    """Qwen 3.5 uses <think>...</think> instead of <thinking>."""
    from src.interface.server import _clean_display_text
    text = "<think>\nThinking Process:\n1. Analyze the request.\n2. Draft response.\n</think>\n\nGood evening, Ian."
    result = _clean_display_text(text)
    assert "<think>" not in result
    assert "</think>" not in result
    assert "Thinking Process" not in result
    assert "Good evening, Ian." in result


def test_strips_think_tags_inline():
    from src.interface.server import _clean_display_text
    text = "<think>quick thought</think>Hello there."
    result = _clean_display_text(text)
    assert "quick thought" not in result
    assert "Hello there." in result


def test_strips_mixed_think_and_thinking():
    from src.interface.server import _clean_display_text
    # Some models might mix both forms
    text = "<think>reasoning here</think> Answer. <thinking>more reasoning</thinking> Done."
    result = _clean_display_text(text)
    assert "reasoning" not in result
    assert "Answer." in result
    assert "Done." in result


def test_strips_verbose_qwen35_think_block():
    """Qwen 3.5 outputs very long think blocks with numbered steps."""
    from src.interface.server import _clean_display_text
    text = (
        "<think>\nThinking Process:\n\n1.  **Analyze the Request:**\n"
        "    *   User: Ian.\n    *   My Role: Amina\n"
        "    *   Constraint: Greet Ian warmly but briefly.\n\n"
        "2.  **Drafting Greetings:**\n"
        "    *   Draft 1: Good evening, Ian.\n"
        "    *   Draft 2: Evening, Ian. Did you miss me?\n\n"
        "6.  **Final Decision:**\n"
        '    "Good evening, Ian. You\'re just in time."\n\n'
        "</think>\n\n"
        "Good evening, Ian. You're just in time for the best part of my day."
    )
    result = _clean_display_text(text)
    assert "Thinking Process" not in result
    assert "Drafting Greetings" not in result
    assert "Final Decision" not in result
    assert "Good evening, Ian." in result


def _build_harmony_prompt(messages):
    """Standalone copy of Harmony formatter logic for testing without llama_cpp."""
    prompt = ""
    for msg in messages:
        role = msg["role"]
        content = msg.get("content", "")
        if role == "system":
            prompt += f"<|start|>system<|message|>{content}<|end|>\n"
        elif role == "user":
            prompt += f"<|start|>user<|message|>{content}<|end|>\n"
        elif role == "assistant":
            if msg.get("name") == "analysis_prefill":
                prompt += f"<|start|>assistant<|channel|>analysis<|message|>{content}<|end|>\n"
            else:
                prompt += f"<|start|>assistant<|channel|>final<|message|>{content}<|end|>\n"
    prompt += "<|start|>assistant<|channel|>final<|message|>"
    return prompt


def test_harmony_format_function_in_llm_client():
    """llm_client.py should define _format_harmony function."""
    from pathlib import Path
    src = (Path(__file__).parent.parent / "src" / "brain" / "llm_client.py").read_text(encoding="utf-8")
    assert "def _format_harmony" in src
    assert 'register_chat_format("harmony")' in src


def test_harmony_formatter_output():
    """Harmony formatter should produce correct prompt structure."""
    messages = [
        {"role": "system", "content": "You are Amina."},
        {"role": "user", "content": "Hello!"},
    ]
    prompt = _build_harmony_prompt(messages)
    assert "<|start|>system<|message|>You are Amina.<|end|>" in prompt
    assert "<|start|>user<|message|>Hello!<|end|>" in prompt
    assert prompt.endswith("<|start|>assistant<|channel|>final<|message|>")


def test_harmony_formatter_preserves_emoji():
    """Harmony formatter should handle emoji in messages."""
    messages = [
        {"role": "user", "content": "How are you? \U0001f60a"},
    ]
    prompt = _build_harmony_prompt(messages)
    assert "\U0001f60a" in prompt


def test_strips_harmony_tokens():
    """GPT-OSS models use Harmony format tokens that should be stripped."""
    from src.interface.server import _clean_display_text
    text = '<|start|>assistant<|channel|>final<|message|>Hello Ian!<|end|>'
    result = _clean_display_text(text)
    assert "<|start|>" not in result
    assert "<|end|>" not in result
    assert "<|message|>" not in result
    assert "<|channel|>" not in result


def test_strips_harmony_orphan_tokens():
    """Harmony tokens may appear individually (leaked by model)."""
    from src.interface.server import _clean_display_text
    text = "Hello there.<|end|>"
    result = _clean_display_text(text)
    assert "<|end|>" not in result
    assert "Hello there." in result


def test_strips_harmony_multiline_block():
    """Harmony analysis channel output should be stripped."""
    from src.interface.server import _clean_display_text
    text = '<|start|>assistant<|channel|>analysis<|message|>Let me think about this.<|end|>\nHere is my answer.'
    result = _clean_display_text(text)
    assert "Let me think" not in result
    assert "Here is my answer." in result


def test_strip_llm_thinking_xml_tags():
    """strip_llm_thinking handles <think>/<thinking> XML blocks."""
    from src.brain.llm_client import strip_llm_thinking
    text = "<think>\nReasoning about the request.\n</think>\nHello world."
    result = strip_llm_thinking(text)
    assert "Reasoning" not in result
    assert "Hello world." in result


def test_strip_llm_thinking_plain_text():
    """strip_llm_thinking handles untagged 'Thinking Process:' preambles (Qwen 3.5)."""
    from src.brain.llm_client import strip_llm_thinking
    text = (
        "Thinking Process:1.  **Analyze the Request:**\n"
        "    *   User: Ian.\n"
        "    *   Task: Create a playlist name.\n"
        "2.  **Brainstorming:**\n"
        "    *   Name 1: Cool Beats\n"
        "TITLE: Cool Beats"
    )
    result = strip_llm_thinking(text)
    assert "Brainstorming" not in result
    assert "TITLE: Cool Beats" in result


def test_strip_llm_thinking_harmony_tokens():
    """strip_llm_thinking handles Harmony format tokens."""
    from src.brain.llm_client import strip_llm_thinking
    text = "<|start|>assistant<|channel|>analysis<|message|>Thinking...<|end|>\nReal output."
    result = strip_llm_thinking(text)
    assert "<|start|>" not in result
    assert "Real output." in result


def test_strip_llm_thinking_no_false_positives():
    """strip_llm_thinking doesn't mangle normal text."""
    from src.brain.llm_client import strip_llm_thinking
    text = "Here is a creative playlist name: Neon Bambara Pulse"
    result = strip_llm_thinking(text)
    assert result == text


def test_parse_block_response_invalid_timesig():
    """parse_block_response clamps invalid time signatures to '4'."""
    from src.tools.comfyui.comfy_manager import parse_block_response
    text = "TITLE: Test Song\nARTIST: Test\nSTYLE: rock\nDURATION: 120\nBPM: 120\nKEY: C Major\nTIME_SIGNATURE: 7"
    plan = parse_block_response(text)
    assert plan["timesignature"] == "4"  # 7 is invalid, should default


def test_parse_block_response_valid_timesig():
    """parse_block_response accepts valid time signatures."""
    from src.tools.comfyui.comfy_manager import parse_block_response
    for valid in ('2', '3', '4', '6'):
        text = f"TITLE: Test\nARTIST: Test\nSTYLE: rock\nTIME_SIGNATURE: {valid}"
        plan = parse_block_response(text)
        assert plan["timesignature"] == valid, f"Failed for timesig {valid}"


def test_parse_block_response_strips_thinking():
    """parse_block_response strips think blocks before parsing metadata."""
    from src.tools.comfyui.comfy_manager import parse_block_response
    text = "<think>The user wants a rock song...</think>\nTITLE: Rock Anthem\nARTIST: The Rockers\nSTYLE: hard rock"
    plan = parse_block_response(text)
    assert plan["title"] == "Rock Anthem"
    assert plan["artist"] == "The Rockers"


def test_chat_html_has_markdown_renderer():
    """Chat page should have a renderMarkdown function for bot messages."""
    from pathlib import Path
    html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "index.html"
    content = html_path.read_text(encoding="utf-8")
    assert "renderMarkdown" in content
    assert ".msg table" in content  # CSS for markdown tables
    assert ".msg code" in content   # CSS for inline code
    assert ".msg strong" in content # CSS for bold
