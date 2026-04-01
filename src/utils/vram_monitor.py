"""Centralized VRAM monitoring via nvidia-smi.

All VRAM queries go through this module to avoid duplicating the nvidia-smi
subprocess call pattern across multiple files.
"""

import asyncio
import logging
import subprocess

logger = logging.getLogger("Amina.VRAMMonitor")

# VRAM budget estimates (MB) for each service
VRAM_ESTIMATES = {
    "composer": 4000,       # ACE Step ~4GB
    "image_gen": 6000,      # SDXL/NovaAnime ~6GB
    "video_gen": 12000,     # LTX Video ~12GB
    "personaplex": 16000,   # Moshi 7B ~16GB
    "vision": 5500,         # Qwen3-VL-4B ~5.5GB
}


def _query_nvidia_smi(metric: str) -> int:
    """Query nvidia-smi for a GPU memory metric.

    Args:
        metric: One of 'memory.used', 'memory.free', 'memory.total'.

    Returns:
        Value in MB, or -1 on failure.
    """
    try:
        result = subprocess.run(
            ["nvidia-smi", f"--query-gpu={metric}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            return int(result.stdout.strip().split('\n')[0])
    except Exception:
        pass
    return -1


def get_vram_used_mb() -> int:
    """Get current VRAM usage in MB via nvidia-smi. Returns -1 on failure."""
    return _query_nvidia_smi("memory.used")


def get_vram_free_mb() -> int:
    """Get free VRAM in MB via nvidia-smi. Returns -1 on failure."""
    return _query_nvidia_smi("memory.free")


def get_vram_free_gb() -> float | None:
    """Return free VRAM in GB. Uses nvidia-smi primary, torch fallback.

    Returns None if neither method works.
    """
    free_mb = get_vram_free_mb()
    if free_mb >= 0:
        return free_mb / 1024

    # Fallback: PyTorch CUDA (unreliable on Windows when llama-cpp holds VRAM)
    try:
        import torch
        if torch.cuda.is_available():
            free_vram, _ = torch.cuda.mem_get_info(0)
            return free_vram / (1024**3)
    except Exception:
        pass
    return None


async def verify_vram_freed(pre_unload_mb: int, max_wait: float = 10.0) -> bool:
    """Poll nvidia-smi until VRAM drops by at least 2GB or max_wait seconds elapse.
    Returns True if VRAM was confirmed freed, False if timeout."""
    if pre_unload_mb <= 0:
        await asyncio.sleep(5)  # Fallback: flat wait if we can't read VRAM
        return True

    threshold = pre_unload_mb - 2000  # Expect at least 2GB freed after brain unload
    waited = 0.0
    while waited < max_wait:
        await asyncio.sleep(1.0)
        waited += 1.0
        current = get_vram_used_mb()
        if current >= 0 and current <= threshold:
            logger.info(f"VRAM confirmed freed: {pre_unload_mb}MB -> {current}MB (waited {waited:.0f}s)")
            return True
    current = get_vram_used_mb()
    logger.warning(f"VRAM free timeout: {pre_unload_mb}MB -> {current}MB after {max_wait}s")
    return False
