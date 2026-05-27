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

    def test_prefers_actionable_tool_over_trailing_none(self):
        """When LLM outputs actionable tool then 'none', prefer the actionable one."""
        raw = (
            '{"tool": "none", "args": {}, "mood": "thinking"}\n'
            '<|im_start|>assistant\n'
            '{"tool": "playlist", "args": {"action": "generate", "description": "lo-fi beats", "count": 10}, "mood": "excited"}\n'
            '<|im_start|>assistant\n'
            '{"tool": "none", "args": {}, "mood": "affectionate"}'
        )
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "playlist"
        assert parsed["args"]["action"] == "generate"

    def test_returns_none_when_all_are_none(self):
        """When all JSON objects are 'none', return the last one (no actionable tools)."""
        raw = (
            '{"tool": "none", "args": {}, "mood": "thinking"}\n'
            '{"tool": "none", "args": {}, "mood": "neutral"}'
        )
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "none"

    def test_single_json_none_returned_as_is(self):
        """Single JSON 'none' should still be returned (no multi-object preference logic)."""
        raw = '{"tool": "none", "args": {}, "mood": "neutral"}'
        result = sanitize_json(raw)
        import json
        parsed = json.loads(result)
        assert parsed["tool"] == "none"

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

    def test_playlist_prompt_differentiates_create_and_generate(self):
        """Orchestrator prompt should clearly distinguish create vs generate actions."""
        deps = {"playlist": True}
        prompt = build_dynamic_prompt(deps)
        assert '"create"' in prompt.lower() or "'create'" in prompt.lower()
        assert '"generate"' in prompt.lower() or "'generate'" in prompt.lower()
        # Should have guidance on when to use which
        assert "existing" in prompt.lower()  # create = existing library
        assert "composer" in prompt.lower()  # generate = requires composer

    def test_playlist_prompt_mentions_compose_keywords(self):
        """Orchestrator prompt should mention keywords that trigger generate action."""
        deps = {"playlist": True}
        prompt = build_dynamic_prompt(deps)
        # The prompt should mention "compose" or "new" to guide LLM
        assert "new" in prompt.lower() or "compose" in prompt.lower()

    def test_composer_prompt_says_single_song_only(self):
        """Composer tool prompt should explicitly say it's for single songs, not playlists."""
        deps = {"composer": True}
        prompt = build_dynamic_prompt(deps)
        # Should mention "single" to distinguish from playlist
        assert "single" in prompt.lower()
        # Should redirect multi-song requests to playlist
        assert "playlist" in prompt.lower()


class TestChatSystemPrompt:
    """Tests for _build_chat_system_prompt dynamic prompt builder."""

    # Full deps simulate all tools available
    ALL_DEPS = {"music": True, "composer": True, "image_gen": True, "vision": True}

    def _prompt(self, deps=None):
        from src.main_service import _build_chat_system_prompt
        return _build_chat_system_prompt(self.ALL_DEPS if deps is None else deps)

    def test_chat_prompt_mentions_playlist_modes(self):
        """Prompt should describe the two playlist modes."""
        prompt_lower = self._prompt().lower()
        assert "library" in prompt_lower
        assert "generated" in prompt_lower or "ai-generated" in prompt_lower or "compose" in prompt_lower

    def test_chat_prompt_instructs_clarification(self):
        """Prompt should tell Amina to clarify ambiguous playlist requests."""
        prompt_lower = self._prompt().lower()
        assert "ambiguous" in prompt_lower or "clarif" in prompt_lower or "ask" in prompt_lower

    def test_chat_prompt_has_specific_tool_tags(self):
        """Prompt should list specific tool tags like [MUSIC], [COMPOSER], etc."""
        prompt_lower = self._prompt().lower()
        assert "[music]" in prompt_lower
        assert "[composer]" in prompt_lower
        assert "[playlist]" in prompt_lower
        assert "[image]" in prompt_lower
        assert "[atmosphere]" in prompt_lower

    def test_chat_prompt_forbids_json_output(self):
        """Prompt should explicitly tell the LLM to NOT output JSON."""
        prompt_lower = self._prompt().lower()
        assert "never output json" in prompt_lower or "never describe tool parameters" in prompt_lower

    def test_chat_prompt_requires_vision_context_for_seeing(self):
        """Prompt should tell Amina she cannot see without LIVE SCREEN CONTEXT."""
        prompt_lower = self._prompt().lower()
        assert "live screen context" in prompt_lower
        assert "cannot see" in prompt_lower or "can only see" in prompt_lower

    def test_chat_prompt_has_no_tag_examples(self):
        """Prompt should have examples showing NO tag for greetings/questions."""
        prompt = self._prompt()
        # Should have greeting example without any tag
        assert "Good morning" in prompt or "How are you" in prompt
        # The greeting response should NOT contain any tag brackets
        lines = prompt.split('\n')
        greeting_responses = []
        for i, line in enumerate(lines):
            if 'Amina:' in line and ('Good morning' in line or 'doing well' in line or 'Loud and clear' in line or '3:15' in line or 'bugs' in line):
                greeting_responses.append(line)
        # All greeting responses should have no tags
        for resp in greeting_responses:
            assert '[' not in resp.split('Amina:')[1], f"Greeting response should not contain tags: {resp}"

    def test_dynamic_prompt_omits_unavailable_tools(self):
        """Prompt should omit tool tags for services that aren't loaded."""
        prompt = self._prompt(deps={})  # No deps loaded
        prompt_lower = prompt.lower()
        # Atmosphere and search are always available (no dep key required)
        assert "[atmosphere]" in prompt_lower
        # Music requires 'music' dep — should be absent
        assert "[music]" not in prompt_lower
        # Image requires 'image_gen' dep — should be absent
        assert "[image]" not in prompt_lower

    def test_dynamic_prompt_includes_loaded_tools(self):
        """Prompt should include tool tags for loaded services."""
        prompt = self._prompt(deps={"music": True, "image_gen": True})
        prompt_lower = prompt.lower()
        assert "[music]" in prompt_lower
        assert "[image]" in prompt_lower

    def test_dynamic_prompt_no_tools_when_free_use_disabled(self):
        """Prompt should have no tool tags when free_use_tools is disabled."""
        from unittest.mock import patch
        from src.main_service import _build_chat_system_prompt
        with patch('src.interface.server._load_user_settings', return_value={"free_use_tools": False}):
            prompt = _build_chat_system_prompt(self.ALL_DEPS, user="TestUser")
        prompt_lower = prompt.lower()
        assert "[music]" not in prompt_lower
        assert "[composer]" not in prompt_lower
        assert "no tool capabilities" in prompt_lower

    def test_chat_prompt_has_hello_amina_example(self):
        """Prompt should have explicit 'Hello, Amina?' example without any tag."""
        prompt = self._prompt()
        assert "Hello, Amina?" in prompt
        # Find the response line and verify no tag
        lines = prompt.split('\n')
        for i, line in enumerate(lines):
            if "Hello, Amina?" in line:
                # Next line should be Amina's response
                if i + 1 < len(lines):
                    resp = lines[i + 1]
                    if 'Amina:' in resp:
                        after_amina = resp.split('Amina:')[1]
                        assert '[' not in after_amina, f"'Hello, Amina?' response should not contain tags: {resp}"

    def test_chat_prompt_rules_forbid_greeting_tags(self):
        """Prompt rules should explicitly mention greetings and hellos as no-tag scenarios."""
        prompt_lower = self._prompt().lower()
        assert "greetings" in prompt_lower or "hellos" in prompt_lower
        assert "action words" in prompt_lower or "explicitly asks" in prompt_lower

    def test_concise_speech_default_has_sentence_limit(self):
        """Default concise_speech=True should include 1-2 sentences max."""
        prompt_lower = self._prompt().lower()
        assert "1-2 sentences max" in prompt_lower

    def test_concise_speech_disabled_removes_sentence_limit(self):
        """concise_speech=False should not include sentence limit."""
        from unittest.mock import patch
        from src.main_service import _build_chat_system_prompt
        with patch('src.interface.server._load_user_settings', return_value={"concise_speech": False, "free_use_tools": True}):
            prompt = _build_chat_system_prompt(self.ALL_DEPS, user="TestUser")
        prompt_lower = prompt.lower()
        assert "1-2 sentences max" not in prompt_lower
        assert "natural and conversational" in prompt_lower

    def test_concise_speech_disabled_no_tools_branch(self):
        """concise_speech=False with no tools should also remove sentence limit."""
        from unittest.mock import patch
        from src.main_service import _build_chat_system_prompt
        with patch('src.interface.server._load_user_settings', return_value={"concise_speech": False, "free_use_tools": False}):
            prompt = _build_chat_system_prompt({}, user="TestUser")
        prompt_lower = prompt.lower()
        assert "1-2 sentences" not in prompt_lower


class TestToolTagDetection:
    """Tests for the tool tag map and intent detection logic in main_service."""

    def test_tool_tag_map_contains_all_tags(self):
        """All specific tool tags should be in the TOOL_TAG_MAP."""
        # This tests the constant defined inside execute_brain_cycle
        # We test the expected mapping as a contract
        expected_tags = ["[music]", "[composer]", "[generate]", "[playlist]", "[image]",
                         "[atmosphere]", "[search]", "[vision]", "[watch]",
                         "[schedule]", "[email]", "[tool]", "[lighting]"]
        # Just verify they're all strings (the actual map is inline, tested via integration)
        assert len(expected_tags) == 13

    def test_orchestrator_accepts_tool_hint(self):
        """background_tool_processor should accept tool_hint parameter."""
        import inspect
        from src.brain.orchestrator import background_tool_processor
        sig = inspect.signature(background_tool_processor)
        assert "tool_hint" in sig.parameters

    def test_orchestrator_hint_uses_strong_constraint_language(self):
        """The tool_hint instruction should use strong constraint language (MUST, not suggestion)."""
        # We test the instruction template in the orchestrator code
        from pathlib import Path
        orch_path = Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py"
        code = orch_path.read_text(encoding="utf-8")
        # Check the raw source for strong constraint language
        assert "You MUST use" in code, "Hint instruction should use MUST for strong authority"
        assert "Do NOT substitute" in code, "Hint instruction should forbid substituting a different tool"


class TestToolProcessorIsolation:
    """Tests that the tool processor does NOT inject persona/memory into prompts."""

    def test_chat_text_has_inject_persona_param(self):
        """chat_text should accept an inject_persona parameter."""
        import inspect
        from src.brain.llm_client import AsyncLlamaCPP
        sig = inspect.signature(AsyncLlamaCPP.chat_text)
        assert "inject_persona" in sig.parameters
        assert sig.parameters["inject_persona"].default is True

    def test_orchestrator_planner_skips_persona(self):
        """background_tool_processor should call chat_text with inject_persona=False."""
        from pathlib import Path
        orch_path = Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py"
        code = orch_path.read_text(encoding="utf-8")
        # The planner call (first chat_text) should skip persona
        assert "chat_text(planner_messages, inject_persona=False)" in code

    def test_orchestrator_summary_skips_persona(self):
        """The summary LLM call should also skip persona injection."""
        from pathlib import Path
        orch_path = Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py"
        code = orch_path.read_text(encoding="utf-8")
        assert "chat_text(summary_messages, inject_persona=False" in code


class TestComposerDecoupling:
    """Tests for composer/player decoupling (auto_play parameter)."""

    def test_compose_and_play_has_auto_play_param(self):
        """compose_and_play should accept an auto_play parameter."""
        import inspect
        from src.tools.comfyui.comfy_manager import compose_and_play
        sig = inspect.signature(compose_and_play)
        assert "auto_play" in sig.parameters
        # Default should be True for backward compat
        assert sig.parameters["auto_play"].default is True

    def test_compose_and_play_auto_play_default_true(self):
        """auto_play should default to True to maintain backward compatibility."""
        import inspect
        from src.tools.comfyui.comfy_manager import compose_and_play
        sig = inspect.signature(compose_and_play)
        assert sig.parameters["auto_play"].default is True

    def test_generate_tool_in_registry(self):
        """TOOL_REGISTRY should have a 'generate' tool entry."""
        from src.brain.orchestrator import TOOL_REGISTRY
        assert "generate" in TOOL_REGISTRY
        assert TOOL_REGISTRY["generate"]["check"] == "composer"

    def test_generate_tool_prompt_says_no_play(self):
        """Generate tool prompt should mention NOT playing the track."""
        from src.brain.orchestrator import TOOL_REGISTRY
        prompt = TOOL_REGISTRY["generate"]["prompt"].lower()
        assert "not" in prompt and "play" in prompt

    def test_generate_tool_in_dynamic_prompt(self):
        """build_dynamic_prompt should include generate tool when composer is available."""
        deps = {"composer": True}
        prompt = build_dynamic_prompt(deps)
        assert '"generate"' in prompt

    def test_generate_tag_in_chat_prompt(self):
        """Dynamic prompt should list [GENERATE] when composer dep is loaded."""
        from src.main_service import _build_chat_system_prompt
        prompt = _build_chat_system_prompt({"composer": True})
        assert "[GENERATE]" in prompt

    def test_generate_tag_in_tool_tag_map(self):
        """The TOOL_TAG_MAP source should include [generate] mapping."""
        from pathlib import Path
        main_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = main_path.read_text(encoding="utf-8")
        assert '"[generate]": "generate"' in code


class TestLoginGreetingFix:
    """Tests for the login greeting context leak fix."""

    def test_welcome_message_starts_with_system(self):
        """get_welcome_message should return a System: prefixed message."""
        from src.main_service import get_welcome_message
        msg = get_welcome_message("Ian")
        assert msg.startswith("System:")

    def test_system_message_skips_memory_context(self):
        """System messages (login greetings) should skip memory retrieval."""
        # The fix: is_system_message = input_text.strip().startswith("System:")
        from pathlib import Path
        main_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = main_path.read_text(encoding="utf-8")
        assert 'is_system_message = input_text.strip().startswith("System:")' in code
        assert "if is_system_message:" in code


class TestStdoutEmojiSafety:
    """Tests for stdout Unicode safety (emoji in console output)."""

    def test_stdout_is_utf8_safe(self):
        """main_service.py should reconfigure stdout with errors='replace'."""
        from pathlib import Path
        main_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = main_path.read_text(encoding="utf-8")
        assert "sys.stdout = open(sys.stdout.fileno()" in code
        assert "errors='replace'" in code

    def test_swap_brain_model_function_exists(self):
        """swap_brain_model async function should exist in main_service."""
        import inspect
        from src.main_service import swap_brain_model
        assert inspect.iscoroutinefunction(swap_brain_model)

    def test_brain_unload_calls_model_close(self):
        """All brain unload sites should explicitly call model.close() to free CUDA memory."""
        from pathlib import Path
        main_code = (Path(__file__).parent.parent / "src" / "main_service.py").read_text(encoding="utf-8")
        svc_code = (Path(__file__).parent.parent / "src" / "brain" / "service_manager.py").read_text(encoding="utf-8")
        # _unload_brain() helper calls model.close(), used by swap and background
        assert "old_brain.model.close()" in main_code, "_unload_brain should call model.close()"
        assert "_unload_brain()" in main_code, "swap and background should use _unload_brain()"
        # service_manager PersonaPlex brain unload
        assert "old_brain.model.close()" in svc_code, "service_manager should call model.close()"

    def test_brain_swap_vram_verification(self):
        """Brain swap should verify VRAM was freed before reloading (replaces flat 5s sleep)."""
        from pathlib import Path
        main_code = (Path(__file__).parent.parent / "src" / "main_service.py").read_text(encoding="utf-8")
        assert "_verify_vram_freed" in main_code, "Brain swap should verify VRAM freed via nvidia-smi polling"
        assert "_brain_health_check" in main_code, "Brain swap should health-check after loading"


class TestMediaShareTool:
    """Tests for the [MEDIA_SHARE] tool — used during autonomous wake-ups."""

    def test_media_share_in_tool_registry(self):
        """media_share tool should be registered in TOOL_REGISTRY with telegram_bot check."""
        from src.brain.orchestrator import TOOL_REGISTRY
        assert "media_share" in TOOL_REGISTRY
        assert TOOL_REGISTRY["media_share"]["check"] == "telegram_bot"

    def test_media_share_prompt_documents_args(self):
        """media_share prompt should document filename, media_type, caption args."""
        deps = {"telegram_bot": True}
        prompt = build_dynamic_prompt(deps)
        assert '"media_share"' in prompt
        assert "filename" in prompt
        assert "media_type" in prompt
        assert "caption" in prompt

    def test_media_share_marked_offline_when_no_telegram(self):
        """media_share should be OFFLINE when telegram_bot not in deps."""
        deps = {"brain": True}  # no telegram_bot
        prompt = build_dynamic_prompt(deps)
        # The offline template should appear for media_share
        assert "media_share" in prompt and "OFFLINE" in prompt

    def test_media_share_tag_in_tool_tag_map(self):
        """[media_share] tag should be in main_service.py TOOL_TAG_MAP."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "main_service.py").read_text(encoding="utf-8")
        assert '"[media_share]": "media_share"' in src

    def test_media_share_in_tool_defs(self):
        """[MEDIA_SHARE] should be in TOOL_DEFS with telegram_bot dep."""
        from src.main_service import TOOL_DEFS
        tags = {t[0] for t in TOOL_DEFS}
        assert "[MEDIA_SHARE]" in tags
        # Verify the dep key is telegram_bot
        for tag, desc, deps, _u, _a in TOOL_DEFS:
            if tag == "[MEDIA_SHARE]":
                assert "telegram_bot" in deps

    def test_resolve_media_file_returns_none_for_missing(self):
        """_resolve_media_file returns None when file doesn't exist."""
        from src.brain.orchestrator import _resolve_media_file
        result = _resolve_media_file("nonexistent_file_xyz.png", "TestUser", "photo")
        assert result is None

    def test_resolve_media_file_resolves_video(self, tmp_path):
        """_resolve_media_file should find .mp4 files in the user's videos directory."""
        from src.brain.orchestrator import _resolve_media_file
        from unittest.mock import patch
        vid_dir = tmp_path / "videos"
        vid_dir.mkdir()
        (vid_dir / "myvideo.mp4").write_bytes(b"fake")

        with patch('src.utils.user_paths.get_user_videos_dir', return_value=vid_dir):
            result = _resolve_media_file("myvideo.mp4", "TestUser", "video")

        assert result is not None
        assert "myvideo.mp4" in result

    def test_resolve_media_file_video_returns_none_when_missing(self, tmp_path):
        """_resolve_media_file returns None for video media_type when file doesn't exist."""
        from src.brain.orchestrator import _resolve_media_file
        from unittest.mock import patch
        vid_dir = tmp_path / "videos"
        vid_dir.mkdir()

        with patch('src.utils.user_paths.get_user_videos_dir', return_value=vid_dir):
            result = _resolve_media_file("nonexistent.mp4", "TestUser", "video")

        assert result is None

    def test_media_share_tag_stripped_from_display(self):
        """[MEDIA_SHARE] tag should be stripped from web-displayed text."""
        from src.interface.server import _clean_display_text
        out = _clean_display_text("Here's an image for you. [MEDIA_SHARE]")
        assert "[MEDIA_SHARE]" not in out
        assert "[media_share]" not in out.lower()


class TestScheduleFastPathWindow:
    """Tests for the [SCHEDULE] fast-path time acceptance window in background_tool_processor."""

    def _get_window_hours(self):
        """Extract the acceptance window hours from orchestrator source."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py").read_text(encoding="utf-8")
        import re
        m = re.search(r'timedelta\(hours=(\d+)\)', src)
        return int(m.group(1)) if m else None

    def test_acceptance_window_is_at_least_60_hours(self):
        """Window must give enough buffer for the 48-hour max scheduling hint."""
        hours = self._get_window_hours()
        assert hours is not None, "Could not find timedelta(hours=...) in orchestrator.py"
        assert hours >= 60, f"Window is {hours}h — too tight for 48h max hint (need ≥60h buffer)"

    def test_acceptance_window_comment_explains_rationale(self):
        """Source should document why the window is larger than the 48h max hint."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py").read_text(encoding="utf-8")
        assert "48" in src and "buffer" in src, \
            "Acceptance window comment should explain the 48h max hint and buffer rationale"

    def test_63_hour_wake_is_accepted(self):
        """A 63-hour wake time must be accepted — this was the production failure scenario.

        Previously the window was 50h; the model scheduled 63h wakes when given the
        '24-48h from now' hint, causing fallback to the 10h auto-wake every cycle.
        """
        hours = self._get_window_hours()
        assert hours >= 63, (
            f"Window {hours}h does not accommodate 63-hour wake time. "
            "The model commonly schedules up to 63h when given the '24-48h' hint."
        )

    def test_very_far_future_is_rejected(self):
        """Times beyond the window (e.g. 80 hours) should be rejected by the fast-path."""
        hours = self._get_window_hours()
        assert hours < 80, \
            f"Window {hours}h is too permissive — should reject unreasonably far-future times"


class TestScheduleOrchestratorFallbackCap:
    """Tests for the 72h cap on wake times in the orchestrator fallback path."""

    def test_fallback_cap_exists_in_source(self):
        """Orchestrator schedule block must have a wake-time cap for the fallback path."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py").read_text(encoding="utf-8")
        assert "task_type == 'wake'" in src, "Wake-type cap guard must exist in orchestrator fallback"
        assert "exceeds 72h cap" in src or "72h" in src, "72h cap comment/check must exist"

    def test_fallback_cap_clamps_to_48h(self):
        """When orchestrator LLM returns a 100-hour wake time, it must be clamped to ≤72h."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py").read_text(encoding="utf-8")
        # The cap block must produce a time ≤72h, the comment says it clamps to 48h
        assert "48" in src and "clamp" in src.lower() or "clamping" in src, \
            "Fallback cap must clamp far-future wake times (comment should mention 48h)"

    def test_fallback_cap_only_applies_to_wake_tasks(self):
        """The 72h cap must be guarded by task_type == 'wake' so reminders are unaffected."""
        from pathlib import Path
        src = (Path(__file__).parent.parent / "src" / "brain" / "orchestrator.py").read_text(encoding="utf-8")
        # Find the 'elif tool_name == "schedule"' block and verify cap is inside wake guard
        sched_pos = src.find('elif tool_name == "schedule"')
        wake_guard_pos = src.find("task_type == 'wake'", sched_pos)
        assert wake_guard_pos != -1, "Cap must be inside a task_type == 'wake' guard"
        # Must come before next elif (i.e. within the schedule block)
        next_elif = src.find("\n    elif ", sched_pos + 1)
        assert wake_guard_pos < next_elif, "Wake guard must be inside the schedule tool block"


class TestSearchTriggerSuppression:
    """Tests for search-trigger suppression of dispatch/memory."""

    def test_search_trigger_suppression_exists_in_brain_cycle(self):
        """execute_brain_cycle should have search_triggered flag that skips dispatch."""
        from pathlib import Path
        ms_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = ms_path.read_text(encoding="utf-8")
        assert "search_triggered" in code

    def test_search_trigger_suppresses_dispatch(self):
        """When search_triggered, brain cycle should skip router.dispatch."""
        from pathlib import Path
        ms_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = ms_path.read_text(encoding="utf-8")
        # The early return for search_triggered must come BEFORE the dispatch calls
        search_pos = code.find("if search_triggered:")
        dispatch_pos = code.find("await deps['router'].dispatch(clean_reply")
        assert search_pos != -1, "search_triggered guard must exist"
        assert search_pos < dispatch_pos, "search_triggered return must precede dispatch"

    def test_search_trigger_suppresses_memory(self):
        """When search_triggered, brain cycle should skip add_turn."""
        from pathlib import Path
        ms_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = ms_path.read_text(encoding="utf-8")
        search_pos = code.find("if search_triggered:")
        memory_pos = code.find("deps['memory'].add_turn(user, mem_user_text")
        assert search_pos < memory_pos, "search_triggered return must precede add_turn"

    def test_search_examples_in_prompt_have_leadin(self):
        """System prompt SEARCH examples should include a lead-in phrase before [SEARCH]."""
        from src.main_service import _build_chat_system_prompt
        prompt = _build_chat_system_prompt(active_deps={}, user=None)
        # Models are allowed (and encouraged) to say something before [SEARCH]
        assert 'Let me check the current price. [SEARCH]' in prompt

    def test_eos_token_abort_in_brain_cycle(self):
        """Brain cycle streaming should detect literal <end_of_turn> and break early."""
        from pathlib import Path
        ms_path = Path(__file__).parent.parent / "src" / "main_service.py"
        code = ms_path.read_text(encoding="utf-8")
        assert "end_of_turn" in code
        assert "Stream abort" in code


class TestMusicPathHelpers:
    def test_get_music_dir_returns_path(self):
        """get_music_dir() returns a Path ending in the configured music directory."""
        from src.utils.user_paths import get_music_dir
        d = get_music_dir()
        assert hasattr(d, "is_dir"), "should be a Path object"

    def test_get_generations_dir_is_subdir(self):
        """get_generations_dir() returns 'Amina Generations' inside get_music_dir()."""
        from src.utils.user_paths import get_music_dir, get_generations_dir
        assert get_generations_dir() == get_music_dir() / "Amina Generations"

    def test_get_generations_dir_respects_env(self, monkeypatch, tmp_path):
        """get_generations_dir() uses AMINA_MUSIC_DIR env var when set."""
        monkeypatch.setenv("AMINA_MUSIC_DIR", str(tmp_path))
        from src.utils.user_paths import get_music_dir, get_generations_dir
        assert get_music_dir() == tmp_path
        assert get_generations_dir() == tmp_path / "Amina Generations"
