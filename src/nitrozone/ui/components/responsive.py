"""Control groups that stack when the current font needs more space."""

from PySide6.QtCore import QEvent, QSize
from PySide6.QtWidgets import QBoxLayout, QLayout, QSizePolicy, QWidget


class ControlRow(QWidget):
    """Keep each label with its controls and let a scroll area shrink to one group."""

    def __init__(self, *groups, gap=12):
        super().__init__()
        self.groups = groups
        self.gap = gap
        self.box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.box.setSpacing(gap)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        for group in groups:
            self.box.addLayout(group)

    def minimumSizeHint(self):
        widest = max(group.minimumSize().width() for group in self.groups)
        return QSize(widest, self.box.minimumSize().height())

    def _reflow(self):
        required = sum(group.minimumSize().width() for group in self.groups)
        required += self.gap * (len(self.groups) - 1)
        stack = self.width() < required
        direction = QBoxLayout.Direction.TopToBottom if stack else QBoxLayout.Direction.LeftToRight
        if self.box.direction() != direction:
            self.box.setDirection(direction)
            self.box.setSpacing(10 if stack else self.gap)
            self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def event(self, event):
        # Text and font changes can affect the fit even when the window hasn't resized.
        result = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:
            self._reflow()
        return result
