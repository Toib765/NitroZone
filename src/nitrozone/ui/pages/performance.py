"""NitroWindow PerformancePageMixin component."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

import nitroctl as n
from nitrozone.ui import components as w


class PerformancePageMixin:
    def _build_perf_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 8, 16, 16)
        lay.setSpacing(12)

        r1 = QHBoxLayout()
        r1.setSpacing(12)

        p_card, p_lay = w.make_card("Power Mode")
        p_row = QHBoxLayout()
        p_row.setSpacing(7)
        self.mode_btns = {}
        for txt, key in (("Quiet", "quiet"), ("Entertainment", "ent"), ("Performance", "perf"), ("Turbo", "turbo")):
            b = QPushButton(txt)
            b.clicked.connect(lambda _=False, m=key: self.request(self.core.set_power_mode, m))
            p_row.addWidget(b, 1)
            self.mode_btns[key] = b
        p_lay.addLayout(p_row)
        r1.addWidget(p_card, 1)

        self.fan_state = QLabel("")
        self.fan_state.setStyleSheet("color: #fbbf24;")
        f_card, f_lay = w.make_card("Fan Control", right_widget=self.fan_state)
        f_row = QHBoxLayout()
        f_row.setSpacing(7)
        self.fan_btns = {}
        for txt, key in (("Auto", "auto"), ("Maximum", "max"), ("Noiseless", "noiseless"), ("Custom", "custom")):
            b = QPushButton(txt)
            b.clicked.connect(lambda _=False, f=key: self.on_fan_click(f))
            f_row.addWidget(b, 1)
            self.fan_btns[key] = b
        f_lay.addLayout(f_row)
        r1.addWidget(f_card, 1)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setSpacing(12)

        self.lbl_g_temp = QLabel("CPU --°C  •  GPU --°C")
        self.lbl_g_temp.setStyleSheet("font-size: 11px; font-weight: 700; color: #00d4ff;")
        tc, tl = w.make_card("Thermals (Last 60s)", right_widget=self.lbl_g_temp)
        self.temp_chart = w.SparklineChart(
            [
                ("cpu", "#00d4ff", QColor(0, 212, 255, 65)),
                ("gpu", "#ff2a6d", QColor(255, 42, 109, 60)),
            ],
            25,
            100,
        )
        tl.addWidget(self.temp_chart)
        r2.addWidget(tc, 1)

        self.lbl_g_fan = QLabel("CPU -- RPM  •  GPU -- RPM")
        self.lbl_g_fan.setStyleSheet("font-size: 11px; font-weight: 700; color: #22c55e;")
        fc, fl = w.make_card("Fan Speeds (Last 60s)", bullet_color="#22c55e", right_widget=self.lbl_g_fan)
        self.fan_chart = w.SparklineChart(
            [
                ("fan1", "#22c55e", QColor(34, 197, 94, 60)),
                ("fan2", "#f59e0b", QColor(245, 158, 11, 55)),
            ],
            0,
            5600,
        )
        fl.addWidget(self.fan_chart)
        r2.addWidget(fc, 1)
        lay.addLayout(r2)

        cc, cl = w.make_card(
            "Battery charge limit (simulated)" if self.core.demo else "Battery charge limit (manual BIOS setting)"
        )
        crow = QHBoxLayout()
        crow.setSpacing(8)
        self.charge_badge = QLabel("BIOS NOT READY")
        self.charge_badge.setObjectName("badge")
        self.cb_ch_start = QComboBox()
        self.cb_ch_start.addItems([str(x) for x in n.CHARGE_START_OPTIONS])
        self.cb_ch_stop = QComboBox()
        self.cb_ch_stop.addItems(["60", "70", "80", "90", "100"])
        self.btn_ch_lim = QPushButton("Apply Limit")
        self.btn_ch_lim.clicked.connect(self.on_charge_limit)
        self.btn_ch_full = QPushButton("Full Charge (100%)")
        self.btn_ch_full.clicked.connect(self.on_charge_full)
        btn_ch_read = QPushButton("Read Demo" if self.core.demo else "Read Hardware")
        btn_ch_read.setProperty("size", "sm")
        btn_ch_read.clicked.connect(lambda: self.request(self.core.read_charge_hw))

        crow.addWidget(self.charge_badge)
        l1 = QLabel("Start below")
        l1.setObjectName("muted")
        l2 = QLabel("Stop at")
        l2.setObjectName("muted")
        crow.addWidget(l1)
        crow.addWidget(self.cb_ch_start)
        crow.addWidget(l2)
        crow.addWidget(self.cb_ch_stop)
        crow.addWidget(self.btn_ch_lim)
        crow.addWidget(self.btn_ch_full)
        crow.addStretch(1)
        crow.addWidget(btn_ch_read)
        cl.addLayout(crow)
        lay.addWidget(cc)

        hc, hl = w.make_card("Hardware Switches")
        mux_row = QHBoxLayout()
        mux_row.setSpacing(8)
        self.mux_lbl = QLabel("GPU mode (estimate)")
        self.mux_lbl.setStyleSheet("font-weight: 600;")
        self.btn_mux_disc = QPushButton("Discrete GPU Only")
        self.btn_mux_disc.clicked.connect(lambda: self.confirm_mux("discrete"))
        self.btn_mux_hyb = QPushButton("MSHybrid (iGPU + RTX)")
        self.btn_mux_hyb.clicked.connect(lambda: self.confirm_mux("mshybrid"))
        mux_row.addWidget(self.mux_lbl)
        mux_row.addWidget(self.btn_mux_disc)
        mux_row.addWidget(self.btn_mux_hyb)
        mux_row.addStretch(1)

        hz_lbl = QLabel("Refresh:")
        hz_lbl.setObjectName("muted")
        mux_row.addWidget(hz_lbl)
        self.hz_btns = {}
        display_rates = [r for r in self.core.avail_hz if r in (60, 120, 144, 165, 240)] or self.core.avail_hz[:2]
        for r in display_rates:
            b = QPushButton(f"{r} Hz")
            b.setProperty("size", "sm")
            b.clicked.connect(lambda _=False, hz=r: self.request(self.core.set_refresh, hz))
            mux_row.addWidget(b)
            self.hz_btns[r] = b
        hl.addLayout(mux_row)

        tog_row = QHBoxLayout()
        tog_row.setSpacing(8)
        self.btn_win_lock = QPushButton("Win-Key Lock: OFF")
        self.btn_win_lock.clicked.connect(lambda: self.request(self.core.toggle_kbd_lock, "win_lock"))
        self.btn_fn_lock = QPushButton("Fn-Key Lock: ON")
        self.btn_fn_lock.clicked.connect(lambda: self.request(self.core.toggle_kbd_lock, "fn_lock"))
        self.btn_swap_fn = QPushButton("Swap Win-Fn: OFF")
        self.btn_swap_fn.clicked.connect(lambda: self.request(self.core.toggle_kbd_lock, "swap_win_fn"))
        self.btn_camera = QPushButton("Camera: ON")
        self.btn_camera.clicked.connect(lambda: self.request(self.core.toggle_camera))
        for b in (self.btn_win_lock, self.btn_fn_lock, self.btn_swap_fn, self.btn_camera):
            tog_row.addWidget(b)
        tog_row.addStretch(1)
        hl.addLayout(tog_row)
        lay.addWidget(hc)

        sc, sl = w.make_card("App Settings & Automation")
        sr1 = QHBoxLayout()
        sr1.setSpacing(16)
        self.sw_autostart = w.ToggleSwitch("Autostart (3s boot)")
        self.sw_block_cc = w.ToggleSwitch("Keep Acer CC closed")
        self.sw_wake = w.ToggleSwitch("Re-apply after sleep")
        self.sw_boot_led = w.ToggleSwitch("Boot LED effect")
        self.sw_toast = w.ToggleSwitch("On-screen Toast OSD")
        self.sw_autostart.toggled.connect(lambda v: self._upd_setting("autostart", v))
        self.sw_block_cc.toggled.connect(lambda v: self._upd_setting("block_cc", v))
        self.sw_wake.toggled.connect(lambda v: self._upd_setting("reapply_on_wake", v))
        self.sw_boot_led.toggled.connect(lambda v: self._upd_setting("boot_led", v))
        self.sw_toast.toggled.connect(lambda v: self._upd_setting("toast_osd", v))
        for s in (self.sw_autostart, self.sw_block_cc, self.sw_wake, self.sw_boot_led, self.sw_toast):
            sr1.addWidget(s)
        sr1.addStretch(1)
        sl.addLayout(sr1)

        sr2 = QHBoxLayout()
        sr2.setSpacing(10)
        self.sw_auto_pow = w.ToggleSwitch("Auto-switch AC/Battery")
        self.sw_auto_pow.toggled.connect(lambda v: self._upd_setting("auto_power", v))
        self.cb_ac_mode = QComboBox()
        self.cb_bat_mode = QComboBox()
        for m in n.ALL_MODES:
            self.cb_ac_mode.addItem(m.title(), m)
            self.cb_bat_mode.addItem(m.title(), m)
        self.cb_ac_mode.currentIndexChanged.connect(lambda: self._upd_setting("ac_mode", self.cb_ac_mode.currentData()))
        self.cb_bat_mode.currentIndexChanged.connect(
            lambda: self._upd_setting("battery_mode", self.cb_bat_mode.currentData())
        )
        self.sw_quiet_hz = w.ToggleSwitch("Quiet 60Hz on battery (Acer FnKey)")
        self.sw_quiet_hz.toggled.connect(lambda v: self._upd_setting("quiet_hz", v))

        sr2.addWidget(self.sw_auto_pow)
        la = QLabel("AC:")
        la.setObjectName("muted")
        lb = QLabel("Battery:")
        lb.setObjectName("muted")
        sr2.addWidget(la)
        sr2.addWidget(self.cb_ac_mode)
        sr2.addWidget(lb)
        sr2.addWidget(self.cb_bat_mode)
        sr2.addSpacing(8)
        sr2.addWidget(self.sw_quiet_hz)
        sr2.addStretch(1)
        sl.addLayout(sr2)
        lay.addWidget(sc)

        log_row = QHBoxLayout()
        log_row.setSpacing(8)
        self.btn_log_toggle = QPushButton("Show Activity Log ▸")
        self.btn_log_toggle.setProperty("size", "sm")
        self.btn_log_toggle.clicked.connect(self.toggle_log)
        self.btn_log_clear = QPushButton("Clear Log")
        self.btn_log_clear.setProperty("size", "sm")
        self.btn_log_clear.setVisible(False)
        self.btn_log_clear.clicked.connect(self.clear_log)
        log_row.addWidget(self.btn_log_toggle)
        log_row.addWidget(self.btn_log_clear)
        log_row.addStretch(1)
        lay.addLayout(log_row)

        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("logBox")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(400)
        self.log_box.setMinimumHeight(140)
        self.log_box.setVisible(False)
        lay.addWidget(self.log_box)
        lay.addStretch(1)
        return page
