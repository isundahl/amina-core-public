"""Tests for manga_assembler.py — page assembly, filters, and dialogue."""

import pytest
from PIL import Image, ImageDraw
from src.tools.comfyui.manga_assembler import (
    LAYOUTS,
    PAGE_HEIGHT,
    PAGE_WIDTH,
    add_manga_dialogue,
    apply_manga_filter,
    assemble_manga_page,
    image_to_bytes,
    _get_font,
)


def _make_test_image(width=200, height=200, color="red"):
    """Create a small solid-color test image."""
    return Image.new("RGB", (width, height), color)


class TestApplyMangaFilter:
    def test_greyscale_converts_to_L_mode(self):
        img = _make_test_image(color="red")
        result = apply_manga_filter(img, "greyscale")
        assert result.mode == "L"

    def test_ink_filter_high_contrast(self):
        img = _make_test_image(color=(128, 128, 128))
        result = apply_manga_filter(img, "ink")
        assert result.mode == "L"

    def test_binary_filter_bw_only(self):
        img = _make_test_image(color=(200, 200, 200))
        result = apply_manga_filter(img, "binary")
        assert result.mode == "1"

    def test_unknown_style_returns_original(self):
        img = _make_test_image()
        result = apply_manga_filter(img, "nonexistent")
        assert result is img


class TestAddMangaDialogue:
    def test_bubble_does_not_crash(self):
        img = _make_test_image(500, 500, "white")
        draw = ImageDraw.Draw(img)
        coords = (0, 0, 500, 500)
        add_manga_dialogue(draw, "Hello!", coords, 0, shape="bubble")

    def test_box_does_not_crash(self):
        img = _make_test_image(500, 500, "white")
        draw = ImageDraw.Draw(img)
        coords = (0, 0, 500, 500)
        add_manga_dialogue(draw, "Hello!", coords, 0, shape="box")

    def test_ellipse_does_not_crash(self):
        img = _make_test_image(500, 500, "white")
        draw = ImageDraw.Draw(img)
        coords = (0, 0, 500, 500)
        add_manga_dialogue(draw, "Hello!", coords, 0, shape="ellipse")

    def test_empty_dialogue_skipped(self):
        img = _make_test_image(500, 500, "white")
        draw = ImageDraw.Draw(img)
        coords = (0, 0, 500, 500)
        add_manga_dialogue(draw, "", coords, 0)
        add_manga_dialogue(draw, None, coords, 0)

    def test_manual_position(self):
        img = _make_test_image(500, 500, "white")
        draw = ImageDraw.Draw(img)
        coords = (0, 0, 500, 500)
        add_manga_dialogue(draw, "Test", coords, 0, manual_pos=(100, 100))


class TestAssembleMangaPage:
    def test_single_panel_full_page(self):
        panels = [_make_test_image()]
        result = assemble_manga_page(panels)
        assert result is not None
        assert result.size == (PAGE_WIDTH, PAGE_HEIGHT)

    def test_three_panels_layout(self):
        panels = [_make_test_image() for _ in range(3)]
        result = assemble_manga_page(panels)
        assert result is not None
        assert result.size == (PAGE_WIDTH, PAGE_HEIGHT)

    def test_five_panels(self):
        panels = [_make_test_image() for _ in range(5)]
        result = assemble_manga_page(panels)
        assert result is not None

    def test_with_dialogues(self):
        panels = [_make_test_image() for _ in range(3)]
        dialogues = ["Line one", "Line two", "Line three"]
        result = assemble_manga_page(panels, dialogues=dialogues)
        assert result is not None

    def test_with_shapes(self):
        panels = [_make_test_image() for _ in range(3)]
        dialogues = ["Hello", "World", "!"]
        shapes = ["box", "ellipse", "bubble"]
        result = assemble_manga_page(panels, dialogues=dialogues, shapes=shapes)
        assert result is not None

    def test_too_many_panels_returns_none(self):
        panels = [_make_test_image() for _ in range(6)]
        result = assemble_manga_page(panels)
        assert result is None

    def test_zero_panels_returns_none(self):
        result = assemble_manga_page([])
        assert result is None


class TestImageToBytes:
    def test_returns_png_bytes(self):
        img = _make_test_image()
        data = image_to_bytes(img)
        assert isinstance(data, bytes)
        assert data[:4] == b"\x89PNG"

    def test_binary_image_to_bytes(self):
        img = _make_test_image()
        binary = apply_manga_filter(img, "binary")
        data = image_to_bytes(binary)
        assert isinstance(data, bytes)


class TestLayouts:
    @pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
    def test_layout_count_matches_panels(self, count):
        assert len(LAYOUTS[count]) == count

    @pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
    def test_layout_coords_within_page(self, count):
        for left, top, right, bottom in LAYOUTS[count]:
            assert 0 <= left < right <= PAGE_WIDTH
            assert 0 <= top < bottom <= PAGE_HEIGHT


class TestGetFont:
    def test_returns_font_object(self):
        font = _get_font()
        assert font is not None
