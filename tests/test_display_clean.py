# tests/test_display_clean.py
"""
Tests for _clean_display_text(), strip_llm_thinking(), Harmony format, and parse_block_response.
Consolidated: individual tag/token tests → parameterized tests.
"""
import pytest
from pathlib import Path


# ---------------------------------------------------------------------------
#  _clean_display_text — tag/token stripping for web display
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def clean():
    from src.interface.server import _clean_display_text
    return _clean_display_text


@pytest.mark.parametrize("input_text,absent,present", [
    # think/thinking blocks
    ("<thinking> I'll greet Ian warmly. </thinking> Good morning, Ian.",
     "thinking", "Good morning, Ian."),
    ("<thinking>\nI need to consider this.\nLet me think step by step.\n</thinking>\nHere is my answer.",
     "consider", "Here is my answer."),
    ("<think>\nThinking Process:\n1. Analyze.\n</think>\n\nGood evening, Ian.",
     "Thinking Process", "Good evening, Ian."),
    ("<think>quick thought</think>Hello there.",
     "quick thought", "Hello there."),
    ("<think>reasoning here</think> Answer. <thinking>more reasoning</thinking> Done.",
     "reasoning", "Answer."),
], ids=["thinking-inline", "thinking-multiline", "think-qwen35", "think-inline", "mixed-think-thinking"])
def test_strips_think_blocks(clean, input_text, absent, present):
    result = clean(input_text)
    assert absent not in result
    assert present in result


def test_strips_verbose_qwen35_think_block(clean):
    """Qwen 3.5 outputs very long think blocks with numbered steps."""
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
    result = clean(text)
    assert "Thinking Process" not in result
    assert "Drafting Greetings" not in result
    assert "Good evening, Ian." in result


@pytest.mark.parametrize("tag", [
    "[TOOL]", "[MUSIC]", "[ATMOSPHERE]", "[SEARCH]", "[SCHEDULE]",
    "[VISION]", "[LIGHTING]", "[WATCH]", "[COMPOSER]", "[PLAYLIST]",
    "[IMAGE]", "[EMAIL]",
])
def test_strips_tool_tags(clean, tag):
    result = clean(f"Doing something. {tag}")
    assert tag not in result


@pytest.mark.parametrize("input_text,absent,present", [
    ("Hello there.<|im_end|>", "<|im_end|>", "Hello"),
    ("Hello there.<|end|>", "<|end|>", "Hello there."),
    ('<|start|>assistant<|channel|>analysis<|message|>Let me think about this.<|end|>\nHere is my answer.',
     "Let me think", "Here is my answer."),
], ids=["chatml-token", "harmony-orphan", "harmony-analysis"])
def test_strips_format_tokens(clean, input_text, absent, present):
    result = clean(input_text)
    assert absent not in result
    assert present in result


def test_strips_harmony_block_entirely(clean):
    """Full <|start|>...<|end|> harmony blocks are removed entirely."""
    result = clean('<|start|>assistant<|channel|>final<|message|>Hello Ian!<|end|>')
    assert "<|start|>" not in result
    assert "<|end|>" not in result
    assert "<|message|>" not in result
    assert "<|channel|>" not in result


@pytest.mark.parametrize("input_text,expected", [
    ("First paragraph.\n\nSecond paragraph.", None),   # check \n\n preserved
    ("Hello    there     friend.", "Hello there friend."),
], ids=["preserve-paragraphs", "collapse-whitespace"])
def test_whitespace_handling(clean, input_text, expected):
    result = clean(input_text)
    if expected is None:
        assert "\n\n" in result
    else:
        assert result == expected


def test_returns_empty_for_only_tags(clean):
    assert clean("<thinking>Just thinking.</thinking>[TOOL]") == ""


def test_preserves_emojis(clean):
    assert "\U0001f305" in clean("Good morning! \U0001f305 How are you?")


@pytest.mark.parametrize("input_text", [
    'I\'ll create that for you. [TOOL]\n```json\n{\n  "tool": "image",\n  "args": {"prompt": "A sunset"}\n}\n```',
    'Sure thing. [TOOL]\n```\n{"tool": "music"}\n```',
    ('Of course. I\'ll create album art for "It\'s a Hard Crock Life."\n\n'
     '[TOOL]\n```json\n{\n  "prompt": "Create album cover art.",\n  "aspect_ratio": "1:1"\n}\n```'),
], ids=["json-labeled", "json-unlabeled", "json-multiline"])
def test_strips_fenced_json_code_blocks(clean, input_text):
    result = clean(input_text)
    assert "```" not in result
    assert '"tool"' not in result or '"prompt"' not in result


# ---------------------------------------------------------------------------
#  Harmony format helper
# ---------------------------------------------------------------------------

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
    src = (Path(__file__).parent.parent / "src" / "brain" / "llm_client.py").read_text(encoding="utf-8")
    assert "def _format_harmony" in src
    assert 'register_chat_format("harmony")' in src


def test_harmony_formatter_output():
    messages = [
        {"role": "system", "content": "You are Amina."},
        {"role": "user", "content": "Hello!"},
    ]
    prompt = _build_harmony_prompt(messages)
    assert "<|start|>system<|message|>You are Amina.<|end|>" in prompt
    assert "<|start|>user<|message|>Hello!<|end|>" in prompt
    assert prompt.endswith("<|start|>assistant<|channel|>final<|message|>")


def test_harmony_formatter_preserves_emoji():
    messages = [{"role": "user", "content": "How are you? \U0001f60a"}]
    assert "\U0001f60a" in _build_harmony_prompt(messages)


# ---------------------------------------------------------------------------
#  strip_llm_thinking
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("input_text,absent,present", [
    ("<think>\nReasoning about the request.\n</think>\nHello world.",
     "Reasoning", "Hello world."),
    ("<|start|>assistant<|channel|>analysis<|message|>Thinking...<|end|>\nReal output.",
     "<|start|>", "Real output."),
], ids=["xml-tags", "harmony-tokens"])
def test_strip_llm_thinking(input_text, absent, present):
    from src.brain.llm_client import strip_llm_thinking
    result = strip_llm_thinking(input_text)
    assert absent not in result
    assert present in result


def test_strip_llm_thinking_plain_text():
    """Untagged 'Thinking Process:' preambles (Qwen 3.5)."""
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


def test_strip_llm_thinking_no_false_positives():
    from src.brain.llm_client import strip_llm_thinking
    text = "Here is a creative playlist name: Neon Bambara Pulse"
    assert strip_llm_thinking(text) == text


def test_strip_llm_thinking_leading_newline():
    """Thinking Process: preceded by a leading newline — ^ anchor must still fire."""
    from src.brain.llm_client import strip_llm_thinking
    text = "\nThinking Process:\n1.  Analyze.\n2.  Brainstorm.\nOutput: Cool Beats"
    result = strip_llm_thinking(text)
    assert "Brainstorm" not in result
    assert "Cool Beats" in result


def test_strip_llm_thinking_before_json():
    """Thinking Process: followed directly by JSON object — JSON must be preserved."""
    from src.brain.llm_client import strip_llm_thinking
    text = (
        "Thinking Process:\n1.  Deconstruct the transcript.\n"
        "2.  Draft the summary.\n"
        '{"narrative": "Ian greeted me.", "tags": ["greeting"], "importance": 2}'
    )
    result = strip_llm_thinking(text)
    assert "Deconstruct" not in result
    assert '"narrative"' in result
    assert "Ian greeted me" in result


def test_strip_llm_thinking_leading_newline_before_json():
    """Leading newline + Thinking Process: + JSON — both fixes needed together."""
    from src.brain.llm_client import strip_llm_thinking
    text = (
        "\nThinking Process:\n1.  Analyze.\n"
        '{"narrative": "Short session.", "tags": [], "importance": 1}'
    )
    result = strip_llm_thinking(text)
    assert "Analyze" not in result
    assert '"narrative"' in result


def test_strip_llm_thinking_chatml_tokens():
    """strip_llm_thinking should remove leaked <|im_start|>/<|im_end|> chatml tokens."""
    from src.brain.llm_client import strip_llm_thinking
    # Full chatml block with content
    text = "Hello there.<|im_start|>user\nTell me a joke.<|im_end|><|im_start|>assistant\nWhy?"
    result = strip_llm_thinking(text)
    assert "<|im_start|>" not in result
    assert "<|im_end|>" not in result
    assert "Hello there." in result
    # Orphan tokens
    assert strip_llm_thinking("Good answer<|im_start|>") == "Good answer"


# ---------------------------------------------------------------------------
#  parse_block_response — time signature validation
# ---------------------------------------------------------------------------

def test_parse_block_response_invalid_timesig():
    from src.tools.comfyui.comfy_manager import parse_block_response
    plan = parse_block_response("TITLE: Test Song\nARTIST: Test\nSTYLE: rock\nDURATION: 120\nBPM: 120\nKEY: C Major\nTIME_SIGNATURE: 7")
    assert plan["timesignature"] == "4"


@pytest.mark.parametrize("ts", ['2', '3', '4', '6'])
def test_parse_block_response_valid_timesig(ts):
    from src.tools.comfyui.comfy_manager import parse_block_response
    plan = parse_block_response(f"TITLE: Test\nARTIST: Test\nSTYLE: rock\nTIME_SIGNATURE: {ts}")
    assert plan["timesignature"] == ts


def test_parse_block_response_strips_thinking():
    from src.tools.comfyui.comfy_manager import parse_block_response
    plan = parse_block_response("<think>The user wants a rock song...</think>\nTITLE: Rock Anthem\nARTIST: The Rockers\nSTYLE: hard rock")
    assert plan["title"] == "Rock Anthem"
    assert plan["artist"] == "The Rockers"


# ---------------------------------------------------------------------------
#  Chat HTML markdown support
# ---------------------------------------------------------------------------

def test_strip_llm_thinking_nonstandard_channel_tokens():
    """strip_llm_thinking should remove non-standard <|channel>...<channel|> token variants."""
    from src.brain.llm_client import strip_llm_thinking
    # Gemma-style channel tokens (no pipe on one side)
    text = "<|channel>thought\n<channel|>Hey Ian. How are you?"
    result = strip_llm_thinking(text)
    assert "<|channel>" not in result
    assert "<channel|>" not in result
    assert "thought" not in result
    assert "Hey Ian. How are you?" in result
    # Orphan tokens
    assert "<|channel>" not in strip_llm_thinking("Hello<|channel>")
    assert "<channel|>" not in strip_llm_thinking("<channel|>World")


def test_clean_display_text_nonstandard_channel_tokens():
    """_clean_display_text should remove non-standard channel token variants."""
    from src.interface.server import _clean_display_text
    text = "<|channel>thought\n<channel|>Yes, that's correct."
    result = _clean_display_text(text)
    assert "<|channel>" not in result
    assert "<channel|>" not in result
    assert "thought" not in result
    assert "that's correct" in result


def test_clean_display_text_meta_comment_tags():
    """_clean_display_text should strip hallucinated meta-comment tags like [NO TAG], [DONE], [END]."""
    from src.interface.server import _clean_display_text
    # Exact example from Ian's NOTES.md
    assert "[NO TAG]" not in _clean_display_text("Everything has its use. [NO TAG]")
    assert "Everything has its use." in _clean_display_text("Everything has its use. [NO TAG]")
    # Other common false tags
    assert "[DONE]" not in _clean_display_text("All finished. [DONE]")
    assert "[END]" not in _clean_display_text("That's all. [END]")
    assert "[NO_TAG]" not in _clean_display_text("Response text. [NO_TAG]")
    # Should NOT strip markdown links like [NASA](url)
    result = _clean_display_text("Visit [NASA](https://nasa.gov) for more.")
    assert "[NASA]" not in result or "(https://nasa.gov)" in result
    # Should NOT strip lowercase bracket text like [sic] or [laughs]
    assert "[sic]" in _clean_display_text("He said [sic] that.")
    # Known tool tags already stripped by earlier pattern — catch-all handles anything missed
    assert "[MUSIC]" not in _clean_display_text("Playing now. [MUSIC]")


def test_chat_html_has_markdown_renderer():
    content = (Path(__file__).parent.parent / "src" / "interface" / "static" / "index.html").read_text(encoding="utf-8")
    assert "renderMarkdown" in content
    assert ".msg table" in content
    assert ".msg code" in content
    assert ".msg strong" in content


# ---------------------------------------------------------------------------
#  Gemma system role folding
# ---------------------------------------------------------------------------

def test_fold_system_into_user_basic():
    """_fold_system_into_user converts system messages to user prefixes for Gemma."""
    from src.brain.llm_client import AsyncLlamaCPP
    # Create a minimal mock to test the method directly
    brain = object.__new__(AsyncLlamaCPP)
    brain.chat_format = "gemma"
    messages = [
        {"role": "system", "content": "You are Amina."},
        {"role": "user", "content": "Hello!"},
    ]
    result = brain._fold_system_into_user(messages)
    assert len(result) == 1
    assert result[0]["role"] == "user"
    assert "You are Amina." in result[0]["content"]
    assert "Hello!" in result[0]["content"]


def test_fold_system_into_user_no_user_message():
    """System-only messages should become a user message."""
    from src.brain.llm_client import AsyncLlamaCPP
    brain = object.__new__(AsyncLlamaCPP)
    brain.chat_format = "gemma"
    messages = [{"role": "system", "content": "Analyze this image."}]
    result = brain._fold_system_into_user(messages)
    assert len(result) == 1
    assert result[0]["role"] == "user"
    assert "Analyze this image." in result[0]["content"]


def test_fold_system_preserves_non_system_messages():
    """Non-system messages should pass through unchanged."""
    from src.brain.llm_client import AsyncLlamaCPP
    brain = object.__new__(AsyncLlamaCPP)
    brain.chat_format = "gemma"
    messages = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello!"},
        {"role": "user", "content": "How are you?"},
    ]
    result = brain._fold_system_into_user(messages)
    assert len(result) == 3
    assert all(m["role"] != "system" for m in result)


def test_inject_system_prompt_gemma_no_system_role():
    """_inject_system_prompt with Gemma format should produce no system role messages."""
    from src.brain.llm_client import AsyncLlamaCPP
    brain = object.__new__(AsyncLlamaCPP)
    brain.chat_format = "gemma"
    brain.system_prompt = "You are Amina."
    messages = [{"role": "user", "content": "Hello!"}]
    result = brain._inject_system_prompt(messages)
    assert all(m["role"] != "system" for m in result)
    assert result[0]["role"] == "user"
    assert "You are Amina." in result[0]["content"]
    assert "Hello!" in result[0]["content"]


def test_inject_system_prompt_chatml_keeps_system_role():
    """_inject_system_prompt with chatml format should keep system role."""
    from src.brain.llm_client import AsyncLlamaCPP
    brain = object.__new__(AsyncLlamaCPP)
    brain.chat_format = "chatml"
    brain.system_prompt = "You are Amina."
    messages = [{"role": "user", "content": "Hello!"}]
    result = brain._inject_system_prompt(messages)
    assert result[0]["role"] == "system"
    assert result[0]["content"] == "You are Amina."


# ---------------------------------------------------------------------------
#  Web voice sentence-level streaming
# ---------------------------------------------------------------------------

def test_web_voice_uses_sentence_queue():
    """execute_brain_cycle should use an asyncio.Queue for web_voice, not batch buffer."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    # Should have async queue consumer, not batch synthesis
    assert "_wv_queue" in source, "web_voice should use _wv_queue for sentence-level streaming"
    assert "web_voice_buffer" not in source, "web_voice_buffer batch approach should be removed"


def test_web_voice_consumer_sends_in_order():
    """The _wv_consumer pattern should process queue items sequentially."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    # Consumer should await queue.get() in a loop for sequential processing
    assert "await _wv_queue.get()" in source
    # Sentinel (None) stops the consumer
    assert "put_nowait(None)" in source


def test_web_voice_consumer_awaited_before_stream_end():
    """Consumer task must be awaited before stream_end is broadcast."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    # The main consumer-await section (not early return cleanup) should appear
    # in the code after the streaming loop, before stream_end
    assert "signal consumer to finish" in source, "should have sentinel comment"
    # The sentinel + await pattern should exist
    signal_pos = source.find("signal consumer to finish")
    stream_end_pos = source.find('"stream_end"', signal_pos)
    assert stream_end_pos > signal_pos, "stream_end should come after consumer signal"


def test_silent_response_suppressed():
    """Brain cycle should suppress output when brain responds with [SILENT]."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    assert "[SILENT]" in source, "execute_brain_cycle should handle [SILENT] proactive vision response"
    assert "brain chose to stay silent" in source, "should log when brain stays silent"


def test_combined_stt_vision_capture():
    """Main loop should capture fresh vision context when user speaks while watcher is active."""
    import inspect
    from src.main_service import run_amina
    source = inspect.getsource(run_amina)
    assert "capture_fresh_context" in source, "should call watcher.capture_fresh_context when user speaks"
    assert "reset_silent_steps" in source, "should reset proactive step counter on user speech"


def test_vision_verbose_false():
    """Vision model should load with verbose=False to prevent console flooding."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision.py").read_text(encoding="utf-8")
    # Should NOT have verbose=True in the load path
    load_section = code[code.find("def _load_vision_model"):]
    assert "verbose=False" in load_section, "vision model should use verbose=False"
    assert "verbose=True" not in load_section, "vision model should NOT use verbose=True"


def test_vision_no_cpu_fallback():
    """Vision model should NOT fall back to CPU (causes CUDA graph crashes)."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision.py").read_text(encoding="utf-8")
    load_section = code[code.find("def _load_vision_model"):]
    assert "n_gpu_layers=0" not in load_section, "vision model should NOT have CPU fallback"


def test_strip_llm_thinking_gemma_turn_tokens():
    """strip_llm_thinking should remove Gemma turn tokens and truncate at fake user turns."""
    from src.brain.llm_client import strip_llm_thinking

    # <end_of_turn> stripped
    assert strip_llm_thinking("Hello there.<end_of_turn>") == "Hello there."
    # <end_turn> stripped (variant Ian reported)
    assert strip_llm_thinking("Hello.<end_turn>") == "Hello."
    # <start_of_turn>user truncates (model generating fake next user message)
    result = strip_llm_thinking("Good answer.<start_of_turn>user\nTell me more.<start_of_turn>model\nOk.")
    assert "Good answer." in result
    assert "<start_of_turn>" not in result
    assert "Tell me more" not in result
    # Bare <start_of_turn> stripped
    assert "<start_of_turn>" not in strip_llm_thinking("Nice.<start_of_turn>")


def test_qwen_thinking_suppression_in_system_prompt():
    """When thinking_mode=False and model is Qwen, system prompt should suppress thinking."""
    import src.main_service as ms
    from unittest.mock import patch

    class FakeBrain:
        model_name = "Qwen3.5-9B-Uncensored-Q6_K.gguf"
        chat_format = "chatml"
        system_prompt = None

    fake_deps = {"brain": FakeBrain(), "music": None, "scheduler": None, "email": None}
    mock_settings = {"thinking_mode": False, "free_use_tools": True, "concise_speech": True, "action_narration": False}

    with patch("src.interface.server._load_user_settings", return_value=mock_settings):
        prompt = ms._build_chat_system_prompt(fake_deps, user="test")

    assert "Do not use <think>" in prompt, "Should suppress thinking for Qwen when thinking_mode=False"


def test_qwen_thinking_suppression_off_when_enabled():
    """When thinking_mode=True, the no-think instruction should NOT appear for Qwen."""
    import src.main_service as ms
    from unittest.mock import patch

    class FakeBrain:
        model_name = "Qwen3.5-9B-Uncensored-Q6_K.gguf"
        chat_format = "chatml"
        system_prompt = None

    fake_deps = {"brain": FakeBrain(), "music": None, "scheduler": None, "email": None}
    mock_settings = {"thinking_mode": True, "free_use_tools": True, "concise_speech": True, "action_narration": False}

    with patch("src.interface.server._load_user_settings", return_value=mock_settings):
        prompt = ms._build_chat_system_prompt(fake_deps, user="test")

    assert "Do not use <think>" not in prompt
    assert "<think>" in prompt  # think instruction should be present
