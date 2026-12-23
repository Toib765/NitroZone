"""Time the actual Qt source demo with no OEM access, writes or network requests."""

import time

START = time.perf_counter()

import ctypes
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def working_set():
    """Windows process working set in MiB, not system RAM usage."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak", ctypes.c_size_t), ("current", ctypes.c_size_t),
                    ("other", ctypes.c_size_t * 6)]

    info = Counters()
    info.cb = ctypes.sizeof(info)
    if ctypes.windll.kernel32.K32GetProcessMemoryInfo(wintypes.HANDLE(-1), ctypes.byref(info), info.cb):
        return info.current / 2**20
    return None


def measure(app, window):
    from PySide6.QtCore import QTimer

    # Keep the Qt event loop running normally throughout both samples.
    def later(ms, fn):
        QTimer.singleShot(ms, fn)

    def ready():
        print(f"Source demo to first event loop   {time.perf_counter() - START:.3f} s", file=sys.__stdout__, flush=True)
        later(1000, lambda: sample(False))

    def sample(hidden):
        if window.isMinimized() != hidden:
            app.exit(2)
            return
        wall = time.perf_counter()
        cpu = time.process_time()

        def report():
            seconds = time.perf_counter() - wall
            percent = 100 * (time.process_time() - cpu) / (seconds * (os.cpu_count() or 1))
            ram = working_set()
            memory = f"{ram:.1f} MiB working set" if ram is not None else "working set unavailable"
            label = "Minimized" if hidden else "Overview"
            print(f"{label}   {seconds:.1f} s   {percent:.3f}% CPU   {memory}", file=sys.__stdout__, flush=True)
            if hidden:
                app.quit()
            else:
                window.showMinimized()
                later(1000, lambda: sample(True))

        later(10000, report)

    later(0, ready)


if __name__ == "__main__":
    from nitro_tray import _run

    print("Simulated readings only. Leave this demo alone for about 22 seconds. It will close itself.", flush=True)
    sys.exit(_run(True, False, demo_ready=measure))
