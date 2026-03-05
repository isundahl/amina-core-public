"""Minimal Opus codec wrapper via ctypes.

Uses the libopus DLL bundled with the av (PyAV) package.
Provides low-latency raw Opus encode/decode for PersonaPlex
audio transcoding without container format overhead.

PersonaPlex uses 24kHz mono Opus via the sphn library.
"""

import ctypes
import ctypes.util
import logging
import struct
import sys
from pathlib import Path

logger = logging.getLogger("Amina.OpusCodec")

# Opus constants
OPUS_APPLICATION_VOIP = 2048
OPUS_APPLICATION_AUDIO = 2049
OPUS_OK = 0

# Find libopus — bundled with av.libs
_opus_lib = None


def _find_opus_dll() -> str:
    """Locate the libopus DLL from av.libs or pygame."""
    try:
        import av
        av_dir = Path(av.__file__).parent
        libs_dir = av_dir / ".libs" if sys.platform != "win32" else av_dir.parent / "av.libs"
        if libs_dir.exists():
            for f in libs_dir.iterdir():
                if "opus" in f.name.lower() and f.suffix in (".dll", ".so", ".dylib"):
                    return str(f)
    except ImportError:
        pass

    # Fallback: pygame bundles libopus-0.dll
    try:
        import pygame
        pg_dir = Path(pygame.__file__).parent
        opus_dll = pg_dir / "libopus-0.dll"
        if opus_dll.exists():
            return str(opus_dll)
    except ImportError:
        pass

    # Fallback: system library
    path = ctypes.util.find_library("opus")
    if path:
        return path

    return ""


def _get_opus():
    """Load and cache the opus library."""
    global _opus_lib
    if _opus_lib is not None:
        return _opus_lib

    dll_path = _find_opus_dll()
    if not dll_path:
        raise RuntimeError("libopus not found. Install PyAV or pygame.")

    _opus_lib = ctypes.CDLL(dll_path)

    # Set up function signatures
    _opus_lib.opus_get_version_string.restype = ctypes.c_char_p
    _opus_lib.opus_get_version_string.argtypes = []

    _opus_lib.opus_decoder_create.restype = ctypes.c_void_p
    _opus_lib.opus_decoder_create.argtypes = [
        ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)
    ]
    _opus_lib.opus_decoder_destroy.restype = None
    _opus_lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]

    _opus_lib.opus_decode.restype = ctypes.c_int32
    _opus_lib.opus_decode.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_int16), ctypes.c_int,
        ctypes.c_int
    ]

    _opus_lib.opus_encoder_create.restype = ctypes.c_void_p
    _opus_lib.opus_encoder_create.argtypes = [
        ctypes.c_int32, ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int)
    ]
    _opus_lib.opus_encoder_destroy.restype = None
    _opus_lib.opus_encoder_destroy.argtypes = [ctypes.c_void_p]

    _opus_lib.opus_encode.restype = ctypes.c_int32
    _opus_lib.opus_encode.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_int16), ctypes.c_int,
        ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int32
    ]

    version = _opus_lib.opus_get_version_string().decode()
    logger.info(f"Loaded {version} from {dll_path}")
    return _opus_lib


class OpusDecoder:
    """Decode raw Opus packets to PCM Int16 at 24kHz mono."""

    def __init__(self, sample_rate: int = 24000, channels: int = 1):
        self.sample_rate = sample_rate
        self.channels = channels
        opus = _get_opus()
        err = ctypes.c_int(0)
        self._decoder = opus.opus_decoder_create(sample_rate, channels, ctypes.byref(err))
        if err.value != OPUS_OK or not self._decoder:
            raise RuntimeError(f"Failed to create Opus decoder: error {err.value}")
        # Max frame size: 120ms at 24kHz = 2880 samples
        self._max_frame = 5760
        self._out_buf = (ctypes.c_int16 * (self._max_frame * channels))()

    def decode(self, opus_data: bytes) -> bytes:
        """Decode raw Opus packet to PCM Int16 LE bytes."""
        opus = _get_opus()
        data_buf = (ctypes.c_ubyte * len(opus_data))(*opus_data)
        n = opus.opus_decode(
            self._decoder,
            data_buf, len(opus_data),
            self._out_buf, self._max_frame,
            0  # no FEC
        )
        if n < 0:
            return b""
        # Return as bytes (Int16 LE) — use ctypes buffer directly
        byte_count = n * self.channels * 2  # 2 bytes per Int16 sample
        return ctypes.string_at(self._out_buf, byte_count)

    def destroy(self):
        if self._decoder:
            _get_opus().opus_decoder_destroy(self._decoder)
            self._decoder = None

    def __del__(self):
        self.destroy()


class OpusEncoder:
    """Encode PCM Int16 to raw Opus packets at 24kHz mono."""

    def __init__(self, sample_rate: int = 24000, channels: int = 1,
                 application: int = OPUS_APPLICATION_VOIP):
        self.sample_rate = sample_rate
        self.channels = channels
        self.frame_size = sample_rate // 25  # 40ms frames = 960 samples
        opus = _get_opus()
        err = ctypes.c_int(0)
        self._encoder = opus.opus_encoder_create(
            sample_rate, channels, application, ctypes.byref(err)
        )
        if err.value != OPUS_OK or not self._encoder:
            raise RuntimeError(f"Failed to create Opus encoder: error {err.value}")
        self._out_buf = (ctypes.c_ubyte * 4000)()

    def encode(self, pcm_int16: bytes) -> bytes:
        """Encode PCM Int16 LE bytes to a raw Opus packet.

        Input must be exactly frame_size * channels * 2 bytes.
        """
        n_samples = len(pcm_int16) // (2 * self.channels)
        pcm_arr = (ctypes.c_int16 * (n_samples * self.channels)).from_buffer_copy(pcm_int16)
        opus = _get_opus()
        n = opus.opus_encode(
            self._encoder,
            pcm_arr, n_samples,
            self._out_buf, 4000
        )
        if n < 0:
            return b""
        return bytes(self._out_buf[:n])

    def destroy(self):
        if self._encoder:
            _get_opus().opus_encoder_destroy(self._encoder)
            self._encoder = None

    def __del__(self):
        self.destroy()
