"""NitroWindow WindowRefreshMixin component."""

from PySide6.QtWidgets import QPushButton

from nitrozone.ui import components as w


class WindowRefreshMixin:
    def _refresh_slider_labels(self):
        self.lbl_br.setText(f"{self.sl_br.value()} / 4")
        self.lbl_sp.setText(f"{self.sl_sp.value()} / 4")
        fps = self.sl_fps.value()
        tag = "Low CPU" if fps <= 6 else ("Balanced" if fps <= 10 else "Ultra Smooth")
        self.lbl_fps.setText(f"{fps} FPS ({tag})")
        self.lbl_sens.setText(f"{self.sl_sens.value() / 10.0:.1f}x")

    def _refresh_zone_strip(self):
        led = self.view._led()
        zones, logo = self._pending_color or (led["zones"], led["logo"])
        for key in (0, 1, 2, 3, "logo"):
            hx = logo if key == "logo" else zones[key]
            self.zone_tiles[key].set_visual(hx, selected=(key in self.selected_zones))
        w.set_accent(self.btn_sel_all, "cyan" if len(self.selected_zones) == 5 else "")

    def _rebuild_pills(self, layout, mapping, order, active_name, on_click):
        sig = (tuple(order), active_name)
        if mapping and self._pill_sig.get(id(layout)) == sig:  # nothing changed: keep the existing buttons
            return
        self._pill_sig[id(layout)] = sig
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        mapping.clear()
        for nm in order:
            b = QPushButton(nm)
            b.setProperty("size", "sm")
            w.set_accent(b, "cyan" if nm == active_name else "")
            b.clicked.connect(lambda _=False, name=nm: on_click(name))
            layout.addWidget(b)
            mapping[nm] = b

    def refresh_all(self):
        self._syncing_ui = True
        try:
            self.view = c = self.core.view
            st = c.store
            ls = c._ls()
            led = c._led()
            cfg = st["settings"]

            connected = c.connected
            self.conn_dot.setStyleSheet(f"color: {'#22c55e' if connected else '#ff2a6d'}; font-size: 10px;")
            status = (
                "Simulated device" if self.core.demo else ("Driver ready" if connected else "BIOS driver not ready")
            )
            self.conn_dot.setToolTip(c.connection_error or status)
            for button in [
                *self.mode_btns.values(),
                *self.fan_btns.values(),
                self.btn_ch_lim,
                self.btn_ch_full,
                self.btn_mux_disc,
                self.btn_mux_hyb,
                self.btn_win_lock,
                self.btn_fn_lock,
                self.btn_swap_fn,
                self.btn_camera,
                self.sw_boot_led,
                self.sw_quiet_hz,
                self.btn_led_power,
                *self.hw_eff_btns.values(),
                *self.fx_btns.values(),
            ]:
                button.setEnabled(connected)

            self._rebuild_pills(
                self.prof_layout,
                self.prof_btns,
                st["profile_order"],
                st.get("active_profile"),
                lambda name: self.request(self.core.apply_global_profile, name, key="global-profile"),
            )
            self._rebuild_pills(
                self.rgb_preset_layout,
                self.rgb_preset_btns,
                st["rgb_preset_order"],
                st.get("active_rgb_preset"),
                lambda name: self.request(self.core.apply_rgb_preset, name, key="rgb-preset"),
            )

            mode_acc = {"quiet": "green", "ent": "cyan", "perf": "amber", "turbo": "nitro"}
            for b in self.hz_btns.values():
                b.setEnabled(connected)
            for k, b in self.mode_btns.items():
                w.set_accent(b, mode_acc[k] if ls.get("mode") == k else "")
            for k, b in self.fan_btns.items():
                w.set_accent(b, "cyan" if ls.get("fan") == k else "")

            self.fan_btns["noiseless"].setEnabled(connected and ls["mode"] == "ent")
            self.fan_btns["custom"].setEnabled(connected and ls["mode"] in ("ent", "perf"))
            self.fan_state.setText("Unconfirmed" if ls["fan"] == "unknown" else "")

            ch = c.charge_state
            pref_st, pref_sp = c.preferred_charge_window()
            choice = (ch and ch.get("what"), pref_st, pref_sp)
            if choice != getattr(self, "_charge_choice", None):
                self._charge_choice = choice
                for combo, number in ((self.cb_ch_start, pref_st), (self.cb_ch_stop, pref_sp)):
                    if combo.findText(str(number)) < 0:
                        combo.addItem(str(number))
                    combo.setCurrentText(str(number))
            if ch is None or not connected:
                self.charge_badge.setText("BIOS NOT READY")
                self.charge_badge.setStyleSheet("color: #94a3b8;")
                w.set_accent(self.btn_ch_lim, "")
                w.set_accent(self.btn_ch_full, "")
            else:
                is_lim = ch.get("what") == "limit"
                if is_lim:
                    self.charge_badge.setText(f"LIMIT ON: {ch.get('start', pref_st)}% – {ch.get('stop', pref_sp)}%")
                    self.charge_badge.setStyleSheet("color: #22c55e;")
                else:
                    self.charge_badge.setText("FULL CHARGE (100%)")
                    self.charge_badge.setStyleSheet("color: #f59e0b;")
                w.set_accent(self.btn_ch_lim, "green" if is_lim else "")
                w.set_accent(self.btn_ch_full, "amber" if not is_lim else "")

            pending = {"discrete": "Discrete", "mshybrid": "Hybrid"}.get(c.pending_mux)
            self.mux_lbl.setText(f"{pending} pending restart" if pending else "GPU mode (estimate)")
            w.set_accent(self.btn_mux_disc, "nitro" if c.gpu_mux == "discrete" else "")
            w.set_accent(self.btn_mux_hyb, "cyan" if c.gpu_mux == "mshybrid" else "")
            for hz, b in self.hz_btns.items():
                w.set_accent(b, "cyan" if hz == c.cur_hz else "")

            kl = c.kbd_locks
            self.btn_win_lock.setText(f"Win-Key Lock: {'ON' if kl['win_lock'] else 'OFF'}")
            w.set_accent(self.btn_win_lock, "amber" if kl["win_lock"] else "")
            self.btn_fn_lock.setText(f"Fn-Key Lock: {'ON' if kl['fn_lock'] else 'OFF'}")
            w.set_accent(self.btn_fn_lock, "cyan" if kl["fn_lock"] else "")
            self.btn_swap_fn.setText(f"Swap Win-Fn: {'ON' if kl['swap_win_fn'] else 'OFF'}")
            w.set_accent(self.btn_swap_fn, "amber" if kl["swap_win_fn"] else "")
            self.btn_camera.setText(f"Camera: {'ON' if c.camera_on else 'OFF'}")
            w.set_accent(self.btn_camera, "green" if c.camera_on else "")

            self.sw_autostart.setChecked(bool(c.autostart_on))
            self.sw_block_cc.setChecked(bool(cfg.get("block_cc", True)))
            self.sw_wake.setChecked(bool(cfg.get("reapply_on_wake", False)))
            self.sw_boot_led.setChecked(bool(cfg.get("boot_led", True)))
            self.sw_toast.setChecked(bool(cfg.get("toast_osd", True)))
            self.sw_auto_pow.setChecked(bool(cfg.get("auto_power", False)))
            self.sw_quiet_hz.setChecked(bool(c.quiet_hz))
            idx_ac = self.cb_ac_mode.findData(cfg.get("ac_mode", "ent"))
            if idx_ac >= 0:
                self.cb_ac_mode.setCurrentIndex(idx_ac)
            idx_bat = self.cb_bat_mode.findData(cfg.get("battery_mode", "quiet"))
            if idx_bat >= 0:
                self.cb_bat_mode.setCurrentIndex(idx_bat)
            idx_dim = self.cb_idle_dim.findData(int(cfg.get("idle_dim_secs", 0)))
            if idx_dim >= 0:
                self.cb_idle_dim.setCurrentIndex(idx_dim)

            led_on = bool(led.get("on", True))
            self.btn_led_power.setText("LEDs: ON" if led_on else "LEDs: OFF")
            w.set_accent(self.btn_led_power, "green" if led_on else "dangerOff")
            self.sw_wb.setChecked(bool(led.get("white_balance", True)))
            self.sw_fade.setChecked(bool(led.get("smooth_fade", True)))

            fx_m = led.get("fx_mode", "off")
            self.fx_badge.setText(c.fx_status)
            self.fx_badge.setStyleSheet(f"color: {'#ff2a6d' if (led_on and fx_m != 'off') else '#00d4ff'};")

            for eff, b in self.hw_eff_btns.items():
                w.set_accent(b, "cyan" if (led_on and fx_m == "off" and eff == led.get("effect")) else "")
            for fid, b in self.fx_btns.items():
                w.set_accent(b, "nitro" if (led_on and fid == fx_m) else "")

            for slider, value in (
                (self.sl_br, led["brightness"]),
                (self.sl_sp, led["speed"]),
                (self.sl_fps, led["fx_fps"]),
                (self.sl_sens, round(led["sens"] * 10)),
            ):
                if not slider.isSliderDown():
                    slider.setValue(int(value))
            self._refresh_slider_labels()
            self._refresh_zone_strip()

            first_z = next(iter(self.selected_zones), 0)
            target = (led["logo"] if first_z == "logo" else led["zones"][first_z]).lstrip("#").lower()
            if (
                not self._pending_color and self.picker.current_hex() != "#" + target
            ):  # equal -> skip: set_hex re-derives HSV from 8-bit RGB and nudges the cursor
                self.picker.set_hex(target, notify=False)
            self._rebuild_tray_menu()
        finally:
            self._syncing_ui = False
