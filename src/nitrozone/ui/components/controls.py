"""Reusable toggles and input filters."""

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QObject,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QComboBox, QSlider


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
        if not self.isEnabled():
            p.setOpacity(0.45)
        if self.hasFocus():
            p.setPen(QPen(QColor("#5cdcfb"), 1))
            p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)
        h = self.height()
        track_w, track_h = 34, 18
        y = (h - track_h) / 2.0
        track_rect = QRectF(1, y, track_w, track_h)

        if self.isChecked():
            p.setBrush(QColor(60, 204, 244, 55))
            p.setPen(QPen(QColor("#5cdcfb"), 1.2))
            thumb_col = QColor("#5cdcfb")
        else:
            p.setBrush(QColor("#293341"))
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
