"""Vector symbols on the AN516-74G1 keycaps, in an 18 by 14 box."""

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker


@lru_cache(maxsize=32)
def symbol(name):
    solid = QPainterPath()
    lines = QPainterPath()

    def line(*points):
        lines.moveTo(*points[0])
        for x, y in points[1:]:
            lines.lineTo(x, y)

    def polygon(*points):
        solid.moveTo(*points[0])
        for x, y in points[1:]:
            solid.lineTo(x, y)
        solid.closeSubpath()

    def lens(x, y, r):
        lines.addEllipse(QPointF(x, y), r, r)

    if name == "Windows":
        for x in (2.0, 9.6):
            for y in (0.0, 7.6):
                solid.addRect(x, y, 6.4, 6.4)
    elif name == "Copilot":
        # The two folded ribbons between Alt Gr and right Ctrl.
        polygon((1, 9), (4, 1), (6, 0), (12, 0), (14, 4), (10, 4), (9, 2), (6, 10), (3, 10))
        polygon((17, 5), (14, 13), (12, 14), (6, 14), (4, 10), (8, 10), (9, 12), (12, 4), (15, 4))
    elif name in ("←", "→", "↑", "↓"):
        line((2, 7), (16, 7))
        line((10, 1), (16, 7), (10, 13))
        from PySide6.QtGui import QTransform

        rotate = QTransform().translate(9, 7).rotate({"←": 180, "→": 0, "↑": -90, "↓": 90}[name]).translate(-9, -7)
        lines = rotate.map(lines)
    elif name == "↵":
        line((16, 1), (16, 8), (2, 8))
        line((7, 3), (2, 8), (7, 13))
    elif name == "Tab":
        line((1, 1), (1, 6))
        line((5, 1), (2, 3.5), (5, 6))
        line((2, 3.5), (16, 3.5))
        line((17, 8), (17, 13))
        line((13, 8), (16, 10.5), (13, 13))
        line((1, 10.5), (16, 10.5))
    elif name == "Touchpad":
        lines.addRoundedRect(QRectF(1, 1, 14, 11), 1, 1)
        line((3, 9), (8, 9))
        polygon((10, 4), (17, 10), (14, 10), (15, 13), (13, 14), (11, 11), (9, 13))
    elif name == "Displays":
        lines.addRect(1, 3, 7, 8)
        lines.addRect(11, 2, 6, 10)
    elif name in ("Mute", "Volume down", "Volume up"):
        line((1, 5), (4, 5), (8, 2), (8, 12), (4, 9), (1, 9), (1, 5))
        if name == "Mute":
            line((2, 1), (15, 13))
        else:
            for r in (4, 7, 10) if name == "Volume up" else (4, 7):
                box = QRectF(7 - r, 7 - r, 2 * r, 2 * r)
                lines.arcMoveTo(box, -38)
                lines.arcTo(box, -38, 76)
    elif name.startswith("Brightness"):
        lens(6, 7, 2.3)
        for i in range(8):
            a = i * math.pi / 4
            line(*[(6 + r * math.cos(a), 7 + r * math.sin(a)) for r in (4.3, 5.8)])
        y = 1 if name.endswith("up") else 13
        polygon((15, y), (12, 14 - y), (18, 14 - y))
    elif name == "Camera":
        line((1, 4), (5, 4), (7, 1), (11, 1), (13, 4), (17, 4), (17, 13), (1, 13), (1, 4))
        lens(9, 8, 3)
    elif name == "Airplane":
        polygon(
            (0, 2),
            (3, 2),
            (6, 6),
            (9, 6),
            (6, 0),
            (9, 0),
            (13, 6),
            (17, 6),
            (18, 8),
            (13, 8),
            (9, 14),
            (6, 14),
            (9, 8),
            (4, 8),
        )
    elif name == "Sleep":
        lines.moveTo(10, 1)
        lines.cubicTo(19, 7, 11, 18, 3, 11)
        lines.cubicTo(8, 11, 11, 6, 10, 1)
    elif name == "Play or pause":
        polygon((1, 2), (8, 7), (1, 12))
        line((10, 12), (13, 2))
        line((15, 3), (15, 11))
        line((18, 3), (18, 11))
    elif name == "Mute microphone":
        lines.addRoundedRect(QRectF(6, 0, 6, 9), 3, 3)
        line((3, 6), (4, 9), (7, 11), (11, 11), (14, 9))
        line((9, 11), (9, 14))
        line((2, 1), (16, 14))
    elif name.startswith("Light"):
        line((2, 6), (16, 6))
        for i in range(-2, 3):
            line((9 + 2.5 * i, 3), (9 + 3.25 * i, 1))
        if name == "Light power":
            lens(9, 11, 2.6)
            line((9, 8), (9, 11))
        elif name == "Light cycle":
            line((4, 9), (6, 13), (11, 13), (14, 9))
            polygon((1, 11), (4, 8), (7, 11))
        else:
            y = 8 if name.endswith("up") else 14
            polygon((9, y), (4, 22 - y), (14, 22 - y))
    else:
        raise KeyError(name)

    if not lines.isEmpty():
        pen = QPainterPathStroker()
        pen.setWidth(1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        solid = solid.united(pen.createStroke(lines))
    return solid
