"""One-minute device cards. A missing sample leaves a gap in the trace."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget, QSizePolicy

from .layout import button, label, row


class Trace(QWidget):
    def __init__(self, accent):
        super().__init__()
        self.accent = QColor(accent)
        self.samples = []
        self.setFixedHeight(77)

    def show_series(self, history, key):
        self.samples = [(sample["timestamp"], sample.get(key)) for sample in history]
        self.minimum_span = 450 if key.startswith("fan") else 12
        self.update()

    def paintEvent(self, event):
        values = [v for _, v in self.samples if v is not None]
        if not values:
            return
        w, h = self.width() - 3, self.height() - 4
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#26303b"))
        for y in (9, h // 2 + 3, h - 3):
            p.drawLine(0, y, w, y)
        top, low = max(values), min(values)
        span = max(self.minimum_span, (top - low) * 1.35)
        mid = (top + low) / 2
        end = self.samples[-1][0]
        gradient = QLinearGradient(0, 0, 0, h)
        start, stop = QColor(self.accent), QColor(self.accent)
        start.setAlpha(68)
        stop.setAlpha(2)
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, stop)
        runs, last = [], None
        for timestamp, value in self.samples:
            if value is None:
                last = None
                continue
            if last is None or timestamp - last > 4:
                runs.append([])
            x = 1 + w * (1 - (end - timestamp) / 60)
            y = 2 + h * (0.5 - (value - mid) / span)
            runs[-1].append(QPointF(x, y))
            last = timestamp
        pen = QPen(self.accent, 2.1)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        for pts in runs:
            if len(pts) == 1:
                p.setPen(pen)
                p.drawPoint(pts[0])
                continue
            line = QPainterPath(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            fill = QPainterPath(line)
            fill.lineTo(pts[-1].x(), h + 3)
            fill.lineTo(pts[0].x(), h + 3)
            p.fillPath(fill, gradient)
            p.strokePath(line, pen)
        p.end()


class DeviceCard(QFrame):
    def __init__(self, name, model, color, fan_key):
        super().__init__()
        self.setObjectName("card")
        self.name, self.sensor, self.fan = name, name.lower(), fan_key
        self.history, self.latest = [], {}
        self.show_rpm = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 19, 17, 16)
        layout.setSpacing(0)
        dot = label("")
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background:{color}; border-radius:4px")
        self.duration = label("Last 60 s", "small")
        layout.addLayout(row(dot, label(name, "cardTitle"), None, self.duration))
        layout.addSpacing(12)
        self.value, self.unit = label("—", "big"), label("", "unit")
        readout = row(self.value, self.unit, None, gap=6)
        readout.setAlignment(self.unit, Qt.AlignmentFlag.AlignBottom)
        self.unit.setContentsMargins(0, 0, 0, 5)
        layout.addLayout(readout)
        self.model = label(model)
        self.model.setToolTip(model)
        self.model.setMinimumWidth(0)
        self.model.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.model)
        layout.addSpacing(14)
        self.trace = Trace(color)
        layout.addWidget(self.trace)
        layout.addSpacing(10)
        self.detail = button(
            "  Fan unavailable", self.swap, "plain", symbol="fan", tip=f"Switch {name} temperature and fan charts"
        )
        self.detail.setFixedHeight(23)
        layout.addWidget(self.detail)

    def swap(self):
        self.show_rpm = not self.show_rpm
        self.display(self.latest, self.history)

    def display(self, sample, history):
        self.latest, self.history = sample, history
        temp, rpm = sample.get(self.sensor), sample.get(self.fan)
        suspect = self.sensor in sample.get("suspect", ())
        sleeping = self.sensor in sample and temp is None
        val = "Sleep" if sleeping else "—" if temp is None else str(temp)
        degrees = "°C" if temp is not None else ""
        if suspect:
            val = "—"
            degrees = f"Raw {temp}°C?"
        self.setToolTip("Unverified sensor value. Check Acer Control Center." if suspect else "")
        speed = f"{rpm:,}" if rpm is not None else "—"
        if self.show_rpm:
            self.value.setText(speed)
            self.unit.setText("RPM" if rpm is not None else "")
            self.detail.setText(f"  {self.name}  {val}{degrees}")
        else:
            self.value.setText(val)
            self.unit.setText(degrees)
            self.detail.setText(f"  {speed} RPM" if rpm is not None else "  Fan unavailable")
        self.trace.show_series(history, self.fan if self.show_rpm else self.sensor)
        self.duration.setText("Last 60 s" if history else "Unavailable")
        self.detail.setEnabled(bool(history))
        duty = sample.get("duty1" if self.fan == "fan1" else "duty2")
        duty_hint = f"Fan duty {duty}%  ·  " if duty is not None else ""
        self.detail.setToolTip(duty_hint + f"Switch {self.name} temperature and fan charts")
