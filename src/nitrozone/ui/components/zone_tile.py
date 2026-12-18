"""One selectable keyboard or lid lighting zone."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QPushButton


class ZoneTile(QPushButton):
    def __init__(self, title, sub, parent=None):
        super().__init__(f"{title}\n{sub}", parent)
        self.setMinimumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hex = "#00d4ff"
        self._selected = True
        self._refresh()

    def set_visual(self, hex_col, selected=None):
        color = "#" + hex_col.lstrip("#")
        active = self._selected if selected is None else bool(selected)
        if self._hex == color and self._selected == active:
            return
        self._hex, self._selected = color, active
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
