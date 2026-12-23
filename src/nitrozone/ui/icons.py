"""Small scalable line icons and the app mark. No symbol font required."""

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "Diagnostics": "M2 12h5l3-9 4 18 3-9h5",
    "Overview": "M3 3h7v9H3z M14 3h7v5h-7z M3 16h7v5H3z M14 12h7v9h-7z",
    "Lighting": "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2z M6 8h.2M10 8h.2M14 8h.2M18 8h.2M6 12h.2M10 12h.2M14 12h.2M18 12h.2M8 16h8",
    "Battery": "M8 6H4q-2 0-2 2v8q0 2 2 2h4 M15 6h3q2 0 2 2v8q0 2-2 2h-3 M23 10v4 M13 4l-5 9h6l-5 8",
    "System": "M3 6h4m4 0h10M3 12h11m4 0h3M3 18h6m4 0h8 M8 4v4M17 10v4M10 16v4",
    "fan": "M14 12a2 2 0 1 1-4 0a2 2 0 1 1 4 0 M10 10C8 3 13 1 16 3l-2 6 M14 10C21 8 23 13 21 16l-6-2 M14 14C16 21 11 23 8 21l2-6 M10 14C3 16 1 11 3 8l6 2",
    "down": "M6 9l6 6 6-6",
    "right": "M9 6l6 6-6 6",
    "log": "M3 4h18v16H3zM7 9l3 3-3 3m6 0h4",
    "refresh": "M20 10A8 8 0 1 0 19 16M20 4v6h-6",
    "more": "M5 12h.1M12 12h.1M19 12h.1",
    "plug": "M8 3v5m8-5v5M5 8h14M6 8v4a6 6 0 1 0 12 0V8M12 18v4",
    "chip": "M5 5h14v14H5zM9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
    "screen": "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2zM8 21h8m-4 0v-4",
}


@lru_cache(maxsize=96)
def pixmap(name, color="#a8b5c7", size=18):
    if name == "N":
        content = f"""
        <defs><linearGradient id="c" x1="0" x2=".9" y1="0" y2="1">
        <stop stop-color="#89edff"/><stop offset="1" stop-color="{color}"/>
        </linearGradient></defs><rect width="24" height="24" rx="6" fill="url(#c)"/>
        <path d="M4.7 18.6 7.5 5.4H11l3.5 8.1 1.7-8.1h3.2l-2.8 13.2h-3.3L9.6 10l-1.8 8.6Z" fill="#0c1b28"/>"""
    else:
        width = 3.6 if name == "more" else 1.65
        content = f'<path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{content}</svg>'
    pm = QPixmap(size * 3, size * 3)
    pm.setDevicePixelRatio(3)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(svg.encode()).render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


def icon(name, color="#a8b5c7", size=18):
    return QIcon(pixmap(name, color, size))
