"""Reusable toggles, telemetry graphs and input filters."""

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, Property, QPropertyAnimation, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QComboBox, QSizePolicy, QSlider, QWidget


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
            p.drawText(
                QRectF(track_w + 9, 0, self.width() - track_w - 9, h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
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
