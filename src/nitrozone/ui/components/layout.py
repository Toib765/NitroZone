"""Layout primitives shared by the four native pages."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..icons import icon, pixmap


def label(text="", style="muted", *, wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setText(text)
    widget.setWordWrap(wrap)
    return widget


def glyph(name, color="#a8b5c7", size=18):
    widget = QLabel()
    widget.setPixmap(pixmap(name, color, size))
    widget.setFixedSize(size, size)
    return widget


def button(text, fn=None, style="", *, symbol=None, tip=None):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if fn:
        widget.clicked.connect(lambda: fn())
    if symbol:
        widget.setIcon(icon(symbol, size=18))
        widget.setIconSize(QSize(18, 18))
    if tip:
        widget.setToolTip(tip)
        widget.setAccessibleName(tip)
    return widget


def menu_button(name, items):
    widget = button("", style="mini", symbol="more", tip=name)
    widget.setFixedSize(36, 36)
    menu = QMenu(widget)
    for text, action in items:
        if text:
            menu.addAction(text, action)
        else:
            menu.addSeparator()
    widget.setMenu(menu)
    return widget


def frame(style, direction=QVBoxLayout, pad=0, gap=0):
    box = QFrame()
    box.setObjectName(style)
    layout = direction(box)
    layout.setContentsMargins(*((pad,) * 4 if isinstance(pad, int) else pad))
    layout.setSpacing(gap)
    return box, layout


def row(*items, gap=9):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, (QVBoxLayout, QHBoxLayout)):
            layout.addLayout(item)
        else:
            layout.addWidget(item)
    return layout


def rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def card(title=None, *right, pad=16, gap=12):
    box, layout = frame("card", pad=pad, gap=gap)
    if title:
        layout.addLayout(row(label(title, "cardTitle"), None, *right))
    return box, layout


def page(title, subtitle, *right):
    root = QWidget()
    root.setObjectName("pageBg")
    layout = QVBoxLayout(root)
    layout.setContentsMargins(20, 21, 20, 20)
    layout.setSpacing(15)
    header = QVBoxLayout()
    header.setSpacing(2)
    header.addWidget(label(title, "heading"))
    header.addWidget(label(subtitle, wrap=True) if isinstance(subtitle, str) else subtitle)
    heading = row(header, *right, gap=8)
    heading.setStretch(0, 1)
    layout.addLayout(heading)
    return root, layout


def segments(entries, callback):
    box, layout = frame("track", QHBoxLayout, 4, 4)
    buttons = {}
    for key, name in entries.items():
        b = button(name, lambda k=key: callback(k), "segment")
        b.setMinimumHeight(39)
        layout.addWidget(b, 1)
        buttons[key] = b
    return box, buttons


class Choice(QComboBox):
    """Only explicit activation sends a command. Refreshes never write back."""

    def __init__(self, name, options=None, action=None, width=144):
        super().__init__()
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedWidth(width)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        for key, text in (options or {}).items():
            self.addItem(text, key)
        if action:
            self.activated.connect(lambda idx: action(self.itemData(idx)))

    def sync(self, names, selected):
        if [self.itemData(i) for i in range(self.count())] != names:
            self.clear()
            for name in names:
                self.addItem(name, name)
        self.setCurrentIndex(self.findData(selected))
        self.setToolTip(selected or "")

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.drawPixmap(self.width() - 25, (self.height() - 15) // 2, pixmap("down", size=15))
        painter.end()
