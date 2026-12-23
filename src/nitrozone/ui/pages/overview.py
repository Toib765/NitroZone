"""Overview, profiles, cooling and shortcut cards."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..components.layout import (
    Choice,
    card,
    glyph,
    label,
    menu_button,
    page,
    row,
    segments,
)
from ..components.telemetry import DeviceCard
from ..theme import set_accent
from nitrozone.modes import FAN_LABELS as FANS, POWER_LABELS as MODES, TURBO_FAN_NOTE, fan_available, needs_review


class PaletteStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(60, 12)
        self.colors = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i, col in enumerate(self.colors):
            p.setBrush(QColor("#" + col.lstrip("#")))
            p.drawRoundedRect(i * 15, 0, 12, 12, 4, 4)
        p.end()


def shortcut(name, title, go, value, preview=None):
    widget = QPushButton()
    widget.setAccessibleName(title)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(go)
    widget.setStyleSheet("""
        QPushButton { background: #191f27; border: 1px solid #2a3340; border-radius: 13px; }
        QPushButton:hover, QPushButton:focus { background: #202a35; border-color: #435061; }
    """)
    widget.setFixedHeight(73)
    captions = QVBoxLayout()
    captions.setSpacing(3)
    captions.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    captions.addWidget(label(title, "status"))
    captions.addWidget(value)
    content = row(
        glyph(name, "#b1bed1", 20),
        captions,
        None,
        *([preview] if preview else []),
        glyph("right", size=16),
        gap=12,
    )
    content.setContentsMargins(17, 8, 14, 8)
    widget.setLayout(content)
    for child in widget.findChildren(QWidget):
        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return widget


class OverviewMixin:
    def build_overview(self):
        self.source_label = label("Reading power status…")
        self.profile = Choice(
            "Global profile",
            action=lambda key: self.request(self.core.apply_global_profile, key, key="global-profile"),
            width=143,
        )
        self.profile_menu = menu_button(
            "Manage profile",
            [
                ("Save current settings", lambda: self.request(self.core.save_global_profile)),
                ("Rename profile…", self.rename_global_dialog),
            ],
        )
        self.repair_turbo = self.profile_menu.menu().addAction("Repair Turbo profile…", self.repair_turbo_dialog)
        self.profile_label = label("Profile")
        root, layout = page("Overview", self.source_label, self.profile_label, self.profile, self.profile_menu)
        self.overview_note = label("", "note", wrap=True)
        layout.addWidget(self.overview_note)
        _, cpu, gpu = self.core.device_labels
        self.cpu = DeviceCard("CPU", cpu, "#48d7f8", "fan1")
        self.gpu = DeviceCard("GPU", gpu, "#ad9aff", "fan2")
        devices = QHBoxLayout()
        devices.setSpacing(15)
        devices.addWidget(self.cpu, 1)
        devices.addWidget(self.gpu, 1)
        layout.addLayout(devices)
        self.mode_label = label()
        self.power_card, opts = card("Power mode", self.mode_label, pad=18)
        control, self.mode_btns = segments(MODES, lambda k: self.request(self.core.set_power_mode, k))
        opts.addWidget(control)
        layout.addWidget(self.power_card)
        self.fan_state = label()
        self.fan_card, opts = card("Fan control", self.fan_state, pad=18)
        control, self.fan_btns = segments(FANS, lambda k: self.request(self.core.set_fan_mode, k))
        self.fan_btns["custom"].setToolTip("Use the built-in fan curve for this power mode")
        opts.addWidget(control)
        layout.addWidget(self.fan_card)
        self.light_summary, self.limit_summary = label(), label()
        self.strip = PaletteStrip()
        self.light_link = shortcut(
            "Lighting", "Lighting", lambda: self.switch_tab(1), self.light_summary, self.strip
        )
        self.battery_link = shortcut("Battery", "Charge limit", lambda: self.switch_tab(2), self.limit_summary)
        links = QHBoxLayout()
        links.setSpacing(15)
        links.addWidget(self.light_link, 1)
        links.addWidget(self.battery_link, 1)
        layout.addLayout(links)
        layout.addStretch()
        return root

    def refresh_overview(self, writable):
        st, ls = self.view.store, self.view._ls()
        self.profile.sync(st["profile_order"], st["active_profile"])
        can_change = writable and self.view.cooling.confirmed and self.view.cooling.fan != "turbo_fan"
        self.profile.setEnabled(can_change)
        self.profile_menu.setEnabled(writable)
        self.legacy_profiles = [
            name for name, profile in st["profiles"].items() if needs_review(profile["mode"], profile["fan"])
        ]
        self.repair_turbo.setVisible(bool(self.legacy_profiles))
        for widget in (self.profile_label, self.profile, self.profile_menu, self.power_card, self.fan_card):
            widget.setVisible(self.preview == "win")
        mode, fan = ls.get("mode"), ls.get("fan")
        self.mode_label.setText(MODES.get(mode, "Unconfirmed"))
        for key, b in self.mode_btns.items():
            b.setEnabled(can_change)
            set_accent(b, "on" if mode == key else "")
        for key, b in self.fan_btns.items():
            valid = fan_available(mode, key)
            if key == "turbo_fan":
                b.setVisible(mode == "perf")
                b.setToolTip(TURBO_FAN_NOTE)
            if key == "noiseless":
                b.setVisible(mode != "perf")
            b.setEnabled(can_change and valid)
            set_accent(b, "on" if fan == key else "")
        self.fan_state.setText("Turbo fan · Acer only" if fan == "turbo_fan" else FANS.get(fan, "Unconfirmed"))
        if writable:
            if self.view.cooling.fan == "turbo_fan":
                notice = TURBO_FAN_NOTE
            elif not self.view.cooling.confirmed:
                notice = self.view.cooling.reason + " Open Diagnostics to check the readings."
            elif mode == "unknown":
                notice = "Choose a power mode to resume."
            else:
                notice = ""
            self.overview_note.setText(notice)
            self.overview_note.setVisible(bool(notice))
        led = self.view._led()
        effect = led["effect"] if led["fx_mode"] == "off" else led["fx_mode"]
        self.light_summary.setText(
            ("Off" if not led["on"] else effect.replace("_", " ").title()) if writable else "Unavailable"
        )
        self.strip.colors = led["zones"] if writable and led["on"] else []
        self.strip.update()
        self.on_power(*self.power_reading)
        self.display_readings()
