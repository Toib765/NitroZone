r"""
nitroctl.py - Verified hardware driver wrapper, built-in laptop keyboard idle monitor,
and state/profile/RGB-preset store for NitroZone v2.0.3.
"""
import ctypes
from ctypes import wintypes
import json
import os
import struct
import subprocess
import sys
import threading
import time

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
ID_TO_MODE = {4: "quiet", 3: "ent", 2: "perf"}
TURBO_BYTE = 0x42
ALL_MODES = ["quiet", "ent", "perf", "turbo"]
VALID_FANS = ("auto", "max", "noiseless", "custom")
VALID_FX = ("off", "music_eq", "music_wave", "ambient", "temps", "smooth_wave", "cyberpunk")
FX_ALIASES = {"music_bars": "music_eq", "music_pulse": "music_wave"}

EFFECTS = {
    "static": 0xFF, "breathing": 0x05, "cycle": 0x07, "wave": 0x04,
    "random": 0x06, "dance": 0x01, "tempo": 0x02, "blink": 0x03,
}
EFFECT_UI = {
    "random": 0, "static": 1, "breathing": 2, "cycle": 3,
    "wave": 4, "dance": 5, "tempo": 6, "blink": 7,
}
ZONE_KEYS = [85, 89, 93, 10]
LOGO_KEY = 13
CHARGE_START_OPTIONS = [40, 50, 60, 70, 80, 95]

WB_SCALE = (1.00, 0.94, 0.76)

U8P = ctypes.POINTER(ctypes.c_ubyte)
LOCK = threading.RLock()

_fade_lock = threading.Lock()
_fade_gen = 0


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resource_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def find_dll():
    for base in (app_dir(), resource_dir()):
        p = os.path.join(base, "InsydeDCHU.dll")
        if os.path.exists(p):
            return p
    for p in (
        r"C:\Program Files\NitroZone\InsydeDCHU.dll",
        r"C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll",
        r"C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll",
    ):
        if os.path.exists(p):
            return p
    return "InsydeDCHU.dll"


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
        b[0x11 + 3 * i: 0x14 + 3 * i] = c
    b[0x21:0x24] = logo
    return bytes(b)


def cancel_fade():
    global _fade_gen
    with _fade_lock:
        _fade_gen += 1
        return _fade_gen


class Dchu:
    def __init__(self, path):
        if struct.calcsize("P") != 8:
            raise RuntimeError("Need 64-bit Python / x64 build (InsydeDCHU.dll is x64)")
        path = os.path.abspath(path)
        if not os.path.exists(path):
            raise RuntimeError(f"DLL not found: {path}")
        os.add_dll_directory(os.path.dirname(path))
        self.d = d = ctypes.CDLL(path)
        d.SetDCHU_Data.argtypes = [ctypes.c_int, U8P, ctypes.c_int]
        d.SetDCHU_DataEx.argtypes = [ctypes.c_int, U8P, ctypes.c_int, U8P]
        d.GetDCHU_Data_Buffer.argtypes = [ctypes.c_int, U8P]
        d.WriteAppSettings.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, U8P]
        d.ReadAppSettings.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, U8P]
        for f in (d.SetDCHU_Data, d.SetDCHU_DataEx, d.GetDCHU_Data_Buffer,
                  d.WriteAppSettings, d.ReadAppSettings):
            f.restype = ctypes.c_int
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
            r = self.d.SetDCHU_Data(cmd, self._buf(data, len(data)), len(data))
        if r != cmd:
            print(f"!! SetDCHU_Data(0x{cmd:x}, {bytes(data).hex()}) returned {r}")
        return r == cmd

    def ex(self, data256, quiet=False):
        assert len(data256) == 256
        out = self._buf(b"", 1024)
        with LOCK:
            r = self.d.SetDCHU_DataEx(4, self._buf(data256, 256), 256, out)
        if r != 4 and not quiet:
            print(f"!! SetDCHU_DataEx op 0x{data256[0]:02x} returned {r}")
        return r == 4, bytes(out)[:64]

    def get_buffer(self, cmd):
        out = self._buf(b"", 1024)
        with LOCK:
            r = self.d.GetDCHU_Data_Buffer(cmd, out)
        return r, bytes(out)[:64]

    def appset(self, group, key, value):
        data = bytes([value]) if isinstance(value, int) else bytes(value)
        with LOCK:
            self.d.WriteAppSettings(group, key, len(data), self._buf(data, 32))

    def read_appset(self, group, key, length=1):
        out = self._buf(b"", 32)
        with LOCK:
            self.d.ReadAppSettings(group, key, length, out)
        return bytes(out[:length])

    def reset_fx_cache(self):
        self._last_fx_key = None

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
        self._last_fx_key, self._last_fx_t = key, now
        ok, _ = self.ex(key, quiet=True)
        return ok


class DryRun(Dchu):
    def __init__(self):
        self._mem = {}
        self._last_fx_key = None
        self._last_fx_t = 0.0

    def set(self, cmd, data):
        print(f"[dry] SetDCHU_Data 0x{cmd:02x} {bytes(data).hex(' ')}")
        return True

    def ex(self, data256, quiet=False):
        if not quiet:
            n = len(data256.rstrip(b"\0")) or 1
            print(f"[dry] SetDCHU_DataEx 4 {data256[:min(n, 40)].hex(' ')}")
        return True, bytes(64)

    def get_buffer(self, cmd):
        return cmd, bytes(64)

    def appset(self, group, key, value):
        data = bytes([value]) if isinstance(value, int) else bytes(value)
        self._mem[(group, key)] = data

    def read_appset(self, group, key, length=1):
        return self._mem.get((group, key), bytes(length))[:length]


# ---------------------------------------------------------------- Power & Fans
def set_mode(h, name):
    if name == "turbo":
        h.appset(1, 16, 2)
        h.appset(1, 1, 2)
        ok = h.set(0x79, bytes([TURBO_BYTE, 0, 0, 0x19]))
        ok &= h.set(0x79, bytes([0, 0, 0, 0x01]))
    else:
        mid, mbyte, fbyte = MODES[name]
        h.appset(1, 16, mid)
        h.appset(1, 1, mid)
        ok = h.set(0x79, bytes([mbyte, 0, 0, 0x19]))
        ok &= h.set(0x79, bytes([0, 0, 0, 0x0E]))
        ok &= h.set(0x79, bytes([fbyte, 0, 0, 0x01]))
    h.appset(4, 5, 0)
    h.appset(4, 72, 0)
    h.appset(4, 76, 0)
    print(f"mode {name} (fan auto) {'OK' if ok else 'FAILED'}")
    return ok


def set_fan(h, what, mode="ent"):
    if what == "custom":
        if mode not in POWER_ID:
            print("custom fan curve only exists in ent/perf")
            return False
        ok = h.set(0x79, bytes([0x06, 0, 0, 0x01])) and h.ex(fan_table(mode))[0]
        h.appset(4, 5, 6)
    elif what == "noiseless":
        ok = h.set(0x79, bytes([0x08, 0, 0, 0x01]))
        h.appset(4, 5, 8)
    else:
        val = {"auto": 0x00, "max": 0x01}[what]
        ok = True
        if mode in ("perf", "turbo"):
            ok &= h.set(0x79, bytes([0x02, 0, 0, 0x19]))
        ok &= h.set(0x79, bytes([val, 0, 0, 0x01]))
        if what == "auto":
            h.appset(4, 5, 0)
            h.appset(4, 72, 0)
            h.appset(4, 76, 0)
    print(f"fan {what} (mode {mode}) {'OK' if ok else 'FAILED'}")
    return ok


def set_boot_effect(h, on):
    ok = h.set(0x79, bytes([1 if on else 0, 0, 0, 0x1E]))
    print(f"boot LED effect {'ON' if on else 'OFF'} {'OK' if ok else 'FAILED'}")
    return ok


# ---------------------------------------------------------------- Lighting & Smooth Fade
def send_led(h, effect, speed, level, zones_hex, logo_hex, white_balance=True,
             cancel_existing_fade=True, update_appset=True):
    if cancel_existing_fade:
        cancel_fade()
    eff = EFFECTS[effect] if isinstance(effect, str) else effect
    zones_raw = [rgb(z) for z in zones_hex]
    logo_raw = rgb(logo_hex)
    zones = [bytes(calibrate_rgb_tuple(z, white_balance)) for z in zones_raw]
    logo = bytes(calibrate_rgb_tuple(logo_raw, white_balance))
    ok, _ = h.ex(led_block(eff, speed, level, zones, logo))
    if ok and update_appset:
        if level <= 0:
            h.appset(2, 80, 0)
        else:
            h.appset(2, 80, 1)
            h.appset(2, 35, level)
            h.appset(2, 34, speed)
            if isinstance(effect, str):
                h.appset(2, 32, EFFECT_UI[effect])
            for k, c in zip(ZONE_KEYS, zones):
                h.appset(2, k, c)
            h.appset(2, LOGO_KEY, logo)
    if update_appset:
        print(f"led {effect} speed={speed} bright={level} wb={int(white_balance)} {'OK' if ok else 'FAILED'}")
    return ok


def smooth_fade_led(h, from_zones, from_logo, from_level, to_zones, to_logo, to_level,
                    effect="static", speed=3, white_balance=True, steps=6, step_delay=0.042,
                    update_appset=True):
    gen = cancel_fade()

    def _run():
        try:
            s_z = [hex_to_tuple(c) for c in from_zones]
            e_z = [hex_to_tuple(c) for c in to_zones]
            s_l = hex_to_tuple(from_logo)
            e_l = hex_to_tuple(to_logo)

            s_scale = 0.0 if from_level <= 0 else 1.0
            e_scale = 0.0 if to_level <= 0 else 1.0
            s_z = [(int(c[0] * s_scale), int(c[1] * s_scale), int(c[2] * s_scale)) for c in s_z]
            s_l = (int(s_l[0] * s_scale), int(s_l[1] * s_scale), int(s_l[2] * s_scale))
            t_z = [(int(c[0] * e_scale), int(c[1] * e_scale), int(c[2] * e_scale)) for c in e_z]
            t_l = (int(e_l[0] * e_scale), int(e_l[1] * e_scale), int(e_l[2] * e_scale))

            active_br = max(1, int(to_level if to_level > 0 else from_level))

            if effect == "static" or to_level <= 0 or from_level <= 0:
                for step in range(1, steps):
                    if _fade_gen != gen:
                        return
                    k = step / float(steps)
                    k = k * k * (3.0 - 2.0 * k)
                    cur_z = [
                        (
                            int(s_z[i][0] + (t_z[i][0] - s_z[i][0]) * k),
                            int(s_z[i][1] + (t_z[i][1] - s_z[i][1]) * k),
                            int(s_z[i][2] + (t_z[i][2] - s_z[i][2]) * k),
                        )
                        for i in range(4)
                    ]
                    cur_l = (
                        int(s_l[0] + (t_l[0] - s_l[0]) * k),
                        int(s_l[1] + (t_l[1] - s_l[1]) * k),
                        int(s_l[2] + (t_l[2] - s_l[2]) * k),
                    )
                    h.send_zones_fast(cur_z[0], cur_z[1], cur_z[2], cur_z[3], cur_l,
                                      brightness_idx=active_br, white_balance=white_balance, force=True)
                    time.sleep(step_delay)

            if _fade_gen == gen:
                send_led(h, effect, speed, to_level, to_zones, to_logo,
                         white_balance=white_balance, cancel_existing_fade=False,
                         update_appset=update_appset)
        except Exception as e:
            print("fade error:", e)

    threading.Thread(target=_run, daemon=True).start()


def get_led_hw_state(h):
    on = h.read_appset(2, 80, 1)[0] != 0
    br = h.read_appset(2, 35, 1)[0]
    return {"on": on, "brightness": max(1, min(4, br)) if br else 4}


# ---------------------------------------------------------------- Charge Limit (Manual Only)
def charge_get(h):
    blk = bytearray(256)
    blk[0] = 0x1E
    ok, out = h.ex(bytes(blk))
    if not ok:
        print("charge limit read FAILED (BIOS not ready)")
        return None
    res = {"on": bool(out[0]), "start": int(out[1]), "stop": int(out[2])}
    print(f"charge limit {'ON' if res['on'] else 'OFF'}: {res['start']}%-{res['stop']}%")
    return res


def charge_set(h, what, start=70, stop=80):
    blk = bytearray(256)
    blk[0] = 0x1F
    if what == "full":
        blk[1], blk[2], blk[3] = 0, 0x5F, 0x64
    else:
        if not (40 <= start <= 95 and start < stop <= 100):
            raise ValueError("start must be 40-95 and below stop (<=100)")
        blk[1], blk[2], blk[3] = 1, start, stop
    ok = h.ex(bytes(blk))[0]
    print(f"charge {what} {f'{start}-{stop}' if what != 'full' else ''} {'OK' if ok else 'FAILED'}")
    return ok


# ---------------------------------------------------------------- Verified Hardware Switches
def set_gpu_mux(h, target):
    val = {"discrete": 0x02, "mshybrid": 0x03}[target]
    blk = bytearray(256)
    blk[0] = 0x16
    blk[1] = val
    ok = h.ex(bytes(blk))[0]
    print(f"gpu_mux -> {target} {'OK' if ok else 'FAILED'}")
    return ok


def get_kbd_locks(h):
    raw = h.read_appset(1, 36, 3)
    b36 = raw[0] if raw[0] in (1, 2) else 2
    b37 = raw[1] if raw[1] in (1, 2) else 1
    b38 = raw[2] if raw[2] in (1, 2) else 2
    return {
        "fn_lock": (b36 == 2),
        "win_lock": (b37 == 2),
        "swap_win_fn": (b38 == 1),
    }


def set_kbd_locks(h, fn_lock, win_lock, swap_win_fn):
    b36 = 0x02 if fn_lock else 0x01
    b37 = 0x02 if win_lock else 0x01
    b38 = 0x01 if swap_win_fn else 0x02
    h.appset(1, 36, bytes([b36, b37, b38]))
    blk = bytearray(256)
    blk[0], blk[1], blk[2], blk[3] = 0x19, b36, b37, b38
    ok = h.ex(bytes(blk))[0]
    print(f"kbd_locks fn={int(fn_lock)} win={int(win_lock)} swap={int(swap_win_fn)} {'OK' if ok else 'FAILED'}")
    return ok


def get_camera(h):
    return h.read_appset(1, 6, 1)[0] != 0


def set_camera(h, on):
    v = 1 if on else 0
    h.appset(1, 6, v)
    ok = h.set(0x22, bytes([v, 0, 0, 0]))
    print(f"camera {'ON' if on else 'OFF'} {'OK' if ok else 'FAILED'}")
    return ok


def get_quiet_refresh_saver(h):
    return h.read_appset(1, 28, 1)[0] != 0


def set_quiet_refresh_saver(h, on):
    h.appset(1, 28, 1 if on else 0)
    print(f"quiet_refresh_saver {'ON' if on else 'OFF'}")
    return True


# ---------------------------------------------------------------- Live Telemetry
def _rpm(raw):
    return round(2156220 / raw) if raw else 0


def status(h):
    r, b = h.get_buffer(0x0C)
    gpu_awake = bool(b[25])
    gpu_raw = int(b[21])
    gpu_temp = None if (not gpu_awake and gpu_raw == 0x14) else gpu_raw

    hw_id = h.read_appset(1, 1, 1)[0]
    hw_mode = ID_TO_MODE.get(hw_id)
    if not hw_mode:
        if b[26] == 0x80:
            hw_mode = "quiet"
        elif b[26] == 0x02:
            hw_mode = "ent"
        elif b[26] == 0x08:
            hw_mode = "perf"

    return {
        "ret": r,
        "fan1": _rpm((b[2] << 8) | b[3]),
        "fan2": _rpm((b[4] << 8) | b[5]),
        "duty1": round(b[16] * 100 / 255),
        "duty2": round(b[19] * 100 / 255),
        "cpu": int(b[18]),
        "gpu": gpu_temp,
        "gpu_awake": gpu_awake,
        "hw_mode": hw_mode,
        "mode_byte": int(b[26]),
    }


# ---------------------------------------------------------------- Windows Display Helpers
class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPosition_x", wintypes.LONG),
        ("dmPosition_y", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


def detect_gpu_mux():
    if os.name != "nt":
        return "unknown"
    try:
        u32 = ctypes.windll.user32
        dd = _DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        names = set()
        i = 0
        while u32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            if dd.StateFlags & 0x1:
                names.add(dd.DeviceString.lower())
            i += 1
        if any("intel" in nm or "radeon" in nm for nm in names):
            return "mshybrid"
        if any("nvidia" in nm for nm in names):
            return "discrete"
    except Exception:
        pass
    return "unknown"


def get_display_refresh_info():
    if os.name != "nt":
        return 60, [60]
    try:
        u32 = ctypes.windll.user32
        cur = _DEVMODEW()
        cur.dmSize = ctypes.sizeof(cur)
        if not u32.EnumDisplaySettingsW(None, -1, ctypes.byref(cur)):
            return 60, [60]
        cw, ch, cbpp, chz = cur.dmPelsWidth, cur.dmPelsHeight, cur.dmBitsPerPel, cur.dmDisplayFrequency
        rates = {int(chz)}
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        idx = 0
        while u32.EnumDisplaySettingsW(None, idx, ctypes.byref(dm)):
            if dm.dmPelsWidth == cw and dm.dmPelsHeight == ch and dm.dmBitsPerPel == cbpp:
                if dm.dmDisplayFrequency >= 40:
                    rates.add(int(dm.dmDisplayFrequency))
            idx += 1
        return int(chz), sorted(rates)
    except Exception:
        return 60, [60]


def set_refresh_rate(hz):
    if os.name != "nt":
        return False
    try:
        u32 = ctypes.windll.user32
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        if not u32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):
            return False
        dm.dmDisplayFrequency = int(hz)
        dm.dmFields = 0x400000
        r = u32.ChangeDisplaySettingsW(ctypes.byref(dm), 0x01)
        ok = (r == 0)
        print(f"refresh_rate -> {hz} Hz {'OK' if ok else f'FAILED ({r})'}")
        return ok
    except Exception as e:
        print("refresh_rate error:", e)
        return False


# ---------------------------------------------------------------- Built-in Laptop Keyboard Idle Monitor (0% CPU Raw Input)
class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", ctypes.c_ushort),
        ("usUsage", ctypes.c_ushort),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class _RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class LaptopKeyboardMonitor:
    """
    Tracks idle time strictly from the built-in laptop keyboard via Win32 Raw Input (WM_INPUT).
    Ignores mouse, touchpad, gamepad, and external USB/BT keyboards (when an ACPI built-in keyboard exists).
    Never reads key codes (header-only) and blocks in GetMessageW at 0.0% CPU when idle.
    """
    def __init__(self, on_activity=None):
        self._on_activity = on_activity
        self._last_key_t = time.monotonic()
        self._hwnd = None
        self._wndproc = None
        self._has_acpi_kbd = False
        self._dev_cache = {}
        self.mode_desc = "unavailable"
        if os.name == "nt":
            threading.Thread(target=self._run, daemon=True).start()

    def touch(self):
        self._last_key_t = time.monotonic()

    def idle_seconds(self):
        return max(0.0, time.monotonic() - self._last_key_t)

    def stop(self):
        if os.name == "nt" and self._hwnd:
            try:
                u32 = ctypes.windll.user32
                u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                u32.PostMessageW(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass

    @staticmethod
    def _dev_name(u32, hdev):
        cnt = wintypes.UINT(512)
        buf = ctypes.create_unicode_buffer(512)
        r = u32.GetRawInputDeviceInfoW(ctypes.c_void_p(hdev), 0x20000007, buf, ctypes.byref(cnt))
        if r == 0xFFFFFFFF or r == 0:
            return ""
        return buf.value.upper()

    @staticmethod
    def _is_acpi_path(name):
        return ("ACPI#" in name) or ("PNP0303" in name) or ("I8042" in name)

    def _is_laptop_kbd(self, u32, hdev):
        if not hdev:
            return False
        key = int(hdev)
        cached = self._dev_cache.get(key)
        if cached is not None:
            return cached
        name = self._dev_name(u32, key)
        if self._has_acpi_kbd:
            ok = self._is_acpi_path(name)
        else:
            ok = bool(name) and ("ROOT#" not in name) and ("RDP_" not in name)
        self._dev_cache[key] = ok
        return ok

    def _scan_devices(self, u32):
        cnt = wintypes.UINT(0)
        sz = ctypes.sizeof(_RAWINPUTDEVICELIST)
        u32.GetRawInputDeviceList(None, ctypes.byref(cnt), sz)
        if cnt.value == 0:
            return
        arr = (_RAWINPUTDEVICELIST * cnt.value)()
        got = u32.GetRawInputDeviceList(arr, ctypes.byref(cnt), sz)
        if got == 0xFFFFFFFF:
            return
        acpi_found = False
        for i in range(got):
            if arr[i].dwType == 1:
                nm = self._dev_name(u32, arr[i].hDevice)
                if self._is_acpi_path(nm):
                    acpi_found = True
                    break
        self._has_acpi_kbd = acpi_found
        self.mode_desc = "built-in ACPI laptop keyboard" if acpi_found else "hardware keyboards (no ACPI PS/2 found)"
        print(f"keyboard idle tracker: {self.mode_desc}")

    def _run(self):
        try:
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

            class _WNDCLASSEXW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON),
                ]

            u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            u32.DefWindowProcW.restype = ctypes.c_ssize_t
            u32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
            u32.RegisterClassExW.restype = wintypes.ATOM
            u32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
            ]
            u32.CreateWindowExW.restype = wintypes.HWND
            u32.DestroyWindow.argtypes = [wintypes.HWND]
            u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            u32.GetMessageW.restype = wintypes.BOOL
            u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
            u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
            u32.PostQuitMessage.argtypes = [ctypes.c_int]
            u32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
            u32.RegisterRawInputDevices.restype = wintypes.BOOL
            u32.GetRawInputDeviceList.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
            u32.GetRawInputDeviceList.restype = wintypes.UINT
            u32.GetRawInputData.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
            u32.GetRawInputData.restype = wintypes.UINT
            u32.GetRawInputDeviceInfoW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)]
            u32.GetRawInputDeviceInfoW.restype = wintypes.UINT
            k32.GetModuleHandleW.restype = wintypes.HMODULE

            self._scan_devices(u32)

            hdr = _RAWINPUTHEADER()
            hdr_sz = ctypes.sizeof(_RAWINPUTHEADER)

            def wndproc(hwnd, msg, wp, lp):
                if msg == 0x00FF:  # WM_INPUT
                    sz = wintypes.UINT(hdr_sz)
                    res = u32.GetRawInputData(ctypes.c_void_p(lp), 0x10000005, ctypes.byref(hdr), ctypes.byref(sz), hdr_sz)
                    if res != 0xFFFFFFFF and hdr.dwType == 1 and self._is_laptop_kbd(u32, hdr.hDevice):
                        self._last_key_t = time.monotonic()
                        if self._on_activity:
                            self._on_activity()
                    return 0
                if msg == 0x0010:  # WM_CLOSE
                    u32.DestroyWindow(hwnd)
                    return 0
                if msg == 0x0002:  # WM_DESTROY
                    u32.PostQuitMessage(0)
                    return 0
                return u32.DefWindowProcW(hwnd, msg, wp, lp)

            self._wndproc = WNDPROC(wndproc)
            hinst = k32.GetModuleHandleW(None)
            cls_name = "NitroZoneKbdRawInput"
            wc = _WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            u32.RegisterClassExW(ctypes.byref(wc))

            hwnd_msg = ctypes.c_void_p(-3)  # HWND_MESSAGE
            hwnd = u32.CreateWindowExW(0, cls_name, "", 0, 0, 0, 0, 0, hwnd_msg, None, hinst, None)
            if not hwnd:
                return
            self._hwnd = hwnd

            rid = _RAWINPUTDEVICE(0x01, 0x06, 0x00000100, hwnd)
            u32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE))

            msg_buf = wintypes.MSG()
            while u32.GetMessageW(ctypes.byref(msg_buf), None, 0, 0) > 0:
                u32.TranslateMessage(ctypes.byref(msg_buf))
                u32.DispatchMessageW(ctypes.byref(msg_buf))
        except Exception as e:
            print("keyboard monitor error:", e)


# ---------------------------------------------------------------- State, Profiles & RGB Presets
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "nitro")
STATE_PATH = os.path.join(DATA_DIR, "state.json")


def default_led(on=True, zones=None, logo="00d4ff", effect="static", fx_mode="off",
                brightness=4, speed=3, wb=True, sens=1.5, fx_fps=10, smooth_fade=True):
    return {
        "on": bool(on),
        "effect": effect,
        "fx_mode": fx_mode,
        "speed": int(speed),
        "brightness": int(brightness),
        "zones": list(zones or ["ffffff", "ffffff", "ffffff", "ffffff"]),
        "logo": logo,
        "white_balance": bool(wb),
        "sens": float(sens),
        "fx_fps": int(fx_fps),
        "smooth_fade": bool(smooth_fade),
    }


def default_snapshot(mode="ent", fan="auto", led=None):
    return {
        "mode": mode,
        "fan": fan,
        "led": dict(led or default_led()),
    }


def default_rgb_presets():
    return (
        ["Pure White", "Cyber Dual", "Nitro Red"],
        {
            "Pure White": default_led(zones=["ffffff"] * 4, logo="00d4ff", wb=True),
            "Cyber Dual": default_led(zones=["ff0078", "a855f7", "00d4ff", "00d4ff"], logo="ff0078", wb=True),
            "Nitro Red": default_led(zones=["ff1744"] * 4, logo="ff1744", wb=True),
        },
    )


def default_state():
    daily = default_snapshot(mode="ent", fan="auto", led=default_led(zones=["ffffff"] * 4, logo="00d4ff"))
    gaming = default_snapshot(mode="perf", fan="auto", led=default_led(zones=["ff0050", "ff0050", "00d4ff", "00d4ff"], logo="ff0050"))
    night = default_snapshot(mode="quiet", fan="auto", led=default_led(brightness=1, zones=["ff9933"] * 4, logo="ff9933"))
    rgb_order, rgb_map = default_rgb_presets()
    return {
        "version": 4,
        "active_profile": "Daily",
        "profile_order": ["Daily", "Gaming", "Night"],
        "profiles": {"Daily": daily, "Gaming": gaming, "Night": night},
        "active_rgb_preset": rgb_order[0],
        "rgb_preset_order": rgb_order,
        "rgb_presets": rgb_map,
        "last_state": json.loads(json.dumps(daily)),
        "settings": {
            "block_cc": True,
            "reapply_on_wake": False,
            "auto_power": False,
            "ac_mode": "ent",
            "battery_mode": "quiet",
            "idle_dim_secs": 0,
            "boot_led": True,
            "toast_osd": True,
            "charge_start": 70,
            "charge_stop": 80,
        },
    }


def _clean_hex(val, fallback):
    if isinstance(val, str):
        s = val.strip().lstrip("#").lower()
        if len(s) == 6 and all(c in "0123456789abcdef" for c in s):
            return s
    return fallback


def _clamp_int(val, lo, hi, fallback):
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return fallback


def _clamp_float(val, lo, hi, fallback):
    try:
        v = float(val)
        if v != v:  # NaN
            return fallback
        return round(max(lo, min(hi, v)), 2)
    except (TypeError, ValueError):
        return fallback


def _sanitize_led(led, fallback=None):
    fb = fallback or default_led()
    if not isinstance(led, dict):
        return json.loads(json.dumps(fb))
    zones_in = led.get("zones")
    fb_zones = fb["zones"]
    if isinstance(zones_in, list):
        zones = [_clean_hex(zones_in[i] if i < len(zones_in) else None, fb_zones[i]) for i in range(4)]
    else:
        zones = list(fb_zones)
    eff = led.get("effect")
    eff = eff if eff in EFFECTS else fb["effect"]
    fx_raw = FX_ALIASES.get(led.get("fx_mode"), led.get("fx_mode"))
    fx_m = fx_raw if fx_raw in VALID_FX else fb["fx_mode"]
    return {
        "on": bool(led.get("on", fb["on"])),
        "effect": eff,
        "fx_mode": fx_m,
        "speed": _clamp_int(led.get("speed"), 1, 4, fb["speed"]),
        "brightness": _clamp_int(led.get("brightness"), 0, 4, fb["brightness"]),
        "zones": zones,
        "logo": _clean_hex(led.get("logo"), fb["logo"]),
        "white_balance": bool(led.get("white_balance", fb["white_balance"])),
        "sens": _clamp_float(led.get("sens"), 0.5, 3.5, fb["sens"]),
        "fx_fps": _clamp_int(led.get("fx_fps"), 4, 15, fb["fx_fps"]),
        "smooth_fade": bool(led.get("smooth_fade", fb["smooth_fade"])),
    }


def _sanitize_snapshot(snap, fallback=None):
    fb = fallback or default_snapshot()
    if not isinstance(snap, dict):
        return json.loads(json.dumps(fb))
    mode = snap.get("mode") if snap.get("mode") in ALL_MODES else fb["mode"]
    fan = snap.get("fan") if snap.get("fan") in VALID_FANS else fb["fan"]
    return {
        "mode": mode,
        "fan": fan,
        "led": _sanitize_led(snap.get("led"), fb["led"]),
    }


def load_state(path=None):
    path = path or STATE_PATH
    st = default_state()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            if not isinstance(saved, dict):
                return st

            # Sanitize settings
            if isinstance(saved.get("settings"), dict):
                s_in = saved["settings"]
                cfg = st["settings"]
                for bk in ("block_cc", "reapply_on_wake", "auto_power", "boot_led", "toast_osd"):
                    if bk in s_in:
                        cfg[bk] = bool(s_in[bk])
                if s_in.get("ac_mode") in ALL_MODES:
                    cfg["ac_mode"] = s_in["ac_mode"]
                if s_in.get("battery_mode") in ALL_MODES:
                    cfg["battery_mode"] = s_in["battery_mode"]
                if "idle_dim_secs" in s_in:
                    cfg["idle_dim_secs"] = _clamp_int(s_in["idle_dim_secs"], 0, 3600, 0)
                elif "idle_dim_mins" in s_in:
                    cfg["idle_dim_secs"] = _clamp_int(s_in["idle_dim_mins"], 0, 60, 0) * 60
                ch_st = _clamp_int(s_in.get("charge_start"), 40, 95, 70)
                ch_sp = _clamp_int(s_in.get("charge_stop"), 50, 100, 80)
                if ch_st >= ch_sp:
                    ch_st, ch_sp = 70, 80
                cfg["charge_start"], cfg["charge_stop"] = ch_st, ch_sp

            # Sanitize last_state
            st["last_state"] = _sanitize_snapshot(saved.get("last_state"), st["last_state"])

            # Sanitize global profiles
            if isinstance(saved.get("profiles"), dict) and saved["profiles"]:
                clean_profs = {}
                for k, v in saved["profiles"].items():
                    if isinstance(k, str) and k.strip():
                        clean_profs[k.strip()[:16]] = _sanitize_snapshot(v)
                if clean_profs:
                    raw_order = saved.get("profile_order") if isinstance(saved.get("profile_order"), list) else []
                    order = [k for k in raw_order if k in clean_profs]
                    for k in clean_profs:
                        if k not in order:
                            order.append(k)
                    st["profiles"] = clean_profs
                    st["profile_order"] = order
            ap = saved.get("active_profile")
            st["active_profile"] = ap if ap in st["profiles"] else st["profile_order"][0]

            # Sanitize RGB presets
            if isinstance(saved.get("rgb_presets"), dict) and saved["rgb_presets"]:
                clean_rgb = {}
                for k, v in saved["rgb_presets"].items():
                    if isinstance(k, str) and k.strip():
                        clean_rgb[k.strip()[:16]] = _sanitize_led(v)
                if clean_rgb:
                    raw_ro = saved.get("rgb_preset_order") if isinstance(saved.get("rgb_preset_order"), list) else []
                    ro = [k for k in raw_ro if k in clean_rgb]
                    for k in clean_rgb:
                        if k not in ro:
                            ro.append(k)
                    st["rgb_presets"] = clean_rgb
                    st["rgb_preset_order"] = ro
            ar = saved.get("active_rgb_preset")
            st["active_rgb_preset"] = ar if ar in st["rgb_presets"] else st["rgb_preset_order"][0]

            return st
        except Exception as e:
            print("load_state error, using defaults:", e)
    return st


def save_state(st, path=None):
    path = path or STATE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=2)
    os.replace(tmp, path)


def apply_snapshot(h, snap, wait=True, skip_mode=False):
    if wait:
        for _ in range(45):
            if h.get_buffer(0x0C)[0] == 12:
                break
            time.sleep(1.0)
        else:
            print("BIOS driver not answering, trying anyway")
    ok = True
    if not skip_mode and snap.get("mode"):
        ok &= set_mode(h, snap["mode"])
        time.sleep(0.2)
        fan = snap.get("fan")
        if fan and fan not in ("auto", "default"):
            ok &= set_fan(h, fan, snap["mode"])
            time.sleep(0.15)
    led = snap.get("led")
    if led:
        lvl = led.get("brightness", 4) if led.get("on", True) else 0
        ok &= send_led(
            h,
            led.get("effect", "static"),
            led.get("speed", 3),
            lvl,
            led.get("zones", ["ffffff"] * 4),
            led.get("logo", "00d4ff"),
            white_balance=bool(led.get("white_balance", True)),
        )
        time.sleep(0.15)
    return ok


def is_autostart_enabled():
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(
            ["schtasks", "/query", "/tn", "NitroZone"],
            capture_output=True, text=True, creationflags=flags
        )
        return r.returncode == 0
    except Exception:
        return False


def autostart(on, dll=None):
    if os.name != "nt":
        return False
    import tempfile
    from xml.sax.saxutils import escape as xml_escape

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for old_task in ("NitroApply", "NitroControl"):
        subprocess.run(["schtasks", "/delete", "/tn", old_task, "/f"], capture_output=True, creationflags=flags)

    if not on:
        r = subprocess.run(["schtasks", "/delete", "/tn", "NitroZone", "/f"], capture_output=True, text=True, creationflags=flags)
        ok = r.returncode == 0 or not is_autostart_enabled()
        print(f"autostart OFF {'OK' if ok else 'FAILED: ' + (r.stderr or r.stdout).strip()}")
        return ok

    if getattr(sys, "frozen", False):
        exe, args, here = sys.executable, "--minimized", app_dir()
    else:
        exe = sys.executable
        pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pw):
            exe = pw
        here = app_dir()
        args = f'"{os.path.join(here, "nitro_tray.py")}" --minimized'

    dom = os.environ.get("USERDOMAIN", "")
    usr = os.environ.get("USERNAME", "")
    user_id = f"{dom}\\{usr}" if dom else usr

    task_xml = (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        '  <Triggers>\n'
        '    <LogonTrigger>\n'
        '      <Enabled>true</Enabled>\n'
        '      <Delay>PT3S</Delay>\n'
        f'      <UserId>{xml_escape(user_id)}</UserId>\n'
        '    </LogonTrigger>\n'
        '  </Triggers>\n'
        '  <Principals>\n'
        '    <Principal id="Author">\n'
        f'      <UserId>{xml_escape(user_id)}</UserId>\n'
        '      <LogonType>InteractiveToken</LogonType>\n'
        '      <RunLevel>HighestAvailable</RunLevel>\n'
        '    </Principal>\n'
        '  </Principals>\n'
        '  <Settings>\n'
        '    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n'
        '    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n'
        '    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n'
        '    <StartWhenAvailable>true</StartWhenAvailable>\n'
        '    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n'
        '    <Enabled>true</Enabled>\n'
        '  </Settings>\n'
        '  <Actions Context="Author">\n'
        '    <Exec>\n'
        f'      <Command>{xml_escape(exe)}</Command>\n'
        f'      <Arguments>{xml_escape(args)}</Arguments>\n'
        f'      <WorkingDirectory>{xml_escape(here)}</WorkingDirectory>\n'
        '    </Exec>\n'
        '  </Actions>\n'
        '</Task>\n'
    )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".xml", encoding="utf-16", delete=False) as tf:
            tf.write(task_xml)
            tmp_path = tf.name
        r = subprocess.run(
            ["schtasks", "/create", "/tn", "NitroZone", "/xml", tmp_path, "/f"],
            capture_output=True, text=True, creationflags=flags
        )
        ok = (r.returncode == 0)
        print(f"autostart ON {'OK' if ok else 'FAILED: ' + (r.stderr or r.stdout).strip()}")
        return ok
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass