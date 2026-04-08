"""Tests for the desktop agent module."""
import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from PIL import Image

from src.tools.desktop_agent import (
    ActionMemory,
    DesktopAgent,
    annotate_screenshot,
    capture_screen,
    execute_actions,
    _AGENT_PROMPT,
    is_agent_active,
)


# --- ActionMemory ---

def test_action_memory_record():
    mem = ActionMemory(capacity=3)
    mem.record({"action_type": "click", "point": [100, 200]}, "Clicked button")
    assert len(mem.log) == 1
    assert "click at [100, 200]" in mem.log[0]


def test_action_memory_capacity():
    mem = ActionMemory(capacity=2)
    mem.record({"action_type": "click", "point": [1, 1]}, "a")
    mem.record({"action_type": "type", "point": [0, 0]}, "b")
    mem.record({"action_type": "hotkey", "point": [0, 0]}, "c")
    assert len(mem.log) == 2
    assert "hotkey" in mem.log[-1]


def test_action_memory_context():
    mem = ActionMemory()
    assert mem.get_context() == "No previous actions."
    mem.record({"action_type": "click", "point": [50, 50]}, "ok")
    ctx = mem.get_context()
    assert "Step 1:" in ctx


def test_action_memory_clear():
    mem = ActionMemory()
    mem.record({"action_type": "click", "point": [1, 1]}, "test")
    mem.clear()
    assert len(mem.log) == 0


# --- Screenshot Annotation ---

def test_annotate_screenshot_returns_data_uri():
    img = Image.new("RGB", (200, 200), color=(128, 128, 128))
    result = annotate_screenshot(img)
    assert result.startswith("data:image/jpeg;base64,")


def test_annotate_screenshot_with_last_point():
    img = Image.new("RGB", (200, 200), color=(128, 128, 128))
    # last_point uses normalized 0-1000 coords
    result = annotate_screenshot(img, last_point=[500, 500])
    assert result.startswith("data:image/jpeg;base64,")


def test_annotate_screenshot_with_diff():
    img1 = Image.new("RGB", (200, 200), color=(100, 100, 100))
    img2 = Image.new("RGB", (200, 200), color=(200, 200, 200))
    result = annotate_screenshot(img2, prev_image=img1)
    assert result.startswith("data:image/jpeg;base64,")


def test_annotate_screenshot_resizes_large():
    # Image wider than _MAX_IMAGE_WIDTH (1280) should be resized
    img = Image.new("RGB", (2560, 1440), color=(128, 128, 128))
    result = annotate_screenshot(img)
    assert result.startswith("data:image/jpeg;base64,")


# --- Action Execution ---

@patch("src.tools.desktop_agent.pyautogui")
def test_execute_click(mock_pyautogui):
    # Normalized 0-1000 coords: 500, 500 = center of 1920x1080 monitor
    actions = {"actions": [{"action_type": "click", "point": [500, 500], "description": "test"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert "click" in outcome
    assert not done
    mock_pyautogui.click.assert_called_once()
    # Verify coordinate translation: 500/1000 * 1920 = 960, 500/1000 * 1080 = 540
    mock_pyautogui.moveTo.assert_called_once_with(960, 540, duration=0.0)


@patch("src.tools.desktop_agent.pyautogui")
def test_execute_type(mock_pyautogui):
    actions = {"actions": [{"action_type": "type", "text": "hello", "point": [0, 0], "description": "test"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert "Typed" in outcome
    mock_pyautogui.write.assert_called_once_with("hello", interval=0.01)


@patch("src.tools.desktop_agent.pyautogui")
def test_execute_hotkey(mock_pyautogui):
    actions = {"actions": [{"action_type": "hotkey", "text": "ctrl+l", "point": [0, 0], "description": "test"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert "Hotkey" in outcome
    mock_pyautogui.hotkey.assert_called_once_with("ctrl", "l")


@patch("src.tools.desktop_agent.pyautogui")
def test_execute_done(mock_pyautogui):
    actions = {"actions": [{"action_type": "done", "description": "Goal achieved"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert done
    assert "Goal complete" in outcome


def test_execute_empty_actions():
    outcome, done = execute_actions({}, {"left": 0, "top": 0, "width": 1920, "height": 1080})
    assert not done
    assert "No valid" in outcome


@patch("src.tools.desktop_agent.pyautogui")
def test_execute_press_key(mock_pyautogui):
    actions = {"actions": [{"action_type": "press_key", "text": "enter", "point": [0, 0], "description": "test"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert "Pressed" in outcome
    mock_pyautogui.press.assert_called_once_with("enter")


@patch("src.tools.desktop_agent.pyautogui")
def test_execute_maximize_window(mock_pyautogui):
    actions = {"actions": [{"action_type": "maximize_window", "point": [0, 0], "description": "test"}]}
    monitor = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    outcome, done = execute_actions(actions, monitor)
    assert "Maximized" in outcome
    mock_pyautogui.hotkey.assert_called_once_with("win", "up")


# --- DesktopAgent class ---

def test_desktop_agent_init():
    agent = DesktopAgent()
    assert not agent.active
    assert not agent.running


@pytest.mark.asyncio
async def test_desktop_agent_start_requires_vision():
    agent = DesktopAgent()
    deps = {}  # No vision
    await agent.start("test goal", deps, "Ian")
    assert not agent.active  # Should not start without vision


@pytest.mark.asyncio
async def test_desktop_agent_stop():
    agent = DesktopAgent()
    agent.running = True
    await agent.stop()
    assert not agent.running


def test_parse_actions():
    agent = DesktopAgent()
    # Test with think block
    text = '<think>planning</think>{"actions": [{"action_type": "click", "point": [100, 200]}]}'
    result = agent._parse_actions(text)
    assert result is not None
    assert "actions" in result
    assert result["actions"][0]["action_type"] == "click"


def test_parse_actions_invalid():
    agent = DesktopAgent()
    result = agent._parse_actions("No JSON here")
    assert result is None


# --- Agent prompt ---

def test_agent_prompt_has_schema():
    assert "action_type" in _AGENT_PROMPT
    assert "click" in _AGENT_PROMPT
    assert "hotkey" in _AGENT_PROMPT
    assert "PRECISION AIMING" in _AGENT_PROMPT
    assert "0 to 1000" in _AGENT_PROMPT


# --- Integration: TOOL_REGISTRY ---

def test_desktop_agent_in_tool_registry():
    from src.brain.orchestrator import TOOL_REGISTRY
    assert "desktop_agent" in TOOL_REGISTRY
    assert TOOL_REGISTRY["desktop_agent"]["check"] == "desktop_agent"


# --- Integration: TOOL_TAG_MAP ---

def test_desktop_tag_in_tag_map():
    """Verify [DESKTOP] tag is recognized in the tag detection logic."""
    # The tag map is defined inside execute_brain_cycle, so we verify
    # the TOOL_DEFS entry instead
    from src.main_service import TOOL_DEFS
    desktop_defs = [d for d in TOOL_DEFS if d[0] == "[DESKTOP]"]
    assert len(desktop_defs) == 1
    assert "desktop_agent" in desktop_defs[0][2]  # dep key


# --- Integration: clean display ---

def test_desktop_tag_stripped_from_display():
    from src.interface.server import _clean_display_text
    text = "I'll take control now. [DESKTOP]"
    clean = _clean_display_text(text)
    assert "[DESKTOP]" not in clean
    assert "take control" in clean


# --- Integration: default settings ---

def test_desktop_agent_default_setting():
    from src.interface.server import _DEFAULT_SETTINGS
    assert "desktop_agent_enabled" in _DEFAULT_SETTINGS
    assert _DEFAULT_SETTINGS["desktop_agent_enabled"] is False


# --- Module-level helpers ---

def test_is_agent_active_false():
    assert not is_agent_active()
