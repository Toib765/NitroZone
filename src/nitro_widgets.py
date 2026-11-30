"""
nitro_widgets.py - Sleek dark PySide6 custom widgets, QPainter graphs, SV Color Studio & QSS.
"""
import colorsys
import ctypes
import os

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    Property,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

MODE_META = {
    "quiet": ("Quiet Mode", "#22c55e", "#22c55e", "#86efac"),
    "ent": ("Entertainment Mode", "#00d4ff", "#00d4ff", "#7df9ff"),
    "perf": ("Performance Mode", "#f59e0b", "#f59e0b", "#fde047"),
    "turbo": ("Turbo Mode", "#ff2a6d", "#ff2a6d", "#ff96b4"),
}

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

DARK_QSS = """
QMainWindow, QWidget#rootBg {
    background-color: #0b0e14;
    color: #f1f5f9;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget {
    color: #f1f5f9;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
}
QFrame#topBar {
    background-color: #131824;
    border-bottom: 1px solid rgba(255, 255, 255, 20);
}
QFrame#card {
    background-color: #141a27;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 14px;
}
QFrame#pill {
    background-color: #1a2233;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
}
QLabel#cardTitle {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.7px;
}
QLabel#muted {
    color: #94a3b8;
    font-size: 12px;
}
QLabel#badge {
    background-color: #1a2233;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton {
    background-color: #20283a;
    color: #f1f5f9;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #2a354d;
    border-color: rgba(255, 255, 255, 42);
}
QPushButton:pressed {
    background-color: #1a2130;
}
QPushButton[size="sm"] {
    padding: 5px 10px;
    font-size: 11px;
    border-radius: 8px;
}
QPushButton[accent="cyan"] {
    background-color: #00d4ff;
    color: #06111a;
    border-color: #00d4ff;
    font-weight: 700;
}
QPushButton[accent="green"] {
    background-color: #22c55e;
    color: #05140b;
    border-color: #22c55e;
    font-weight: 700;
}
QPushButton[accent="amber"] {
    background-color: #f59e0b;
    color: #161004;
    border-color: #f59e0b;
    font-weight: 700;
}
QPushButton[accent="nitro"] {
    background-color: #ff2a6d;
    color: #ffffff;
    border-color: #ff2a6d;
    font-weight: 700;
}
QPushButton[accent="dangerOff"] {
    background-color: #361825;
    color: #fda4af;
    border-color: #9f1239;
    font-weight: 700;
}
QPushButton#tabBtn {
    background-color: #131824;
    color: #94a3b8;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#tabBtn:hover {
    background-color: #1a2233;
    color: #f1f5f9;
}
QPushButton#tabBtn[active="true"] {
    background-color: rgba(0, 212, 255, 36);
    color: #00d4ff;
    border-color: rgba(0, 212, 255, 130);
}
QComboBox, QLineEdit, QSpinBox {
    background-color: #20283a;
    color: #f1f5f9;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 8px;
    padding: 4px 8px;
    font-size: 12px;
}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {
    border-color: #00d4ff;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #141a27;
    color: #f1f5f9;
    border: 1px solid #2d3952;
    selection-background-color: #00d4ff;
    selection-color: #06111a;
    outline: none;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 14px;
    background: transparent;
    border: none;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #20283a;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #00d4ff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #00d4ff;
    border: 2px solid #0b0e14;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider[tint="red"]::sub-page:horizontal, QSlider[tint="red"]::handle:horizontal { background: #ff4d6d; }
QSlider[tint="green"]::sub-page:horizontal, QSlider[tint="green"]::handle:horizontal { background: #22c55e; }
QSlider[tint="blue"]::sub-page:horizontal, QSlider[tint="blue"]::handle:horizontal { background: #38bdf8; }
QSlider[tint="nitro"]::sub-page:horizontal, QSlider[tint="nitro"]::handle:horizontal { background: #ff2a6d; }
QPlainTextEdit#logBox {
    background-color: #080b10;
    color: #94a3b8;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    font-family: Consolas, monospace;
    font-size: 11px;
    padding: 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #263147;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QMenu {
    background-color: #131824;
    color: #f1f5f9;
    border: 1px solid #2b364d;
    border-radius: 10px;
    padding: 6px 4px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 6px;
    margin: 1px 4px;
}
QMenu::item:selected {
    background-color: #202b40;
    color: #00d4ff;
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 22);
    margin: 5px 10px;
}
QDialog, QMessageBox {
    background-color: #131824;
    color: #f1f5f9;
}
"""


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

    poly = QPolygonF([
        QPointF(36, 12), QPointF(20, 36), QPointF(32, 36),
        QPointF(26, 52), QPointF(44, 28), QPointF(32, 28),
    ])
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


class ToggleSwitch(QCheckBox):
    """Smooth animated pill switch replacing standard checkboxes."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _get_pos(self):
        return self._pos

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    thumbPos = Property(float, _get_pos, _set_pos)

    def setChecked(self, state):
        super().setChecked(state)
        self._pos = 1.0 if state else 0.0
        self.update()

    def _animate(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sizeHint(self):
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.text()) + (10 if self.text() else 0)
        return QSize(38 + tw, 24)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        track_w, track_h = 34, 18
        y = (h - track_h) / 2.0
        track_rect = QRectF(1, y, track_w, track_h)

        if self.isChecked():
            p.setBrush(QColor(0, 212, 255, 65))
            p.setPen(QPen(QColor("#00d4ff"), 1.2))
            thumb_col = QColor("#00d4ff")
        else:
            p.setBrush(QColor("#20283a"))
            p.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
            thumb_col = QColor("#94a3b8")

        p.drawRoundedRect(track_rect, 9, 9)
        tx = 4.0 + self._pos * (track_w - 18.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(thumb_col)
        p.drawEllipse(QRectF(tx, y + 3.0, 12.0, 12.0))

        if self.text():
            p.setPen(QColor("#f1f5f9"))
            p.drawText(QRectF(track_w + 9, 0, self.width() - track_w - 9, h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


class SparklineChart(QWidget):
    """Smooth antialiased 60-second dual-series area chart."""
    def __init__(self, series, min_y=0.0, max_y=100.0, parent=None):
        super().__init__(parent)
        self.series = series  # [(key, line_hex, fill_qcolor)]
        self.min_y = float(min_y)
        self.max_y = float(max_y)
        self.history = []
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_history(self, hist):
        self.history = hist[-30:]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        p.setBrush(QColor("#0a0d14"))
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.drawRoundedRect(rect, 10, 10)

        # Clip inside rounded box
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(1, 1, -1, -1), 9, 9)
        p.setClipPath(clip)

        # Subtle horizontal grid lines
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        for i in range(1, 4):
            gy = h * i / 4.0
            p.drawLine(QPointF(0, gy), QPointF(w, gy))

        pts = self.history
        if len(pts) < 2:
            p.end()
            return

        pad_x, pad_y = 6.0, 9.0
        step_x = (w - pad_x * 2.0) / 29.0
        offset = 30 - len(pts)
        span = max(1.0, self.max_y - self.min_y)

        for key, line_hex, fill_col in self.series:
            coords = []
            for idx, item in enumerate(pts):
                v = item.get(key)
                if v is None:
                    continue
                clamped = max(self.min_y, min(self.max_y, float(v)))
                x = pad_x + (offset + idx) * step_x
                y = h - pad_y - ((clamped - self.min_y) / span) * (h - pad_y * 2.0)
                coords.append(QPointF(x, y))
            if len(coords) < 2:
                continue

            # Gradient area fill
            area = QPainterPath()
            area.moveTo(coords[0].x(), h)
            for pt in coords:
                area.lineTo(pt)
            area.lineTo(coords[-1].x(), h)
            area.closeSubpath()

            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0.0, fill_col)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            p.drawPath(area)

            # Crisp top stroke
            line_path = QPainterPath()
            line_path.moveTo(coords[0])
            for pt in coords[1:]:
                line_path.lineTo(pt)
            pen = QPen(QColor(line_hex), 2.1)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(pen)
            p.drawPath(line_path)

        p.end()


class ZoneTile(QPushButton):
    def __init__(self, title, sub, parent=None):
        super().__init__(f"{title}\n{sub}", parent)
        self.setMinimumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hex = "#00d4ff"
        self._selected = True
        self._refresh()

    def set_visual(self, hex_col, selected=None):
        self._hex = "#" + hex_col.lstrip("#")
        if selected is not None:
            self._selected = bool(selected)
        self._refresh()

    def _refresh(self):
        c = QColor(self._hex)
        lum = c.red() + c.green() + c.blue()
        fg = "#090c12" if lum > 390 else "#ffffff"
        border = "2px solid #00d4ff" if self._selected else "1px solid rgba(255,255,255,35)"
        self.setStyleSheet(
            f"QPushButton {{ background-color: {self._hex}; color: {fg}; border: {border}; "
            f"border-radius: 11px; font-weight: 700; font-size: 12px; }}"
        )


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


class NoWheelFilter(QObject):
    """Ignore the mouse wheel on combo boxes / sliders / spin boxes until they have been clicked (focused).
    The event is *ignored* (not just swallowed) so Qt hands it to the parent QScrollArea and the page scrolls
    instead of flipping a setting by accident."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return False


def install_no_wheel(root):
    flt = NoWheelFilter(root)
    for cls in (QComboBox, QSlider, QAbstractSpinBox):
        for widget in root.findChildren(cls):
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            widget.installEventFilter(flt)
    return flt
