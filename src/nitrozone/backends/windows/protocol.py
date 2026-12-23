"""Verified DCHU transport, constants and packet encoding."""

import ctypes
import os
import struct
import sys
import threading
import time
from functools import wraps

from nitrozone.backends.windows.compat import require_supported_hardware

_TABLE_PERF = bytes.fromhex(
    "290000000000000000000000000000008259592e2d646364044c151814b40102"
    "0304050607080024292e333d4247515b23282d323c4146505a64000006540870"
    "097e0a8c0ca80ec410e012fc1518000006540870097e0a8c0ca80ec410e012fc"
    "15181a1a1a1a1a1a1a1a1a1a0a0a0a0a0a0a0a0a0a0a61616161616161616161"
    "925959292864636403e814b4145001020304050607080024292e333d4247515b"
    "23282d323c4146505a6400000636084809510a5a0c6c0e7e109012a214b40000"
    "0636084809510a5a0c6c0e7e109012a214b41a1a1a1a1a1a1a1a1a1a0a0a0a0a"
    "0a0a0a0a0a0a6161616161616161616100000000000000000000000000000000"
)
assert len(_TABLE_PERF) == 256
POWER_ID = {"ent": 3, "perf": 2}
MODES = {"quiet": (4, 0x00, 0x00), "ent": (3, 0x03, 0x00), "perf": (2, 0x02, 0x00)}
ID_TO_MODE = {values[0]: key for key, values in MODES.items()}
ALL_MODES = list(MODES)
VALID_FANS = ("auto", "max", "noiseless", "custom")
VALID_FX = ("off", "music_eq", "music_wave", "ambient", "temps", "smooth_wave", "cyberpunk")
FX_ALIASES = {"music_bars": "music_eq", "music_pulse": "music_wave"}

EFFECTS = {
    "static": 0xFF,
    "breathing": 0x05,
    "cycle": 0x07,
    "wave": 0x04,
    "random": 0x06,
    "dance": 0x01,
    "tempo": 0x02,
    "blink": 0x03,
}
EFFECT_UI = {
    "random": 0,
    "static": 1,
    "breathing": 2,
    "cycle": 3,
    "wave": 4,
    "dance": 5,
    "tempo": 6,
    "blink": 7,
}
ZONE_KEYS = [85, 89, 93, 10]
LOGO_KEY = 13
CHARGE_START_OPTIONS = [40, 50, 60, 70, 80, 95]

WB_SCALE = (1.00, 0.94, 0.76)

U8P = ctypes.POINTER(ctypes.c_ubyte)
LOCK = threading.RLock()


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def resource_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def program_files(*, x86=False):
    """Use Windows known folders, never an environment-provided DLL path."""
    folder = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x2A if x86 else 0x26, None, 0, folder):
        raise OSError("Windows could not locate Program Files.")
    return folder.value


def find_dll():
    from pathlib import Path

    from nitrozone.storage.lifecycle import linked

    root = Path(program_files(x86=True)) / "ControlCenter"
    for parent in (root / "DCHU", root):
        dll = parent / "InsydeDCHU.dll"
        if dll.is_file() and not any(linked(p) for p in (root, parent, dll)):
            return str(dll)
    return None


def fan_table(mode):
    b = bytearray(_TABLE_PERF)
    b[0x10] = 0x80 | POWER_ID[mode]
    b[0x80] = 0x90 | POWER_ID[mode]
    return bytes(b)


def calibrate_rgb_tuple(rgb_tuple, white_balance=True):
    r, g, b = int(rgb_tuple[0]), int(rgb_tuple[1]), int(rgb_tuple[2])
    if white_balance:
        r = min(255, max(0, int(round(r * WB_SCALE[0]))))
        g = min(255, max(0, int(round(g * WB_SCALE[1]))))
        b = min(255, max(0, int(round(b * WB_SCALE[2]))))
    return (r, g, b)


def rgb(s):
    s = s.lstrip("#")
    if len(s) != 6:
        raise ValueError(f"bad colour {s!r}, use RRGGBB")
    return bytes.fromhex(s)


def hex_to_tuple(s):
    b = rgb(s)
    return (b[0], b[1], b[2])


def bright_byte(level):
    return 0 if level <= 0 else min(0x30 * int(level) - 1, 0xBF)


def led_block(effect, speed, level, zones, logo):
    b = bytearray(256)
    b[0] = 0x2C
    b[1] = effect
    b[2] = speed
    b[0x10] = b[0x24] = bright_byte(level)
    for i, c in enumerate(zones):
        b[0x11 + 3 * i : 0x14 + 3 * i] = c
    b[0x21:0x24] = logo
    return bytes(b)


class AppSettingsError(RuntimeError):
    """A failed OEM shared-memory read must never masquerade as zero."""


def serialized(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with LOCK:
            return fn(*args, **kwargs)

    return wrapped


def write_appsettings(h, *entries):
    """Stop at the first failed write; completed hardware writes cannot be undone atomically."""
    with LOCK:
        for group, key, value in entries:
            if not h.appset(group, key, value):
                print(f"!! AppSettings sync incomplete at {group}:{key}")
                return False
    return True


class Dchu:
    def __init__(self, path):
        self.identity = require_supported_hardware()
        if struct.calcsize("P") != 8:
            raise RuntimeError("Need 64-bit Python / x64 build (InsydeDCHU.dll is x64)")
        if not path:
            raise RuntimeError("Install the matching Acer Control Center and DCHU driver first.")
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            raise RuntimeError(f"DLL not found: {path}")
        self._dll_directory = os.add_dll_directory(os.path.dirname(path))
        self.d = d = ctypes.CDLL(path)
        d.SetDCHU_Data.argtypes = [ctypes.c_int, U8P, ctypes.c_int]
        d.SetDCHU_DataEx.argtypes = [ctypes.c_int, U8P, ctypes.c_int, U8P]
        d.GetDCHU_Data_Buffer.argtypes = [ctypes.c_int, U8P]
        d.WriteAppSettings.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, U8P]
        d.ReadAppSettings.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, U8P]
        for f in (d.SetDCHU_Data, d.SetDCHU_DataEx, d.GetDCHU_Data_Buffer, d.WriteAppSettings, d.ReadAppSettings):
            f.restype = ctypes.c_int
        self.ready = False
        self._last_fx_key = None
        self._last_fx_t = 0.0

    @staticmethod
    def _buf(data, size):
        b = (ctypes.c_ubyte * size)()
        for i, v in enumerate(data[:size]):
            b[i] = v
        return b

    def set(self, cmd, data):
        with LOCK:
            if not self.ready:
                return False
            r = self.d.SetDCHU_Data(cmd, self._buf(data, len(data)), len(data))
        if r != cmd:
            print(f"!! SetDCHU_Data(0x{cmd:x}, {bytes(data).hex()}) returned {r}")
        return r == cmd

    def ex(self, data256, quiet=False):
        assert len(data256) == 256
        out = self._buf(b"", 1024)
        with LOCK:
            if not self.ready:
                return False, bytes(64)
            r = self.d.SetDCHU_DataEx(4, self._buf(data256, 256), 256, out)
        if r != 4 and not quiet:
            print(f"!! SetDCHU_DataEx op 0x{data256[0]:02x} returned {r}")
        return r == 4, bytes(out)[:64]

    def get_buffer(self, cmd):
        out = self._buf(b"", 1024)
        with LOCK:
            r = self.d.GetDCHU_Data_Buffer(cmd, out)
            if cmd == 0x0C:
                self.ready = r == 12 and any(out[:27])
        return r, bytes(out)[:64]

    def appset(self, group, key, value):
        data = bytes([value]) if isinstance(value, int) else bytes(value)
        if not 1 <= len(data) <= 32:
            raise ValueError("AppSettings write length must be 1..32")
        with LOCK:
            if not self.ready:
                return False
            r = self.d.WriteAppSettings(group, key, len(data), self._buf(data, 32))
        if r != 1:
            print(f"!! WriteAppSettings({group}, {key}) returned {r}")
        return r == 1

    def read_appset(self, group, key, length=1):
        if not 1 <= length <= 32:
            raise ValueError("AppSettings read length must be 1..32")
        out = self._buf(b"", 32)
        with LOCK:
            if not self.ready:
                raise AppSettingsError("BIOS driver not ready")
            r = self.d.ReadAppSettings(group, key, length, out)
        if r != 4096:
            raise AppSettingsError(f"ReadAppSettings({group}, {key}) returned {r}")
        return bytes(out[:length])

    @serialized
    def reset_fx_cache(self):
        self._last_fx_key = None

    @serialized
    def send_zones_fast(self, z1, z2, z3, z4, logo, brightness_idx=4, white_balance=True, min_gap=0.05, force=False):
        b = bytearray(256)
        b[0] = 0x2C
        b[1] = 0xFF
        b[2] = 0x01
        b[0x10] = b[0x24] = bright_byte(max(0, min(4, int(brightness_idx))))
        for offset, col in ((0x11, z1), (0x14, z2), (0x17, z3), (0x1A, z4), (0x21, logo)):
            r, g, bl = calibrate_rgb_tuple(col, white_balance)
            b[offset] = r
            b[offset + 1] = g
            b[offset + 2] = bl
        key = bytes(b)
        now = time.monotonic()
        if not force and (key == self._last_fx_key or (now - self._last_fx_t) < min_gap):
            return False
        ok, _ = self.ex(key, quiet=True)
        if ok:
            self._last_fx_key, self._last_fx_t = key, now
        return ok


class DryRun(Dchu):
    def __init__(self):
        self.ready = True
        self.identity = {"BIOSVersion": "Simulated", "SystemProductName": "AN516-74G1"}
        self._mem = {(1, 1): b"\x03"}
        # Simulate device status independently of the shared preference writes.
        self._dry_power = 3
        self._dry_fan = 0
        self._last_fx_key = None
        self._last_fx_t = 0.0

    def set(self, cmd, data):
        self._simulate_set(cmd, data)
        return True

    def ex(self, data256, quiet=False):
        if not quiet:
            n = len(data256.rstrip(b"\0")) or 1
            print(f"[dry] SetDCHU_DataEx 4 {data256[: min(n, 40)].hex(' ')}")
        return True, bytes(64)

    def _simulate_set(self, cmd, data):
        if cmd != 0x79 or len(data) != 4:
            return
        if data[3] == 0x19:
            self._dry_power = {0: 4, 3: 3, 2: 2}.get(data[0], 0)
        elif data[3] == 1:
            self._dry_fan = data[0]

    def _dry_code(self):
        if self._dry_fan:
            return {1: 0x10, 6: 0x04, 8: 0x40}.get(self._dry_fan, 0)
        return {2: 0x08, 3: 0x02, 4: 0x80}.get(self._dry_power, 0)

    def get_buffer(self, cmd):
        data = bytearray(64)
        if cmd == 12:
            data[18], data[26] = 52, self._dry_code()
        return cmd, bytes(data)

    def appset(self, group, key, value):
        data = bytes([value]) if isinstance(value, int) else bytes(value)
        self._mem[(group, key)] = data
        return True

    def read_appset(self, group, key, length=1):
        return self._mem.get((group, key), bytes(length))[:length]
