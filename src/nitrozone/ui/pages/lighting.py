"""Keyboard editor, independent RGB presets, hardware effects and live FX."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

import nitroctl as n
from nitrozone.effects.lid import LID_MODES, ANIMATED, allows_lid, lid_active, static_logo
from nitrozone.models.an516_74g1 import saved_map, MAP_KEY
from .calibration import CalibrationDialog

from ..components import ColorStudio, ToggleSwitch, set_accent
from ..components.brightness import BrightnessSlider
from ..components.keyboard import ZONES, KeyboardPreview
from ..components.layout import (
    Choice,
    button,
    card,
    label,
    menu_button,
    page,
    row,
    rule,
)
from ..components.responsive import ControlRow
from ..components.stepped_slider import SteppedSlider
from ..effect_controls import slider_hints
from ..theme import SWATCHES

LIVE = {
    "music_eq": "Music EQ",
    "music_wave": "Music wave",
    "ambient": "Ambilight",
    "temps": "Temperature",
    "smooth_wave": "Smooth wave",
    "cyberpunk": "Cyberpunk",
}
IDLE = {
    0: "Off",
    30: "30 seconds",
    60: "1 minute",
    180: "3 minutes",
    300: "5 minutes",
    600: "10 minutes",
    900: "15 minutes",
}


class LightingPageMixin:
    def build_lighting(self):
        self.preset = Choice(
            "RGB preset",
            action=lambda key: self.request(self.core.apply_rgb_preset, key, key="rgb-preset"),
            width=150,
        )
        self.preset_menu = menu_button(
            "Manage lighting presets",
            [
                ("Save colors and effect", lambda: self.request(self.core.save_rgb_preset)),
                ("New preset…", self.new_rgb_dialog),
                ("Rename preset…", self.rename_rgb_dialog),
                ("", None),
                ("Delete preset…", self.delete_rgb_dialog),
            ],
        )
        self.preset_label = label("Preset")
        self.fx_badge = label("Keyboard and lid lighting", wrap=True)
        root, layout = page("Lighting", self.fx_badge, self.preset_label, self.preset, self.preset_menu)
        layout.setContentsMargins(20, 15, 20, 12)
        layout.setSpacing(10)
        self.lighting_note = label("", "note", wrap=True)
        layout.addWidget(self.lighting_note)
        self.zone_dialog = None
        self.calibrate = button("Calibrate", self.open_calibration, tip="Match the preview to your keyboard zones")
        self.btn_sel_all = button("Select all", self.select_all_zones)
        self.led_switch = ToggleSwitch()
        self.led_switch.setAccessibleName("Keyboard lighting")
        self.led_switch.clicked.connect(lambda: self.request(self.core.toggle_led_power, notify=False))
        hint = label("Ctrl-click to group zones", "small", wrap=True)
        hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.keyboard_card, body = card(pad=(16, 12, 16, 11), gap=7)
        body.addWidget(
            ControlRow(
                row(label("Keyboard and lid", "cardTitle"), None),
                row(None, hint, self.calibrate, self.btn_sel_all, self.led_switch),
                gap=9,
            )
        )
        self.keyboard_preview = KeyboardPreview()
        self.keyboard_preview.activated.connect(self.toggle_zone)
        self.zone_tiles = self.keyboard_preview.buttons
        self._live_frame = None
        body.addWidget(self.keyboard_preview)
        body.addWidget(rule())
        self.picker = ColorStudio()
        self.picker.colorPicked.connect(self.on_color_picked)
        self.picker.hide()
        self.custom_color = button("Custom color", self.toggle_picker)
        tones = QHBoxLayout()
        tones.setSpacing(9)
        for name, color in SWATCHES:
            tone = button("", lambda hx=color: self.picker.set_hex(hx, notify=True, smooth=True), tip=name)
            tone.setFixedSize(27, 27)
            tone.setStyleSheet(
                f"QPushButton {{ background: {color}; border-radius: 13px; border: 1px solid #394858; padding: 0; }}"
                "QPushButton:hover, QPushButton:focus {border: 2px solid #5cdcfb;}"
            )
            tones.addWidget(tone)
        tones.addStretch()
        tones.addWidget(self.custom_color)
        body.addLayout(tones)
        body.addWidget(self.picker)
        self.sl_br = BrightnessSlider()
        self.sl_br.valueChanged.connect(lambda value: self._on_slider("brightness", value))
        caption, self.lbl_br = label("Brightness", "status"), label("", "cyan")
        for item in (caption, self.lbl_br):
            item.setContentsMargins(0, 0, 0, 18)
        body.addLayout(row(caption, self.sl_br, self.lbl_br, gap=18))
        layout.addWidget(self.keyboard_card)

        self.effect_hint = label("", "small")
        self.effect_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.effects_card, effects = card("Effects", self.effect_hint, gap=7, pad=(16, 11, 16, 11))
        hardware = {k: k.title() for k in n.EFFECTS}
        self.hardware = Choice("Hardware effect", hardware, lambda e: self.request(self.core.set_hw_effect, e), 133)
        self.hardware.setToolTip("Selecting a hardware effect stops Live FX.")
        self.live = Choice(
            "Live effect", {"off": "Off", **LIVE}, lambda e: self.request(self.core.set_live_fx, e), 135
        )
        self.lid_mode = Choice("Lid effect", LID_MODES, lambda mode: self.request(self.core.set_lid_mode, mode), 132)
        self.lid_label = label("Lid")
        effects.addWidget(
            ControlRow(
                row(label("Hardware"), self.hardware, None),
                row(None, label("Live FX"), self.live, None),
                row(None, self.lid_label, self.lid_mode),
            )
        )
        effects.addWidget(rule())
        controls = []
        self.effect_controls = {}
        for name, key, lo, hi, tag in (
            ("Effect speed", "speed", 1, 4, "sp"),
            ("Live FX rate", "fx_fps", 4, 15, "fps"),
            ("Sensitivity", "sens", 5, 35, "sens"),
        ):
            slider, value = self.slider(name, key, lo, hi)
            setattr(self, "sl_" + tag, slider)
            setattr(self, "lbl_" + tag, value)
            column = QVBoxLayout()
            column.setSpacing(3)
            title = label(name)
            self.effect_controls[key] = title, slider, value
            column.addLayout(row(title, None, value))
            column.addWidget(slider)
            if key == "speed":
                # Firmware speed and independent lid animation are mutually exclusive.
                self.sl_lid = SteppedSlider("Lid speed", 1, 4)
                self.lbl_lid = label("", "cyan")
                self.lid_speed_title = label("Lid speed")
                self.sl_lid.valueChanged.connect(self._change_lid_speed)
                column.addLayout(row(self.lid_speed_title, None, self.lbl_lid))
                column.addWidget(self.sl_lid)
            controls.append(column)
        effect_row = ControlRow(*controls, gap=25)
        effect_row.setObjectName("effectControls")
        effects.addWidget(effect_row)
        layout.addWidget(self.effects_card)
        self.options_card, options = card("Lighting preferences", gap=10, pad=(16, 13, 16, 13))
        self.sw_wb, self.sw_fade = ToggleSwitch("True white calibration"), ToggleSwitch("Smooth fades")
        self.sw_wb.toggled.connect(lambda v: self._upd_led("white_balance", v))
        self.sw_fade.toggled.connect(lambda v: self._upd_led("smooth_fade", v))
        self.cb_idle_dim = Choice("Keyboard idle dim", IDLE, lambda s: self._upd_setting("idle_dim_secs", s), 133)
        self.lighting_options = ControlRow(
            row(self.sw_wb, None),
            row(self.sw_fade, None),
            row(label("Idle dim"), self.cb_idle_dim),
        )
        options.addWidget(self.lighting_options)
        layout.addWidget(self.options_card)
        layout.addStretch()
        return root

    def open_calibration(self):
        if self.zone_dialog or not self.writable:
            return
        self._drag_timer.stop()
        self._flush_drag_color()
        self.zone_dialog = CalibrationDialog(self)
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            self.zone_dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.zone_dialog.finished.connect(self._close_calibration)
        self.tray_menu.setEnabled(False)
        self.zone_dialog.open()

    def _close_calibration(self, result):
        self.tray_menu.setEnabled(True)
        self.zone_dialog = None

    def _change_lid_speed(self, value):
        if not self._syncing_ui and self.sl_lid.isEnabled() and self.writable:
            self.lbl_lid.setText(f"{value} / 4")
            self.request(self.core.set_lid_speed, value, key="lid-speed")

    def slider(self, name, key, lo, hi):
        if key == "sens":
            control = SteppedSlider(name, lo, hi, major=5, format_level=lambda level: f"{level / 10:g}")
        else:
            control = SteppedSlider(name, lo, hi)
        control.valueChanged.connect(lambda val: self._on_slider(key, val / 10 if key == "sens" else val))
        return control, label("", "cyan")

    def toggle_picker(self):
        opened = self.picker.isHidden()
        self.picker.setVisible(opened)
        self.custom_color.setText("Close editor" if opened else "Custom color")

    def _refresh_slider_labels(self):
        self.lbl_br.setText(f"{self.sl_br.value()} / 4")
        self.lbl_lid.setText(f"{self.sl_lid.value()} / 4")
        self.lbl_sp.setText(f"{self.sl_sp.value()} / 4")
        self.lbl_fps.setText(f"{self.sl_fps.value()} FPS")
        self.lbl_sens.setText(f"{self.sl_sens.value() / 10:.1f}×")

    def _refresh_zone_strip(self, preview=None):
        led = self.view._led()
        mode = (led["fx_mode"], led.get("lid_mode"), led["effect"])
        animated = led["fx_mode"] != "off" or (lid_active(led) and led.get("lid_mode") in ANIMATED)
        if not animated or not led["on"] or not self.writable:
            self._live_frame = None
        elif preview is not None:
            self._live_frame = (mode, preview)
        elif self._live_frame and self._live_frame[0] != mode:
            self._live_frame = None

        if self._live_frame and not self._pending_color:
            colors = list(self._live_frame[1])
            if led["fx_mode"] == "off":
                colors[:4] = led["zones"]
        else:
            zones, logo = self._pending_color or (led["zones"], static_logo(led))
            colors = [*zones, logo]
        if allows_lid(led) and led.get("lid_mode") == "off" and not self._pending_color:
            colors[4] = "000000"
        self.keyboard_preview.display(colors, self.selected_zones, led["brightness"] if led["on"] else 0)
        if preview is None:
            set_accent(self.btn_sel_all, "on" if len(self.selected_zones) == len(ZONES) else "")

    def _refresh_effect_controls(self, led, writable):
        hints = slider_hints(led)
        lid = led.get("lid_mode", "follow")
        moving = lid in ANIMATED and allows_lid(led)
        for w in self.effect_controls["speed"]:
            w.setVisible(not moving)
        for w in (self.sl_lid, self.lbl_lid, self.lid_speed_title):
            w.setVisible(moving)
            w.setEnabled(writable and lid_active(led) and moving)
        for w in (self.lid_mode, self.lid_label):
            w.setEnabled(writable and lid_active(led))
        self.lid_mode.setCurrentIndex(self.lid_mode.findData(lid))
        self.lid_mode.setToolTip(
            "Choose Static or Live FX for independent lid effects."
            if not allows_lid(led)
            else "Follow uses the keyboard effect. For Solid, Pulse or Breathe, pick a color on the lid tile."
        )
        if not writable:
            summary = "Lighting unavailable"
        elif not led["on"] or not led["brightness"]:
            summary = "Lights off"
        elif led["fx_mode"] == "temps":
            summary = "Updates once per second"
        elif not allows_lid(led):
            summary = "Lid effects need Static or Live FX"
        elif moving:
            summary = "Lid animation runs in NitroZone"
        elif led["fx_mode"] != "off":
            summary = "Hardware effects stop Live FX"
        else:
            summary = "Select the lid to change its color"
        self.effect_hint.setText(summary)
        for key, reason in hints.items():
            if not writable:
                reason = "Lighting controls are unavailable in this view."
            for widget in self.effect_controls[key]:
                widget.setEnabled(not reason)
                widget.setToolTip(reason)
                widget.setAccessibleDescription(reason)

    def refresh_lighting(self, writable):
        c = self.view
        for widget in (
            self.preset,
            self.preset_label,
            self.preset_menu,
            self.keyboard_card,
            self.effects_card,
            self.options_card,
        ):
            widget.setVisible(self.preview == "win")
            widget.setEnabled(writable)
        self.keyboard_preview.set_mapping(saved_map(c.store["settings"]))
        self.calibrate.setText("Recalibrate" if MAP_KEY in c.store["settings"] else "Calibrate")
        self.preset.sync(c.store["rgb_preset_order"], c.store["active_rgb_preset"])
        led = c._led()
        self._refresh_effect_controls(led, writable)
        self.led_switch.setChecked(bool(led["on"]))
        self.sw_wb.setChecked(bool(led["white_balance"]))
        self.sw_fade.setChecked(bool(led["smooth_fade"]))
        self.cb_idle_dim.setCurrentIndex(self.cb_idle_dim.findData(c.store["settings"].get("idle_dim_secs", 0)))
        self.on_fx_status(c.fx_status)
        self.hardware.setCurrentIndex(self.hardware.findData(led["effect"]))
        self.live.setCurrentIndex(self.live.findData(led["fx_mode"]))
        for slider, value in (
            (self.sl_br, led["brightness"] if led["on"] else 0),
            (self.sl_sp, led["speed"]),
            (self.sl_lid, led.get("lid_speed", 2)),
            (self.sl_fps, led["fx_fps"]),
            (self.sl_sens, round(led["sens"] * 10)),
        ):
            if not slider.isSliderDown():
                slider.setValue(int(value))
        self._refresh_slider_labels()
        self._refresh_zone_strip()
        key = next(k for k in ZONES if k in self.selected_zones)
        target = (led["logo"] if key == "logo" else led["zones"][key]).lstrip("#").lower()
        if not self._pending_color and self.picker.current_hex() != "#" + target:
            self.picker.set_hex(target, notify=False)
