"""Scalable four-zone keyboard, selectable keys and a separate square lid."""

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QSizePolicy, QToolTip, QWidget

from nitrozone.models.an516_74g1 import FACTORY_MAP
from ..brand import draw_lid_mark
from .key_legends import KeyLegends
from .keymap import COLUMNS, HEIGHT, KEYS, MODEL, ZONE_EDGES

ZONES = {0: "Zone 1", 1: "Zone 2", 2: "Zone 3", 3: "Zone 4", "logo": "Lid logo"}
LABEL_HEIGHT = 28
GAP = 12


class ZoneButton(QAbstractButton):
    """Accessible keyboard target for selecting a whole lighting channel."""

    def __init__(self, parent, key):
        super().__init__(parent)
        self.setText(ZONES[key])
        self.setAccessibleName(self.text())
        self.setToolTip(self.text() + " · Ctrl-click to group zones")
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def nextCheckState(self):
        # The window applies multiselect rules and publishes the full selection.
        pass

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            active = self.isChecked()
            if self.hasFocus() or self.underMouse():
                p.setPen(QPen(QColor("#53bdd5"), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
                p.setBrush(QColor("#17323e"))
                p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
            ink = QColor("#65dffa" if active else "#a6b3c5")
            p.setPen(ink)
            font = p.font()
            font.setPixelSize(12)
            font.setWeight(QFont.Weight.DemiBold if active else QFont.Weight.Normal)
            p.setFont(font)
            x = (self.width() - p.fontMetrics().horizontalAdvance(self.text()) - 18) / 2
            y = self.height() / 2
            p.setPen(QPen(ink, 1.2))
            p.setBrush(ink if active else Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(x + 5, y), 5, 5)
            if active:
                p.setPen(QPen(QColor("#11202b"), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x + 2.5, y), QPointF(x + 4.5, y + 2))
                p.drawLine(QPointF(x + 4.5, y + 2), QPointF(x + 7.7, y - 2))
            p.setPen(ink)
            p.drawText(QRectF(18, 0, self.width() - 18, self.height()), Qt.AlignmentFlag.AlignCenter, self.text())


class KeyboardPreview(QWidget):
    """The key geometry used for drawing is also used for mouse selection."""

    activated = Signal(object, bool)

    def __init__(self, *, deck_only=False):
        super().__init__()
        self.deck_only = deck_only
        self.keys = KEYS
        self.mapping = FACTORY_MAP
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(375)
        self.setFixedHeight(154 + LABEL_HEIGHT)
        self.setAccessibleName(f"{MODEL} four-zone keyboard and lid")
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click any key to select its zone. Ctrl-click to group zones.")
        self.colors = ("#ffffff",) * 5
        self.level = 0
        self.hovered = self.pressed = None
        self.buttons = {}
        for key in () if deck_only else ZONES:
            b = ZoneButton(self, key)
            b.clicked.connect(lambda checked=False, k=key: self._activate(k))
            self.buttons[key] = b
        self._reflow()

    def set_mapping(self, mapping):
        mapping = tuple(mapping)
        if self.mapping == mapping:
            return
        self.keys = tuple(k._replace(zone=zone) for k, zone in zip(KEYS, mapping, strict=True))
        self.mapping = mapping
        self._reflow()
        self.update()

    def _activate(self, key, modifiers=None):
        if modifiers is None:
            modifiers = QApplication.keyboardModifiers()
        self.activated.emit(key, bool(modifiers & Qt.KeyboardModifier.ControlModifier))

    def _reflow(self):
        side = self.height() if self.deck_only else self.height() - LABEL_HEIGHT
        board_width = self.width() if self.deck_only else max(1, self.width() - side - GAP)
        self.board = QRectF(1, 1, board_width - 2, side - 2)
        self.lid = QRectF()
        if not self.deck_only:
            self.lid = QRectF(self.width() - side + 1, 1, side - 2, side - 2)
            for i in range(4):
                left, right = (round(v * board_width / COLUMNS) for v in ZONE_EDGES[i : i + 2])
                if self.mapping != FACTORY_MAP:
                    left, right = round(i * board_width / 4), round((i + 1) * board_width / 4)
                self.buttons[i].setGeometry(left, side + 2, right - left, LABEL_HEIGHT - 2)
            self.buttons["logo"].setGeometry(self.width() - side, side + 2, side, LABEL_HEIGHT - 2)
        area = self.board.adjusted(9, 9, -9, -9)
        unit, row = area.width() / COLUMNS, area.height() / HEIGHT
        self.key_rects = []
        self.outlines = [QPainterPath() for _ in range(4)]
        self.lips = [QPainterPath() for _ in range(4)]
        self.legends = KeyLegends(self.font())
        self.clear_caps = []
        for key in self.keys:
            rect = QRectF(area.x() + key.x * unit, area.y() + key.y * row, key.width * unit, key.height * row)
            self.key_rects.append(rect)
            gap = min(2.2, row * 0.065)
            cap = rect.adjusted(gap, gap, -gap, -gap)
            radius = min(4, row * 0.126)
            self.outlines[key.zone].addRoundedRect(cap, radius, radius)
            # Diffused light at the bottom edge of each photographed key.
            rim = self.lips[key.zone]
            rim.moveTo(cap.left() + radius, cap.bottom() - 0.5)
            rim.lineTo(cap.right() - radius, cap.bottom() - 0.5)
            if key.clear:
                self.clear_caps.append((key.zone, cap))
            self.legends.add(key, cap, self.mapping != FACTORY_MAP)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        target = max(124, min(257, round((self.width() - GAP) / 4.60)))
        height = min(226, round(self.width() / 3.65)) if self.deck_only else target + LABEL_HEIGHT
        if self.height() != height:
            self.setFixedHeight(height)
        self._reflow()

    def display(self, colors, selected, level):
        colors = tuple(c if c.startswith("#") else "#" + c for c in colors)
        changed = (colors, level) != (self.colors, self.level)
        self.colors, self.level = colors, level
        for key, button in self.buttons.items():
            active = key in selected
            if active != button.isChecked():
                button.setChecked(active)
                changed = True
        if changed:
            self.update()

    def key_at(self, point):
        if self.board.contains(point):
            for key, bounds in zip(self.keys, self.key_rects, strict=True):
                if bounds.contains(point):
                    return key
        return None

    def zone_at(self, point):
        if self.lid.contains(point):
            return "logo"
        key = self.key_at(point)
        return key.zone if key else None

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            key = self.key_at(event.pos())
            if key:
                names = [key.legend, key.secondary, key.symbol]
                title = " / ".join(dict.fromkeys(text for text in names if text))
                if key.keypad and key.y > 0 and key.legend != "→":
                    title = "Numpad " + title
                bounds = self.key_rects[self.keys.index(key)].toAlignedRect()
                QToolTip.showText(event.globalPos(), f"{title}  ·  {ZONES[key.zone]}", self, bounds)
                return True
        return super().event(event)

    def _paint_clear_keys(self, p):
        lift = self.level / 4 if self.level else 0
        inks = {}
        for zone, cap in self.clear_caps:
            tint = QColor(self.colors[zone]) if self.level else QColor("#607082")
            light = QLinearGradient(cap.topLeft(), cap.bottomRight())
            for stop, intensity in ((0, 0.48), (0.29, 1.0), (0.72, 0.84), (1, 0.50)):
                color = QColor(tint)
                color.setAlphaF((0.22 + 0.78 * lift) * intensity)
                light.setColorAt(stop, color)
            p.setBrush(light)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(cap.adjusted(1, 1, -1, -1), 2, 2)
            if lift:
                p.setBrush(QColor(255, 255, 255, round(118 * lift)))
                r = min(cap.width(), cap.height()) * 0.065
                for x, y in ((0.15, 0.75), (0.85, 0.25)):
                    p.drawEllipse(QPointF(cap.left() + cap.width() * x, cap.top() + cap.height() * y), r, r)
            r, g, b, _ = tint.getRgbF()
            luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) * (0.22 + 0.78 * lift)
            inks[zone] = "#08141e" if luminance > 0.39 else "#eff6ff" if lift else "#8995a3"
        for zone, ink in inks.items():
            p.fillPath(self.legends.clear[zone], QColor(ink))

    def mouseMoveEvent(self, event):
        hovered = self.zone_at(event.position())
        if self.hovered != hovered:
            self.hovered = hovered
            self.update()

    def leaveEvent(self, event):
        self.hovered = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = self.zone_at(event.position())
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            key, self.pressed = self.pressed, None
            if key is not None and self.zone_at(event.position()) == key:
                self._activate(key, event.modifiers())
        else:
            event.ignore()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(0.5)
            for box in (self.board,) if self.deck_only else (self.board, self.lid):
                p.setBrush(QColor("#0e131b"))
                p.setPen(QPen(QColor("#354152"), 1.2))
                p.drawRoundedRect(box, 11, 11)

            for index in range(4):
                color = QColor(self.colors[index] if self.level else "#555f72")
                hover = self.hovered == index
                selected = self.deck_only or self.buttons[index].isChecked()
                power = (0.48 + 0.13 * self.level) if self.level else 0.34
                edge = QColor(color)
                edge.setAlphaF(min(1.0, power * (0.83 if selected or hover else 0.57)))
                fill = QColor(color)
                fill.setAlphaF(power * (0.25 if hover else 0.06 if selected else 0.04))
                glow = QColor(color)
                glow.setAlphaF(power * (0.21 if hover else 0.12))
                if self.level:
                    p.strokePath(self.outlines[index], QPen(glow, 3.5))
                p.setPen(QPen(edge, 1.65 if hover else 1.2))
                p.setBrush(fill)
                p.drawPath(self.outlines[index])
                if self.level:
                    lip = QColor(color)
                    lip.setAlphaF(power * (0.80 if selected or hover else 0.40))
                    p.strokePath(self.lips[index], QPen(lip, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                channel = (0.68 if self.level else 0.22) * power
                base = (0.32 if self.level else 0.30) * (1 if selected or hover else 0.83)
                ink = QColor.fromRgbF(*(min(1.0, base + v * channel) for v in color.getRgbF()[:3]))
                p.fillPath(self.legends.primary[index], ink)
                ink.setAlphaF(0.87)
                p.fillPath(self.legends.extra[index], ink)
            self._paint_clear_keys(p)

            if self.deck_only:
                return
            lid_color = QColor(self.colors[4] if self.level else "#566477")
            if self.level:
                lid_color.setAlphaF(0.44 + self.level * 0.14)
            if self.buttons["logo"].isChecked() or self.hovered == "logo":
                p.setPen(QPen(QColor("#5cdcfb"), 1.7 if self.hovered == "logo" else 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(self.lid, 11, 11)
            draw_lid_mark(p, self.lid, lid_color, glow=bool(self.level))
