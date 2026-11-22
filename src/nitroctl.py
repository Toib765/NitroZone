r"""
nitroctl.py - Verified hardware driver wrapper + state/profile/RGB-preset store for NitroZone v1.1.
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
MODES = {"quiet": (4, 0x00, 0x00), "ent": (3, 0x03, 0x00), "perf": (2, 0x02, 0x06)}
ID_TO_MODE = {4: "quiet", 3: "ent", 2: "perf"}
TURBO_BYTE = 0x42
ALL_MODES = ["quiet", "ent", "perf", "turbo"]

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

# White-balance multipliers to eliminate icy bluish tint on laptop RGB LEDs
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
    """Returns PyInstaller _internal (sys._MEIPASS) when frozen, or src/ when running from source."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def find_dll():
    for base in (app_dir(), resource_dir()):
        p = os.path.join(base, "InsydeDCHU.dll")
        if os.path.exists(p):
            return p
    for p in (
        os.environ.get("NITRO_DLL"),
        r"C:\Program Files\NitroZone\InsydeDCHU.dll",
        r"C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll",
        r"C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll",
    ):
        if p and os.path.exists(p):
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
        if name == "perf":
            ok &= h.ex(fan_table("perf"))[0]
    print(f"mode {name} {'OK' if ok else 'FAILED'}")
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
def send_led(h, effect, speed, level, zones_hex, logo_hex, white_balance=True, cancel_existing_fade=True):
    if cancel_existing_fade:
        cancel_fade()
    eff = EFFECTS[effect] if isinstance(effect, str) else effect
    zones_raw = [rgb(z) for z in zones_hex]
    logo_raw = rgb(logo_hex)
    zones = [bytes(calibrate_rgb_tuple(z, white_balance)) for z in zones_raw]
    logo = bytes(calibrate_rgb_tuple(logo_raw, white_balance))
    ok, _ = h.ex(led_block(eff, speed, level, zones, logo))
    if ok:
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
    print(f"led {effect} speed={speed} bright={level} wb={int(white_balance)} {'OK' if ok else 'FAILED'}")
    return ok


def smooth_fade_led(h, from_zones, from_logo, from_level, to_zones, to_logo, to_level,
                    effect="static", speed=3, white_balance=True, steps=6, step_delay=0.042):
    """Smoothly fades 4 zones + logo across discrete transitions (presets, profiles, LED on/off, idle wake)."""
    gen = cancel_fade()

    def _run():
        try:
            s_z = [hex_to_tuple(c) for c in from_zones]
            e_z = [hex_to_tuple(c) for c in to_zones]
            s_l = hex_to_tuple(from_logo)
            e_l = hex_to_tuple(to_logo)

            # Scale endpoints by brightness if fading to/from black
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
                    # Ease-in-out curve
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
                         white_balance=white_balance, cancel_existing_fade=False)
        except Exception as e:
            print("fade error:", e)

    threading.Thread(target=_run, daemon=True).start()


def get_led_hw_state(h):
    on = h.read_appset(2, 80, 1)[0] != 0
    br = h.read_appset(2, 35, 1)[0]
    return {"on": on, "brightness": max(1, min(4, br)) if br else 4}


# ---------------------------------------------------------------- Charge Limit
def charge_get(h):
    blk = bytearray(256)
    blk[0] = 0x1E
    ok, out = h.ex(bytes(blk))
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
    if b[26] == 0x80:
        hw_mode = "quiet"
    elif b[26] == 0x02:
        hw_mode = "ent"
    elif b[26] in (0x04, 0x08):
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


# ---------------------------------------------------------------- Windows Display & Idle Helpers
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


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_idle_seconds():
    if os.name != "nt":
        return 0.0
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(lii)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            return max(0.0, ((tick - lii.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:
        pass
    return 0.0


# ---------------------------------------------------------------- State, Profiles & RGB Presets
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "nitro")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")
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


def default_snapshot(mode="ent", fan="auto", led=None, charge=None):
    return {
        "mode": mode,
        "fan": fan,
        "led": dict(led or default_led()),
        "charge": dict(charge or {"what": "limit", "start": 70, "stop": 80}),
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
        "version": 3,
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
            "idle_dim_mins": 0,
            "boot_led": True,
            "toast_osd": True,
        },
    }


def load_state(path=None):
    path = path or STATE_PATH
    st = default_state()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            for k in ("active_profile", "profile_order", "profiles", "last_state",
                      "active_rgb_preset", "rgb_preset_order", "rgb_presets"):
                if k in saved and saved[k] is not None:
                    st[k] = saved[k]
            if isinstance(saved.get("settings"), dict):
                st["settings"].update(saved["settings"])
            st["last_state"].setdefault("led", {}).setdefault("fx_fps", 10)
            st["last_state"]["led"].setdefault("smooth_fade", True)
            for p in st["profiles"].values():
                p.setdefault("led", {}).setdefault("fx_fps", 10)
                p["led"].setdefault("smooth_fade", True)
            if not st.get("rgb_preset_order") or not st.get("rgb_presets"):
                order, presets = default_rgb_presets()
                st["rgb_preset_order"] = order
                st["rgb_presets"] = presets
                st["active_rgb_preset"] = order[0]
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
    if not skip_mode and snap.get("mode"):
        set_mode(h, snap["mode"])
        time.sleep(0.2)
        fan = snap.get("fan")
        if fan and fan not in ("default",):
            if not (snap["mode"] == "perf" and fan == "custom"):
                set_fan(h, fan, snap["mode"])
                time.sleep(0.15)
    led = snap.get("led")
    if led:
        lvl = led.get("brightness", 4) if led.get("on", True) else 0
        send_led(
            h,
            led.get("effect", "static"),
            led.get("speed", 3),
            lvl,
            led.get("zones", ["ffffff"] * 4),
            led.get("logo", "00d4ff"),
            white_balance=bool(led.get("white_balance", True)),
        )
        time.sleep(0.15)
    c = snap.get("charge")
    if c:
        if c.get("what") == "full":
            charge_set(h, "full")
        elif c.get("what") == "limit":
            charge_set(h, "limit", int(c.get("start", 70)), int(c.get("stop", 80)))


# ---------------------------------------------------------------- Autostart Task (NitroZone, 3s)
def is_autostart_enabled():
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "if (Get-ScheduledTask -TaskName 'NitroZone' -ErrorAction SilentlyContinue) { 'ON' } else { 'OFF' }"],
            capture_output=True, text=True, creationflags=flags
        )
        return "ON" in (r.stdout or "")
    except Exception:
        return False


def autostart(on, dll=None):
    task = "NitroZone"
    q = lambda x: x.replace("'", "''")
    cleanup = (
        "Unregister-ScheduledTask -TaskName 'NitroApply' -Confirm:$false -ErrorAction SilentlyContinue; "
        "Unregister-ScheduledTask -TaskName 'NitroControl' -Confirm:$false -ErrorAction SilentlyContinue; "
    )
    if on:
        if getattr(sys, "frozen", False):
            exe, args, here = sys.executable, "--minimized", app_dir()
        else:
            exe = sys.executable
            pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.exists(pw):
                exe = pw
            here = app_dir()
            args = f'"{os.path.join(here, "nitro_tray.py")}" --minimized'
        ps = (
            cleanup
            + f"$a=New-ScheduledTaskAction -Execute '{q(exe)}' -Argument '{q(args)}' -WorkingDirectory '{q(here)}'; "
            + "$u=\"$env:USERDOMAIN\\$env:USERNAME\"; "
            + "$t=New-ScheduledTaskTrigger -AtLogOn -User $u; $t.Delay='PT3S'; "
            + "$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable "
            + "-ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew; "
            + "$p=New-ScheduledTaskPrincipal -UserId $u -RunLevel Highest -LogonType Interactive; "
            + f"Register-ScheduledTask -TaskName '{task}' -Action $a -Trigger $t -Settings $s -Principal $p -Force | Out-Null"
        )
    else:
        ps = cleanup + f"Unregister-ScheduledTask -TaskName '{task}' -Confirm:$false -ErrorAction SilentlyContinue"

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=flags)
    print(f"autostart {'ON' if on else 'OFF'} {'OK' if r.returncode == 0 else 'FAILED: ' + (r.stderr or r.stdout).strip()}")
    return r.returncode == 0