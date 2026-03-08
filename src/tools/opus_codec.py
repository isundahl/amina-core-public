"""Opus codec wrapper via ctypes + OGG/Opus stream helpers.

Uses the libopus DLL bundled with the av (PyAV) package.
Provides low-latency raw Opus encode/decode for PersonaPlex
audio transcoding.

PersonaPlex (moshi) uses OGG/Opus streams via the sphn library.
The OggOpusReader/OggOpusWriter classes handle the OGG container
format so the proxy can convert between raw Opus (browser side)
and OGG/Opus (moshi side).
"""

import ctypes
import ctypes.util
import logging
import struct
import sys
import zlib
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


# ── OGG/Opus stream helpers ──────────────────────────────────────────
#
# PersonaPlex (moshi) uses sphn.OpusStreamWriter/Reader which produce
# OGG/Opus byte streams, NOT raw Opus packets. These classes translate
# between the OGG container and raw Opus packets so the proxy can
# interface with both moshi (OGG/Opus) and the browser (raw PCM/Opus).


def _ogg_crc(data: bytes) -> int:
    """Compute OGG CRC-32 checksum (polynomial 0x04C11DB7)."""
    crc = 0
    for b in data:
        crc ^= b << 24
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
    return crc


def _build_ogg_page(serial: int, page_seq: int, granule: int,
                     header_type: int, packets: list[bytes]) -> bytes:
    """Build a single OGG page containing one or more packets."""
    # Build segment table
    segments = []
    data = b""
    for pkt in packets:
        remaining = len(pkt)
        while remaining >= 255:
            segments.append(255)
            remaining -= 255
        segments.append(remaining)
        data += pkt

    n_segments = len(segments)
    # Header without CRC
    header = struct.pack('<4sBBqIIIB',
        b'OggS',       # capture pattern
        0,              # version
        header_type,    # header_type flags
        granule,        # granule position
        serial,         # serial number
        page_seq,       # page sequence number
        0,              # CRC (placeholder)
        n_segments,     # number of segments
    )
    seg_table = bytes(segments)
    # Compute CRC over header + segment_table + data (with CRC field zeroed)
    full = header + seg_table + data
    crc = _ogg_crc(full)
    # Patch CRC into header (bytes 22-25)
    header = header[:22] + struct.pack('<I', crc) + header[26:]
    return header + seg_table + data


class OggOpusReader:
    """Parse an OGG/Opus byte stream and extract raw Opus audio packets.

    Buffers incoming OGG data and yields raw Opus packets as they become
    available. Skips the identification and comment header pages.
    """

    OGG_HEADER_SIZE = 27  # fixed header before segment table

    def __init__(self):
        self._buf = bytearray()
        self._pages_seen = 0  # count pages to skip headers

    def feed(self, data: bytes) -> list[bytes]:
        """Add OGG stream bytes and return any complete Opus packets extracted."""
        self._buf.extend(data)
        packets = []

        while True:
            # Find "OggS" sync pattern
            idx = self._buf.find(b'OggS')
            if idx < 0:
                # Keep last 3 bytes (partial "OggS" could span feeds)
                if len(self._buf) > 3:
                    del self._buf[:len(self._buf) - 3]
                break
            if idx > 0:
                del self._buf[:idx]

            # Need at least the fixed header
            if len(self._buf) < self.OGG_HEADER_SIZE:
                break

            n_segments = self._buf[26]
            header_end = self.OGG_HEADER_SIZE + n_segments

            if len(self._buf) < header_end:
                break

            # Sum segment sizes to get body length
            seg_table = self._buf[self.OGG_HEADER_SIZE:header_end]
            body_len = sum(seg_table)
            page_end = header_end + body_len

            if len(self._buf) < page_end:
                break

            # Extract page body
            body = bytes(self._buf[header_end:page_end])
            del self._buf[:page_end]

            self._pages_seen += 1

            # Skip first two pages (Opus identification + comment headers)
            if self._pages_seen <= 2:
                continue

            # Parse segments into packets
            offset = 0
            pkt_data = bytearray()
            for seg_len in seg_table:
                pkt_data.extend(body[offset:offset + seg_len])
                offset += seg_len
                if seg_len < 255:
                    # Packet complete
                    if pkt_data:
                        packets.append(bytes(pkt_data))
                    pkt_data = bytearray()
            # If last segment was 255, packet continues in next page (don't emit yet)

        return packets


class OggOpusWriter:
    """Wrap raw Opus packets into an OGG/Opus byte stream.

    Produces the required identification and comment header pages,
    then wraps each raw Opus packet into its own OGG audio page.
    """

    def __init__(self, sample_rate: int = 24000, channels: int = 1,
                 frame_size: int = 960):
        self._serial = struct.unpack('<I', struct.pack('<I',
            zlib.crc32(b'amina_pp') & 0xFFFFFFFF))[0]
        self._page_seq = 0
        self._granule = 0
        self._sample_rate = sample_rate
        self._channels = channels
        self._frame_size = frame_size
        self._headers = self._build_headers()

    def _build_headers(self) -> bytes:
        """Build the Opus identification and comment header OGG pages."""
        # Opus identification header (RFC 7845 section 5.1)
        id_header = struct.pack('<8sBBHIhB',
            b'OpusHead',   # magic
            1,              # version
            self._channels, # channel count
            0,              # pre-skip (samples)
            self._sample_rate,  # input sample rate
            0,              # output gain
            0,              # channel mapping family
        )

        # Opus comment header (RFC 7845 section 5.2)
        vendor = b'Amina'
        comment_header = struct.pack('<8sI',
            b'OpusTags',
            len(vendor),
        ) + vendor + struct.pack('<I', 0)  # 0 user comments

        # Page 0: identification (BOS flag = 0x02)
        page0 = _build_ogg_page(self._serial, 0, 0, 0x02, [id_header])
        self._page_seq = 1

        # Page 1: comment header
        page1 = _build_ogg_page(self._serial, 1, 0, 0x00, [comment_header])
        self._page_seq = 2

        return page0 + page1

    def get_headers(self) -> bytes:
        """Return the OGG/Opus header pages (must be sent first)."""
        return self._headers

    def write_packet(self, opus_packet: bytes) -> bytes:
        """Wrap a single raw Opus packet into an OGG audio page."""
        self._granule += self._frame_size
        page = _build_ogg_page(
            self._serial, self._page_seq, self._granule,
            0x00,  # normal audio page
            [opus_packet]
        )
        self._page_seq += 1
        return page
