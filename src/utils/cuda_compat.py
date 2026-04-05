"""CUDA 12.x compatibility shim for ctranslate2 on Windows + CUDA 13.x driver.

ctranslate2 4.7.1 bundles cublas64_12.dll (built against CUDA 12.x). On systems
with CUDA 13.x driver, Python 3.8+ DLL isolation prevents the bundled DLL from
finding its transitive dependencies. The CUDA 12.8 Toolkit cublas64_12.dll works
fine because its deps are co-located in the toolkit bin directory.

Call ensure_cuda_dlls() before any import that reaches ctranslate2.
"""
import os
import sys
import ctypes
import importlib.util

_applied = False

CUDA_TOOLKIT_BIN = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin"


def ensure_cuda_dlls() -> None:
    """Register CUDA 12.8 toolkit DLLs and disable ctranslate2's broken bundled cublas."""
    global _applied
    if _applied or sys.platform != "win32":
        return

    _applied = True

    if not os.path.isdir(CUDA_TOOLKIT_BIN):
        return

    if not hasattr(os, "add_dll_directory"):
        return

    # Add CUDA 12.8 toolkit to DLL search path
    os.add_dll_directory(CUDA_TOOLKIT_BIN)

    # Preload toolkit cublas so ctranslate2's native extension finds cublas symbols
    for dll_name in ("cublas64_12.dll", "cublasLt64_12.dll"):
        dll_path = os.path.join(CUDA_TOOLKIT_BIN, dll_name)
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
