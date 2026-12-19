"""Windows display and adapter detection."""

import os
import ctypes
from ctypes import wintypes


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
        ok = r == 0
        print(f"refresh_rate -> {hz} Hz {'OK' if ok else f'FAILED ({r})'}")
        return ok
    except Exception as e:
        print("refresh_rate error:", e)
        return False


def device_labels():
    """Best-effort metadata, read once by the worker. Never used to authorize writes."""
    from .compat import read_identity

    model, cpu, gpu = "Windows PC", "Processor", "Graphics processor"
    try:
        product = read_identity().get("SystemProductName")
        if product:
            model = "Acer Nitro  AN516-74G1" if "AN516-74G1" in product.upper() else product
    except (OSError, RuntimeError):
        pass
    if os.name != "nt":
        return model, cpu, gpu
    import winreg
    import re

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            name = winreg.QueryValueEx(key, "ProcessorNameString")[0]
            name = re.sub(r"(\(R\)|\(TM\)|\d+th Gen |Intel )", "", name, flags=re.I).strip()
            cpu = name or cpu
    except OSError:
        pass
    try:
        data = _DISPLAY_DEVICEW()
        data.cb = ctypes.sizeof(data)
        index = 0
        while ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(data), 0):
            if "nvidia" in data.DeviceString.lower():
                gpu = data.DeviceString.removeprefix("NVIDIA ").removesuffix(" Laptop GPU")
                break
            index += 1
    except OSError:
        pass
    return model, cpu, gpu
