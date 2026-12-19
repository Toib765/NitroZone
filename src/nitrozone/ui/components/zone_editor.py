"""Reassign preview keys to physical lighting channels. No device I/O here."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShortcut
from nitrozone.models.an516_74g1 import FACTORY_MAP, REVIEW_COLORS
from .keyboard import KeyboardPreview


class ZoneEditor(KeyboardPreview):
    changed = Signal()

    def __init__(self):
        super().__init__(deck_only=True)
        self.setAccessibleName("AN516-74G1 zone map")
        self.setToolTip("Click or drag across the keys lit on your laptop.")
        self.history = []
        self.dragging = False
        self.show_step(-1)
        QShortcut("Ctrl+Z", self, activated=self.undo)

    def show_step(self, step):
        self.dragging = False
        self.step = step
        colors = list(REVIEW_COLORS)
        if 0 <= step < 4:
            colors = ["ffffff" if i == step else "39485b" for i in range(4)]
        self.display(colors, (), 4)
        self.setCursor(Qt.CursorShape.CrossCursor if 0 <= step < 4 else Qt.CursorShape.ArrowCursor)

    def undo(self):
        if self.history:
            self.set_mapping(self.history.pop())
            self.changed.emit()

    def reset(self):
        if self.mapping != FACTORY_MAP:
            self.history.append(self.mapping)
            self.set_mapping(FACTORY_MAP)
            self.changed.emit()

    def _assign(self, point):
        key = self.key_at(point)
        if key and key.zone != self.step:
            if not self.dragging:
                self.history.append(self.mapping)
                self.history = self.history[-64:]
                self.dragging = True
            values = list(self.mapping)
            values[self.keys.index(key)] = self.step
            self.set_mapping(values)
            self.changed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and 0 <= self.step < 4:
            self.dragging = False
            self._assign(event.position())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and 0 <= self.step < 4:
            self._assign(event.position())

    def mouseReleaseEvent(self, event):
        self.dragging = False
