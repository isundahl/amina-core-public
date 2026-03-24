"""Tests for hardware_monitor.py — idle detection (Ian's additions)."""
import pytest
from unittest.mock import patch, MagicMock


class TestIdleDetection:
    """Test the system idle detection methods added by Ian."""

    def test_get_user_idle_time_returns_float(self):
        """get_user_idle_time returns a float (seconds since last input)."""
        from src.brain.hardware_monitor import HardwareMonitor
        with patch("pynvml.nvmlInit"), \
             patch("pynvml.nvmlDeviceGetHandleByIndex"), \
             patch("pynvml.nvmlDeviceGetName", return_value="Test GPU"):
            hw = HardwareMonitor()

        # Mock the Windows API calls
        with patch("ctypes.windll.user32.GetLastInputInfo", return_value=True), \
             patch("ctypes.windll.kernel32.GetTickCount", return_value=100000):
            idle = hw.get_user_idle_time()
        assert isinstance(idle, float)

    def test_get_user_idle_time_api_fail_returns_zero(self):
        """get_user_idle_time returns 0.0 if Windows API fails."""
        from src.brain.hardware_monitor import HardwareMonitor
        with patch("pynvml.nvmlInit"), \
             patch("pynvml.nvmlDeviceGetHandleByIndex"), \
             patch("pynvml.nvmlDeviceGetName", return_value="Test GPU"):
            hw = HardwareMonitor()

        with patch("ctypes.windll.user32.GetLastInputInfo", return_value=False):
            assert hw.get_user_idle_time() == 0.0

    def test_is_system_idle_user_active(self):
        """is_system_idle returns False when user is recently active."""
        from src.brain.hardware_monitor import HardwareMonitor
        with patch("pynvml.nvmlInit"), \
             patch("pynvml.nvmlDeviceGetHandleByIndex"), \
             patch("pynvml.nvmlDeviceGetName", return_value="Test GPU"):
            hw = HardwareMonitor()

        # User idle for only 10 seconds (threshold is 900)
        with patch.object(hw, "get_user_idle_time", return_value=10.0):
            assert hw.is_system_idle() is False

    def test_is_system_idle_cpu_busy(self):
        """is_system_idle returns False when CPU is busy even if user is idle."""
        from src.brain.hardware_monitor import HardwareMonitor
        with patch("pynvml.nvmlInit"), \
             patch("pynvml.nvmlDeviceGetHandleByIndex"), \
             patch("pynvml.nvmlDeviceGetName", return_value="Test GPU"):
            hw = HardwareMonitor()

        with patch.object(hw, "get_user_idle_time", return_value=1000.0), \
             patch("psutil.cpu_percent", return_value=50.0):
            assert hw.is_system_idle() is False

    def test_is_system_idle_all_clear(self):
        """is_system_idle returns True when user is idle and loads are low."""
        import src.brain.hardware_monitor as hwmod
        original = hwmod.HAS_NVIDIA

        with patch("pynvml.nvmlInit"), \
             patch("pynvml.nvmlDeviceGetHandleByIndex"), \
             patch("pynvml.nvmlDeviceGetName", return_value="Test GPU"):
            hw = hwmod.HardwareMonitor()

        # Temporarily disable GPU check to simplify test
        hwmod.HAS_NVIDIA = False
        try:
            with patch.object(hw, "get_user_idle_time", return_value=1000.0), \
                 patch("psutil.cpu_percent", return_value=5.0):
                assert hw.is_system_idle() is True
        finally:
            hwmod.HAS_NVIDIA = original

    def test_lastinputinfo_structure(self):
        """LASTINPUTINFO nested class has correct fields."""
        from src.brain.hardware_monitor import HardwareMonitor
        lii = HardwareMonitor.LASTINPUTINFO()
        assert hasattr(lii, "cbSize")
        assert hasattr(lii, "dwTime")
