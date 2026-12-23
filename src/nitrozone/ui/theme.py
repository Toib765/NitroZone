"""Dark styling, theme metadata, tray icon and layout helpers."""

import ctypes
import os

from nitrozone.modes import MODE_META

from .icons import icon
from .stylesheet import DARK_QSS as DARK_QSS

SWATCHES = [
    ("True White", "#ffffff"),
    ("Warm White", "#ffd8a8"),
    ("Nitro Red", "#ff1744"),
    ("Cyber Pink", "#ff0080"),
    ("Electric Cyan", "#00d4ff"),
    ("Royal Blue", "#2563eb"),
    ("Neon Purple", "#a855f7"),
    ("Emerald", "#10b981"),
    ("Amber", "#f59e0b"),
    ("Sunset Orange", "#ff5500"),
]


def set_accent(btn, accent=""):
    if btn.property("accent") == accent:  # unchanged: skip the costly unpolish/polish
        return
    btn.setProperty("accent", accent)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def apply_dark_titlebar(window):
    if os.name != "nt":
        return
    try:
        hwnd = ctypes.c_void_p(int(window.winId()))
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
        # Match #13171f caption color on Windows 11 (COLORREF 0x00BBGGRR)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ctypes.c_int(0x001F1713)), 4)
    except Exception:
        pass


def make_tray_icon(mode="ent"):
    color = MODE_META[mode][2] if mode in MODE_META else "#9aa7b8"
    return icon("N", color, 32)
