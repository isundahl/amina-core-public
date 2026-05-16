"""CUDA compatibility shim for Windows + multiple CUDA toolkit versions.

Handles two problems with Python 3.8+ DLL isolation on Windows:
1. ctranslate2 4.7.1 bundles cublas64_12.dll whose transitive deps are broken
   under CUDA 13.x driver. We preload the CUDA 12.8 Toolkit version instead.
2. torchaudio/torch nightly (cu130) links against CUDA 13.x libs. Python 3.8+
   ignores PATH for DLL lookup — must use os.add_dll_directory().

Call ensure_cuda_dlls() before any import that reaches ctranslate2 or torchaudio.
"""
import os
import sys
import ctypes
import importlib.util

_applied = False

CUDA_12_TOOLKIT_BIN = os.environ.get("CUDA_12_TOOLKIT_BIN", r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin")
CUDA_13_TOOLKIT_BIN = os.environ.get("CUDA_13_TOOLKIT_BIN", r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin")


def ensure_cuda_dlls() -> None:
    """Register CUDA toolkit DLLs and disable ctranslate2's broken bundled cublas."""
    global _applied
    if _applied or sys.platform != "win32":
        return

    _applied = True

    if not hasattr(os, "add_dll_directory"):
        return

    # Add CUDA 13.1 toolkit to DLL search path (for torchaudio/torch cu130 nightly)
    if os.path.isdir(CUDA_13_TOOLKIT_BIN):
        os.add_dll_directory(CUDA_13_TOOLKIT_BIN)

    # Add CUDA 12.8 toolkit to DLL search path (for ctranslate2/faster-whisper)
    if not os.path.isdir(CUDA_12_TOOLKIT_BIN):
        return

    os.add_dll_directory(CUDA_12_TOOLKIT_BIN)

    # Preload toolkit cublas so ctranslate2's native extension finds cublas symbols
    for dll_name in ("cublas64_12.dll", "cublasLt64_12.dll"):
        dll_path = os.path.join(CUDA_12_TOOLKIT_BIN, dll_name)
        if os.path.exists(dll_path):
            try:
                ctypes.CDLL(dll_path)
            except OSError:
                pass

    # Disable ctranslate2's bundled cublas64_12.dll (its deps are broken under CUDA 13)
    # The toolkit version we preloaded above satisfies the same symbols.
    spec = importlib.util.find_spec("ctranslate2")
    if spec and spec.origin:
        ct2_dir = os.path.dirname(spec.origin)
        bundled = os.path.join(ct2_dir, "cublas64_12.dll")
        disabled = bundled + ".disabled"
        if os.path.exists(bundled) and not os.path.exists(disabled):
            try:
                os.rename(bundled, disabled)
            except OSError:
                pass
