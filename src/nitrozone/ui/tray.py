"""NitroWindow TrayMixin component."""

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from nitrozone.ui import components as w
from nitrozone.modes import FAN_LABELS, POWER_LABELS, TURBO_FAN_NOTE, fan_available


class TrayMixin:
    def _build_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray_menu = QMenu()
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        if self.tray.isSystemTrayAvailable():
            self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            self.bring_to_front()

    def _tray_selection_changed(self, *_):
        # Checkable QActions change immediately, even if a command later fails.
        self._tray_sig = None

    def _rebuild_tray_menu(self):
        c = self.view
        ls = c._ls()
        led = c._led()
        can_change = c.cooling.confirmed and c.cooling.fan != "turbo_fan"
        sig = (
            self.writable, can_change,
            tuple(c.store["profile_order"]),
            c.store.get("active_profile"),
            tuple(c.store["rgb_preset_order"]),
            c.store.get("active_rgb_preset"),
            ls.get("mode"),
            ls.get("fan"),
            bool(led.get("on", True)),
            led.get("fx_mode", "off"),
            (c.charge_state or {}).get("what"),
            c.preferred_charge_window(),
        )
        if sig == self._tray_sig:  # menu would be identical: don't tear it down on every colour-drag tick
            return
        self._tray_sig = sig
        m = self.tray_menu
        for group in m.findChildren(QActionGroup):
            group.deleteLater()
        m.clear()

        act_open = QAction("Open NitroZone", m)
        font = act_open.font()
        font.setBold(True)
        act_open.setFont(font)
        act_open.triggered.connect(self.bring_to_front)
        m.addAction(act_open)

        start = len(m.actions())
        pm = m.addMenu("Global Profiles")
        pm.setEnabled(can_change)
        pg = QActionGroup(pm)
        for nm in c.store["profile_order"]:
            a = QAction(nm, pm, checkable=True)
            a.setChecked(c.store.get("active_profile") == nm)
            a.triggered.connect(lambda _=False, name=nm: self.request(self.core.apply_global_profile, name))
            pg.addAction(a)
            pm.addAction(a)

        rm = m.addMenu("RGB Presets")
        rg = QActionGroup(rm)
        for nm in c.store["rgb_preset_order"]:
            a = QAction(nm, rm, checkable=True)
            a.setChecked(c.store.get("active_rgb_preset") == nm)
            a.triggered.connect(lambda _=False, name=nm: self.request(self.core.apply_rgb_preset, name))
            rg.addAction(a)
            rm.addAction(a)

        m.addSeparator()
        mg = QActionGroup(m)
        for key, label in POWER_LABELS.items():
            a = QAction(f"Mode: {label}", m, checkable=True)
            a.setChecked(ls.get("mode") == key)
            a.setEnabled(can_change)
            a.triggered.connect(lambda _=False, k=key: self.request(self.core.set_power_mode, k))
            mg.addAction(a)
            m.addAction(a)

        m.addSeparator()
        fg = QActionGroup(m)
        if ls.get("fan") == "unknown":
            m.addAction("Fan: Unconfirmed").setEnabled(False)
        for key, name in FAN_LABELS.items():
            if not fan_available(ls.get("mode"), key):
                continue
            a = QAction(f"Fan: {name}", m, checkable=True)
            a.setChecked(ls.get("fan") == key)
            a.triggered.connect(lambda _=False, k=key: self.request(self.core.set_fan_mode, k))
            a.setEnabled(can_change)
            fg.addAction(a)
            m.addAction(a)
        if ls.get("mode") == "perf":
            info = m.addAction("Fan: Turbo fan (Acer only)")
            info.setCheckable(True)
            info.setChecked(ls.get("fan") == "turbo_fan")
            info.setToolTip(TURBO_FAN_NOTE)
            info.setEnabled(False)

        m.addSeparator()
        a_led = QAction("LEDs On", m, checkable=True)
        a_led.setChecked(bool(led.get("on", True)))
        a_led.triggered.connect(lambda: self.request(self.core.toggle_led_power))
        m.addAction(a_led)

        fxm = m.addMenu("Live FX")
        fxg = QActionGroup(fxm)
        for lbl, key in (
            ("Off (Hardware Effect)", "off"),
            ("Music EQ", "music_eq"),
            ("Music Wave", "music_wave"),
            ("Smooth Wave", "smooth_wave"),
            ("Screen Ambilight", "ambient"),
            ("CPU/GPU Temp", "temps"),
            ("Cyberpunk", "cyberpunk"),
        ):
            a = QAction(lbl, fxm, checkable=True)
            a.setChecked(led.get("fx_mode", "off") == key)
            a.triggered.connect(lambda _=False, k=key: self.request(self.core.set_live_fx, k, notify=True))
            fxg.addAction(a)
            fxm.addAction(a)

        m.addSeparator()
        cg = QActionGroup(m)
        ch_w = (c.charge_state or {}).get("what")
        ch_st, ch_sp = c.preferred_charge_window()
        a_lim = QAction(f"Charge Limit ({ch_st}-{ch_sp}%)", m, checkable=True)
        a_lim.setChecked(ch_w == "limit")
        a_lim.triggered.connect(
            lambda _=False, st=ch_st, sp=ch_sp: self.request(self.core.set_charge, "limit", st, sp)
        )
        a_full = QAction("Full Charge (100%)", m, checkable=True)
        a_full.setChecked(ch_w == "full")
        a_full.triggered.connect(lambda: self.request(self.core.set_charge, "full"))
        cg.addAction(a_lim)
        cg.addAction(a_full)
        m.addAction(a_lim)
        m.addAction(a_full)

        m.addSeparator()
        for item in m.actions()[start:]:
            item.setEnabled(self.writable and item.isEnabled())
        for action in m.findChildren(QAction):
            if action.isCheckable():
                action.triggered.connect(self._tray_selection_changed)
        a_quit = QAction("Quit", m)
        a_quit.triggered.connect(self.quit_app)
        m.addAction(a_quit)

        mode = ls.get("mode", "ent")
        if mode != self._last_tray_mode:
            self._last_tray_mode = mode
            icon = w.make_tray_icon(mode)
            self.tray.setIcon(icon)
            self.setWindowIcon(icon)
        label = POWER_LABELS.get(mode, "Unconfirmed")
        fan = FAN_LABELS.get(ls.get("fan"), "Unconfirmed")
        self.tray.setToolTip(f"NitroZone ({label} · {fan})" + (" • DEMO" if self.core.demo else ""))
