"""NitroWindow LightingPageMixin component."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

import nitroctl as n
from nitrozone.ui import components as w


class LightingPageMixin:
    def _build_led_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 8, 16, 16)
        lay.setSpacing(12)

        self.fx_badge = QLabel("Hardware: Static")
        self.fx_badge.setObjectName("badge")
        self.fx_badge.setStyleSheet("color: #00d4ff;")
        mc, ml = w.make_card("Lighting Power & Independent RGB Presets", right_widget=self.fx_badge)

        mr1 = QHBoxLayout()
        mr1.setSpacing(14)
        self.btn_led_power = QPushButton("LEDs: ON")
        self.btn_led_power.setFixedWidth(112)
        self.btn_led_power.clicked.connect(lambda: self.request(self.core.toggle_led_power, notify=False))
        self.sw_wb = w.ToggleSwitch("True White Calibration")
        self.sw_wb.toggled.connect(lambda v: self._upd_led("white_balance", v))
        self.sw_fade = w.ToggleSwitch("Smooth Color Fade")
        self.sw_fade.toggled.connect(lambda v: self._upd_led("smooth_fade", v))
        ilbl = QLabel("Laptop Kbd Idle Dim:")
        ilbl.setObjectName("muted")
        self.cb_idle_dim = QComboBox()
        for val, lbl in (
            (0, "Off"),
            (30, "30 sec"),
            (60, "1 min"),
            (180, "3 min"),
            (300, "5 min"),
            (600, "10 min"),
            (900, "15 min"),
        ):
            self.cb_idle_dim.addItem(lbl, val)
        self.cb_idle_dim.currentIndexChanged.connect(
            lambda: self._upd_setting("idle_dim_secs", int(self.cb_idle_dim.currentData()))
        )
        mr1.addWidget(self.btn_led_power)
        mr1.addWidget(self.sw_wb)
        mr1.addWidget(self.sw_fade)
        mr1.addWidget(ilbl)
        mr1.addWidget(self.cb_idle_dim)
        mr1.addStretch(1)
        ml.addLayout(mr1)

        mr2 = QHBoxLayout()
        mr2.setSpacing(6)
        rlbl = QLabel("RGB Presets:")
        rlbl.setObjectName("muted")
        mr2.addWidget(rlbl)
        self.rgb_preset_layout = QHBoxLayout()
        self.rgb_preset_layout.setSpacing(5)
        mr2.addLayout(self.rgb_preset_layout)
        self.rgb_preset_btns = {}

        for txt, fn in (
            ("Save", lambda: self.request(self.core.save_rgb_preset)),
            ("+ New", self.new_rgb_dialog),
            ("Rename", self.rename_rgb_dialog),
            ("Delete", lambda: self.request(self.core.delete_rgb_preset)),
        ):
            b = QPushButton(txt)
            b.setProperty("size", "sm")
            b.clicked.connect(fn)
            mr2.addWidget(b)
        mr2.addStretch(1)
        ml.addLayout(mr2)
        lay.addWidget(mc)

        z_tools = QWidget()
        ztl = QHBoxLayout(z_tools)
        ztl.setContentsMargins(0, 0, 0, 0)
        ztl.setSpacing(6)
        self.btn_sel_all = QPushButton("Select All")
        self.btn_sel_all.setProperty("size", "sm")
        self.btn_sel_all.clicked.connect(self.select_all_zones)
        btn_solo = QPushButton("Single (Zone 1)")
        btn_solo.setProperty("size", "sm")
        btn_solo.clicked.connect(self.select_solo_zone)
        ztl.addWidget(self.btn_sel_all)
        ztl.addWidget(btn_solo)

        zc, zl = w.make_card("Zones & Back Logo — Click Any Combination to Edit Together", right_widget=z_tools)
        zrow = QHBoxLayout()
        zrow.setSpacing(8)
        self.zone_tiles = {}
        for key, title, sub in (
            (0, "Zone 1", "Sub"),
            (1, "Zone 2", "Bass"),
            (2, "Zone 3", "Mids"),
            (3, "Zone 4", "Highs"),
            ("logo", "Back Logo", "Lid"),
        ):
            t = w.ZoneTile(title, sub)
            t.clicked.connect(lambda _=False, k=key: self.toggle_zone(k))
            zrow.addWidget(t, 1)
            self.zone_tiles[key] = t
        zl.addLayout(zrow)
        lay.addWidget(zc)

        mid = QHBoxLayout()
        mid.setSpacing(12)

        pc, pl = w.make_card("Color Studio")
        self.picker = w.ColorStudio()
        self.picker.colorPicked.connect(self.on_color_picked)
        pl.addWidget(self.picker)
        mid.addWidget(pc, 11)

        ec, el = w.make_card("Hardware Effects")
        hw_grid = QGridLayout()
        hw_grid.setSpacing(6)
        self.hw_eff_btns = {}
        for idx, eff in enumerate(n.EFFECTS.keys()):
            b = QPushButton(eff.title())
            b.setProperty("size", "sm")
            b.clicked.connect(lambda _=False, e=eff: self.request(self.core.set_hw_effect, e))
            hw_grid.addWidget(b, idx // 4, idx % 4)
            self.hw_eff_btns[eff] = b
        el.addLayout(hw_grid)

        el.addSpacing(8)
        fx_hdr = QHBoxLayout()
        d2 = QLabel("●")
        d2.setStyleSheet("color: #ff2a6d; font-size: 9px;")
        l2 = QLabel("LIVE FX (MUSIC / SCREEN / TEMPS)")
        l2.setObjectName("cardTitle")
        fx_hdr.addWidget(d2)
        fx_hdr.addWidget(l2)
        fx_hdr.addStretch(1)
        el.addLayout(fx_hdr)

        fx_grid = QGridLayout()
        fx_grid.setSpacing(6)
        self.fx_btns = {}
        for idx, (lbl, fid) in enumerate(
            [
                ("Music EQ", "music_eq"),
                ("Music Wave", "music_wave"),
                ("Ambilight", "ambient"),
                ("Temp RGB", "temps"),
                ("Smooth Wave", "smooth_wave"),
                ("Cyberpunk", "cyberpunk"),
            ]
        ):
            b = QPushButton(lbl)
            b.setProperty("size", "sm")
            b.clicked.connect(lambda _=False, m=fid: self.request(self.core.set_live_fx, m))
            fx_grid.addWidget(b, idx // 3, idx % 3)
            self.fx_btns[fid] = b
        el.addLayout(fx_grid)
        el.addStretch(1)
        mid.addWidget(ec, 9)
        lay.addLayout(mid)

        slc, sll = w.make_card("Brightness, Speed, Smoothness (FPS) & Music Sensitivity")
        sl_row = QHBoxLayout()
        sl_row.setSpacing(16)

        def mk_slider(name, lo, hi, tint, color, on_val):
            col = QVBoxLayout()
            col.setSpacing(5)
            h = QHBoxLayout()
            ln = QLabel(name)
            ln.setObjectName("muted")
            lv = QLabel("")
            lv.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 11px;")
            h.addWidget(ln)
            h.addStretch(1)
            h.addWidget(lv)
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            if tint:
                s.setProperty("tint", tint)
            s.valueChanged.connect(on_val)
            col.addLayout(h)
            col.addWidget(s)
            sl_row.addLayout(col, 1)
            return s, lv

        self.sl_br, self.lbl_br = mk_slider(
            "Brightness", 0, 4, "", "#00d4ff", lambda v: self._on_slider("brightness", v)
        )
        self.sl_sp, self.lbl_sp = mk_slider(
            "HW Effect Speed", 1, 4, "", "#00d4ff", lambda v: self._on_slider("speed", v)
        )
        self.sl_fps, self.lbl_fps = mk_slider(
            "FX Smoothness", 4, 15, "green", "#22c55e", lambda v: self._on_slider("fx_fps", v)
        )
        self.sl_sens, self.lbl_sens = mk_slider(
            "Music Sensitivity", 5, 35, "nitro", "#ff2a6d", lambda v: self._on_slider("sens", v / 10.0)
        )
        sll.addLayout(sl_row)
        lay.addWidget(slc)
        lay.addStretch(1)
        return page
