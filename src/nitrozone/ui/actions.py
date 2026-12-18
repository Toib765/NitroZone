"""NitroWindow WindowActionsMixin component."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QInputDialog, QMessageBox


class WindowActionsMixin:
    def request(self, action, *args, **kwargs):
        if self._pending_color:
            self._drag_timer.stop()
            self._flush_drag_color()
        self.core.post(action, *args, **kwargs)

    def show_notice(self, title, text):
        if not self.core.quitting:
            QMessageBox.warning(self, title, text)

    def on_stale(self):
        self.hdr_tele.setText("Waiting for telemetry…")
        self.lbl_g_temp.setText("Unavailable")
        self.lbl_g_fan.setText("Unavailable")

    def _upd_setting(self, key, val):
        if not self._syncing_ui:
            self.request(self.core.update_setting, key, val)

    def _upd_led(self, key, val):
        if not self._syncing_ui:
            self.request(self.core.update_led_param, key, val, key=("slider", key))

    def _on_slider(self, key, val):
        self._refresh_slider_labels()
        if not self._syncing_ui:
            self.request(self.core.update_led_param, key, val, key=("slider", key))

    def on_fan_click(self, fan):
        self.request(self.core.set_fan_mode, fan)

    def on_charge_limit(self):
        self.request(
            self.core.set_charge, "limit", int(self.cb_ch_start.currentText()), int(self.cb_ch_stop.currentText())
        )

    def on_charge_full(self):
        self.request(self.core.set_charge, "full")

    def confirm_mux(self, target):
        if self.view.pending_mux == target:
            return
        label = "Discrete GPU Only" if target == "discrete" else "MSHybrid"
        message = (
            "This is a simulation. No device settings will change."
            if self.core.demo
            else "Restart Windows manually when you are ready. NitroZone will leave your apps open."
        )
        res = QMessageBox.question(
            self,
            "Change GPU mode",
            f"Select {label} for the next restart?\n\n{message}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if res == QMessageBox.StandardButton.Yes:
            self.request(self.core.switch_gpu_mux, target)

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
        vis = not self.log_box.isVisible()
        self.log_box.setVisible(vis)
        self.btn_log_clear.setVisible(vis)
        self.btn_log_toggle.setText("Hide Activity Log ▾" if vis else "Show Activity Log ▸")
        if vis:
            self.log_box.moveCursor(QTextCursor.MoveOperation.End)
            self.log_box.ensureCursorVisible()
            QTimer.singleShot(
                30,
                lambda: self.perf_scroll.verticalScrollBar().setValue(self.perf_scroll.verticalScrollBar().maximum()),
            )

    def clear_log(self):
        self.core.logger.clear()
        self.log_box.clear()

    def toggle_zone(self, key):
        if key in self.selected_zones:
            if len(self.selected_zones) > 1:
                self.selected_zones.remove(key)
        else:
            self.selected_zones.add(key)
        led = self.view._led()
        if key in self.selected_zones:
            hx = led["logo"] if key == "logo" else led["zones"][key]
            self.picker.set_hex(hx, notify=False)
        self._refresh_zone_strip()

    def select_all_zones(self):
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self.picker.set_hex(self.view._led()["zones"][0], notify=False)
        self._refresh_zone_strip()

    def select_solo_zone(self):
        self.selected_zones = {0}
        self.picker.set_hex(self.view._led()["zones"][0], notify=False)
        self._refresh_zone_strip()

    def on_color_picked(self, hx, smooth):
        led = self.view._led()
        previous, logo = self._pending_color or (led["zones"], led["logo"])
        zones = list(previous)
        clean = hx.lstrip("#").lower()
        for z in self.selected_zones:
            if z == "logo":
                logo = clean
            else:
                zones[z] = clean
        self._pending_color = (zones, logo)
        self._refresh_zone_strip()
        if smooth:
            self._drag_timer.stop()
            self._pending_color = None
            self.core.post(self.core.set_led_colors, zones, logo, smooth=True, key="color")
        else:
            if not self._drag_timer.isActive():
                self._drag_timer.start()

    def _flush_drag_color(self):
        if self._pending_color:
            zones, logo = self._pending_color
            self._pending_color = None
            self.core.post(self.core.set_led_colors, zones, logo, smooth=False, key="color")

    def on_telemetry(self, pt, hist):
        def label(key):
            if key in pt.get("suspect", ()):
                return f"raw {pt[key]}?"
            return "Sleep" if pt[key] is None else f"{pt[key]}°C"

        cpu, gpu = label("cpu"), label("gpu")
        self.hdr_tele.setText(f"CPU {cpu}  |  GPU {gpu}  |  Fans {pt['fan1']} / {pt['fan2']} RPM")
        self.lbl_g_temp.setText(f"CPU {cpu}  •  GPU {gpu}")
        self.hdr_tele.setToolTip("Unverified raw sensor value. Check Acer Control Center." if pt.get("suspect") else "")
        self.lbl_g_fan.setText(f"CPU {pt['fan1']} RPM  •  GPU {pt['fan2']} RPM")
        self.temp_chart.set_history(hist)
        self.fan_chart.set_history(hist)

    def on_fx_preview(self, cols):
        if not self.isVisible() or self.stack.currentIndex() != 1:
            return
        if self.view._led().get("fx_mode", "off") == "off":
            return
        for key, hx in zip((0, 1, 2, 3, "logo"), cols):
            self.zone_tiles[key].set_visual(hx)

    def on_fx_status(self, txt):
        self.fx_badge.setText(txt)

    def on_log_line(self, s):
        cur = self.log_box.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertText(s)
        self.log_box.setTextCursor(cur)
        self.log_box.ensureCursorVisible()
