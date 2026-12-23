"""Windows battery reading, manual charge thresholds and AC policy."""

from PySide6.QtWidgets import QProgressBar

import nitroctl as n

from ..components.controls import ToggleSwitch
from ..components.layout import Choice, button, card, glyph, label, page, row, rule
from ..components.responsive import ControlRow
from .overview import MODES


class BatteryMixin:
    def build_battery(self):
        root, layout = page("Battery", "Charge limits and power source preferences")
        self.battery_note = label("", "note", wrap=True)
        layout.addWidget(self.battery_note)
        self.power_source = label()
        self.battery_card, level = card("Battery level", glyph("plug"), self.power_source)
        self.battery_percent = label("—", "big")
        self.battery_bar = QProgressBar()
        self.battery_bar.setTextVisible(False)
        self.battery_bar.setFixedHeight(10)
        self.battery_bar.setRange(0, 100)
        level.addLayout(row(self.battery_percent, self.battery_bar, gap=20))
        layout.addWidget(self.battery_card)

        self.charge_badge = label("", "positive")
        self.btn_ch_read = button(
            "",
            lambda: self.request(self.core.read_charge_hw),
            "mini",
            symbol="refresh",
            tip="Read charge limit from BIOS",
        )
        self.btn_ch_read.setFixedSize(31, 31)
        self.thresholds, body = card("Charge limit", self.charge_badge, self.btn_ch_read)
        body.addWidget(
            label(
                "Charging starts below the first value and stops at the second. Only a manual change updates this BIOS setting.",
                wrap=True,
            )
        )
        self.cb_ch_start = Choice("Start below", {i: f"{i}%" for i in n.CHARGE_START_OPTIONS}, width=94)
        self.cb_ch_stop = Choice("Stop at", {i: f"{i}%" for i in (60, 70, 80, 90, 100)}, width=94)
        self.limit_hint = label("", "warning", wrap=True)
        self.btn_ch_lim = button("Apply limit", self.on_charge_limit, "primary")
        self.btn_ch_full = button("Full charge (100%)", self.on_charge_full)
        body.addLayout(
            row(
                label("Start below", "status"),
                self.cb_ch_start,
                None,
                label("Stop at", "status"),
                self.cb_ch_stop,
                None,
            )
        )
        body.addWidget(self.limit_hint)
        body.addWidget(rule())
        manual = row(label("Manual control", "small", wrap=True), self.btn_ch_full, self.btn_ch_lim)
        manual.setStretch(0, 1)
        body.addLayout(manual)
        for combo in (self.cb_ch_start, self.cb_ch_stop):
            combo.currentIndexChanged.connect(self.validate_limit)
        layout.addWidget(self.thresholds)

        self.sw_auto_pow = ToggleSwitch()
        self.sw_auto_pow.setAccessibleName("Switch power modes automatically")
        self.sw_auto_pow.toggled.connect(lambda v: self._upd_setting("auto_power", v))
        self.power_automation, auto = card("Switch power modes automatically", self.sw_auto_pow)
        self.cb_ac_mode = Choice("Plugged in mode", MODES, lambda v: self._upd_setting("ac_mode", v), 161)
        self.cb_bat_mode = Choice("Battery mode", MODES, lambda v: self._upd_setting("battery_mode", v), 161)
        auto.addWidget(
            ControlRow(
                row(label("Plugged in"), self.cb_ac_mode, None),
                row(None, label("On battery"), self.cb_bat_mode),
            )
        )
        self.sw_quiet_hz = ToggleSwitch()
        self.sw_quiet_hz.setAccessibleName("Quiet mode at 60 Hz on battery")
        self.sw_quiet_hz.toggled.connect(lambda v: self._upd_setting("quiet_hz", v))
        auto.addWidget(rule())
        saver = row(
            label("Use 60 Hz in Quiet mode on battery", "status", wrap=True),
            label("Acer FnKey", "small"),
            self.sw_quiet_hz,
        )
        saver.setStretch(0, 1)
        auto.addLayout(saver)
        layout.addWidget(self.power_automation)
        layout.addStretch()
        return root

    def on_power(self, ac, percent):
        self.power_reading = ac, percent
        source = {True: "Plugged in", False: "On battery", None: "Power source unknown"}[ac]
        self.power_source.setText(source)
        self.battery_percent.setText("—" if percent is None else f"{percent}%")
        self.battery_bar.setValue(percent or 0)
        self.battery_bar.setVisible(percent is not None)
        overview = source if percent is None else f"{source} · Battery {percent}%"
        self.source_label.setText(
            {"offline": "Hardware unavailable"}.get(self.preview, overview)
        )

    def validate_limit(self):
        low, high = self.cb_ch_start.currentData(), self.cb_ch_stop.currentData()
        valid = low is not None and high is not None and low < high
        self.limit_hint.setText("" if valid else "Start below must be lower than Stop at.")
        self.limit_hint.setVisible(not valid)
        self.btn_ch_lim.setEnabled(self.writable and valid)

    def refresh_battery(self, writable):
        c = self.view
        cfg = c.store["settings"]
        self.battery_card.setVisible(self.preview != "offline")
        for panel in (self.thresholds, self.power_automation):
            panel.setVisible(self.preview == "win")
            panel.setEnabled(writable)
        ch = c.charge_state
        start, stop = c.preferred_charge_window()
        choice = (ch and ch.get("what"), start, stop)
        if choice != getattr(self, "_charge_choice", None):
            self._charge_choice = choice
            for cb, value in ((self.cb_ch_start, start), (self.cb_ch_stop, stop)):
                if cb.findData(value) < 0:
                    cb.addItem(f"{value}%", value)
                cb.setCurrentIndex(cb.findData(value))
        self.validate_limit()
        state = "Unconfirmed" if writable else "Unavailable"
        if ch and writable:
            state = f"{ch['start']}% – {ch['stop']}%" if ch["what"] == "limit" else "Full charge (100%)"
        self.charge_badge.setText(state)
        self.charge_badge.setStyleSheet("" if ch and writable else "color: #ffc277;")
        self.limit_summary.setText(state)
        self.sw_auto_pow.setChecked(bool(cfg.get("auto_power")))
        self.sw_quiet_hz.setChecked(bool(c.quiet_hz))
        self.sw_quiet_hz.setEnabled(c.quiet_hz is not None)
        self.sw_quiet_hz.setToolTip("Unavailable. Reopen Battery to check again." if c.quiet_hz is None else "")
        self.cb_ac_mode.setCurrentIndex(self.cb_ac_mode.findData(cfg.get("ac_mode", "ent")))
        self.cb_bat_mode.setCurrentIndex(self.cb_bat_mode.findData(cfg.get("battery_mode", "quiet")))
