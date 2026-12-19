"""Arrange the photographed legends once per keyboard resize."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QPainterPath, QTransform

from .key_symbols import symbol


class KeyLegends:
    """Cache paths instead of laying out hundreds of labels during each RGB frame."""

    def __init__(self, font):
        self.font = QFont(font)
        self.font.setPixelSize(48)
        self.font.setWeight(QFont.Weight.DemiBold)
        self.primary = [QPainterPath() for _ in range(4)]
        self.extra = [QPainterPath() for _ in range(4)]
        self.clear = [QPainterPath() for _ in range(4)]
        for path in self.primary + self.extra + self.clear:
            path.setFillRule(Qt.FillRule.WindingFill)

    def _place(self, target, value, box, *, icon=False):
        if icon and value not in ("€", "LCD"):
            source = symbol(value)
        else:
            source = QPainterPath()
            source.addText(QPointF(0, 0), self.font, value)
        bounds = source.boundingRect()
        if bounds.isEmpty():
            return
        scale = min(box.width() / bounds.width(), box.height() / bounds.height())
        # A dot or dash has a much shorter ink box than a digit. Keep these
        # marks on the same typographic scale as their neighbouring legends.
        if not icon and len(value) == 1 and not value.isalnum():
            scale = min(scale, box.height() / (self.font.pixelSize() * 0.70))
        transform = QTransform().translate(box.center().x(), box.center().y()).scale(scale, scale)
        transform.translate(-bounds.center().x(), -bounds.center().y())
        target.addPath(transform.map(source))

    def add(self, key, cap, calibrated=False):
        w, h = cap.width(), cap.height()
        main = (self.clear if key.clear else self.primary)[key.zone]
        alt = self.extra[key.zone]
        name = key.legend
        x, y = cap.left(), cap.top()

        # Position in fractions of the cap, independent of DPI and key width.
        def region(left, top, width, height):
            return QRectF(x + left * w, y + top * h, width * w, height * h)

        if name == "Space":
            for left in (0.055, 0.855):
                # The spacebar spans the first two light guides.
                zone = key.zone if calibrated else int(left > 0.5)
                self.primary[zone].addRoundedRect(region(left, 0.69, 0.09, 0.047), 0.6, 0.6)
        elif name in ("Win", "Copilot"):
            self._place(main, key.symbol, region(0.20, 0.19, 0.60, 0.62), icon=True)
            if name == "Copilot" and h >= 25:
                for n in range(3):
                    alt.addRect(region(0.77, 0.72 + n * 0.06, 0.12, 0.025))
        elif name in ("←", "↑", "↓", "→"):
            self._place(main, name, region(0.24, 0.25, 0.52, 0.50), icon=True)
        elif name in ("Shift", "Tab", "Backspace") or (name == "Enter" and not key.keypad):
            mark = {"Shift": "↑", "Tab": "Tab", "Backspace": "←", "Enter": "↵"}[name]
            self._place(main, mark, region(0.71 if name == "Tab" else 0.055, 0.30, 0.20, 0.40), icon=True)
            self._place(
                main, name, region(0.08 if name == "Tab" else 0.28, 0.31, 0.60 if name == "Tab" else 0.66, 0.38)
            )
        elif key.y == 0 and name.startswith("F") and w >= 22 and h >= 12:
            self._place(main, name, region(0.065, 0.09, 0.54, 0.47))
            if key.symbol:
                self._place(alt, key.symbol, region(0.52, 0.43, 0.42, 0.48), icon=True)
        elif key.secondary and (key.keypad or key.y == 0):
            if h < 14 or (w < 20 and len(key.secondary) > 3):
                self._place(main, name, region(0.06, 0.29, 0.88, 0.42))
            else:
                tall = key.height == 2
                self._place(main, name, region(0.06, 0.31 if tall else 0.09, 0.88, 0.20 if tall else 0.39))
                sub = key.secondary
                self._place(
                    alt, sub, region(0.06, 0.59, 0.88, 0.16 if tall else 0.30), icon=sub in ("←", "↑", "↓", "→", "↵")
                )
        elif key.secondary and (name.isdigit() or name == "`"):
            self._place(main, name, region(0.31, 0.31, 0.41, 0.43))
            self._place(alt, key.secondary, region(0.05, 0.07, 0.29, 0.29))
            if key.symbol and w >= 24:
                self._place(alt, key.symbol, region(0.68 if name == "5" else 0.05, 0.66, 0.27, 0.27), icon=True)
        elif key.secondary:
            self._place(alt, key.secondary, region(0.22, 0.09, 0.56, 0.32))
            self._place(main, name, region(0.25, 0.58, 0.50, 0.32))
        elif key.keypad and key.symbol:
            self._place(main, name, region(0.20, 0.35, 0.58, 0.29 if key.height < 2 else 0.15))
            if w >= 20:
                self._place(
                    alt,
                    key.symbol,
                    region(0.58, 0.70 if key.height < 2 else 0.80, 0.35, 0.24 if key.height < 2 else 0.14),
                    icon=True,
                )
        else:
            size = 0.53 if key.clear else 0.44 if len(name) == 1 else 0.37
            self._place(main, name, region(0.075, (1 - size) / 2, 0.85, size))
