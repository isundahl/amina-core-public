import psutil
import platform
import logging
import os
import ctypes

logger = logging.getLogger("Amina.Hardware")

# Try to import NVIDIA management library
try:
    import pynvml
    HAS_NVIDIA = True
except ImportError:
    HAS_NVIDIA = False
    logger.warning("⚠️ pynvml not found. GPU stats will be disabled.")

class HardwareMonitor:
    def __init__(self):
        # ✅ FIX: Declare global to prevent UnboundLocalError
        global HAS_NVIDIA 
        
        self.cpu_name = self._get_cpu_name()
        
        if HAS_NVIDIA:
            try:
                pynvml.nvmlInit()
                self.gpu_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                self.gpu_name = pynvml.nvmlDeviceGetName(self.gpu_handle)
                # Decode bytes if necessary (older pynvml versions)
                if isinstance(self.gpu_name, bytes):
                    self.gpu_name = self.gpu_name.decode("utf-8")
            except Exception as e:
                logger.error(f"Failed to init NVIDIA driver: {e}")
                # Now we can safely modify the global flag
                HAS_NVIDIA = False

    def _get_cpu_name(self):
        try:
            return platform.processor() or os.environ.get('PROCESSOR_IDENTIFIER', 'Unknown CPU')
        except Exception:
            return "Generic CPU"

    def get_snapshot(self) -> str:
        """Returns a formatted block of system stats."""
        stats = []

        # 1. CPU STATS
        cpu_usage = psutil.cpu_percent(interval=None)
        stats.append(f"CPU: {self.cpu_name} @ {cpu_usage}% Load")

        # 2. MEMORY STATS
        mem = psutil.virtual_memory()
        used_gb = round(mem.used / (1024**3), 1)
        total_gb = round(mem.total / (1024**3), 1)
        stats.append(f"RAM: {used_gb}GB / {total_gb}GB ({mem.percent}%)")

        # 3. GPU STATS (Critical for your RTX 5090)
        if HAS_NVIDIA:
            try:
                # Memory
                mem_info = pynvml.nvmlDeviceGetMemoryInfo(self.gpu_handle)
                vram_used = round(mem_info.used / (1024**3), 1)
                vram_total = round(mem_info.total / (1024**3), 1)
                
                # Temp
                temp = pynvml.nvmlDeviceGetTemperature(self.gpu_handle, pynvml.NVML_TEMPERATURE_GPU)
                
                # Utilization
                util = pynvml.nvmlDeviceGetUtilizationRates(self.gpu_handle)
                
                stats.append(f"GPU: {self.gpu_name}")
                stats.append(f"  - VRAM: {vram_used}GB / {vram_total}GB")
                stats.append(f"  - Core: {util.gpu}% Load | {temp}°C")
            except Exception as e:
                stats.append(f"GPU: Error fetching stats ({e})")
        
        # 4. DISK (C: Drive)
        try:
            disk = psutil.disk_usage('C:\\')
            free_gb = round(disk.free / (1024**3), 1)
            stats.append(f"Disk (C:): {free_gb}GB Free")
        except Exception:
            logger.debug("Could not read disk usage for C:\\")

        return "\n".join([f"- {s}" for s in stats])
        
    # Windows API structure for tracking input
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint),
            ("dwTime", ctypes.c_uint)
        ]

    def get_user_idle_time(self) -> float:
        """Returns the number of seconds since the last mouse or keyboard input."""
        lii = self.LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(self.LASTINPUTINFO)
        
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return millis / 1000.0
        return 0.0

    def is_system_idle(self, idle_seconds: int = 900, max_cpu: float = 20.0, max_gpu: float = 10.0) -> bool:
        """
        Determines if the system is clear for Amina's background tasks.
        Requires the user to be inactive AND hardware loads to be low.
        """
        # 1. Check physical user input
        if self.get_user_idle_time() < idle_seconds:
            return False

        # 2. Check CPU load
        if psutil.cpu_percent(interval=0.5) > max_cpu:
            return False

        # 3. Check GPU load (Crucial for VRAM management)
        global HAS_NVIDIA
        if HAS_NVIDIA:
            try:
                util = pynvml.nvmlDeviceGetUtilizationRates(self.gpu_handle)
                if util.gpu > max_gpu:
                    return False
            except Exception as e:
                logger.error(f"Error checking GPU utilization for idle state: {e}")
                return False # Default to safe behavior if reading fails

        return True