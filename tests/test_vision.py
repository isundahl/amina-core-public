# tests/test_vision.py
"""
Vision system tests.

The full diagnostic test requires a camera and GPU.
Mark it as a manual/live test so it doesn't break the automated suite.
Run manually with: pytest tests/test_vision.py -m live -s
"""
import pytest
import asyncio
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


# === UNIT TESTS (always run, no hardware) ===

def test_vision_module_imports():
    """Verify the vision module can be imported without crashing."""
    from src.tools import vision
    assert hasattr(vision, "VisionSystem")


# === LIVE TESTS (manual only, need camera + GPU) ===

@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("AMINA_LIVE_TESTS") != "1",
    reason="Live test — set AMINA_LIVE_TESTS=1 to run"
)
def test_camera_capture():
    """Capture a frame from the camera and save to disk."""
    import cv2
    from src.tools.vision import VisionSystem

    vision = VisionSystem(camera_index=0)
    assert vision.cap.isOpened(), "Camera failed to open"

    import time; time.sleep(2)  # Warmup
    frame = vision.get_snapshot()
    assert frame is not None, "No frame captured"

    bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
    cv2.imwrite("debug_vision_capture.jpg", bgr)
    vision.shutdown()
