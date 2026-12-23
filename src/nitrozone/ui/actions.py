"""NitroWindow WindowActionsMixin component."""

from nitrozone.modes import POWER_LABELS
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QInputDialog, QMessageBox


class WindowActionsMixin:
    def request(self, action, *args, **kwargs):
        if self._pending_color:
            self._drag_timer.stop()
            self._flush_drag_color()
        if self.preview == "win":
            return self.core.post(action, *args, **kwargs)

    def show_notice(self, title, text):
        if not self.core.quitting:
            QMessageBox.warning(self, title, text)

    def _upd_setting(self, key, val):
        if not self._syncing_ui:
            self.request(self.core.update_setting, key, val)

    def _upd_led(self, key, val):
        if not self._syncing_ui:
            self.request(self.core.update_led_param, key, val, key=("slider", key))

    def _on_slider(self, key, val):
        if self._syncing_ui or not self.writable:
            return
        if key in self.effect_controls and not self.effect_controls[key][1].isEnabled():
            return
        self._refresh_slider_labels()
        self.request(self.core.update_led_param, key, val, key=("slider", key))

    def on_charge_limit(self):
        self.request(self.core.set_charge, "limit", self.cb_ch_start.currentData(), self.cb_ch_stop.currentData())

    def on_charge_full(self):
        self.request(self.core.set_charge, "full")

    def delete_rgb_dialog(self):
        name = self.view.store.get("active_rgb_preset", "")
        res = QMessageBox.question(
            self,
            "Delete lighting preset",
            f"Delete {name}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if res == QMessageBox.StandardButton.Yes:
            self.request(self.core.delete_rgb_preset)

    def repair_turbo_dialog(self):
        if not self.legacy_profiles:
            return
        name, ok = QInputDialog.getItem(
            self, "Repair Turbo profile", "Saved profile", self.legacy_profiles, 0, False
        )
        if not ok:
            return
        options = {f"{label} + Automatic": mode for mode, label in POWER_LABELS.items()}
        choice, ok = QInputDialog.getItem(
            self, "Repair Turbo profile",
            f"Save a replacement in '{name}'. Lighting stays unchanged.\n"
            "Select the profile separately to apply it.",
            list(options), 0, False,
        )
        if ok and choice in options:
            self.request(self.core.repair_turbo_profile, name, options[choice])

    def rename_global_dialog(self):
        cur = self.view.store.get("active_profile", "Daily")
        txt, ok = QInputDialog.getText(self, "Rename Global Profile", f"New name for '{cur}':", text=cur)
        if ok and txt.strip():
            self.request(self.core.rename_global_profile, txt.strip())

    def new_rgb_dialog(self):
        txt, ok = QInputDialog.getText(self, "New RGB Preset", "Enter name for lighting preset (lighting only):")
        if ok and txt.strip():
            self.request(self.core.new_rgb_preset, txt.strip())

    def rename_rgb_dialog(self):
        cur = self.view.store.get("active_rgb_preset", "Preset")
        txt, ok = QInputDialog.getText(self, "Rename RGB Preset", f"New name for '{cur}':", text=cur)
        if ok and txt.strip():
            self.request(self.core.rename_rgb_preset, txt.strip())

    def toggle_log(self):
        if self.log_dialog.isVisible():
            self.log_dialog.hide()
        else:
            self.log_dialog.show()
            self.log_box.moveCursor(QTextCursor.MoveOperation.End)

    def clear_log(self):
        self.core.logger.clear()
        self.log_box.clear()

    def toggle_zone(self, key, additive=False):
        if additive:
            if key in self.selected_zones and len(self.selected_zones) > 1:
                self.selected_zones.remove(key)
                key = next(iter(self.selected_zones))
            else:
                self.selected_zones.add(key)
        else:
            self.selected_zones = {key}
        led = self.view._led()
        zones, logo = self._pending_color or (led["zones"], led["logo"])
        self.picker.set_hex(logo if key == "logo" else zones[key], notify=False)
        self._refresh_zone_strip()

    def select_all_zones(self):
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self.picker.set_hex(self.view._led()["zones"][0], notify=False)
        self._refresh_zone_strip()

    def on_color_picked(self, hx, smooth):
        if not self.writable:
            return
        led = self.view._led()
        previous, logo = self._pending_color or (led["zones"], led["logo"])
        zones = list(previous)
        clean = hx.lstrip("#").lower()
        for z in self.selected_zones:
            if z == "logo":
                logo = clean
            else:
                zones[z] = clean
        self._lid_only = self.selected_zones == {"logo"} and (not self._pending_color or self._lid_only)
        self._pending_color = (zones, logo)
        self._refresh_zone_strip()
        if smooth:
            self._drag_timer.stop()
            self._pending_color = None
            self.core.post(self.core.set_led_colors, zones, logo, smooth=True, lid_only=self._lid_only, key="color")
        else:
            if not self._drag_timer.isActive():
                self._drag_timer.start()

    def _flush_drag_color(self):
        if self._pending_color:
            zones, logo = self._pending_color
            self._pending_color = None
            self.core.post(self.core.set_led_colors, zones, logo, smooth=False, lid_only=self._lid_only, key="color")

    def on_stale(self):
        self.on_telemetry({}, [])

    def on_telemetry(self, pt, hist):
        self.reading = pt, hist
        self.display_readings()

    def display_readings(self):
        pt, history = self.reading
        if self.preview == "offline" or not self.view.connected:
            pt, history = {}, []
        self.cpu.display(pt, history)
        self.gpu.display(pt, history)
        self.show_diagnostic_rpm(pt)

    def on_fx_preview(self, cols):
        if not self.isVisible() or self.stack.currentIndex() != 1 or not self.writable:
            return
        self._refresh_zone_strip(cols)

    def on_fx_status(self, txt):
        self.fx_badge.setText(txt if self.writable else "Lighting unavailable")

    def on_log_line(self, s):
        cur = self.log_box.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertText(s)
        self.log_box.setTextCursor(cur)
        self.log_box.ensureCursorVisible()
