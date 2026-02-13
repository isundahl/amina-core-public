# tests/test_orchestrator.py
import pytest
from src.brain.orchestrator import sanitize_json, build_dynamic_prompt


class TestSanitizeJson:
    def test_extracts_json_from_markdown(self):
        raw = '```json\n{"tool": "none", "args": {}}\n```'
        result = sanitize_json(raw)
        assert '"tool": "none"' in result
        assert "```" not in result

    def test_strips_trailing_commas(self):
        raw = '{"items": [1, 2, 3,]}'
        result = sanitize_json(raw)
        assert ",]" not in result

    def test_returns_original_on_no_braces(self):
        raw = "no json here"
        result = sanitize_json(raw)
        assert result == "no json here"

    def test_handles_nested_json(self):
        raw = 'Sure! {"tool": "music", "args": {"action": "play", "song": "Strobe"}}'
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "music"
        assert parsed["args"]["song"] == "Strobe"

    def test_extracts_last_json_from_multi_object(self):
        """When the LLM outputs multiple JSON objects, extract the last valid one."""
        raw = (
            '{"tool": "none", "args": {}, "mood": "thinking"}\n'
            '<|im_start|>user\nsome text\n<|im_start|>assistant\n'
            '{"tool": "playlist", "args": {"action": "create"}, "mood": "happy"}'
        )
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "playlist"
        assert parsed["args"]["action"] == "create"

    def test_strips_chat_template_tokens(self):
        raw = '<|im_start|>assistant\n{"tool": "none", "args": {}, "mood": "neutral"}<|im_end|>'
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "none"


class TestBuildDynamicPrompt:
    def test_includes_available_tools(self):
        deps = {"scheduler": True, "music": True, "brain": True}
        prompt = build_dynamic_prompt(deps)
        assert '"schedule"' in prompt
        assert '"music"' in prompt

    def test_marks_missing_tools_offline(self):
        deps = {"brain": True}  # no scheduler, no music, etc.
        prompt = build_dynamic_prompt(deps)
        assert "OFFLINE" in prompt

    def test_atmosphere_always_available(self):
        # atmosphere has check=None, so it's always included
        deps = {}
        prompt = build_dynamic_prompt(deps)
        assert '"atmosphere"' in prompt
        assert "atmosphere" in prompt.lower()
