"""Read-only diagnostics. Only the Refresh button asks the hardware worker for data."""

from functools import partial

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import QVBoxLayout

from nitrozone.backends.windows import battery_info
from nitrozone.modes import FAN_LABELS, POWER_LABELS, TURBO_FAN_NOTE

from ..components.layout import button, card, label, page, row, rule


def _collect_battery(bridge):
    try:
        report = battery_info.read_battery()
    except Exception:
        # Keep the button usable and never log the report, a private path or raw errors.
        report = battery_info.BatteryReport("Windows", issue="Battery check failed.")
    bridge.battery_ready.emit(report)


def metric(title):
    column = QVBoxLayout()
    column.setSpacing(4)
    column.addWidget(label(title, "small", wrap=True))
    value = label("—", "status", wrap=True)
    column.addWidget(value)
    return column, value


class DiagnosticsMixin:
    def build_diagnostics(self):
        self.diag_refresh = button(
            "Refresh cooling", lambda: self.core.post(self.core.refresh_cooling, key="read-cooling")
        )
        self.diag_source = label("", wrap=True)
        root, layout = page("Diagnostics", self.diag_source, self.diag_refresh)

        self.diag_badge = label("", "cyan")
        panel, body = card("Cooling", self.diag_badge)
        mode, self.diag_mode = metric("Power mode")
        fan, self.diag_fan = metric("Fan setting")
        rpm, self.diag_rpm = metric("CPU / GPU fan speed")
        body.addLayout(row(mode, None, fan, None, rpm))
        self.diag_note = label("", "note", wrap=True)
        body.addWidget(self.diag_note)
        body.addWidget(rule())
        self.diag_last = label("", "status", wrap=True)
        body.addWidget(label("Last NitroZone request", "small"))
        body.addWidget(self.diag_last)
        layout.addWidget(panel)

        panel, body = card("Device and Acer readings")
        fields = ("Status byte 26", "Mode ID", "Fan override", "Noiseless flag")
        columns = [metric(name) for name in fields]
        self.diag_values = [value for _, value in columns]
        body.addLayout(row(columns[0][0], None, columns[1][0], None, columns[2][0], None, columns[3][0]))
        body.addWidget(
            label(
                "The status byte comes from the device. The other three values come from Acer’s shared settings.",
                "small",
                wrap=True,
            )
        )
        layout.addWidget(panel)

        self.battery_busy = False
        self.bridge.battery_ready.connect(self._battery_result, Qt.ConnectionType.QueuedConnection)
        self.battery_read = button("Read battery", self._read_battery)
        panel, body = card("Battery report", self.battery_read)
        cycles, self.diag_cycles = metric("Charge cycles")
        ratio, self.diag_ratio = metric("Estimated health")
        pair, self.diag_capacity = metric("Full / design capacity")
        body.addLayout(row(ratio, None, pair, None, cycles))
        self.battery_hint = label(
            "Read once from Windows. Charging settings stay unchanged.", "small", wrap=True
        )
        body.addWidget(self.battery_hint)
        layout.addWidget(panel)
        layout.addStretch()
        return root

    def refresh_diagnostics(self):
        live = self.writable
        source = "Simulated" if self.core.demo else "Windows"
        self.diag_source.setText(
            f"{source}  ·  AN516-74G1  ·  BIOS {self.view.bios}" if live else "Device offline"
        )
        self.diag_refresh.setEnabled(live)
        # Windows can still report capacity while Acer's driver reconnects.
        # Only the separate offline simulator hides all data.
        self.battery_read.setEnabled(self.preview == "win" and not self.battery_busy)
        reading = self.view.cooling
        matched = live and reading.confirmed
        self.diag_badge.setText("Matched" if matched else "Unconfirmed")
        self.diag_badge.setStyleSheet("color: #69d9a5" if matched else "color: #ffc277")
        self.diag_mode.setText(POWER_LABELS.get(reading.mode, "Unconfirmed") if live else "—")
        self.diag_fan.setText(FAN_LABELS.get(reading.fan, "Unconfirmed") if live else "—")
        self.diag_last.setText(self.view.last_check)
        if self.preview == "offline":
            self._clear_battery()
            self.battery_hint.setText("Read once from Windows. Charging settings stay unchanged.")
        if not live:
            note = "Waiting for the driver. No live cooling data."
        elif not reading.confirmed:
            note = reading.reason + " Check the setting in Acer, then refresh."
        elif reading.fan == "turbo_fan":
            note = TURBO_FAN_NOTE
        elif reading.fan == "custom":
            note = "Custom is active. The device status cannot verify individual curve points."
        elif self.view.external_cooling:
            note = "Showing the current device setting. Saved profiles are unchanged."
        else:
            note = "The device and Acer settings agree. Fan speed can take a moment to change."
        self.diag_note.setText(note)
        code = f"0x{reading.code:02X}" if reading.code is not None else None
        for widget, value in zip(
            self.diag_values, (code, reading.mode_id, reading.override, reading.noiseless)
        ):
            widget.setText(str(value) if live and value is not None else "—")

    def show_diagnostic_rpm(self, point):
        def rpm(name):
            value = point.get(name)
            return f"{value:,}" if value is not None and name not in point.get("suspect", ()) else "—"

        self.diag_rpm.setText(f"{rpm('fan1')} / {rpm('fan2')} RPM" if point else "—")

    def _clear_battery(self):
        for value in (self.diag_cycles, self.diag_capacity, self.diag_ratio):
            value.setText("—")

    def _read_battery(self):
        if self.preview != "win" or self.battery_busy:
            return
        if self.core.demo:
            self._battery_result(battery_info.BatteryReport("Simulated battery data", 83, 57900, 60000, True))
            return
        self.battery_busy = True
        self.battery_read.setEnabled(False)
        self.battery_hint.setText("Reading Windows battery data…")
        self._clear_battery()
        # A slow Windows query must never hold up the cooling queue or the UI.
        QThreadPool.globalInstance().start(partial(_collect_battery, self.bridge))

    def _battery_result(self, report):
        self.battery_busy = False
        self.battery_read.setEnabled(self.preview == "win")
        if self.preview != "win":
            return
        self.diag_cycles.setText(f"{report.cycles:,}" if report.cycles else "Unavailable")
        self.diag_ratio.setText(f"{report.health:.1f}%" if report.health is not None else "Unavailable")
        self.diag_capacity.setText(report.capacity_text)
        self.battery_hint.setText(report.description)
