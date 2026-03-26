"""Manga page assembly and post-processing.

Pure PIL functions for manga filter effects, dialogue bubbles,
and multi-panel page layout. No ComfyUI communication — this module
only does image manipulation.

Extracted from Ian's comfy_manga.py reference implementation.
"""

import io
import logging
import textwrap

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

logger = logging.getLogger("Amina.MangaAssembler")

# A4 page at ~300 DPI equivalent
PAGE_WIDTH = 2480
PAGE_HEIGHT = 3508

# Dynamic panel layouts: {panel_count: [(left, top, right, bottom), ...]}
LAYOUTS = {
    1: [(150, 150, 2330, 3350)],
    2: [
        (150, 150, 2330, 1650),
        (150, 1750, 2330, 3350),
    ],
    3: [
        (150, 150, 2330, 1200),
        (150, 1250, 1200, 3350),
        (1250, 1250, 2330, 3350),
    ],
    4: [
        (150, 150, 2330, 1000),
        (150, 1050, 1200, 2200),
        (1250, 1050, 2330, 2200),
        (150, 2250, 2330, 3350),
    ],
    5: [
        (150, 150, 1200, 1100),
        (1250, 150, 2330, 1100),
        (150, 1150, 2330, 2000),
        (150, 2050, 1200, 3350),
        (1250, 2050, 2330, 3350),
    ],
}


def _get_font(size=60):
    """Load a bold font, falling back to default if unavailable."""
    try:
        return ImageFont.truetype("arialbd.ttf", size)
    except (IOError, OSError):
        try:
            return ImageFont.truetype("arial.ttf", size)
        except (IOError, OSError):
            return ImageFont.load_default()


def apply_manga_filter(image, style="greyscale"):
    """Apply a manga visual filter to a PIL Image.

    Args:
        image: PIL Image object
        style: "greyscale", "ink", or "binary"

    Returns:
        Filtered PIL Image, or the original if style is invalid.
    """
    grey = image.convert("L")

    if style == "greyscale":
        return grey
    elif style == "ink":
        enhancer = ImageEnhance.Contrast(grey)
        return enhancer.enhance(2.5)
    elif style == "binary":
        return grey.point(lambda p: 255 if p > 128 else 0).convert("1")
    else:
        logger.warning(f"Unknown manga filter style: {style}")
        return image


def add_manga_dialogue(draw, dialogue, coords, panel_index, font=None,
                       shape="bubble", manual_pos=None):
    """Render a dialogue bubble/box on a panel.

    Args:
        draw: PIL ImageDraw object
        dialogue: text string to render
        coords: (left, top, right, bottom) panel bounding box
        panel_index: 0-based index (affects auto-placement)
        font: PIL ImageFont (uses default if None)
        shape: "bubble", "box", or "ellipse"
        manual_pos: optional (x, y) override for bubble position
    """
    if not dialogue:
        return

    if font is None:
        font = _get_font()

    lines = textwrap.wrap(dialogue, width=16)
    wrapped_text = "\n".join(lines)

    bbox = draw.multiline_textbbox((0, 0), wrapped_text, font=font, spacing=10)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    pad_x, pad_y = 60, 50
    box_w = text_w + (pad_x * 2)
    box_h = text_h + (pad_y * 2)

    # Auto-placement or manual override
    if manual_pos:
        box_x, box_y = manual_pos
    else:
        if panel_index % 2 == 0:
            box_x = coords[0] + 60
            box_y = coords[1] + 60
        else:
            box_x = coords[2] - box_w - 60
            box_y = coords[1] + 60

    border_width = 8

    if shape == "box":
        draw.rectangle(
            [box_x, box_y, box_x + box_w, box_y + box_h],
            fill="white", outline="black", width=border_width,
        )
    elif shape == "ellipse":
        draw.ellipse(
            [box_x, box_y, box_x + box_w, box_y + box_h],
            fill="white", outline="black", width=border_width,
        )
    elif shape == "bubble":
        # Tailed speech bubble
        if panel_index % 2 == 0:
            tail_tip = (box_x + box_w // 2 + 50, box_y + box_h + 40)
        else:
            tail_tip = (box_x + box_w // 2 - 50, box_y + box_h + 40)

        tail_left = (box_x + box_w // 2 - 25, box_y + box_h - 10)
        tail_right = (box_x + box_w // 2 + 25, box_y + box_h - 10)

        # Outer (black border)
        draw.polygon([tail_tip, tail_left, tail_right], fill="black")
        draw.ellipse(
            [box_x - border_width, box_y - border_width,
             box_x + box_w + border_width, box_y + box_h + border_width],
            fill="black",
        )
        # Inner (white fill)
        inner_tail_left = (box_x + box_w // 2 - 20, box_y + box_h - 5)
        inner_tail_right = (box_x + box_w // 2 + 20, box_y + box_h - 5)
        draw.polygon([tail_tip, inner_tail_left, inner_tail_right], fill="white")
        draw.ellipse(
            [box_x, box_y, box_x + box_w, box_y + box_h],
            fill="white",
        )
    else:
        # Default to box for unknown shapes
        draw.rectangle(
            [box_x, box_y, box_x + box_w, box_y + box_h],
            fill="white", outline="black", width=border_width,
        )

    # Draw text
    draw.multiline_text(
        (box_x + pad_x, box_y + pad_y), wrapped_text,
        fill="black", font=font, spacing=10, align="center",
    )


def assemble_manga_page(panel_images, dialogues=None, shapes=None):
    """Assemble panel images into a manga page.

    Args:
        panel_images: list of PIL Image objects (1-5 panels)
        dialogues: optional list of dialogue strings (one per panel, or None)
        shapes: optional list of bubble shapes per panel ("bubble"/"box"/"ellipse")

    Returns:
        PIL Image of the assembled page, or None if panel count unsupported.
    """
    panel_count = len(panel_images)
    if panel_count not in LAYOUTS:
        logger.error(f"Unsupported panel count: {panel_count} (must be 1-5)")
        return None

    layout = LAYOUTS[panel_count]
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), "white")
    draw = ImageDraw.Draw(page)
    font = _get_font()

    for i, (img, coords) in enumerate(zip(panel_images, layout)):
        target_width = coords[2] - coords[0]
        target_height = coords[3] - coords[1]

        # Resize panel to fit the layout box
        resized = img.resize((target_width, target_height), Image.Resampling.LANCZOS)
        page.paste(resized, (coords[0], coords[1]))

        # Draw panel border
        draw.rectangle(coords, outline="black", width=12)

        # Add dialogue bubble if provided
        if dialogues and i < len(dialogues) and dialogues[i]:
            shape = "bubble"
            if shapes and i < len(shapes):
                shape = shapes[i]
            add_manga_dialogue(draw, dialogues[i], coords, i, font, shape=shape)

    return page


def image_to_bytes(image, format="PNG"):
    """Convert a PIL Image to bytes."""
    buf = io.BytesIO()
    if image.mode == "1":
        image = image.convert("L")
    image.save(buf, format=format)
    return buf.getvalue()
