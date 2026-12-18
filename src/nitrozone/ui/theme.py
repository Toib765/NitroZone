"""Dark styling, theme metadata, tray icon and layout helpers."""

import ctypes
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from nitrozone.modes import MODE_META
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
        # Match #0b0e14 caption color on Windows 11 (COLORREF 0x00BBGGRR)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ctypes.c_int(0x00140E0B)), 4)
    except Exception:
        pass


_TRAY_ICON_CACHE = {}


def make_tray_icon(mode="ent"):
    if mode in _TRAY_ICON_CACHE:
        return _TRAY_ICON_CACHE[mode]
    _, _, ring_hex, bolt_hex = MODE_META.get(mode, MODE_META["ent"])
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#0d1118"))
    p.setPen(QPen(QColor(ring_hex), 5))
    p.drawRoundedRect(QRectF(5, 5, 54, 54), 14, 14)

    poly = QPolygonF(
        [
            QPointF(36, 12),
            QPointF(20, 36),
            QPointF(32, 36),
            QPointF(26, 52),
            QPointF(44, 28),
            QPointF(32, 28),
        ]
    )
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bolt_hex))
    p.drawPolygon(poly)
    p.end()
    icon = QIcon(pm)
    _TRAY_ICON_CACHE[mode] = icon
    return icon


def make_card(title="", bullet_color="#00d4ff", right_widget=None):
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(9)
    if title:
        hdr = QHBoxLayout()
        hdr.setSpacing(7)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {bullet_color}; font-size: 9px;")
        lbl = QLabel(title.upper())
        lbl.setObjectName("cardTitle")
        hdr.addWidget(dot)
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        if right_widget is not None:
            hdr.addWidget(right_widget)
        lay.addLayout(hdr)
    return frame, lay
