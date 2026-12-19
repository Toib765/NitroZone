"""One geometry for the painted track, clickable labels and native slider values."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QSlider, QStyle


class SteppedSlider(QSlider):
    """Dots are major stops. The track and arrow keys retain every single step."""

    INSET = 16
    TRACK_Y = 13
    LABEL_Y = 24
    LABEL_HEIGHT = 16
    HANDLE_RADIUS = 9

    def __init__(self, name, low, high, *, major=1, format_level=str):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(low, high)
        self.setSingleStep(1)
        self.setPageStep(major)
        self.marks = tuple(range(low, high + 1, major))
        self.labels = {step: format_level(step) for step in self.marks}
        self.setMinimumWidth(154)
        # Reserve space for labels even with the application's slider style.
        height = self.LABEL_Y + self.LABEL_HEIGHT + 1
        self.setStyleSheet(f"min-height: {height}px; max-height: {height}px;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(name)

    def _reverse(self):
        return self.isRightToLeft() != self.invertedAppearance()

    def level_x(self, level):
        return self.INSET + QStyle.sliderPositionFromValue(
            self.minimum(), self.maximum(), level, self.width() - 2 * self.INSET, self._reverse()
        )

    def _label_font(self):
        font = self.font()
        font.setPixelSize(11 if len(self.marks) > 8 and self.width() < 262 else 12)
        return font

    def label_boxes(self):
        """Thin crowded labels from the middle. Never drop the two endpoints."""
        metrics = QFontMetricsF(self._label_font())
        width = min(2 * self.INSET, max(metrics.horizontalAdvance(label) for label in self.labels.values()) + 2)
        # Keep a regular interval even when two-digit FPS labels no longer fit.
        pitch = (self.width() - 2 * self.INSET) / (len(self.marks) - 1)
        stride = max(1, math.ceil((width + 3) / pitch))
        steps = (*self.marks[:-stride:stride], self.maximum())
        return {
            step: QRectF(self.level_x(step) - width / 2, self.LABEL_Y, width, self.LABEL_HEIGHT) for step in steps
        }

    def _pick(self, event):
        x = round(event.position().x())
        value = QStyle.sliderValueFromPosition(
            self.minimum(), self.maximum(), x - self.INSET, self.width() - 2 * self.INSET, self._reverse()
        )
        if self.LABEL_Y <= event.position().y() < self.height():
            for step, box in self.label_boxes().items():
                if box.adjusted(-2, 0, 2, 0).contains(event.position()):
                    value = step
                    break
        self.setSliderPosition(value)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.setSliderDown(True)
        self._pick(event)
        self.update()

    def mouseMoveEvent(self, event):
        if self.isSliderDown() and event.buttons() & Qt.MouseButton.LeftButton:
            self._pick(event)
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        if self.isSliderDown() and event.button() == Qt.MouseButton.LeftButton:
            self._pick(event)
            self.setSliderDown(False)
            self.update()
        else:
            event.ignore()

    def paintEvent(self, event):
        enabled = self.isEnabled()
        low, high = self.minimum(), self.maximum()
        level, y = self.sliderPosition(), self.TRACK_Y
        x, start = self.level_x(level), self.level_x(low)
        accent = QColor("#50d4f1" if enabled else "#526070")
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for end, color in ((self.level_x(high), QColor("#384655")), (x, accent)):
                if end != start:
                    p.setPen(QPen(color, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLine(start, y, end, y)

            # Small intermediate dots show tenths on wider sensitivity controls.
            if self.pageStep() > 1 and abs(self.level_x(low + 1) - start) >= 8:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#1c2a35"))
                for step in range(low + 1, high):
                    if step not in self.labels:
                        p.drawEllipse(QPointF(self.level_x(step), y), 1.25, 1.25)
            p.setPen(QPen(QColor("#191f27"), 1.5))
            for step in self.marks:
                if step == level:
                    continue
                dot = "#78e5fb" if step < level else "#8192a9"
                p.setBrush(QColor(dot if enabled else "#687587"))
                radius = 5 if step in (low, high) else 4.5
                p.drawEllipse(QPointF(self.level_x(step), y), radius, radius)

            p.setFont(self._label_font())
            for step, rect in self.label_boxes().items():
                color = "#6fe4ff" if step == level else "#a1afc1"
                p.setPen(QColor(color if enabled else "#8996a7"))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.labels[step])

            center = QPointF(x, y)
            if self.hasFocus() and enabled:
                p.setPen(QPen(QColor("#70def6"), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                r = self.HANDLE_RADIUS + 3
                p.drawEllipse(center, r, r)
            p.setPen(QPen(QColor("#101820"), 2))
            handle = "#a0edff" if self.isSliderDown() else "#63ddfb"
            p.setBrush(QColor(handle if enabled else "#8090a3"))
            p.drawEllipse(center, self.HANDLE_RADIUS, self.HANDLE_RADIUS)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#143745" if enabled else "#2c3540"))
            p.drawEllipse(center, 3.5, 3.5)
