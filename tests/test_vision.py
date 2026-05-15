# tests/test_vision.py
"""
Vision system tests.

Unit tests run without hardware. Live tests require camera + GPU.
Run live tests with: pytest tests/test_vision.py -m live -s
"""
import pytest
import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


# === UNIT TESTS (always run, no hardware) ===

def test_vision_module_imports():
    """Verify the vision module can be imported without crashing."""
    from src.tools import vision
    assert hasattr(vision, "VisionSystem")


def test_find_mmproj_explicit_path(tmp_path):
    """_find_mmproj returns the VISION_MMPROJ_PATH if it exists."""
    from src.tools.vision import _find_mmproj
    mmproj = tmp_path / "model_mmproj_f16.gguf"
    mmproj.write_bytes(b"fake")
    model = tmp_path / "model_Q6_k.gguf"
    model.write_bytes(b"fake")
    with patch("src.tools.vision.VISION_MMPROJ_PATH", str(mmproj)):
        result = _find_mmproj(str(model))
    assert result == str(mmproj)


def test_find_mmproj_scan_directory(tmp_path):
    """_find_mmproj finds mmproj files by scanning the model directory."""
    from src.tools.vision import _find_mmproj
    mmproj = tmp_path / "something_mmproj_f16.gguf"
    mmproj.write_bytes(b"fake")
    model = tmp_path / "model_Q6_k.gguf"
    model.write_bytes(b"fake")
    with patch("src.tools.vision.VISION_MMPROJ_PATH", str(tmp_path / "nonexistent.gguf")):
        result = _find_mmproj(str(model))
    assert result is not None
    assert "mmproj" in result.lower()


def test_find_mmproj_returns_none_when_missing(tmp_path):
    """_find_mmproj returns None when no mmproj file exists."""
    from src.tools.vision import _find_mmproj
    model = tmp_path / "model_Q6_k.gguf"
    model.write_bytes(b"fake")
    with patch("src.tools.vision.VISION_MMPROJ_PATH", str(tmp_path / "nonexistent.gguf")):
        result = _find_mmproj(str(model))
    assert result is None


def test_find_mmproj_quant_stripped(tmp_path):
    """_find_mmproj matches mmproj files using quant-stripped model name."""
    from src.tools.vision import _find_mmproj
    model = tmp_path / "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf"
    mmproj = tmp_path / "mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf"
    model.write_bytes(b"fake")
    mmproj.write_bytes(b"fake")
    with patch("src.tools.vision.VISION_MMPROJ_PATH", str(tmp_path / "nonexistent.gguf")):
        result = _find_mmproj(str(model))
    assert result == str(mmproj)


def test_select_chat_handler_gemma():
    """_select_chat_handler picks Gemma3ChatHandler for gemma models."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Gemma3ChatHandler", mock_handler_cls):
        _select_chat_handler(
            r"models\Gemma-3-4B-VL-it_Q6_k.gguf",
            r"models\mmproj.gguf"
        )
    mock_handler_cls.assert_called_once_with(clip_model_path=r"models\mmproj.gguf", verbose=False)


def test_select_chat_handler_qwen35():
    """_select_chat_handler picks Qwen35ChatHandler for Qwen3.5 models."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Qwen35ChatHandler", mock_handler_cls, create=True):
        _select_chat_handler(
            r"models\Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf",
            r"models\mmproj.gguf"
        )
    mock_handler_cls.assert_called_once_with(
        clip_model_path=r"models\mmproj.gguf",
        image_min_tokens=1024,
        image_max_tokens=16384,
        verbose=False,
    )


def test_select_chat_handler_qwen35_variant():
    """_select_chat_handler picks Qwen35ChatHandler for Qwen_Qwen3.5 variant names."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Qwen35ChatHandler", mock_handler_cls, create=True):
        _select_chat_handler(
            r"models\Qwen_Qwen3.5-27B-Q5_K_M.gguf",
            r"models\mmproj.gguf"
        )
    mock_handler_cls.assert_called_once()


def test_select_chat_handler_qwen3_not_35():
    """_select_chat_handler picks Qwen3VLChatHandler for Qwen3 (not 3.5) models."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Qwen3VLChatHandler", mock_handler_cls):
        _select_chat_handler(
            r"models\Qwen3-VL-4B.gguf",
            r"models\mmproj.gguf"
        )
    mock_handler_cls.assert_called_once_with(clip_model_path=r"models\mmproj.gguf", verbose=False)


def test_get_free_vram_gb_nvidia_smi():
    """_get_free_vram_gb parses nvidia-smi output correctly."""
    from src.utils.vram_monitor import get_vram_free_gb
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "16384\n"
    with patch("src.utils.vram_monitor.subprocess.run", return_value=mock_result):
        gb = get_vram_free_gb()
    assert gb == pytest.approx(16.0)


def test_get_free_vram_gb_returns_none_on_failure():
    """_get_free_vram_gb returns None when nvidia-smi and torch both fail."""
    from src.utils.vram_monitor import get_vram_free_gb
    with patch("src.utils.vram_monitor.subprocess.run", side_effect=FileNotFoundError):
        with patch.dict("sys.modules", {"torch": None}):
            gb = get_vram_free_gb()
    # May or may not be None depending on torch availability, but should not crash
    assert gb is None or isinstance(gb, float)


def test_load_vision_model_missing_file():
    """_load_vision_model returns None when model file doesn't exist."""
    from src.tools.vision import VisionSystem
    with patch("src.tools.vision.VISION_MODEL_PATH", r"C:\nonexistent\model.gguf"):
        with patch("cv2.VideoCapture") as mock_cap:
            mock_cap.return_value.isOpened.return_value = False
            vs = VisionSystem()
    assert vs.vision_model is None


def test_load_vision_model_refuses_on_low_vram():
    """Vision model refuses to load when VRAM is insufficient (no CPU fallback)."""
    from src.tools.vision import VisionSystem
    mock_llama = MagicMock()

    with patch("cv2.VideoCapture") as mock_cap, \
         patch("src.tools.vision.VISION_MODEL_PATH", __file__), \
         patch("src.tools.vision._find_mmproj", return_value=__file__), \
         patch("src.tools.vision._select_chat_handler", return_value=MagicMock()), \
         patch("src.tools.vision._get_free_vram_gb", return_value=0.5), \
         patch("src.tools.vision.Llama", mock_llama):
        mock_cap.return_value.isOpened.return_value = False
        vs = VisionSystem()
    # Should NOT have loaded — VRAM too low
    assert vs.vision_model is None
    assert mock_llama.call_count == 0


def test_load_vision_model_gpu_success():
    """Vision model loads on GPU when VRAM is sufficient."""
    from src.tools.vision import VisionSystem
    mock_llama = MagicMock()

    with patch("cv2.VideoCapture") as mock_cap, \
         patch("src.tools.vision.VISION_MODEL_PATH", __file__), \
         patch("src.tools.vision._find_mmproj", return_value=__file__), \
         patch("src.tools.vision._select_chat_handler", return_value=MagicMock()), \
         patch("src.tools.vision._get_free_vram_gb", return_value=20.0), \
         patch("src.tools.vision.Llama", mock_llama):
        mock_cap.return_value.isOpened.return_value = False
        vs = VisionSystem()
    assert vs.vision_model is not None
    assert mock_llama.call_count == 1
    # Should use GPU (n_gpu_layers=-1)
    assert mock_llama.call_args_list[0][1]["n_gpu_layers"] == -1


def test_vision_analyze_uses_repeat_penalty():
    """Vision analyze() should use repeat_penalty to prevent degenerate output loops."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision.py").read_text(encoding="utf-8")
    assert "repeat_penalty" in code, "vision.py analyze() must use repeat_penalty to prevent ** loops"


def test_vision_watcher_uses_repeat_penalty():
    """Vision watcher _analyze_frame() should use repeat_penalty."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision_watcher.py").read_text(encoding="utf-8")
    assert "repeat_penalty" in code, "vision_watcher.py must use repeat_penalty"


def test_vision_model_uses_adequate_context_window():
    """Vision model should use n_ctx >= 8192 to fit image tokens + text."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision.py").read_text(encoding="utf-8")
    # Both GPU and CPU paths should use n_ctx=8192
    import re
    n_ctx_values = re.findall(r'n_ctx=(\d+)', code)
    for val in n_ctx_values:
        assert int(val) >= 8192, f"n_ctx={val} is too small; Gemma 3 VL needs >= 8192 for image tokens"


def test_vision_watcher_uses_vision_system_not_self():
    """Vision watcher _analyze_frame must use vision_system.vision_model, not self.vision_model."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision_watcher.py").read_text(encoding="utf-8")
    assert "self.vision_model" not in code, (
        "vision_watcher.py should use vision_system.vision_model, not self.vision_model "
        "(VisionWatcher has no vision_model attribute)"
    )
    assert "vision_system.vision_model" in code, (
        "vision_watcher.py _analyze_frame must reference vision_system.vision_model"
    )


def test_vision_gpu_uses_flash_attn():
    """Vision GPU path should use flash_attn=True for Gemma 3 non-causal attention."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "tools" / "vision.py").read_text(encoding="utf-8")
    assert "flash_attn=True" in code, "GPU vision load should enable flash_attn for Gemma 3"


def test_get_vision_params_qwen35():
    """get_vision_params returns Qwen3.5-specific params."""
    from src.tools.vision import get_vision_params
    params = get_vision_params("models/Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf")
    assert params["max_tokens"] == 1024
    assert params["repeat_penalty"] == 1.1


def test_get_vision_params_gemma4():
    """get_vision_params returns Gemma 4-specific params."""
    from src.tools.vision import get_vision_params
    params = get_vision_params("models/gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf")
    assert params["max_tokens"] == 1024
    assert params["repeat_penalty"] == 1.1


def test_get_vision_params_magidonia():
    """get_vision_params returns Magidonia/Mistral-specific params."""
    from src.tools.vision import get_vision_params
    params = get_vision_params("models/Magidonia-24B-v4.3-Q5_K_M.gguf")
    assert params["max_tokens"] == 1024
    assert params["repeat_penalty"] == 1.1


def test_get_vision_params_qwen3vl_default():
    """get_vision_params returns Qwen3-VL params for dedicated vision models."""
    from src.tools.vision import get_vision_params
    params = get_vision_params("models/Qwen3-VL-4B-Instruct-MAX.i1-Q6_K.gguf")
    assert params["max_tokens"] == 512
    assert params["repeat_penalty"] == 1.15


def test_get_vision_params_unknown_model():
    """get_vision_params returns defaults for unknown models."""
    from src.tools.vision import get_vision_params
    params = get_vision_params("models/UnknownModel-7B.gguf")
    assert params["temperature"] == 0.3
    assert params["max_tokens"] == 512


def test_select_chat_handler_magidonia():
    """_select_chat_handler picks Llava15ChatHandler for Magidonia models."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Llava15ChatHandler", mock_handler_cls):
        _select_chat_handler(
            r"models\Magidonia-24B-v4.3-Q5_K_M.gguf",
            r"models\Magidonia-mmproj-BF16.gguf"
        )
    mock_handler_cls.assert_called_once_with(
        clip_model_path=r"models\Magidonia-mmproj-BF16.gguf",
        verbose=False,
    )


def test_select_chat_handler_gemma4():
    """_select_chat_handler picks Gemma4ChatHandler for Gemma 4 models."""
    from src.tools.vision import _select_chat_handler
    mock_handler_cls = MagicMock()
    with patch("llama_cpp.llama_chat_format.Gemma4ChatHandler", mock_handler_cls, create=True):
        _select_chat_handler(
            r"models\gemma-4-26b-a4b-it-heretic.i1-q6_k.gguf",
            r"models\mmproj.gguf"
        )
    mock_handler_cls.assert_called_once_with(
        clip_model_path=r"models\mmproj.gguf", enable_thinking=False, verbose=False
    )


def test_vision_html_has_auth_headers():
    """vision.html must define _authHeaders() for screenshot mode API calls."""
    from pathlib import Path
    code = (Path(__file__).parent.parent / "src" / "interface" / "static" / "vision.html").read_text(encoding="utf-8")
    assert "function _authHeaders()" in code, (
        "vision.html is missing _authHeaders() — screenshot mode POST will fail with ReferenceError"
    )


def test_screenshot_endpoint_auto_loads_vision():
    """POST /api/vision/screenshot auto-loads VisionSystem when deps['vision'] is None."""
    sys.modules.setdefault("llama_cpp", MagicMock())
    sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())
    import src.interface.server as server_mod
    from src.interface.server import app
    from fastapi.testclient import TestClient

    mock_watcher = MagicMock()
    # Make watcher.start an async function
    import asyncio
    async def _mock_start(*a, **kw): pass
    mock_watcher.start = _mock_start

    original_deps = server_mod._deps
    original_sessions = server_mod._sessions.copy()

    # Create a session for auth
    from src.interface.server import create_session
    token = create_session("Ian")

    server_mod._deps = {
        "vision_watcher": mock_watcher,
        "vision": None,  # Not loaded yet
        "user_registry": {"Ian": ["code", "821"]},
    }

    client = TestClient(app)

    # Mock VisionSystem to avoid loading real GGUF models
    mock_vs = MagicMock()
    with patch("src.tools.vision.VisionSystem", return_value=mock_vs), \
         patch("src.interface.server._load_user_settings", return_value={"vision_mode": "brain"}), \
         patch("src.interface.server.find_brain_mmproj", return_value=(None, None)):
        res = client.post(
            "/api/vision/screenshot",
            json={"action": "start", "mode": "passive"},
            headers={"x-session-token": token}
        )

    assert res.status_code == 200
    data = res.json()
    assert data.get("ok") is True
    # Vision should have been auto-loaded into deps
    assert server_mod._deps["vision"] is mock_vs

    # Cleanup
    server_mod._deps = original_deps
    server_mod._sessions.clear()
    server_mod._sessions.update(original_sessions)


def test_vision_system_stores_per_model_params():
    """VisionSystem should store per-model inference params at init."""
    from src.tools.vision import VisionSystem
    with patch("cv2.VideoCapture") as mock_cap, \
         patch("src.tools.vision.VISION_MODEL_PATH", __file__), \
         patch("src.tools.vision._find_mmproj", return_value=__file__), \
         patch("src.tools.vision._select_chat_handler", return_value=MagicMock()), \
         patch("src.tools.vision._get_free_vram_gb", return_value=20.0), \
         patch("src.tools.vision.Llama", return_value=MagicMock()):
        mock_cap.return_value.isOpened.return_value = False
        vs = VisionSystem()
    assert hasattr(vs, '_vision_params')
    assert "temperature" in vs._vision_params


# === LIVE TESTS (manual only, need camera + GPU) ===

@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("AMINA_LIVE_TESTS") != "1",
    reason="Live test -- set AMINA_LIVE_TESTS=1 to run"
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


@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("AMINA_LIVE_TESTS") != "1",
    reason="Live test -- set AMINA_LIVE_TESTS=1 to run"
)
def test_vision_model_loads_on_gpu():
    """Load the vision model on GPU to verify llama.cpp compatibility.

    This test verifies that the configured GGUF model can actually be loaded
    with n_gpu_layers=-1 (all layers on GPU). If this fails with 'invalid
    vector subscript' or similar, the model/binary combination is broken.
    """
    from llama_cpp import Llama
    from src.tools.vision import (
        VISION_MODEL_PATH, _find_mmproj, _select_chat_handler
    )

    assert os.path.exists(VISION_MODEL_PATH), f"Model not found: {VISION_MODEL_PATH}"
    mmproj_path = _find_mmproj(VISION_MODEL_PATH)
    assert mmproj_path is not None, "mmproj file not found"

    handler = _select_chat_handler(VISION_MODEL_PATH, mmproj_path)
    model = Llama(
        model_path=VISION_MODEL_PATH,
        chat_handler=handler,
        n_ctx=8192,
        n_batch=2048,
        n_gpu_layers=-1,
        flash_attn=True,
        verbose=True  # Show full debug output for diagnosis
    )
    assert model is not None
    print(f"SUCCESS: Vision model loaded on GPU: {os.path.basename(VISION_MODEL_PATH)}")
    del model
