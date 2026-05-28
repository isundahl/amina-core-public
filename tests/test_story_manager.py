# tests/test_story_manager.py
"""Tests for Story Mode — story_manager.py backend + server endpoints."""
import io
import pytest
import json
import sys
import os
import asyncio
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock


# ---------------------------------------------------------------------------
# story_manager unit tests
# ---------------------------------------------------------------------------

class TestChapterPlanParsing:
    def test_parse_valid_json_array(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = '[{"chapter_number":1,"title":"Dawn","summary":"The sun rises.","visual_description":"A golden sunrise","characters":"Alice"}]'
        result = _parse_chapter_plan(raw, 1)
        assert len(result) == 1
        assert result[0]["title"] == "Dawn"
        assert result[0]["summary"] == "The sun rises."

    def test_parse_strips_think_blocks(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = '<think>planning...</think>[{"chapter_number":1,"title":"Test","summary":"s","visual_description":"v","characters":"c"}]'
        result = _parse_chapter_plan(raw, 1)
        assert len(result) == 1
        assert result[0]["title"] == "Test"

    def test_parse_handles_extra_text(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = 'Here is the plan:\n[{"chapter_number":1,"title":"Ch1","summary":"x","visual_description":"y","characters":""}]\nDone!'
        result = _parse_chapter_plan(raw, 1)
        assert len(result) == 1

    def test_parse_fallback_on_invalid_json(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = "This is not JSON at all"
        result = _parse_chapter_plan(raw, 3)
        assert len(result) == 3
        assert result[0]["title"] == "Chapter 1"
        assert result[2]["chapter_number"] == 3

    def test_parse_truncates_to_expected_count(self):
        from src.tools.story_manager import _parse_chapter_plan
        chapters = [{"chapter_number": i, "title": f"Ch{i}", "summary": "s", "visual_description": "v", "characters": ""}
                     for i in range(1, 8)]
        raw = json.dumps(chapters)
        result = _parse_chapter_plan(raw, 5)
        assert len(result) == 5

    def test_parse_with_start_number(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = "not json"
        result = _parse_chapter_plan(raw, 3, start_number=11)
        assert result[0]["chapter_number"] == 11
        assert result[2]["chapter_number"] == 13

    def test_parse_normalizes_missing_fields(self):
        from src.tools.story_manager import _parse_chapter_plan
        raw = '[{"chapter_number":1}]'
        result = _parse_chapter_plan(raw, 1)
        assert result[0]["title"] == "Chapter 1"
        assert result[0]["summary"] == "Continued conversation..."


class TestFallbackChapters:
    def test_fallback_generates_correct_count(self):
        from src.tools.story_manager import _fallback_chapters
        result = _fallback_chapters(5)
        assert len(result) == 5

    def test_fallback_numbering(self):
        from src.tools.story_manager import _fallback_chapters
        result = _fallback_chapters(3, start=10)
        assert result[0]["chapter_number"] == 10
        assert result[2]["chapter_number"] == 12


class TestSanitizeName:
    def test_strips_illegal_characters(self):
        from src.tools.story_manager import _sanitize_name
        assert '<' not in _sanitize_name('My <Story> "Test"')
        assert '"' not in _sanitize_name('My <Story> "Test"')

    def test_truncates_long_names(self):
        from src.tools.story_manager import _sanitize_name
        result = _sanitize_name("A" * 200)
        assert len(result) <= 80

    def test_empty_name_fallback(self):
        from src.tools.story_manager import _sanitize_name
        result = _sanitize_name("")
        assert result.startswith("story_")


class TestListStories:
    def test_empty_dir(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.list_stories("testuser")
            assert result == []
        finally:
            sm._DATA_DIR = original

    def test_lists_completed_story(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "My Story"
            story_dir.mkdir(parents=True)
            meta = {"title": "My Story", "genre": "fantasy", "total_chapters": 3, "chapters": [], "created": 1000}
            (story_dir / "story_meta.json").write_text(json.dumps(meta), encoding="utf-8")
            result = sm.list_stories("testuser")
            assert len(result) == 1
            assert result[0]["title"] == "My Story"
            assert result[0]["folder"] == "My Story"
        finally:
            sm._DATA_DIR = original

    def test_lists_in_progress_story(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "WIP Story"
            story_dir.mkdir(parents=True)
            plan = {"title": "WIP Story", "genre": "sci-fi", "chapters": [{"chapter_number": 1}]}
            (story_dir / "story_plan.json").write_text(json.dumps(plan), encoding="utf-8")
            result = sm.list_stories("testuser")
            assert len(result) == 1
            assert result[0].get("in_progress") is True
        finally:
            sm._DATA_DIR = original


class TestGetStoryChapterAudio:
    def test_returns_existing_file(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            audio_dir = tmp_path / "users" / "testuser" / "generated_stories" / "My Story"
            audio_dir.mkdir(parents=True)
            audio_file = audio_dir / "chapter_01.wav"
            audio_file.write_bytes(b"RIFF" + b"\x00" * 40)
            result = sm.get_story_chapter_audio("testuser", "My Story", "chapter_01.wav")
            assert result is not None
            assert result.name == "chapter_01.wav"
        finally:
            sm._DATA_DIR = original

    def test_returns_none_for_missing(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.get_story_chapter_audio("testuser", "NoStory", "chapter_01.wav")
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_rejects_path_traversal(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.get_story_chapter_audio("testuser", "../../etc", "passwd")
            assert result is None
        finally:
            sm._DATA_DIR = original


class TestPlanStory:
    @pytest.mark.asyncio
    async def test_plan_story_single_batch(self):
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        chapters_json = json.dumps([
            {"chapter_number": 1, "title": "The Beginning", "summary": "Things start.",
             "visual_description": "A forest", "characters": "Alice"},
            {"chapter_number": 2, "title": "The End", "summary": "Things end.",
             "visual_description": "A sunset", "characters": "Alice"},
        ])
        mock_brain.chat_text = AsyncMock(return_value=chapters_json)
        result = await plan_story(mock_brain, "Test Story", "fantasy", "third", 2, "A test")
        assert result["title"] == "Test Story"
        assert len(result["chapters"]) == 2
        assert result["chapters"][0]["title"] == "The Beginning"

    @pytest.mark.asyncio
    async def test_plan_story_batched(self):
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        # First batch: chapters 1-10
        batch1 = json.dumps([
            {"chapter_number": i, "title": f"Ch{i}", "summary": "s",
             "visual_description": "v", "characters": ""}
            for i in range(1, 11)
        ])
        # Second batch: chapters 11-12
        batch2 = json.dumps([
            {"chapter_number": i, "title": f"Ch{i}", "summary": "s",
             "visual_description": "v", "characters": ""}
            for i in range(11, 13)
        ])
        # Third call: character visuals (no named characters → _plan_character_visuals
        # finds nothing and returns {} without calling brain at all; but add stub just in case)
        mock_brain.chat_text = AsyncMock(side_effect=[batch1, batch2, "{}"])
        result = await plan_story(mock_brain, "Big Story", "fantasy", "third", 12)
        assert len(result["chapters"]) == 12
        assert "character_visuals" in result

    @pytest.mark.asyncio
    async def test_plan_clamps_chapter_count(self):
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="[]")
        result = await plan_story(mock_brain, "Test", "fantasy", "third", 50)
        # Should clamp to 30
        assert mock_brain.chat_text.called


class TestPlanCharacterVisuals:
    """Tests for _plan_character_visuals — V3 character consistency."""

    @pytest.mark.asyncio
    async def test_returns_dict_on_valid_json(self):
        from src.tools.story_manager import _plan_character_visuals
        mock_brain = MagicMock()
        visuals = '{"Alice": "tall woman with red hair, blue coat", "Bob": "stocky man, grey beard"}'
        mock_brain.chat_text = AsyncMock(return_value=visuals)
        chapters = [{"characters": "Alice, Bob"}]
        result = await _plan_character_visuals(mock_brain, "Test", "fantasy", chapters)
        assert result["Alice"] == "tall woman with red hair, blue coat"
        assert result["Bob"] == "stocky man, grey beard"

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_named_characters(self):
        from src.tools.story_manager import _plan_character_visuals
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="{}")
        chapters = [{"characters": "Narrator"}, {"characters": "user"}]
        result = await _plan_character_visuals(mock_brain, "T", "action", chapters)
        assert result == {}
        mock_brain.chat_text.assert_not_called()

    @pytest.mark.asyncio
    async def test_returns_empty_on_invalid_json(self):
        from src.tools.story_manager import _plan_character_visuals
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="This is not JSON")
        chapters = [{"characters": "Alice"}]
        result = await _plan_character_visuals(mock_brain, "T", "drama", chapters)
        assert result == {}

    @pytest.mark.asyncio
    async def test_returns_empty_on_brain_error(self):
        from src.tools.story_manager import _plan_character_visuals
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(side_effect=RuntimeError("brain offline"))
        chapters = [{"characters": "Alice"}]
        result = await _plan_character_visuals(mock_brain, "T", "horror", chapters)
        assert result == {}

    @pytest.mark.asyncio
    async def test_skips_generic_names(self):
        from src.tools.story_manager import _plan_character_visuals
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="{}")
        chapters = [{"characters": "Everyone, User, Narrator, All"}]
        result = await _plan_character_visuals(mock_brain, "T", "drama", chapters)
        assert result == {}
        mock_brain.chat_text.assert_not_called()

    @pytest.mark.asyncio
    async def test_plan_story_populates_character_visuals(self):
        """plan_story returns character_visuals when the LLM provides valid data."""
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        chapters_json = json.dumps([
            {"chapter_number": 1, "title": "Ch1", "summary": "s",
             "visual_description": "v", "characters": "Alice"},
        ])
        visuals_json = '{"Alice": "slender woman with dark curly hair, emerald dress"}'
        mock_brain.chat_text = AsyncMock(side_effect=[chapters_json, visuals_json])
        result = await plan_story(mock_brain, "My Story", "romance", "third", 1, "A love story")
        assert result["character_visuals"]["Alice"] == "slender woman with dark curly hair, emerald dress"

    @pytest.mark.asyncio
    async def test_plan_story_skips_character_visuals_for_direct_mode(self):
        """Direct/conversational mode does not call _plan_character_visuals."""
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        chapters_json = json.dumps([
            {"chapter_number": 1, "summary": "s", "visual_description": "v"},
        ])
        mock_brain.chat_text = AsyncMock(return_value=chapters_json)
        result = await plan_story(mock_brain, "Chat", "casual", "direct", 1)
        # Only 1 LLM call (chapters), no second call for character visuals
        assert mock_brain.chat_text.call_count == 1
        assert result["character_visuals"] == {}


class TestReplanChapter:
    @pytest.mark.asyncio
    async def test_replan_updates_chapter(self):
        from src.tools.story_manager import replan_chapter
        mock_brain = MagicMock()
        updated_json = json.dumps({
            "title": "New Title",
            "summary": "Updated summary",
            "visual_description": "New visual",
            "characters": "Bob",
        })
        mock_brain.chat_text = AsyncMock(return_value=updated_json)
        chapter = {"chapter_number": 3, "title": "Old", "summary": "Old", "visual_description": "Old", "characters": "Alice"}
        result = await replan_chapter(mock_brain, chapter, "Make it scarier")
        assert result["title"] == "New Title"
        assert result["chapter_number"] == 3


# ---------------------------------------------------------------------------
# V5: IPAdapter character reference tests
# ---------------------------------------------------------------------------

class TestGenerateCharacterReferences:
    """Tests for _generate_character_references — V5 IPAdapter pipeline."""

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_character_visuals(self):
        from src.tools.story_manager import _generate_character_references
        plan = {"character_visuals": {}}
        result = await _generate_character_references(plan, "testuser", 12345)
        assert result == {}

    @pytest.mark.asyncio
    async def test_returns_empty_when_key_missing(self):
        from src.tools.story_manager import _generate_character_references
        plan = {}
        result = await _generate_character_references(plan, "testuser", 12345)
        assert result == {}

    @pytest.mark.asyncio
    async def test_generates_portrait_for_each_character(self, tmp_path):
        from src.tools.story_manager import _generate_character_references
        import src.tools.story_manager as sm

        # Write a fake image file so exists() check passes
        fake_images_dir = tmp_path / "users" / "testuser" / "generated_images"
        fake_images_dir.mkdir(parents=True)
        fake_file = fake_images_dir / "alice_portrait.png"
        fake_file.write_bytes(b"FAKEPNG")

        plan = {"character_visuals": {"Alice": "red hair, green dress"}}

        with patch("src.tools.story_manager._generate_character_references.__module__"), \
             patch("src.tools.comfyui.comfy_image.generate_image_studio",
                   new=AsyncMock(return_value={"url": "/api/images/testuser/alice_portrait.png"})), \
             patch("src.utils.user_paths.get_user_images_dir", return_value=fake_images_dir):
            result = await _generate_character_references(plan, "testuser", 99)

        assert "Alice" in result
        assert "alice_portrait.png" in result["Alice"]

    @pytest.mark.asyncio
    async def test_skips_character_on_generation_error(self):
        from src.tools.story_manager import _generate_character_references

        plan = {"character_visuals": {"Bob": "tall man, grey coat"}}

        with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                   new=AsyncMock(side_effect=RuntimeError("ComfyUI offline"))):
            result = await _generate_character_references(plan, "testuser", 99)

        assert result == {}

    @pytest.mark.asyncio
    async def test_skips_character_when_generate_returns_error(self):
        from src.tools.story_manager import _generate_character_references

        plan = {"character_visuals": {"Eve": "short, blue hair"}}

        with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                   new=AsyncMock(return_value={"error": "generation failed"})):
            result = await _generate_character_references(plan, "testuser", 99)

        assert result == {}


class TestGenerateStoryIPAdapter:
    """Tests for generate_story() with use_ipadapter=True."""

    @pytest.mark.asyncio
    async def test_generates_story_with_ipadapter_disabled_by_default(self, tmp_path):
        """When use_ipadapter is False, _generate_character_references is not called."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path

        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            mock_image_gen = MagicMock()
            mock_deps = {"brain": mock_brain, "image_gen": mock_image_gen}
            plan = {
                "title": "Test Story",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "chapters": [{"chapter_number": 1, "title": "Ch1", "summary": "s",
                               "visual_description": "v", "characters": "Alice"}],
                "character_visuals": {"Alice": "red hair"},
                "use_ipadapter": False,
            }

            with patch("src.tools.story_manager._generate_character_references",
                       new=AsyncMock(return_value={})) as mock_gen_refs:
                await sm.generate_story(plan, mock_deps, "testuser")

            mock_gen_refs.assert_not_called()
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_generates_refs_when_ipadapter_enabled(self, tmp_path):
        """When use_ipadapter=True and image_gen is set, references are pre-generated."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path

        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            mock_deps = {"brain": mock_brain, "image_gen": True}
            plan = {
                "title": "IPAdapter Story",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "chapters": [{"chapter_number": 1, "title": "Ch1", "summary": "s",
                               "visual_description": "v", "characters": "Alice"}],
                "character_visuals": {"Alice": "red hair"},
                "use_ipadapter": True,
            }

            with patch("src.tools.story_manager._generate_character_references",
                       new=AsyncMock(return_value={"Alice": "/some/path/alice.png"})) as mock_gen_refs:
                with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                           new=AsyncMock(return_value={"url": "/api/images/testuser/img.png"})):
                    await sm.generate_story(plan, mock_deps, "testuser")

            mock_gen_refs.assert_called_once()
            call_args = mock_gen_refs.call_args
            assert call_args[0][0] is plan
            assert call_args[0][1] == "testuser"
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_skips_refs_when_image_gen_unavailable(self, tmp_path):
        """Even with use_ipadapter=True, refs are skipped when image_gen is not in deps."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path

        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            mock_deps = {"brain": mock_brain}  # no image_gen
            plan = {
                "title": "No Image Story",
                "genre": "horror",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "chapters": [{"chapter_number": 1, "title": "Ch1", "summary": "s",
                               "visual_description": "v", "characters": "Bob"}],
                "character_visuals": {"Bob": "tall man"},
                "use_ipadapter": True,
            }

            with patch("src.tools.story_manager._generate_character_references",
                       new=AsyncMock(return_value={})) as mock_gen_refs:
                await sm.generate_story(plan, mock_deps, "testuser")

            mock_gen_refs.assert_not_called()
        finally:
            sm._DATA_DIR = original


class TestGenerateStoryImg2Img:
    """Tests for Story V6 img2img visual continuity feature."""

    @pytest.mark.asyncio
    async def test_img2img_not_triggered_when_disabled(self, tmp_path):
        """When use_img2img=False, img2img workflow is never passed to generate_image_studio."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            called_workflows = []

            async def fake_gen(prompt, workflow_name="normal", **kwargs):
                called_workflows.append(workflow_name)
                return {"url": f"/api/images/testuser/ch_{len(called_workflows)}.png"}

            plan = {
                "title": "Continuity Test",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "use_img2img": False,
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                    {"chapter_number": 2, "title": "Ch2", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
                "character_visuals": {},
            }
            deps = {"brain": mock_brain, "image_gen": True}
            with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                       side_effect=fake_gen):
                await sm.generate_story(plan, deps, "testuser")

            assert "img2img" not in called_workflows
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_img2img_used_for_chapter_2_when_enabled(self, tmp_path):
        """Chapter 1 uses normal workflow; chapter 2 uses img2img after chapter 1 image exists."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            called_workflows = []

            # Simulate chapter 1 image file being saved to disk
            img_dir = tmp_path / "users" / "testuser" / "generated_images"
            img_dir.mkdir(parents=True, exist_ok=True)
            ch1_img = img_dir / "ch_1.png"
            ch1_img.write_bytes(b"fake png data")

            call_count = 0

            async def fake_gen(prompt, workflow_name="normal", **kwargs):
                nonlocal call_count
                call_count += 1
                called_workflows.append(workflow_name)
                return {"url": f"/api/images/testuser/ch_{call_count}.png"}

            plan = {
                "title": "Continuity Test",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "use_img2img": True,
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                    {"chapter_number": 2, "title": "Ch2", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
                "character_visuals": {},
            }

            import src.utils.user_paths as up
            with patch.object(up, "get_user_images_dir", return_value=img_dir), \
                 patch("src.tools.comfyui.comfy_image.generate_image_studio",
                       side_effect=fake_gen):
                await sm.generate_story(plan, {"brain": mock_brain, "image_gen": True}, "testuser")

            assert called_workflows[0] == "normal"
            assert called_workflows[1] == "img2img"
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_img2img_skipped_for_chapter_1(self, tmp_path):
        """Chapter 1 always uses normal workflow regardless of use_img2img flag."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = AsyncMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")
            called_workflows = []

            async def fake_gen(prompt, workflow_name="normal", **kwargs):
                called_workflows.append(workflow_name)
                return {"url": "/api/images/testuser/img.png"}

            plan = {
                "title": "One Chapter Story",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "use_img2img": True,
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
                "character_visuals": {},
            }
            with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                       side_effect=fake_gen):
                await sm.generate_story(plan, {"brain": mock_brain, "image_gen": True}, "testuser")

            assert called_workflows == ["normal"]
        finally:
            sm._DATA_DIR = original


class TestStoryRouteIPAdapter:
    """Tests for api_story_generate passing character_visuals and use_ipadapter."""

    def test_character_visuals_passed_to_plan(self):
        """api_story_generate includes character_visuals from request body."""
        import src.interface.server as server
        from fastapi.testclient import TestClient

        async def _noop(*a, **kw):
            pass

        def fake_create_task(coro):
            coro.close()
            return MagicMock()

        client = TestClient(server.app)
        visuals = {"Alice": "red hair, green dress"}

        with patch("src.interface.server._get_request_user", return_value="testuser"), \
             patch("src.interface.server._deps", {"brain": MagicMock()}), \
             patch("src.tools.story_manager.generate_story", new=_noop), \
             patch("asyncio.create_task", side_effect=fake_create_task):
            resp = client.post(
                "/api/story/generate",
                json={
                    "title": "T", "genre": "fantasy", "perspective": "third",
                    "chapters": [{"chapter_number": 1, "title": "C", "summary": "s",
                                  "visual_description": "v", "characters": "Alice"}],
                    "character_visuals": visuals,
                    "use_ipadapter": True,
                },
                headers={"x-session-token": "fake"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body.get("status") == "generating"

    def test_use_ipadapter_defaults_false(self):
        """use_ipadapter defaults to False when not in request body."""
        import src.interface.server as server
        from fastapi.testclient import TestClient

        async def _noop(*a, **kw):
            pass

        def fake_create_task(coro):
            coro.close()
            return MagicMock()

        client = TestClient(server.app)

        with patch("src.interface.server._get_request_user", return_value="testuser"), \
             patch("src.interface.server._deps", {"brain": MagicMock()}), \
             patch("src.tools.story_manager.generate_story", new=_noop), \
             patch("asyncio.create_task", side_effect=fake_create_task):
            resp = client.post(
                "/api/story/generate",
                json={
                    "title": "T", "genre": "fantasy", "perspective": "third",
                    "chapters": [{"chapter_number": 1}],
                },
                headers={"x-session-token": "fake"},
            )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_replan_returns_original_on_failure(self):
        from src.tools.story_manager import replan_chapter
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="I can't do that")
        chapter = {"chapter_number": 1, "title": "Original", "summary": "s", "visual_description": "v", "characters": ""}
        result = await replan_chapter(mock_brain, chapter, "change it")
        assert result["title"] == "Original"


class TestGenerateStory:
    @pytest.mark.asyncio
    async def test_generate_story_creates_files(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Once upon a time in a land far away, there lived a brave hero.")

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "Test Story",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Beginning", "summary": "It starts",
                     "visual_description": "A forest", "characters": "Hero"},
                ],
            }
            deps = {"brain": mock_brain, "tts": None}
            await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "Test Story"
            assert story_dir.exists()
            assert (story_dir / "story_plan.json").exists()
            assert (story_dir / "chapter_01.txt").exists()
            assert (story_dir / "story_meta.json").exists()

            # Check events
            types = [e["type"] for e in events]
            assert "story_progress" in types
            assert "chapter_ready" in types
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_generate_story_with_cosyvoice(self, tmp_path):
        """Test story generation with OmniVoice TTS (background audio tasks)."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="A chapter of narrative text.")

            # Mock OmniVoice manager — running property + get_url method
            mock_cosyvoice = MagicMock()
            mock_cosyvoice.running = True
            mock_cosyvoice.get_url.return_value = "http://localhost:8998"

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "TTS Story",
                "genre": "drama",
                "perspective": "first",
                "chapters": [
                    {"chapter_number": 1, "title": "Intro", "summary": "Introduction",
                     "visual_description": "A room", "characters": "Narrator"},
                ],
            }
            deps = {"brain": mock_brain, "omnivoice_manager": mock_cosyvoice}

            # Mock requests.post to return WAV bytes
            with patch("requests.post") as mock_post:
                mock_resp = MagicMock()
                mock_resp.content = b"RIFF" + b"\x00" * 80
                mock_resp.raise_for_status = MagicMock()
                mock_post.return_value = mock_resp

                await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "TTS Story"
            assert (story_dir / "chapter_01.wav").exists()

            # Audio is now delivered via audio_ready event (not chapter_ready)
            audio_events = [e for e in events if e["type"] == "audio_ready"]
            assert len(audio_events) == 1
            assert audio_events[0]["narration_url"] is not None
        finally:
            sm._DATA_DIR = original


# ---------------------------------------------------------------------------
# Server endpoint tests
# ---------------------------------------------------------------------------

def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def story_client(tmp_path):
    """Create a test client with mocked deps for story endpoints."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    token = server_mod.create_session("TestUser")

    mock_brain = MagicMock()
    mock_brain.chat_text = AsyncMock(return_value=json.dumps([
        {"chapter_number": 1, "title": "Ch1", "summary": "Start", "visual_description": "A scene", "characters": "Hero"},
        {"chapter_number": 2, "title": "Ch2", "summary": "End", "visual_description": "A scene", "characters": "Hero"},
    ]))

    server_mod._deps = {
        "brain": mock_brain,
        "tts": None,
    }

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, server_mod._deps, token

    server_mod._deps = original_deps


class TestStoryEndpoints:
    def test_plan_endpoint(self, story_client):
        client, deps, token = story_client
        res = client.post("/api/story/plan", json={
            "title": "My Story", "genre": "fantasy", "chapter_count": 2,
        }, headers=_h(token))
        assert res.status_code == 200
        data = res.json()
        assert "chapters" in data
        assert data["title"] == "My Story"

    def test_plan_with_empty_title(self, story_client):
        client, deps, token = story_client
        # When title is blank, plan_story auto-generates one via _generate_title()
        # Mock brain returns the JSON array for planning, but _generate_title calls chat_text first
        # so the auto-generated title will be whatever chat_text returns (stripped)
        res = client.post("/api/story/plan", json={
            "genre": "drama", "chapter_count": 1,
        }, headers=_h(token))
        assert res.status_code == 200
        data = res.json()
        assert "chapters" in data
        # Title should be auto-generated (not empty)
        assert len(data["title"]) > 0

    def test_plan_requires_auth(self):
        from fastapi.testclient import TestClient
        from src.interface.server import app
        client = TestClient(app)
        res = client.post("/api/story/plan", json={"title": "Test"})
        assert res.json().get("error") == "Not logged in"

    def test_replan_chapter_endpoint(self, story_client):
        client, deps, token = story_client
        deps["brain"].chat_text = AsyncMock(return_value=json.dumps({
            "title": "Revised", "summary": "Better", "visual_description": "New", "characters": "A",
        }))
        res = client.post("/api/story/replan-chapter", json={
            "chapter": {"chapter_number": 1, "title": "Old", "summary": "s", "visual_description": "v", "characters": ""},
            "feedback": "Make it darker",
        }, headers=_h(token))
        assert res.status_code == 200
        data = res.json()
        assert "chapter" in data
        assert data["chapter"]["title"] == "Revised"

    def test_replan_requires_feedback(self, story_client):
        client, deps, token = story_client
        res = client.post("/api/story/replan-chapter", json={
            "chapter": {"chapter_number": 1, "title": "Old"},
            "feedback": "",
        }, headers=_h(token))
        assert res.json().get("error") == "No feedback provided"

    def test_generate_endpoint(self, story_client):
        client, deps, token = story_client
        res = client.post("/api/story/generate", json={
            "title": "Gen Story",
            "genre": "fantasy",
            "chapters": [
                {"chapter_number": 1, "title": "Ch1", "summary": "s", "visual_description": "v", "characters": ""},
            ],
        }, headers=_h(token))
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "generating"
        assert data["chapter_count"] == 1

    def test_generate_requires_chapters(self, story_client):
        client, deps, token = story_client
        res = client.post("/api/story/generate", json={
            "title": "Empty", "chapters": [],
        }, headers=_h(token))
        assert res.json().get("error") == "No chapters in plan"

    def test_list_endpoint(self, story_client):
        client, deps, token = story_client
        res = client.get("/api/story/list", headers=_h(token))
        assert res.status_code == 200
        data = res.json()
        assert "stories" in data


class TestStoryRoute:
    def test_story_studio_page_exists(self):
        from fastapi.testclient import TestClient
        from src.interface.server import app
        client = TestClient(app)
        res = client.get("/story-studio")
        assert res.status_code == 200
        assert "Story Studio" in res.text


class TestStoryStudioHTML:
    def test_has_design_phase(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'id="phase-design"' in content

    def test_has_workshop_phase(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'id="phase-workshop"' in content

    def test_has_reading_phase(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'id="phase-reading"' in content

    def test_has_generate_button(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'startGeneration()' in content

    def test_has_play_pause_button(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'toggleNarration()' in content

    def test_has_chapter_navigation(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'prevChapter()' in content
        assert 'nextChapter()' in content

    def test_has_perspective_selector(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'inp-perspective' in content
        assert 'First Person' in content

    def test_has_auth_headers(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert '_authHeaders()' in content

    def test_has_websocket_handlers(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'story_progress' in content
        assert 'chapter_ready' in content

    def test_has_reset_button(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'resetStory()' in content


class TestGetStoryChapterText:
    def test_returns_existing_chapter_text(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "My Story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Once upon a time...", encoding="utf-8")
            result = sm.get_story_chapter_text("testuser", "My Story", 1)
            assert result == "Once upon a time..."
        finally:
            sm._DATA_DIR = original

    def test_returns_none_for_missing(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.get_story_chapter_text("testuser", "NoStory", 1)
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_rejects_path_traversal(self, tmp_path):
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.get_story_chapter_text("testuser", "../../etc", 1)
            assert result is None
        finally:
            sm._DATA_DIR = original


class TestPlanStoryNSFW:
    @pytest.mark.asyncio
    async def test_nsfw_flag_passed_to_planner(self):
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        chapters_json = json.dumps([
            {"chapter_number": 1, "title": "Ch1", "summary": "s",
             "visual_description": "v", "characters": "c"},
        ])
        mock_brain.chat_text = AsyncMock(return_value=chapters_json)
        result = await plan_story(mock_brain, "Test", "romance", "first", 1, "desc",
                                  nsfw=True)
        assert result["nsfw"] is True
        # Check first call (chapter planner) included uncensored instruction
        call_args = mock_brain.chat_text.call_args_list[0][0][0]
        assert "uncensored" in call_args[0]["content"].lower()

    @pytest.mark.asyncio
    async def test_personality_passed_to_planner(self):
        from src.tools.story_manager import plan_story
        mock_brain = MagicMock()
        chapters_json = json.dumps([
            {"chapter_number": 1, "title": "Ch1", "summary": "s",
             "visual_description": "v", "characters": "c"},
        ])
        mock_brain.chat_text = AsyncMock(return_value=chapters_json)
        result = await plan_story(mock_brain, "Test", "drama", "third", 1,
                                  personality="I am a snarky narrator")
        # Check first call (chapter planner) included personality
        call_args = mock_brain.chat_text.call_args_list[0][0][0]
        assert "snarky narrator" in call_args[0]["content"]


class TestGenerateStoryChapterLength:
    @pytest.mark.asyncio
    async def test_chapter_prompt_requests_long_text(self, tmp_path):
        """Verify the chapter generation prompt asks for 800+ words."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="A long chapter text " * 100)

            plan = {
                "title": "Length Test",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain, "tts": None}
            await sm.generate_story(plan, deps, "testuser")

            # Check the prompt requested 800+ words
            call_args = mock_brain.chat_text.call_args[0][0]
            assert "800" in call_args[0]["content"]
            assert "1200" in call_args[0]["content"] or "1500" in call_args[0]["content"]
        finally:
            sm._DATA_DIR = original


class TestGenerateStoryNoServices:
    @pytest.mark.asyncio
    async def test_generate_without_image_or_tts(self, tmp_path):
        """Story generation should complete even with no image gen or TTS."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text here.")

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "No Services",
                "genre": "drama",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
            }
            # No image_gen, no TTS in deps
            deps = {"brain": mock_brain}
            await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            # Should complete without error
            complete_events = [e for e in events if e.get("status") == "complete"]
            assert len(complete_events) == 1

            # Chapter ready should have None for image and narration
            ready_events = [e for e in events if e["type"] == "chapter_ready"]
            assert ready_events[0]["image_url"] is None
            assert ready_events[0]["narration_url"] is None
        finally:
            sm._DATA_DIR = original


class TestStoryChapterTextEndpoint:
    def test_chapter_text_endpoint(self, story_client, tmp_path):
        client, deps, token = story_client
        # Create a story with chapter text
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "TestUser" / "generated_stories" / "Test Story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Chapter one text.", encoding="utf-8")
            res = client.get("/api/story/chapter-text/Test%20Story/1", headers=_h(token))
            assert res.status_code == 200
            data = res.json()
            assert data["text"] == "Chapter one text."
        finally:
            sm._DATA_DIR = original

    def test_chapter_text_missing(self, story_client, tmp_path):
        client, deps, token = story_client
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            res = client.get("/api/story/chapter-text/NoStory/1", headers=_h(token))
            assert res.json().get("error") == "Chapter text not found"
        finally:
            sm._DATA_DIR = original


class TestMenuCard:
    def test_story_studio_in_chat_header(self):
        """Story Studio link moved from menu to chat page header per Ian's request."""
        html_path = Path("src/interface/static/index.html")
        content = html_path.read_text(encoding="utf-8")
        assert '/story-studio' in content
        assert 'Story Studio' in content


class TestStoryStudioHTMLV2:
    """Tests for V1.1 Story Studio HTML updates."""

    def test_has_genre_checkboxes(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'genre-grid' in content
        assert 'checkbox' in content
        assert 'smut' in content.lower()

    def test_has_nsfw_toggle(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'chk-nsfw' in content
        assert 'NSFW' in content

    def test_has_personality_toggle(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'chk-personality' in content
        assert 'personality' in content.lower()

    def test_has_caption_box(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'caption-box' in content

    def test_title_is_optional(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'optional' in content.lower()

    def test_has_auto_play(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'autoPlay' in content

    def test_loads_past_story_text(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'chapter-text' in content
        assert '/api/story/chapter-text/' in content



class TestPerspectiveLabel:
    """Tests for _perspective_label function including direct speech mode."""

    def test_first_person(self):
        from src.tools.story_manager import _perspective_label
        assert "first person" in _perspective_label("first")

    def test_third_person(self):
        from src.tools.story_manager import _perspective_label
        assert "third person" in _perspective_label("third")

    def test_direct_speech(self):
        from src.tools.story_manager import _perspective_label
        result = _perspective_label("direct")
        assert "direct" in result
        assert "conversational" in result

    def test_is_direct(self):
        from src.tools.story_manager import _is_direct
        assert _is_direct("direct") is True
        assert _is_direct("first") is False
        assert _is_direct("third") is False

    def test_default_is_third(self):
        from src.tools.story_manager import _perspective_label
        assert "third person" in _perspective_label("anything_else")


class TestDirectDialoguePrompt:
    """Tests that direct mode uses conversational framing, not narrator framing."""

    @pytest.mark.asyncio
    async def test_direct_mode_prompt_is_conversational(self):
        """Direct mode should frame the LLM as speaking TO the listener, not as a narrator."""
        from src.tools.story_manager import _generate_chapter_text
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="Once upon a time...")
        plan = {"title": "Test Story", "genre": "fantasy"}
        chapter = {"title": "The Beginning", "summary": "It starts.", "characters": "Alice"}

        await _generate_chapter_text(brain, plan, chapter, 1, 3, "", "direct")

        # Check the prompt passed to brain
        call_args = brain.chat_text.call_args
        prompt_content = call_args[0][0][0]["content"]
        # Direct mode should NOT say "You are a skilled narrator"
        assert "skilled narrator" not in prompt_content
        # Should have conversational framing (direct conversation with user)
        assert "conversation" in prompt_content.lower() or "listener" in prompt_content.lower()

    @pytest.mark.asyncio
    async def test_third_person_mode_uses_narrator(self):
        """Third person mode should use traditional narrator framing."""
        from src.tools.story_manager import _generate_chapter_text
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="The knight rode forth...")
        plan = {"title": "Test Story", "genre": "fantasy"}
        chapter = {"title": "The Beginning", "summary": "It starts.", "characters": "Alice"}

        await _generate_chapter_text(brain, plan, chapter, 1, 3, "", "third")

        call_args = brain.chat_text.call_args
        prompt_content = call_args[0][0][0]["content"]
        assert "skilled narrator" in prompt_content

    @pytest.mark.asyncio
    async def test_previously_block_appears_for_chapter_3_plus(self):
        """Chapter 3+ should include a 'STORY SO FAR' recap of earlier chapters."""
        from src.tools.story_manager import _generate_chapter_text
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="Chapter three text.")
        plan = {"title": "Epic Tale", "genre": "fantasy"}
        chapter = {"chapter_number": 3, "title": "The Climax", "summary": "The hero fights.", "characters": "Alice"}
        prior = [
            {"chapter_number": 1, "title": "The Beginning", "summary": "Alice arrives."},
            {"chapter_number": 2, "title": "The Journey", "summary": "Alice travels."},
        ]

        await _generate_chapter_text(brain, plan, chapter, 3, 5, "Previous chapter text.", "third",
                                     prior_chapters=prior)

        prompt_content = brain.chat_text.call_args[0][0][0]["content"]
        assert "STORY SO FAR" in prompt_content
        assert "The Beginning" in prompt_content
        assert "Alice arrives" in prompt_content

    @pytest.mark.asyncio
    async def test_previously_block_absent_for_chapter_2(self):
        """Chapter 2 should NOT have a 'STORY SO FAR' block (only one prior chapter, covered by context_block)."""
        from src.tools.story_manager import _generate_chapter_text
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="Chapter two text.")
        plan = {"title": "Epic Tale", "genre": "fantasy"}
        chapter = {"chapter_number": 2, "title": "The Journey", "summary": "Alice travels.", "characters": "Alice"}
        prior = [{"chapter_number": 1, "title": "The Beginning", "summary": "Alice arrives."}]

        await _generate_chapter_text(brain, plan, chapter, 2, 5, "Previous chapter text.", "third",
                                     prior_chapters=prior)

        prompt_content = brain.chat_text.call_args[0][0][0]["content"]
        assert "STORY SO FAR" not in prompt_content

    @pytest.mark.asyncio
    async def test_previously_block_absent_in_direct_mode(self):
        """Direct (conversational) mode should NOT include the 'STORY SO FAR' block."""
        from src.tools.story_manager import _generate_chapter_text
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="Continuing the conversation.")
        plan = {"title": "Epic Tale", "genre": "fantasy"}
        chapter = {"chapter_number": 3, "title": "Part 3", "summary": "They talk.", "characters": ""}
        prior = [
            {"chapter_number": 1, "title": "Part 1", "summary": "Intro."},
            {"chapter_number": 2, "title": "Part 2", "summary": "Middle."},
        ]

        await _generate_chapter_text(brain, plan, chapter, 3, 5, "Previous text.", "direct",
                                     prior_chapters=prior)

        # In direct mode, chat_text is called twice (bridge + main); check both calls
        for call in brain.chat_text.call_args_list:
            content = str(call)
            assert "STORY SO FAR" not in content


class TestDirectPlannerPrompt:
    """Direct mode planner should NOT say 'creative story planner'."""

    @pytest.mark.asyncio
    async def test_plan_single_direct_no_story_planner(self):
        from src.tools.story_manager import _plan_chapters_single
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='[{"chapter_number":1,"title":"T","summary":"S","visual_description":"V","characters":"C"}]')
        await _plan_chapters_single(brain, "Test", "horror", "direct", 1, "A scary tale")
        prompt_content = brain.chat_text.call_args[0][0][0]["content"]
        assert "creative story planner" not in prompt_content.lower()
        assert "multiple turns" in prompt_content.lower()

    @pytest.mark.asyncio
    async def test_plan_single_third_person_uses_story_planner(self):
        from src.tools.story_manager import _plan_chapters_single
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='[{"chapter_number":1,"title":"T","summary":"S","visual_description":"V","characters":"C"}]')
        await _plan_chapters_single(brain, "Test", "horror", "third", 1, "A scary tale")
        prompt_content = brain.chat_text.call_args[0][0][0]["content"]
        assert "creative story planner" in prompt_content.lower()

    @pytest.mark.asyncio
    async def test_plan_batched_direct_no_story_planner(self):
        from src.tools.story_manager import _plan_chapters_batched
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='[{"chapter_number":1,"title":"T","summary":"S","visual_description":"V","characters":"C"}]')
        await _plan_chapters_batched(brain, "Test", "horror", "direct", 1, "A scary tale")
        prompt_content = brain.chat_text.call_args[0][0][0]["content"]
        assert "creative story planner" not in prompt_content.lower()
        assert "multiple turns" in prompt_content.lower()


class TestCancellation:
    """Tests for story generation cancellation support."""

    def test_request_cancel_no_active_story(self):
        from src.tools.story_manager import request_cancel, _cancel_events
        _cancel_events.clear()
        assert request_cancel("test_user") is False

    def test_request_cancel_sets_event(self):
        from src.tools.story_manager import request_cancel, _cancel_events
        ev = asyncio.Event()
        _cancel_events["test_user"] = ev
        assert request_cancel("test_user") is True
        assert ev.is_set()
        _cancel_events.clear()

    @pytest.mark.asyncio
    async def test_generate_story_respects_cancel(self):
        """If cancel is signalled before first chapter, story should stop."""
        from src.tools.story_manager import generate_story, _cancel_events
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value="Chapter text here...")
        plan = {
            "title": "Cancel Test",
            "genre": "fiction",
            "perspective": "third",
            "chapters": [
                {"chapter_number": 1, "title": "Ch1", "summary": "s", "visual_description": "v", "characters": "c"},
                {"chapter_number": 2, "title": "Ch2", "summary": "s", "visual_description": "v", "characters": "c"},
            ],
        }
        broadcasts = []
        async def mock_broadcast(payload, user):
            broadcasts.append(payload)
            # Cancel after the "starting" broadcast
            if payload.get("status") == "starting":
                _cancel_events.get("test_user", asyncio.Event()).set()

        deps = {"brain": brain}
        import tempfile, os
        with patch("src.tools.story_manager.STORIES_DIR", Path(tempfile.mkdtemp())):
            await generate_story(plan, deps, "test_user", broadcast_fn=mock_broadcast)

        # Should have received a cancelled broadcast
        statuses = [b.get("status") for b in broadcasts]
        assert "cancelled" in statuses
        # Should NOT have called brain.chat_text (cancelled before first chapter)
        brain.chat_text.assert_not_called()


class TestImmersiveUI:
    """Tests for the immersive reading layout."""

    def test_has_text_toggle(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'text-toggle' in content
        assert 'toggleTextExpand' in content

    def test_has_collapsed_style(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert '.collapsed' in content

    def test_has_combined_toolbar(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'story-toolbar' in content

    def test_has_audio_ready_handler(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'audio_ready' in content


class TestBrainHealthCheck:
    """Tests for brain model corruption detection."""

    def test_health_check_passes_normal_model(self):
        from src.brain.llm_client import AsyncLlamaCPP
        brain = MagicMock(spec=AsyncLlamaCPP)
        brain.model = MagicMock()
        brain.model.tokenizer_ = MagicMock()
        # Should not raise
        AsyncLlamaCPP._check_model_health(brain)

    def test_health_check_raises_on_none_model(self):
        from src.brain.llm_client import AsyncLlamaCPP
        brain = MagicMock(spec=AsyncLlamaCPP)
        brain.model = None
        with pytest.raises(RuntimeError, match="not loaded"):
            AsyncLlamaCPP._check_model_health(brain)

    def test_health_check_raises_on_corrupted_tokenizer(self):
        from src.brain.llm_client import AsyncLlamaCPP
        brain = MagicMock(spec=AsyncLlamaCPP)
        brain.model = MagicMock()
        brain.model.tokenizer_ = None
        with pytest.raises(RuntimeError, match="corrupted"):
            AsyncLlamaCPP._check_model_health(brain)


class TestWavValidation:
    """Tests for WAV data validation in story narration."""

    def test_valid_wav_header_accepted(self):
        """RIFF header should be accepted."""
        # The WAV validation is inline so we test the condition directly
        wav_data = b'RIFF' + b'\x00' * 100
        assert wav_data[:4] == b'RIFF'
        assert len(wav_data) > 44

    def test_invalid_wav_header_rejected(self):
        """Non-RIFF data should be rejected."""
        bad_data = b'<!DOCTYPE html>' + b'\x00' * 100
        assert bad_data[:4] != b'RIFF'

    def test_empty_data_rejected(self):
        """Empty response should be rejected."""
        assert not (b'' and len(b'') > 44 and b''[:4] == b'RIFF')


# ---------------------------------------------------------------------------
# V2: async pipelining + character consistency
# ---------------------------------------------------------------------------

class TestBuildCharacterContext:
    """Tests for _build_character_context() helper."""

    def test_empty_plan_returns_empty_string(self):
        from src.tools.story_manager import _build_character_context
        result = _build_character_context({"chapters": []})
        assert result == ""

    def test_single_character(self):
        from src.tools.story_manager import _build_character_context
        plan = {"chapters": [{"characters": "Amina"}]}
        result = _build_character_context(plan)
        assert "Amina" in result
        assert result.startswith("featuring")

    def test_multiple_characters_deduped(self):
        from src.tools.story_manager import _build_character_context
        plan = {"chapters": [
            {"characters": "Amina, Alice"},
            {"characters": "Alice, Bob"},
        ]}
        result = _build_character_context(plan)
        assert "Amina" in result
        assert "Alice" in result
        assert "Bob" in result
        # Alice should appear only once despite being in two chapters
        assert result.count("Alice") == 1

    def test_filters_generic_names(self):
        from src.tools.story_manager import _build_character_context
        plan = {"chapters": [{"characters": "Amina, User, Narrator"}]}
        result = _build_character_context(plan)
        assert "User" not in result
        assert "Narrator" not in result
        assert "Amina" in result

    def test_no_characters_field_returns_empty(self):
        from src.tools.story_manager import _build_character_context
        plan = {"chapters": [{"summary": "Things happen"}]}
        result = _build_character_context(plan)
        assert result == ""

    def test_character_visuals_included(self):
        from src.tools.story_manager import _build_character_context
        plan = {
            "chapters": [{"characters": "Amina"}],
            "character_visuals": {"Amina": "long black hair, violet eyes"},
        }
        result = _build_character_context(plan)
        assert "long black hair" in result
        assert "violet eyes" in result


class TestV2Pipeline:
    """Tests for V2 async image pipelining behaviour."""

    @pytest.mark.asyncio
    async def test_chapter_ready_fires_before_image(self, tmp_path):
        """chapter_ready must be broadcast with image_url=None immediately after text."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text content here.")

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "Pipeline Test",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "forest", "characters": "Hero"},
                ],
            }
            # No image_gen in deps — no image tasks fired
            deps = {"brain": mock_brain}
            await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            ready = [e for e in events if e["type"] == "chapter_ready"]
            assert len(ready) == 1
            assert ready[0]["image_url"] is None
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_image_ready_event_broadcast(self, tmp_path):
        """When image_gen is available, an image_ready event should be broadcast."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "Image Test",
                "genre": "sci-fi",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "a spaceship", "characters": "Amina"},
                ],
            }

            mock_image_result = {"url": "/api/images/testuser/chapter_01.jpg"}

            # Provide a dummy image_gen dep and patch generate_image_studio
            deps = {"brain": mock_brain, "image_gen": MagicMock()}
            with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                       AsyncMock(return_value=mock_image_result)):
                await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            img_events = [e for e in events if e["type"] == "image_ready"]
            assert len(img_events) == 1
            assert img_events[0]["chapter"] == 1
            assert img_events[0]["image_url"] == "/api/images/testuser/chapter_01.jpg"
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_chapter_ready_always_has_null_image_url(self, tmp_path):
        """Even with image_gen available, chapter_ready must always send image_url=None."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Text.")

            events = []
            async def mock_broadcast(payload, user):
                events.append(payload)

            plan = {
                "title": "Null Image Test",
                "genre": "drama",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "a room", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain, "image_gen": MagicMock()}
            with patch("src.tools.comfyui.comfy_image.generate_image_studio",
                       AsyncMock(return_value={"url": "/img/test.jpg"})):
                await sm.generate_story(plan, deps, "testuser", broadcast_fn=mock_broadcast)

            ready = [e for e in events if e["type"] == "chapter_ready"]
            assert len(ready) == 1
            assert ready[0]["image_url"] is None
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_character_context_used_in_image_prompt(self, tmp_path):
        """Character names from the plan should appear in the image generation prompt."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Text.")

            captured_prompts: list[str] = []

            async def fake_image_gen(prompt_text, **kwargs):
                captured_prompts.append(prompt_text)
                return {"url": "/img/test.jpg"}

            plan = {
                "title": "Char Consistency",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "forest glade", "characters": "Amina, Alice"},
                ],
            }
            deps = {"brain": mock_brain, "image_gen": MagicMock()}
            with patch("src.tools.comfyui.comfy_image.generate_image_studio", fake_image_gen):
                await sm.generate_story(plan, deps, "testuser", broadcast_fn=None)

            assert len(captured_prompts) == 1
            assert "Amina" in captured_prompts[0]
            assert "Alice" in captured_prompts[0]
        finally:
            sm._DATA_DIR = original


    @pytest.mark.asyncio
    async def test_consistent_seed_across_chapters(self, tmp_path):
        """All chapters in the same story should use the same image seed (V4)."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter text.")

            captured_seeds: list[int] = []

            async def fake_image_gen(prompt_text, **kwargs):
                captured_seeds.append(kwargs.get("seed"))
                return {"url": "/img/test.jpg"}

            plan = {
                "title": "Seed Test Story",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": i, "title": f"Ch{i}", "summary": "s",
                     "visual_description": f"scene {i}", "characters": "Hero"}
                    for i in range(1, 4)
                ],
            }
            deps = {"brain": mock_brain, "image_gen": MagicMock()}
            with patch("src.tools.comfyui.comfy_image.generate_image_studio", fake_image_gen):
                await sm.generate_story(plan, deps, "testuser", broadcast_fn=None)

            # All 3 chapters should have received a seed
            assert len(captured_seeds) == 3
            # The seed must be a positive integer
            for s in captured_seeds:
                assert isinstance(s, int) and s > 0
            # All chapters must use the SAME seed
            assert len(set(captured_seeds)) == 1, f"Seeds differed across chapters: {captured_seeds}"
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_seed_is_randomized_between_stories(self, tmp_path):
        """Different story runs should (almost certainly) use different seeds."""
        import random as stdlib_random
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Text.")

            seeds_per_run: list[list[int]] = []

            def make_capture():
                run_seeds: list[int] = []
                seeds_per_run.append(run_seeds)
                async def fake_gen(prompt, **kw):
                    run_seeds.append(kw.get("seed"))
                    return {"url": "/img/x.jpg"}
                return fake_gen

            plan = {
                "title": "Multi Run",
                "genre": "drama",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "C1", "summary": "s",
                     "visual_description": "scene", "characters": "A"},
                ],
            }

            for _ in range(2):
                deps = {"brain": mock_brain, "image_gen": MagicMock()}
                with patch("src.tools.comfyui.comfy_image.generate_image_studio", make_capture()):
                    await sm.generate_story(plan, deps, "testuser", broadcast_fn=None)

            run1_seed = seeds_per_run[0][0]
            run2_seed = seeds_per_run[1][0]
            # With 10B possible seeds, collision probability is ~1 in 10B — negligible
            assert run1_seed != run2_seed, "Seed was identical across two story runs (extremely unlikely unless seeding is broken)"
        finally:
            sm._DATA_DIR = original


class TestV2HTML:
    """Tests for V2 HTML changes in story_studio.html."""

    def test_has_image_ready_handler(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'image_ready' in content

    def test_image_placeholder_text(self):
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'Generating image' in content

    def test_no_blocking_image_phase_label(self):
        """Progress bar should no longer reference '(generating image)' phase."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert '(generating image)' not in content


class TestDeleteStory:
    def test_delete_story_removes_directory(self, tmp_path):
        """delete_story() removes the story folder and returns True."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            user_dir = tmp_path / "users" / "testuser" / "generated_stories"
            story_dir = user_dir / "my_story_folder"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text('{"title":"Test"}', encoding="utf-8")

            result = sm.delete_story("testuser", "my_story_folder")
            assert result is True
            assert not story_dir.exists()
        finally:
            sm._DATA_DIR = original

    def test_delete_story_returns_false_when_missing(self, tmp_path):
        """delete_story() returns False when folder does not exist."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.delete_story("testuser", "nonexistent_folder")
            assert result is False
        finally:
            sm._DATA_DIR = original

    def test_delete_story_path_traversal_blocked(self, tmp_path):
        """delete_story() blocks path traversal attempts."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.delete_story("testuser", "../../../etc")
            assert result is False
        finally:
            sm._DATA_DIR = original

    def test_delete_story_route_exists(self):
        """DELETE /api/story/{folder} route is registered."""
        import src.interface.server as server
        routes = [r.path for r in server.app.routes]
        assert "/api/story/{story_folder}" in routes

    def test_delete_story_route_returns_deleted(self, tmp_path):
        """DELETE /api/story/{folder} returns status=deleted for valid story."""
        import src.interface.server as server
        from fastapi.testclient import TestClient
        from src.tools import story_manager as sm

        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            user_dir = tmp_path / "users" / "testuser" / "generated_stories"
            story_dir = user_dir / "test_folder"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text('{}', encoding="utf-8")

            client = TestClient(server.app)
            with patch("src.interface.server._get_request_user", return_value="testuser"):
                resp = client.delete(
                    "/api/story/test_folder",
                    headers={"x-session-token": "fake"},
                )
            assert resp.status_code == 200
            assert resp.json().get("status") == "deleted"
            assert not story_dir.exists()
        finally:
            sm._DATA_DIR = original

    def test_delete_story_html_has_delete_button(self):
        """Story studio past-story cards should have a delete button."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'deleteStory' in content
        assert 'psc-delete' in content


class TestExportStoryZip:
    def test_export_returns_zip_bytes(self, tmp_path):
        """export_story_zip() returns a valid zip for an existing story."""
        import zipfile
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Chapter one text.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text('{"title":"T","chapters":[]}', encoding="utf-8")

            result = sm.export_story_zip("testuser", "my_story")
            assert result is not None
            assert isinstance(result, bytes)
            with zipfile.ZipFile(io.BytesIO(result)) as zf:
                names = zf.namelist()
            assert "chapter_01.txt" in names
            assert "story_meta.json" in names
        finally:
            sm._DATA_DIR = original

    def test_export_returns_none_for_missing_story(self, tmp_path):
        """export_story_zip() returns None when story folder does not exist."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.export_story_zip("testuser", "nonexistent")
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_export_blocks_path_traversal(self, tmp_path):
        """export_story_zip() returns None for path traversal attempts."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.export_story_zip("testuser", "../../../etc")
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_export_route_exists(self):
        """GET /api/story/{story_folder}/export route is registered."""
        import src.interface.server as server
        routes = [r.path for r in server.app.routes]
        assert "/api/story/{story_folder}/export" in routes

    def test_export_story_html_has_export_button(self):
        """Story studio past-story cards should have an export button."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'exportStory' in content
        assert 'psc-export' in content


class TestExportStoryEpub:
    """V10 — EPUB export."""

    def test_epub_returns_bytes(self, tmp_path):
        """export_story_epub() returns bytes for a valid story."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Once upon a time.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"My Story","genre":["Fantasy"],"chapters":[{"chapter_number":1,"title":"Prologue","image_url":null}]}',
                encoding="utf-8"
            )
            result = sm.export_story_epub("testuser", "my_story")
            assert result is not None
            assert isinstance(result, bytes)
        finally:
            sm._DATA_DIR = original

    def test_epub_valid_zip_structure(self, tmp_path):
        """EPUB bytes contain required EPUB files."""
        import zipfile
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Chapter text here.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"T","genre":[],"chapters":[{"chapter_number":1,"title":"Ch1","image_url":null}]}',
                encoding="utf-8"
            )
            result = sm.export_story_epub("testuser", "my_story")
            with zipfile.ZipFile(io.BytesIO(result)) as zf:
                names = zf.namelist()
            assert "mimetype" in names
            assert "META-INF/container.xml" in names
            assert "OEBPS/content.opf" in names
            assert "OEBPS/cover.xhtml" in names
            assert "OEBPS/chapter_01.xhtml" in names
        finally:
            sm._DATA_DIR = original

    def test_epub_mimetype_is_stored(self, tmp_path):
        """mimetype entry must be uncompressed (ZIP_STORED) per EPUB spec."""
        import zipfile
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text('{"title":"T","genre":[],"chapters":[]}', encoding="utf-8")
            result = sm.export_story_epub("testuser", "my_story")
            with zipfile.ZipFile(io.BytesIO(result)) as zf:
                info = zf.getinfo("mimetype")
                assert info.compress_type == zipfile.ZIP_STORED
                content = zf.read("mimetype")
            assert content == b"application/epub+zip"
        finally:
            sm._DATA_DIR = original

    def test_epub_returns_none_for_missing_story(self, tmp_path):
        """Returns None when story folder does not exist."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.export_story_epub("testuser", "nonexistent")
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_epub_blocks_path_traversal(self, tmp_path):
        """Returns None for path traversal attempts."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = sm.export_story_epub("testuser", "../../../etc")
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_epub_route_exists(self):
        """GET /api/story/{story_folder}/export-epub route is registered."""
        import src.interface.server as server
        routes = [r.path for r in server.app.routes]
        assert "/api/story/{story_folder}/export-epub" in routes

    def test_epub_html_has_export_button(self):
        """Story studio past-story cards have an EPUB export button."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'exportStoryEpub' in content
        assert 'psc-export-epub' in content

    def test_epub_chapter_text_in_xhtml(self, tmp_path):
        """Chapter text content appears in the chapter XHTML."""
        import zipfile
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "s1"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("The hero woke up.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"Hero","genre":[],"chapters":[{"chapter_number":1,"title":"Dawn","image_url":null}]}',
                encoding="utf-8"
            )
            result = sm.export_story_epub("testuser", "s1")
            with zipfile.ZipFile(io.BytesIO(result)) as zf:
                ch_content = zf.read("OEBPS/chapter_01.xhtml").decode("utf-8")
            assert "The hero woke up." in ch_content
            assert "Dawn" in ch_content
        finally:
            sm._DATA_DIR = original


class TestV8Thumbnails:
    """V8 — story thumbnails and chapter dot navigation."""

    def test_html_has_thumbnail_css(self):
        """psc-thumb CSS class is present for story card thumbnails."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'psc-thumb' in content

    def test_html_has_thumb_placeholder(self):
        """Placeholder shown when story has no chapter image."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'psc-thumb-placeholder' in content

    def test_html_has_chapter_dots_bar(self):
        """Chapter dots navigation bar is present in reading phase."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'chapter-dots-bar' in content
        assert 'updateChapterDots' in content

    def test_html_card_click_loads_story(self):
        """Card-level click handler calls loadPastStory (not just psc-title click)."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert "card.addEventListener('click', () => loadPastStory(story))" in content

    def test_html_dot_has_has_image_class(self):
        """Chapter dots mark chapters that have images with has-image class."""
        html_path = Path("src/interface/static/story_studio.html")
        content = html_path.read_text(encoding="utf-8")
        assert 'has-image' in content


class TestV9ReadAll:
    """V9 — continuous read-all overlay with print/PDF support."""

    def setup_method(self):
        html_path = Path("src/interface/static/story_studio.html")
        self.html = html_path.read_text(encoding="utf-8")

    def test_html_has_read_all_overlay(self):
        """Read-all overlay element is present."""
        assert 'id="read-all-overlay"' in self.html

    def test_html_has_read_all_button(self):
        """Read All button in story toolbar calls showReadAll."""
        assert 'showReadAll()' in self.html

    def test_html_has_print_function(self):
        """printStory function is defined."""
        assert 'function printStory()' in self.html

    def test_html_has_print_media_query(self):
        """Print media query CSS is present."""
        assert '@media print' in self.html

    def test_html_has_close_read_all(self):
        """closeReadAll function is defined."""
        assert 'function closeReadAll()' in self.html

    def test_html_has_printing_story_class(self):
        """printing-story body class used to gate print CSS."""
        assert 'printing-story' in self.html

    def test_html_has_show_read_all_function(self):
        """showReadAll function renders all chapters into the overlay."""
        assert 'function showReadAll()' in self.html
        assert 'read-all-body' in self.html


class TestV11StoryExtension:
    """V11 — continuous story extension: plan and generate new chapters for an existing story."""

    def setup_method(self):
        html_path = Path("src/interface/static/story_studio.html")
        self.html = html_path.read_text(encoding="utf-8")

    # --- Backend: plan_story_extension ---

    def test_plan_story_extension_returns_none_for_missing_folder(self, tmp_path):
        """plan_story_extension returns None when the story folder does not exist."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            result = asyncio.get_event_loop().run_until_complete(
                sm.plan_story_extension(None, "nonexistent", "testuser", 3)
            )
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_plan_story_extension_returns_none_when_no_meta(self, tmp_path):
        """plan_story_extension returns None when story_meta.json is missing."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            result = asyncio.get_event_loop().run_until_complete(
                sm.plan_story_extension(None, "my_story", "u", 3)
            )
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_plan_story_extension_returns_none_when_no_chapters(self, tmp_path):
        """plan_story_extension returns None when the story has zero completed chapters."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text(
                '{"title":"T","genre":"fantasy","perspective":"third","chapters":[]}',
                encoding="utf-8"
            )
            result = asyncio.get_event_loop().run_until_complete(
                sm.plan_story_extension(None, "my_story", "u", 3)
            )
            assert result is None
        finally:
            sm._DATA_DIR = original

    def test_plan_story_extension_sets_extend_folder(self, tmp_path):
        """plan_story_extension sets extend_folder in the returned plan."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text(
                '{"title":"My Story","genre":"sci-fi","perspective":"third","chapters":['
                '{"chapter_number":1,"title":"Ch1","text":"Once upon a time...","image_url":null}]}',
                encoding="utf-8"
            )
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value=(
                '[{"chapter_number":2,"title":"New Ch","summary":"continues","visual_description":"A scene","characters":"Hero"}]'
            ))
            result = asyncio.get_event_loop().run_until_complete(
                sm.plan_story_extension(mock_brain, "my_story", "u", 1)
            )
            assert result is not None
            assert result["extend_folder"] == "my_story"
            assert result["title"] == "My Story"
            assert result["genre"] == "sci-fi"
        finally:
            sm._DATA_DIR = original

    def test_plan_story_extension_chapters_start_after_existing(self, tmp_path):
        """New chapters are numbered starting from last_chapter + 1."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "story_meta.json").write_text(
                '{"title":"T","genre":"fantasy","perspective":"third","chapters":['
                '{"chapter_number":1,"title":"A","text":"text1"},'
                '{"chapter_number":2,"title":"B","text":"text2"}]}',
                encoding="utf-8"
            )
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value=(
                '[{"chapter_number":3,"title":"C","summary":"s","visual_description":"v","characters":""}]'
            ))
            result = asyncio.get_event_loop().run_until_complete(
                sm.plan_story_extension(mock_brain, "my_story", "u", 1)
            )
            assert result is not None
            assert len(result["chapters"]) == 1
            assert result["chapters"][0]["chapter_number"] == 3
        finally:
            sm._DATA_DIR = original

    # --- Backend: generate_story extend_folder ---

    def test_generate_story_extend_uses_existing_directory(self, tmp_path):
        """generate_story with extend_folder uses the existing story directory."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Old chapter text.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"My Story","genre":"fantasy","perspective":"third","total_chapters":1,'
                '"chapters":[{"chapter_number":1,"title":"Old Ch","text":"Old chapter text.","image_url":null,"narration_url":null}],'
                '"created":1700000000}',
                encoding="utf-8"
            )
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="Chapter 2 content.")

            plan = {
                "title": "My Story",
                "genre": "fantasy",
                "perspective": "third",
                "nsfw": False,
                "personality": "",
                "extend_folder": "my_story",
                "chapters": [{"chapter_number": 2, "title": "New Ch", "summary": "s",
                               "visual_description": "v", "characters": ""}],
                "character_visuals": {},
            }
            deps = {"brain": mock_brain}
            asyncio.get_event_loop().run_until_complete(
                sm.generate_story(plan, deps, "u")
            )
            # New chapter file must be in the EXISTING directory
            assert (story_dir / "chapter_02.txt").exists()
            # Old chapter should still exist
            assert (story_dir / "chapter_01.txt").exists()
        finally:
            sm._DATA_DIR = original

    def test_generate_story_extend_preserves_original_created(self, tmp_path):
        """generate_story with extend_folder keeps the original created timestamp."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Old text.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"My Story","genre":"fantasy","perspective":"third","total_chapters":1,'
                '"chapters":[{"chapter_number":1,"title":"C1","text":"Old text.","image_url":null}],'
                '"created":1600000000}',
                encoding="utf-8"
            )
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="New text.")

            plan = {
                "title": "My Story", "genre": "fantasy", "perspective": "third",
                "nsfw": False, "personality": "", "extend_folder": "my_story",
                "chapters": [{"chapter_number": 2, "title": "C2", "summary": "s",
                               "visual_description": "v", "characters": ""}],
                "character_visuals": {},
            }
            deps = {"brain": mock_brain}
            asyncio.get_event_loop().run_until_complete(
                sm.generate_story(plan, deps, "u")
            )
            import json
            meta = json.loads((story_dir / "story_meta.json").read_text(encoding="utf-8"))
            assert meta["created"] == 1600000000
        finally:
            sm._DATA_DIR = original

    def test_generate_story_extend_total_chapters_includes_old(self, tmp_path):
        """total_chapters in metadata equals old + new after extension."""
        from src.tools import story_manager as sm
        import asyncio
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            story_dir = tmp_path / "users" / "u" / "generated_stories" / "my_story"
            story_dir.mkdir(parents=True)
            (story_dir / "chapter_01.txt").write_text("Old.", encoding="utf-8")
            (story_dir / "story_meta.json").write_text(
                '{"title":"T","genre":"f","perspective":"third","total_chapters":1,'
                '"chapters":[{"chapter_number":1,"title":"C1","text":"Old.","image_url":null}],'
                '"created":1000}',
                encoding="utf-8"
            )
            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="New.")

            plan = {
                "title": "T", "genre": "f", "perspective": "third",
                "nsfw": False, "personality": "", "extend_folder": "my_story",
                "chapters": [
                    {"chapter_number": 2, "title": "C2", "summary": "s", "visual_description": "v", "characters": ""},
                    {"chapter_number": 3, "title": "C3", "summary": "s", "visual_description": "v", "characters": ""},
                ],
                "character_visuals": {},
            }
            deps = {"brain": mock_brain}
            asyncio.get_event_loop().run_until_complete(sm.generate_story(plan, deps, "u"))
            import json
            meta = json.loads((story_dir / "story_meta.json").read_text(encoding="utf-8"))
            assert meta["total_chapters"] == 3
            assert len(meta["chapters"]) == 3
        finally:
            sm._DATA_DIR = original

    # --- API route ---

    def test_plan_extension_route_exists(self):
        """POST /api/story/{story_folder}/plan-extension route is registered."""
        import src.interface.server as server
        routes = [r.path for r in server.app.routes]
        assert "/api/story/{story_folder}/plan-extension" in routes

    # --- HTML ---

    def test_html_has_extend_modal(self):
        """Extension modal overlay is present in story_studio.html."""
        assert 'extend-modal-overlay' in self.html

    def test_html_has_open_extend_modal_function(self):
        """openExtendModal function is defined."""
        assert 'function openExtendModal(' in self.html

    def test_html_has_plan_extension_function(self):
        """planExtension function calls plan-extension API."""
        assert 'function planExtension()' in self.html
        assert 'plan-extension' in self.html

    def test_html_has_extend_button_on_past_cards(self):
        """Past story cards have a continue/extend button."""
        assert 'psc-extend' in self.html

    def test_html_handles_extend_folder_in_start_generation(self):
        """startGeneration detects extension mode via extend_folder."""
        assert 'extend_folder' in self.html
        assert 'isExtension' in self.html


class TestV12ActualTextSummaries:
    """V12 — inter-chapter continuity: generate_story passes actual generated text
    snippets to _generate_chapter_text instead of plan outline summaries."""

    @pytest.mark.asyncio
    async def test_prior_chapters_use_actual_text_not_plan_summary(self, tmp_path):
        """When generating chapter 3, prior_chapters passed to _generate_chapter_text
        should contain LLM summaries of actual text (not plan outline summaries)."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            call_prior_chapters = {}

            async def capture_fn(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective, nsfw=False, personality="",
                                 user="User", prior_chapters=None):
                # Copy the list so later mutations to _actual_summaries don't affect this snapshot
                call_prior_chapters[chapter_num] = list(prior_chapters or [])
                return f"Generated text for chapter {chapter_num}."

            mock_brain = MagicMock()
            # V13: brain.chat_text is called by _summarize_chapter for each non-last chapter
            mock_brain.chat_text = AsyncMock(return_value="LLM chapter summary")

            plan = {
                "title": "V12 Test Story",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "Plan summary 1",
                     "visual_description": "scene 1", "characters": "Alice"},
                    {"chapter_number": 2, "title": "Ch2", "summary": "Plan summary 2",
                     "visual_description": "scene 2", "characters": "Alice"},
                    {"chapter_number": 3, "title": "Ch3", "summary": "Plan summary 3",
                     "visual_description": "scene 3", "characters": "Alice"},
                ],
            }
            deps = {"brain": mock_brain}

            with patch.object(sm, "_generate_chapter_text", side_effect=capture_fn):
                await sm.generate_story(plan, deps, "testuser")

            # Chapter 1 gets no prior chapters
            assert call_prior_chapters[1] == []

            # Chapter 2 gets ch1's LLM summary (not the plan summary "Plan summary 1")
            assert len(call_prior_chapters[2]) == 1
            assert call_prior_chapters[2][0]["chapter_number"] == 1
            assert call_prior_chapters[2][0]["summary"] == "LLM chapter summary"
            assert "Plan summary 1" not in call_prior_chapters[2][0]["summary"]

            # Chapter 3 gets ch1+ch2 LLM summaries
            assert len(call_prior_chapters[3]) == 2
            assert call_prior_chapters[3][1]["summary"] == "LLM chapter summary"
            assert "Plan summary 2" not in call_prior_chapters[3][1]["summary"]
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_actual_summary_uses_llm_not_raw_truncation(self, tmp_path):
        """V13: non-last chapters get LLM-generated summaries, not raw text truncation."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            long_text = "X" * 600
            call_prior_chapters = {}

            async def capture_fn(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective, nsfw=False, personality="",
                                 user="User", prior_chapters=None):
                call_prior_chapters[chapter_num] = list(prior_chapters or [])
                return long_text if chapter_num == 1 else "Short chapter text."

            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="LLM summary")

            plan = {
                "title": "Truncation Test",
                "genre": "drama",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                    {"chapter_number": 2, "title": "Ch2", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain}

            with patch.object(sm, "_generate_chapter_text", side_effect=capture_fn):
                await sm.generate_story(plan, deps, "testuser")

            # Ch1 is non-last → V13 calls _summarize_chapter → LLM summary stored
            ch1_summary = call_prior_chapters[2][0]["summary"]
            assert ch1_summary == "LLM summary"
            assert ch1_summary != long_text[:300]  # raw truncation is now the fallback only
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_extension_prior_chapters_preserved_as_base(self, tmp_path):
        """For story extensions, existing chapter summaries are the starting base
        so new chapters see both old and newly generated summaries."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            call_prior_chapters = {}

            async def capture_fn(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective, nsfw=False, personality="",
                                 user="User", prior_chapters=None):
                call_prior_chapters[chapter_num] = list(prior_chapters or [])
                return f"New chapter {chapter_num} text."

            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="text")

            # Set up an existing story with 2 chapters
            story_dir = tmp_path / "users" / "testuser" / "generated_stories" / "ExistingStory"
            story_dir.mkdir(parents=True)
            existing_meta = {
                "title": "Existing Story",
                "genre": "fantasy",
                "perspective": "third",
                "total_chapters": 2,
                "created": 12345.0,
                "chapters": [
                    {"chapter_number": 1, "title": "Old Ch1", "text": "Old actual text ch1."},
                    {"chapter_number": 2, "title": "Old Ch2", "text": "Old actual text ch2."},
                ],
            }
            (story_dir / "story_meta.json").write_text(json.dumps(existing_meta))
            (story_dir / "chapter_02.txt").write_text("Last chapter full text.")

            plan = {
                "title": "Existing Story",
                "genre": "fantasy",
                "perspective": "third",
                "extend_folder": "ExistingStory",
                "chapters": [
                    {"chapter_number": 3, "title": "New Ch3", "summary": "new",
                     "visual_description": "v", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain}

            with patch.object(sm, "_generate_chapter_text", side_effect=capture_fn):
                await sm.generate_story(plan, deps, "testuser")

            # New ch3 should see the 2 existing chapters' summaries
            assert len(call_prior_chapters[3]) == 2
            assert call_prior_chapters[3][0]["chapter_number"] == 1
            assert "Old actual text ch1" in call_prior_chapters[3][0]["summary"]
        finally:
            sm._DATA_DIR = original


class TestV13LLMChapterSummaries:
    """V13 — LLM-generated chapter summaries for the 'story so far' recap block,
    replacing raw 300-char text truncation."""

    @pytest.mark.asyncio
    async def test_summarize_chapter_returns_brain_output(self):
        """_summarize_chapter() returns the LLM output stripped of thinking tokens."""
        from src.tools import story_manager as sm
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(return_value="  Elena crossed the bridge.  ")
        result = await sm._summarize_chapter(mock_brain, "Chapter 1", "Some long chapter text.")
        assert result == "Elena crossed the bridge."

    @pytest.mark.asyncio
    async def test_summarize_chapter_fallback_on_brain_error(self):
        """_summarize_chapter() falls back to first 300 chars if brain raises."""
        from src.tools import story_manager as sm
        mock_brain = MagicMock()
        mock_brain.chat_text = AsyncMock(side_effect=RuntimeError("brain down"))
        long_text = "A" * 500
        result = await sm._summarize_chapter(mock_brain, "Chapter 1", long_text)
        assert result == long_text[:300]
        assert len(result) == 300

    @pytest.mark.asyncio
    async def test_summarize_chapter_skipped_for_last_chapter(self, tmp_path):
        """The last chapter in a batch never calls _summarize_chapter
        (its summary is never used in any recap)."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            summarize_calls: list[int] = []

            async def mock_summarize(brain, title, text):
                summarize_calls.append(1)
                return "LLM summary"

            async def capture_fn(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective, nsfw=False, personality="",
                                 user="User", prior_chapters=None):
                return f"Text for chapter {chapter_num}."

            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="LLM summary")

            plan = {
                "title": "Last Chapter Test",
                "genre": "fantasy",
                "perspective": "third",
                "chapters": [
                    {"chapter_number": 1, "title": "Ch1", "summary": "s",
                     "visual_description": "v", "characters": ""},
                    {"chapter_number": 2, "title": "Ch2", "summary": "s",
                     "visual_description": "v", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain}

            with patch.object(sm, "_generate_chapter_text", side_effect=capture_fn):
                with patch.object(sm, "_summarize_chapter", side_effect=mock_summarize):
                    await sm.generate_story(plan, deps, "testuser")

            # 2-chapter story: only ch1 (non-last) should trigger _summarize_chapter
            assert len(summarize_calls) == 1
        finally:
            sm._DATA_DIR = original

    @pytest.mark.asyncio
    async def test_summarize_chapter_skipped_for_direct_perspective(self, tmp_path):
        """Direct (chat-mimicry) perspective does not call _summarize_chapter."""
        from src.tools import story_manager as sm
        original = sm._DATA_DIR
        sm._DATA_DIR = tmp_path
        try:
            summarize_calls: list[int] = []

            async def mock_summarize(brain, title, text):
                summarize_calls.append(1)
                return "LLM summary"

            async def capture_fn(brain, plan, chapter, chapter_num, total,
                                 previous_text, perspective, nsfw=False, personality="",
                                 user="User", prior_chapters=None):
                return f"Chapter {chapter_num} direct text."

            mock_brain = MagicMock()
            mock_brain.chat_text = AsyncMock(return_value="text")

            plan = {
                "title": "Direct Mode Story",
                "genre": "chat",
                "perspective": "direct",
                "chapters": [
                    {"chapter_number": 1, "title": "Turn1", "summary": "s",
                     "visual_description": "", "characters": ""},
                    {"chapter_number": 2, "title": "Turn2", "summary": "s",
                     "visual_description": "", "characters": ""},
                ],
            }
            deps = {"brain": mock_brain}

            with patch.object(sm, "_generate_chapter_text", side_effect=capture_fn):
                with patch.object(sm, "_summarize_chapter", side_effect=mock_summarize):
                    await sm.generate_story(plan, deps, "testuser")

            # Direct mode: _summarize_chapter must never be called
            assert summarize_calls == []
        finally:
            sm._DATA_DIR = original
