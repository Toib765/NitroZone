"""Saturation, value, hue and numeric color editing."""

import colorsys

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from nitrozone.ui.theme import SWATCHES


class _SVSquare(QWidget):
    svChanged = Signal(float, float)

    def __init__(self, size=184, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.h = 0.55
        self.s = 1.0
        self.v = 1.0

    def set_hsv(self, h, s, v):
        self.h, self.s, self.v = h, s, v
        self.update()

    def _handle_pos(self, pos):
        w, h = max(1, self.width() - 1), max(1, self.height() - 1)
        self.s = max(0.0, min(1.0, pos.x() / w))
        self.v = max(0.0, min(1.0, 1.0 - pos.y() / h))
        self.update()
        self.svChanged.emit(self.s, self.v)

    def mousePressEvent(self, e):
        self._handle_pos(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._handle_pos(e.position())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0, 0, w, h)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 9, 9)
        p.setClipPath(clip)

        # Base pure hue
        r, g, b = colorsys.hsv_to_rgb(self.h % 1.0, 1.0, 1.0)
        p.fillRect(rect, QColor(int(r * 255), int(g * 255), int(b * 255)))

        # White -> transparent horizontal gradient (Saturation)
        wg = QLinearGradient(0, 0, w, 0)
        wg.setColorAt(0.0, QColor(255, 255, 255, 255))
        wg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(rect, wg)

        # Transparent -> black vertical gradient (Value)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(0, 0, 0, 0))
        bg.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.fillRect(rect, bg)

        # Cursor ring
        cx = self.s * (w - 1)
        cy = (1.0 - self.v) * (h - 1)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#000000"), 3.2))
        p.drawEllipse(QPointF(cx, cy), 6.0, 6.0)
        p.setPen(QPen(QColor("#ffffff"), 2.0))
        p.drawEllipse(QPointF(cx, cy), 6.0, 6.0)
        p.end()


class _HueBar(QWidget):
    hueChanged = Signal(float)

    def __init__(self, w=22, h=184, parent=None):
        super().__init__(parent)
        self.setFixedSize(w, h)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.h = 0.55

    def set_hue(self, h):
        self.h = h
        self.update()

    def _handle_pos(self, pos):
        self.h = max(0.0, min(1.0, pos.y() / max(1, self.height() - 1)))
        self.update()
        self.hueChanged.emit(self.h)

    def mousePressEvent(self, e):
        self._handle_pos(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._handle_pos(e.position())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0, 0, w, h)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 7, 7)
        p.setClipPath(clip)

        grad = QLinearGradient(0, 0, 0, h)
        for i, col in enumerate(["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff", "#ff0000"]):
            grad.setColorAt(i / 6.0, QColor(col))
        p.fillRect(rect, grad)

        y = self.h * (h - 6)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#ffffff"), 2.2))
        p.drawRoundedRect(QRectF(1.5, y + 1.0, w - 3.0, 5.0), 2, 2)
        p.end()


class ColorStudio(QWidget):
    """SV Square + Hue Bar + HEX + R/G/B Sliders & SpinBoxes + Quick Swatches."""

    colorPicked = Signal(str, bool)  # (hex_str, smooth_fade)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.h, self.s, self.v = 0.55, 1.0, 1.0
        self._syncing = False

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.sv = _SVSquare(184)
        self.hue = _HueBar(22, 184)
        self.sv.svChanged.connect(self._on_sv)
        self.hue.hueChanged.connect(self._on_hue)

        root.addWidget(self.sv)
        root.addWidget(self.hue)

        right = QVBoxLayout()
        right.setSpacing(7)

        # Preview + HEX row
        hex_row = QHBoxLayout()
        hex_row.setSpacing(7)
        self.preview = QFrame()
        self.preview.setFixedSize(36, 26)
        self.preview.setStyleSheet("background:#00d4ff; border-radius:7px; border:1px solid rgba(255,255,255,35);")
        hex_lbl = QLabel("HEX")
        hex_lbl.setObjectName("muted")
        self.hex_edit = QLineEdit("#00d4ff")
        self.hex_edit.setFixedWidth(84)
        self.hex_edit.setStyleSheet("font-family: Consolas, monospace; font-weight: 700;")
        self.hex_edit.returnPressed.connect(self._apply_hex)
        btn_set = QPushButton("Set")
        btn_set.setProperty("size", "sm")
        btn_set.clicked.connect(self._apply_hex)
        hex_row.addWidget(self.preview)
        hex_row.addWidget(hex_lbl)
        hex_row.addWidget(self.hex_edit)
        hex_row.addWidget(btn_set)
        hex_row.addStretch(1)
        right.addLayout(hex_row)

        # Direct R / G / B Sliders + Spinboxes
        self._sliders = {}
        self._spins = {}
        for ch, tint, col in (("r", "red", "#ff4d6d"), ("g", "green", "#22c55e"), ("b", "blue", "#38bdf8")):
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(ch.upper())
            lbl.setFixedWidth(14)
            lbl.setStyleSheet(f"color: {col}; font-weight: 800; font-size: 11px;")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 255)
            sl.setProperty("tint", tint)
            sp = QSpinBox()
            sp.setRange(0, 255)
            sp.setFixedWidth(54)
            sl.valueChanged.connect(lambda val, c=ch: self._on_rgb_change(c, val))
            sp.valueChanged.connect(lambda val, c=ch: self._on_rgb_change(c, val))
            self._sliders[ch] = sl
            self._spins[ch] = sp
            row.addWidget(lbl)
            row.addWidget(sl, 1)
            row.addWidget(sp)
            right.addLayout(row)

        # Quick Swatches
        sw_grid = QGridLayout()
        sw_grid.setSpacing(6)
        for idx, (name, hx) in enumerate(SWATCHES):
            b = QPushButton()
            b.setFixedHeight(22)
            b.setToolTip(name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background-color: {hx}; border: 1px solid rgba(255,255,255,45); border-radius: 6px; }}"
                f"QPushButton:hover {{ border: 2px solid #ffffff; }}"
            )
            b.clicked.connect(lambda _=False, c=hx: self.set_hex(c, notify=True, smooth=True))
            sw_grid.addWidget(b, idx // 5, idx % 5)
        right.addLayout(sw_grid)
        right.addStretch(1)
        root.addLayout(right, 1)

        self._sync_ui()

    def _current_rgb(self):
        r, g, b = colorsys.hsv_to_rgb(self.h % 1.0, self.s, self.v)
        return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))

    def current_hex(self):
        r, g, b = self._current_rgb()
        return f"#{r:02x}{g:02x}{b:02x}"

    def _on_sv(self, s, v):
        self.s, self.v = s, v
        self._sync_ui()
        r, g, b = self._current_rgb()
        self.colorPicked.emit(f"#{r:02x}{g:02x}{b:02x}", False)

    def _on_hue(self, h):
        self.h = h
        self.sv.set_hsv(self.h, self.s, self.v)
        self._sync_ui()
        r, g, b = self._current_rgb()
        self.colorPicked.emit(f"#{r:02x}{g:02x}{b:02x}", False)

    def _on_rgb_change(self, ch, val):
        if self._syncing:
            return
        self._syncing = True
        self._sliders[ch].setValue(val)
        self._spins[ch].setValue(val)
        r = self._sliders["r"].value()
        g = self._sliders["g"].value()
        b = self._sliders["b"].value()
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s > 0.001:
            self.h = h
        self.s, self.v = s, v
        self._syncing = False
        self._sync_ui(exact_rgb=(r, g, b))
        self.colorPicked.emit(f"#{r:02x}{g:02x}{b:02x}", False)

    def _apply_hex(self):
        s = self.hex_edit.text().strip().lstrip("#")
        if len(s) == 6:
            try:
                int(s, 16)
                self.set_hex("#" + s.lower(), notify=True, smooth=True)
            except ValueError:
                pass

    def set_hex(self, hx, notify=False, smooth=False):
        hx = hx.lstrip("#").lower()
        if len(hx) != 6:
            return
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s > 0.001:
            self.h = h
        self.s, self.v = s, v
        self._sync_ui(exact_rgb=(r, g, b))
        if notify:
            self.colorPicked.emit("#" + hx, smooth)

    def _sync_ui(self, exact_rgb=None):
        self._syncing = True
        try:
            r, g, b = exact_rgb if exact_rgb is not None else self._current_rgb()
            hx = f"#{r:02x}{g:02x}{b:02x}"
            self.sv.set_hsv(self.h, self.s, self.v)
            self.hue.set_hue(self.h)
            self.preview.setStyleSheet(f"background:{hx}; border-radius:7px; border:1px solid rgba(255,255,255,35);")
            self.hex_edit.setText(hx)
            for ch, val in (("r", r), ("g", g), ("b", b)):
                self._sliders[ch].setValue(val)
                self._spins[ch].setValue(val)
        finally:
            self._syncing = False
