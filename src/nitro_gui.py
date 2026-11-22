r"""
nitro_gui.py - Nitro Control v2.1
- Fixed live telemetry & Live FX preview in maximized ("zoomed") mode
- Modern SV Color Square + Hue Bar + RGB sliders/entries + Hex
- Multi-zone selection (toggle any 1, 2, 3, or 4 zones + Logo)
- Independent RGB Presets (separate from Global Profiles)
- Adjustable Live FX Smoothness (4..15 FPS) slider
"""
import argparse
import colorsys
import os
import queue
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from PIL import Image

import nitroctl as n

# Refined dark aesthetic palette
BG = "#0f1219"
CARD = "#171c27"
CARD_ALT = "#1d2433"
BTN = "#252d3f"
BTN_HOVER = "#323d54"
FG = "#f1f5f9"
MUTED = "#94a3b8"
BORDER = "#2a3449"
ACCENT = "#00d4ff"
NITRO = "#ff2a6d"
GREEN = "#22c55e"
AMBER = "#f59e0b"

RESAMPLE_BILINEAR = getattr(Image, "Resampling", Image).BILINEAR

SWATCHES = [
    ("True White", "#ffffff"),
    ("Warm White", "#ffd8a8"),
    ("Nitro Red", "#ff1744"),
    ("Cyber Pink", "#ff0080"),
    ("Electric Cyan", "#00d4ff"),
    ("Royal Blue", "#2563eb"),
    ("Neon Purple", "#a855f7"),
    ("Emerald", "#10b981"),
    ("Amber", "#f59e0b"),
    ("Sunset Orange", "#ff5500"),
]


class LogOut:
    """Thread-safe stdout -> collapsible Text log."""
    def __init__(self, widget, is_visible_fn):
        self.w = widget
        self.is_visible = is_visible_fn
        self.q = queue.Queue()
        self._pump()

    def write(self, s):
        self.q.put(s)

    def flush(self):
        pass

    def _pump(self):
        chunk = []
        try:
            while True:
                chunk.append(self.q.get_nowait())
        except queue.Empty:
            pass
        if chunk:
            self.w.configure(state="normal")
            self.w.insert("end", "".join(chunk))
            if int(self.w.index("end-1c").split(".")[0]) > 800:
                self.w.delete("1.0", "400.0")
            self.w.see("end")
            self.w.configure(state="disabled")
        delay = 250 if self.is_visible() else 2000
        self.w.after(delay, self._pump)


class RoundedCard(tk.Frame):
    """Elevated dark card with subtle rounded-style accent header bar."""
    def __init__(self, parent, title, padx=14, pady=10, pack_kw=None):
        super().__init__(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=padx, pady=pady)
        if pack_kw is not None:
            self.pack(**pack_kw)
        hdr = tk.Frame(self, bg=CARD)
        hdr.pack(fill="x", pady=(0, 7))
        tk.Label(hdr, text="●", bg=CARD, fg=ACCENT, font=("Segoe UI", 7)).pack(side="left", padx=(0, 5))
        tk.Label(hdr, text=title, bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left")
        self.header = hdr


class ColorStudioPicker(tk.Frame):
    """
    Modern Photoshop/Razer-style picker:
    - Large smooth Saturation-Brightness square + vertical Rainbow Hue bar
    - Direct R / G / B (0-255) sliders + numeric entry boxes + Hex input + Swatches
    """
    def __init__(self, parent, on_change, sq_size=186):
        super().__init__(parent, bg=CARD)
        self.on_change = on_change
        self.sq_size = sq_size
        self.hue_w = 22
        self.h = 0.55
        self.s = 1.0
        self.v = 1.0
        self._syncing = False

        # Left: SV Square + Hue Strip
        left = tk.Frame(self, bg=CARD)
        left.pack(side="left", padx=(0, 14), anchor="n")

        self.sv_canvas = tk.Canvas(
            left, width=sq_size, height=sq_size, bg=CARD,
            highlightbackground=BORDER, highlightthickness=1, cursor="crosshair",
        )
        self.sv_canvas.pack(side="left", padx=(0, 8))
        self._sv_img = None
        self._sv_img_id = self.sv_canvas.create_image(0, 0, anchor="nw")
        self._sv_ring_out = self.sv_canvas.create_oval(0, 0, 0, 0, outline="#ffffff", width=2)
        self._sv_ring_in = self.sv_canvas.create_oval(0, 0, 0, 0, outline="#000000", width=1)
        self.sv_canvas.bind("<Button-1>", self._on_sv_drag)
        self.sv_canvas.bind("<B1-Motion>", self._on_sv_drag)

        self.hue_canvas = tk.Canvas(
            left, width=self.hue_w, height=sq_size, bg=CARD,
            highlightbackground=BORDER, highlightthickness=1, cursor="sb_v_double_arrow",
        )
        self.hue_canvas.pack(side="left")
        self._hue_img = self._render_hue_bar(self.hue_w, sq_size)
        self.hue_canvas.create_image(0, 0, anchor="nw", image=self._hue_img)
        self._hue_bar = self.hue_canvas.create_rectangle(1, 0, self.hue_w - 1, 5, outline="#ffffff", width=2)
        self.hue_canvas.bind("<Button-1>", self._on_hue_drag)
        self.hue_canvas.bind("<B1-Motion>", self._on_hue_drag)

        # Right: Preview + Hex + RGB sliders/inputs + Quick Swatches
        right = tk.Frame(self, bg=CARD)
        right.pack(side="left", fill="both", expand=True)

        top_row = tk.Frame(right, bg=CARD)
        top_row.pack(fill="x", pady=(0, 8))
        self.preview = tk.Label(top_row, width=5, bg="#00d4ff", highlightbackground=BORDER, highlightthickness=1)
        self.preview.pack(side="left", padx=(0, 8), ipady=4)
        tk.Label(top_row, text="HEX", bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 4))
        self.hex_var = tk.StringVar(value="#00d4ff")
        hex_ent = tk.Entry(
            top_row, textvariable=self.hex_var, width=9,
            bg=BTN, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 10, "bold"),
        )
        hex_ent.pack(side="left", padx=(0, 6), ipady=3)
        hex_ent.bind("<Return>", lambda e: self._apply_hex_entry())
        hex_ent.bind("<FocusOut>", lambda e: self._apply_hex_entry())
        tk.Button(
            top_row, text="Set", command=self._apply_hex_entry,
            bg=BTN, fg=FG, activebackground=BTN_HOVER, activeforeground=FG,
            relief="flat", padx=8, pady=2, cursor="hand2", font=("Segoe UI Semibold", 8),
        ).pack(side="left")

        # Direct R / G / B Sliders + Numeric Entries
        self.rgb_vars = {}
        self.rgb_entry_vars = {}
        for ch, col in (("R", "#ff4d6d"), ("G", "#22c55e"), ("B", "#38bdf8")):
            row = tk.Frame(right, bg=CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=ch, width=2, bg=CARD, fg=col, font=("Segoe UI", 9, "bold")).pack(side="left")
            iv = tk.IntVar(value=0)
            ev = tk.StringVar(value="0")
            self.rgb_vars[ch] = iv
            self.rgb_entry_vars[ch] = ev
            sc = tk.Scale(
                row, from_=0, to=255, orient="horizontal", variable=iv,
                bg=CARD, fg=col, troughcolor=BTN, activebackground=col,
                highlightthickness=0, bd=0, length=140, showvalue=False,
                command=lambda _v, c=ch: self._on_rgb_slider(c),
            )
            sc.pack(side="left", padx=(2, 6))
            ent = tk.Entry(
                row, textvariable=ev, width=4, justify="center",
                bg=BTN, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 9),
            )
            ent.pack(side="left", ipady=2)
            ent.bind("<Return>", lambda e, c=ch: self._on_rgb_entry(c))
            ent.bind("<FocusOut>", lambda e, c=ch: self._on_rgb_entry(c))

        # Swatches
        sw_hdr = tk.Frame(right, bg=CARD)
        sw_hdr.pack(fill="x", pady=(8, 3))
        tk.Label(sw_hdr, text="Quick Swatches", bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left")
        self.swatch_lbl = tk.Label(sw_hdr, text="", bg=CARD, fg=ACCENT, font=("Segoe UI", 8))
        self.swatch_lbl.pack(side="right")

        sw_grid = tk.Frame(right, bg=CARD)
        sw_grid.pack(anchor="w")
        for idx, (label, hx) in enumerate(SWATCHES):
            r_idx, c_idx = divmod(idx, 5)
            b = tk.Button(
                sw_grid, bg=hx, width=3, height=1, relief="flat", cursor="hand2",
                activebackground=hx, command=lambda c=hx: self.set_hex(c, notify=True),
            )
            b.grid(row=r_idx, column=c_idx, padx=3, pady=3)
            b.bind("<Enter>", lambda e, t=label: self.swatch_lbl.config(text=t))
            b.bind("<Leave>", lambda e: self.swatch_lbl.config(text=""))

        self._render_sv_square()
        self._update_controls()

    def _render_hue_bar(self, w, h):
        steps = 61
        strip = Image.new("RGB", (1, steps))
        px = strip.load()
        for y in range(steps):
            r, g, b = colorsys.hsv_to_rgb(y / float(steps - 1), 1.0, 1.0)
            px[0, y] = (int(r * 255), int(g * 255), int(b * 255))
        resized = strip.resize((w, h), RESAMPLE_BILINEAR)
        ppm = f"P6\n{w} {h}\n255\n".encode("ascii") + resized.tobytes()
        return tk.PhotoImage(data=ppm)

    def _render_sv_square(self):
        # Fast 33x33 HSV grid upscaled via C-speed bilinear interpolation (<1 ms, zero numpy)
        g = 33
        grid = Image.new("RGB", (g, g))
        px = grid.load()
        hr, hg, hb = colorsys.hsv_to_rgb(self.h % 1.0, 1.0, 1.0)
        inv = 1.0 / (g - 1)
        for y in range(g):
            val = (1.0 - y * inv) * 255.0
            for x in range(g):
                sat = x * inv
                inv_s = 1.0 - sat
                px[x, y] = (
                    int(val * (inv_s + sat * hr)),
                    int(val * (inv_s + sat * hg)),
                    int(val * (inv_s + sat * hb)),
                )
        resized = grid.resize((self.sq_size, self.sq_size), RESAMPLE_BILINEAR)
        ppm = f"P6\n{self.sq_size} {self.sq_size}\n255\n".encode("ascii") + resized.tobytes()
        self._sv_img = tk.PhotoImage(data=ppm)
        self.sv_canvas.itemconfig(self._sv_img_id, image=self._sv_img)

    def _on_sv_drag(self, event):
        self.s = max(0.0, min(1.0, event.x / float(self.sq_size - 1)))
        self.v = max(0.0, min(1.0, 1.0 - event.y / float(self.sq_size - 1)))
        self._update_controls()
        self._emit()

    def _on_hue_drag(self, event):
        self.h = max(0.0, min(1.0, event.y / float(self.sq_size - 1)))
        self._render_sv_square()
        self._update_controls()
        self._emit()

    def _on_rgb_slider(self, _ch):
        if self._syncing:
            return
        r = int(self.rgb_vars["R"].get())
        g = int(self.rgb_vars["G"].get())
        b = int(self.rgb_vars["B"].get())
        self._set_rgb_internal(r, g, b, notify=True)

    def _on_rgb_entry(self, ch):
        if self._syncing:
            return
        try:
            v = max(0, min(255, int(self.rgb_entry_vars[ch].get().strip())))
        except ValueError:
            v = int(self.rgb_vars[ch].get())
        self.rgb_vars[ch].set(v)
        self._on_rgb_slider(ch)

    def _apply_hex_entry(self):
        s = self.hex_var.get().strip().lstrip("#")
        if len(s) == 6:
            try:
                int(s, 16)
                self.set_hex("#" + s.lower(), notify=True)
            except ValueError:
                pass

    def _set_rgb_internal(self, r, g, b, notify=False):
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s > 0.001:
            self.h = h
        self.s, self.v = s, v
        self._render_sv_square()
        self._update_controls(exact_rgb=(r, g, b))
        if notify:
            self._emit()

    def current_rgb(self):
        r, g, b = colorsys.hsv_to_rgb(self.h % 1.0, self.s, self.v)
        return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))

    def current_hex(self):
        r, g, b = self.current_rgb()
        return f"#{r:02x}{g:02x}{b:02x}"

    def set_hex(self, hx, notify=False):
        hx = "#" + hx.lstrip("#").lower()
        r, g, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
        self._set_rgb_internal(r, g, b, notify=notify)

    def _update_controls(self, exact_rgb=None):
        self._syncing = True
        try:
            r, g, b = exact_rgb if exact_rgb is not None else self.current_rgb()
            hx = f"#{r:02x}{g:02x}{b:02x}"
            sx = int(self.s * (self.sq_size - 1))
            sy = int((1.0 - self.v) * (self.sq_size - 1))
            self.sv_canvas.coords(self._sv_ring_out, sx - 6, sy - 6, sx + 6, sy + 6)
            self.sv_canvas.coords(self._sv_ring_in, sx - 4, sy - 4, sx + 4, sy + 4)
            hy = int(self.h * (self.sq_size - 5))
            self.hue_canvas.coords(self._hue_bar, 1, hy, self.hue_w - 1, hy + 5)

            self.hex_var.set(hx)
            self.preview.config(bg=hx)
            for ch, val in (("R", r), ("G", g), ("B", b)):
                self.rgb_vars[ch].set(val)
                self.rgb_entry_vars[ch].set(str(val))
        finally:
            self._syncing = False

    def _emit(self):
        if self.on_change:
            self.on_change(self.current_hex())


def find_dll():
    here = n.app_dir()
    for p in (
        os.environ.get("NITRO_DLL"),
        os.path.join(here, "InsydeDCHU.dll"),
        r"C:\Program Files\NitroCtl\InsydeDCHU.dll",
        "InsydeDCHU.dll",
    ):
        if p and os.path.exists(p):
            return p
    return None


class App(tk.Tk):
    def __init__(self, dll, dry=False, auto_poll=True, on_state_change=None):
        super().__init__()
        self.title("Nitro Control v2.1")
        self.configure(bg=BG)
        self.minsize(820, 640)
        self.geometry("880x700")

        ico = os.path.join(n.app_dir(), "nitro.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

        self.dry = dry
        self.dll_path = dll or find_dll() or "InsydeDCHU.dll"
        self.h = None
        self.fx = None
        self.on_state_change = on_state_change

        self.store = n.load_state()
        ls = self.store["last_state"]
        st = self.store["settings"]
        led = ls["led"]

        # Core state
        self.mode_val = ls.get("mode", "ent")
        self.fan_state = ls.get("fan", "auto")
        self.led_on = bool(led.get("on", True))
        self.effect_val = led.get("effect", "static")
        self.fx_mode_val = led.get("fx_mode", "off")
        self.bright_var = tk.IntVar(value=int(led.get("brightness", 4)))
        self.speed_var = tk.IntVar(value=int(led.get("speed", 3)))
        self.sens_var = tk.DoubleVar(value=float(led.get("sens", 1.5)))
        self.fx_fps_var = tk.IntVar(value=int(led.get("fx_fps", 10)))
        self.wb_var = tk.BooleanVar(value=bool(led.get("white_balance", True)))
        self.zone_cols = ["#" + c.lstrip("#") for c in led.get("zones", ["ffffff"] * 4)]
        self.logo_col = "#" + led.get("logo", "00d4ff").lstrip("#")

        # Multi-zone selection set (user can select any 1, 2, 3, 4 zones + logo)
        self.selected_zones = {0, 1, 2, 3, "logo"}

        ch = ls.get("charge", {"what": "limit", "start": 70, "stop": 80})
        self.charge_state = dict(ch)
        self.cs_var = tk.IntVar(value=int(ch.get("start", 70)))
        self.ce_var = tk.IntVar(value=int(ch.get("stop", 80)))

        # App settings
        self.block_cc_var = tk.BooleanVar(value=bool(st.get("block_cc", True)))
        self.reapply_wake_var = tk.BooleanVar(value=bool(st.get("reapply_on_wake", False)))
        self.auto_power_var = tk.BooleanVar(value=bool(st.get("auto_power", False)))
        self.ac_mode_var = tk.StringVar(value=st.get("ac_mode", "ent"))
        self.bat_mode_var = tk.StringVar(value=st.get("battery_mode", "quiet"))
        self.idle_dim_var = tk.IntVar(value=int(st.get("idle_dim_mins", 0)))
        self.boot_led_var = tk.BooleanVar(value=bool(st.get("boot_led", True)))
        self.autostart_var = tk.BooleanVar(value=n.is_autostart_enabled())
        self.quiet_hz_var = tk.BooleanVar(value=False)

        self.kbd_locks = {"fn_lock": True, "win_lock": False, "swap_win_fn": False}
        self.camera_on = True
        self.gpu_mux_mode = n.detect_gpu_mux()
        self.cur_hz, self.avail_hz = n.get_display_refresh_info()

        # Timers & thread-safe FX slots
        self._led_job = None
        self._autosave_job = None
        self._poll_job = None
        self._fx_tick_job = None
        self._fx_preview_slot = None
        self._fx_status_slot = None
        self._fx_fn_slot = None
        self._log_visible = False
        self._active_tab = "perf"

        self._setup_styles()
        self._build_ui()
        sys.stdout = LogOut(self.log_text, lambda: self._log_visible and self._is_shown())
        self.connect()
        self._sync_hw_toggles()
        self._refresh_all_highlights()

        if auto_poll:
            self.start_poll()

    def _is_shown(self):
        """True in both normal windowed mode and maximized ('zoomed') mode on Windows."""
        try:
            return self.state() in ("normal", "zoomed")
        except Exception:
            return False

    # ---------------------------------------------------------------- Styling
    def _setup_styles(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure("Dark.TCombobox", fieldbackground=BTN, background=BTN, foreground=FG, arrowcolor=FG, bordercolor=BORDER)
        s.map("Dark.TCombobox", fieldbackground=[("readonly", BTN)], foreground=[("readonly", FG)])

    def _mk_btn(self, parent, text, cmd, width=None, padx=11, pady=5):
        kw = {"width": width} if width else {}
        b = tk.Button(
            parent, text=text, command=cmd,
            bg=BTN, fg=FG, activebackground=BTN_HOVER, activeforeground=FG,
            relief="flat", padx=padx, pady=pady, cursor="hand2",
            font=("Segoe UI Semibold", 9), bd=0,
            highlightbackground=BORDER, highlightthickness=1, **kw,
        )
        b._is_active = False
        b.bind("<Enter>", lambda e, btn=b: btn.config(bg=BTN_HOVER) if not getattr(btn, "_is_active", False) else None)
        b.bind("<Leave>", lambda e, btn=b: btn.config(bg=BTN) if not getattr(btn, "_is_active", False) else None)
        return b

    def _style_toggle(self, btn, active, active_bg=ACCENT, active_fg="#0a0d12"):
        btn._is_active = bool(active)
        if active:
            btn.config(
                bg=active_bg, fg=active_fg,
                activebackground=active_bg, activeforeground=active_fg,
                highlightbackground=active_bg,
            )
        else:
            btn.config(
                bg=BTN, fg=FG,
                activebackground=BTN_HOVER, activeforeground=FG,
                highlightbackground=BORDER,
            )

    def _mk_check(self, parent, text, var, cmd):
        return tk.Checkbutton(
            parent, text=text, variable=var, command=cmd,
            bg=CARD, fg=FG, selectcolor=BTN, activebackground=CARD, activeforeground=FG,
            font=("Segoe UI", 9), cursor="hand2",
        )

    # ---------------------------------------------------------------- UI Construction
    def _build_ui(self):
        # Top Header Bar
        hdr = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=10)
        hdr.pack(fill="x")

        top_row = tk.Frame(hdr, bg=CARD)
        top_row.pack(fill="x")

        title_col = tk.Frame(top_row, bg=CARD)
        title_col.pack(side="left")
        tk.Label(title_col, text="NITRO CONTROL", bg=CARD, fg=ACCENT, font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Label(title_col, text="v2.1", bg=CARD_ALT, fg=MUTED, padx=6, pady=1, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(6, 14))
        self.stat_lbl = tk.Label(
            title_col, text="Connecting...", bg=CARD_ALT, fg=FG,
            padx=10, pady=3, font=("Segoe UI Semibold", 9),
        )
        self.stat_lbl.pack(side="left")

        prof_col = tk.Frame(top_row, bg=CARD)
        prof_col.pack(side="right")
        tk.Label(prof_col, text="Global Profiles:", bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(0, 6))
        self.prof_btns_frame = tk.Frame(prof_col, bg=CARD)
        self.prof_btns_frame.pack(side="left")
        self.prof_btns = {}
        self._rebuild_profile_pills()

        self._mk_btn(prof_col, "Save", self.save_to_active_profile, padx=8, pady=4).pack(side="left", padx=(6, 2))
        self._mk_btn(prof_col, "Rename", self.rename_active_profile, padx=8, pady=4).pack(side="left", padx=2)

        # Navigation Bar
        nav = tk.Frame(self, bg=BG, padx=14, pady=9)
        nav.pack(fill="x")
        self.tab_btns = {}
        for tid, label in (("perf", "⚡  Performance & System"), ("led", "✦  Lighting Studio")):
            b = self._mk_btn(nav, label, lambda t=tid: self.switch_tab(t), padx=14, pady=6)
            b.pack(side="left", padx=(0, 8))
            self.tab_btns[tid] = b

        self.page_container = tk.Frame(self, bg=BG)
        self.page_container.pack(fill="both", expand=True)

        self.page_perf = tk.Frame(self.page_container, bg=BG)
        self.page_led = tk.Frame(self.page_container, bg=BG)
        self._build_perf_page(self.page_perf)
        self._build_led_page(self.page_led)
        self.switch_tab("perf")

    def _rebuild_profile_pills(self):
        for w in self.prof_btns_frame.winfo_children():
            w.destroy()
        self.prof_btns.clear()
        for name in self.store["profile_order"]:
            b = self._mk_btn(self.prof_btns_frame, name, lambda nm=name: self.apply_named_profile(nm), padx=9, pady=4)
            b.pack(side="left", padx=2)
            self.prof_btns[name] = b

    def switch_tab(self, tab_id):
        self._active_tab = tab_id
        self.page_perf.pack_forget()
        self.page_led.pack_forget()
        if tab_id == "perf":
            self.page_perf.pack(fill="both", expand=True)
        else:
            self.page_led.pack(fill="both", expand=True)
        for tid, b in self.tab_btns.items():
            self._style_toggle(b, tid == tab_id, active_bg=ACCENT)

    # ---------------------------------------------------------------- Page 1: Performance & System
    def _build_perf_page(self, parent):
        row1 = tk.Frame(parent, bg=BG)
        row1.pack(fill="x", padx=14, pady=(0, 6))

        p_card = RoundedCard(row1, "POWER MODE", pack_kw={"side": "left", "fill": "both", "expand": True, "padx": (0, 6)})
        p_row = tk.Frame(p_card, bg=CARD)
        p_row.pack(fill="x")
        self.mode_btns = {}
        for txt, val in (("Quiet", "quiet"), ("Entertainment", "ent"), ("Performance", "perf"), ("Turbo", "turbo")):
            b = self._mk_btn(p_row, txt, lambda v=val: self.set_power_mode(v))
            b.pack(side="left", expand=True, fill="x", padx=2)
            self.mode_btns[val] = b

        f_card = RoundedCard(row1, "FAN CONTROL", pack_kw={"side": "left", "fill": "both", "expand": True, "padx": (6, 0)})
        f_row = tk.Frame(f_card, bg=CARD)
        f_row.pack(fill="x")
        self.fan_btns = {}
        for txt, val in (("Auto", "auto"), ("Maximum", "max"), ("Noiseless", "noiseless"), ("Custom", "custom")):
            b = self._mk_btn(f_row, txt, lambda v=val: self.set_fan_mode(v))
            b.pack(side="left", expand=True, fill="x", padx=2)
            self.fan_btns[val] = b

        # Battery Charge Limit
        c_card = RoundedCard(parent, "BATTERY CHARGE LIMIT", pack_kw={"fill": "x", "padx": 14, "pady": 6})
        c_row = tk.Frame(c_card, bg=CARD)
        c_row.pack(fill="x")
        self.charge_badge = tk.Label(c_row, text="LIMIT: 70-80%", bg=CARD_ALT, fg=GREEN, padx=10, pady=5, font=("Segoe UI Semibold", 9))
        self.charge_badge.pack(side="left", padx=(0, 12))
        tk.Label(c_row, text="Start below:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        ttk.Combobox(c_row, textvariable=self.cs_var, values=n.CHARGE_START_OPTIONS, width=4, state="readonly", style="Dark.TCombobox").pack(side="left", padx=4)
        tk.Label(c_row, text="Stop at:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(6, 0))
        ttk.Combobox(c_row, textvariable=self.ce_var, values=[60, 70, 80, 90, 100], width=4, state="readonly", style="Dark.TCombobox").pack(side="left", padx=4)
        self.btn_ch_limit = self._mk_btn(c_row, "Apply Limit", self.apply_charge_limit)
        self.btn_ch_limit.pack(side="left", padx=(10, 4))
        self.btn_ch_full = self._mk_btn(c_row, "Full Charge (100%)", self.apply_charge_full)
        self.btn_ch_full.pack(side="left", padx=4)
        self._mk_btn(c_row, "Read Hardware", self.read_charge_hw).pack(side="right")

        # Hardware Switches
        h_card = RoundedCard(parent, "HARDWARE SWITCHES (VERIFIED)", pack_kw={"fill": "x", "padx": 14, "pady": 6})
        mux_row = tk.Frame(h_card, bg=CARD)
        mux_row.pack(fill="x", pady=(0, 10))
        tk.Label(mux_row, text="GPU MUX Switch (Reboot):", bg=CARD, fg=FG, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 8))
        self.mux_btns = {}
        for txt, val in (("Discrete GPU Only", "discrete"), ("MSHybrid (iGPU + RTX)", "mshybrid")):
            b = self._mk_btn(mux_row, txt, lambda v=val: self.request_gpu_mux(v))
            b.pack(side="left", padx=3)
            self.mux_btns[val] = b

        hz_box = tk.Frame(mux_row, bg=CARD)
        hz_box.pack(side="right")
        tk.Label(hz_box, text="Refresh:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self.hz_btns = {}
        display_rates = [r for r in self.avail_hz if r in (60, 120, 144, 165, 240)] or self.avail_hz[:2]
        for r in display_rates:
            b = self._mk_btn(hz_box, f"{r} Hz", lambda hz=r: self.change_refresh(hz))
            b.pack(side="left", padx=2)
            self.hz_btns[r] = b

        tog_row = tk.Frame(h_card, bg=CARD)
        tog_row.pack(fill="x")
        self.btn_win_lock = self._mk_btn(tog_row, "Win-Key Lock: OFF", lambda: self.toggle_kbd_lock("win_lock"))
        self.btn_win_lock.pack(side="left", padx=(0, 6))
        self.btn_fn_lock = self._mk_btn(tog_row, "Fn-Key Lock: ON", lambda: self.toggle_kbd_lock("fn_lock"))
        self.btn_fn_lock.pack(side="left", padx=6)
        self.btn_swap_fn = self._mk_btn(tog_row, "Swap Win-Fn: OFF", lambda: self.toggle_kbd_lock("swap_win_fn"))
        self.btn_swap_fn.pack(side="left", padx=6)
        self.btn_camera = self._mk_btn(tog_row, "Camera: ON", self.toggle_camera)
        self.btn_camera.pack(side="left", padx=6)

        # App Settings
        s_card = RoundedCard(parent, "APP SETTINGS & AUTOMATION", pack_kw={"fill": "x", "padx": 14, "pady": 6})
        s_row1 = tk.Frame(s_card, bg=CARD)
        s_row1.pack(fill="x", pady=(0, 6))
        self._mk_check(s_row1, "Autostart at login (3s fast boot)", self.autostart_var, self.on_toggle_autostart).pack(side="left", padx=(0, 12))
        self._mk_check(s_row1, "Keep Acer Control Center closed", self.block_cc_var, self.on_setting_changed).pack(side="left", padx=12)
        self._mk_check(s_row1, "Re-apply after sleep", self.reapply_wake_var, self.on_setting_changed).pack(side="left", padx=12)
        self._mk_check(s_row1, "Boot LED effect", self.boot_led_var, self.on_toggle_boot_led).pack(side="left", padx=12)

        s_row2 = tk.Frame(s_card, bg=CARD)
        s_row2.pack(fill="x")
        self._mk_check(s_row2, "Auto-switch mode on AC/Battery", self.auto_power_var, self.on_setting_changed).pack(side="left", padx=(0, 8))
        tk.Label(s_row2, text="AC:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        cb_ac = ttk.Combobox(s_row2, textvariable=self.ac_mode_var, values=n.ALL_MODES, width=7, state="readonly", style="Dark.TCombobox")
        cb_ac.pack(side="left", padx=4)
        cb_ac.bind("<<ComboboxSelected>>", lambda e: self.on_setting_changed())
        tk.Label(s_row2, text="Battery:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(6, 0))
        cb_bat = ttk.Combobox(s_row2, textvariable=self.bat_mode_var, values=n.ALL_MODES, width=7, state="readonly", style="Dark.TCombobox")
        cb_bat.pack(side="left", padx=4)
        cb_bat.bind("<<ComboboxSelected>>", lambda e: self.on_setting_changed())
        self._mk_check(s_row2, "Quiet 60Hz on battery (Acer FnKey)", self.quiet_hz_var, self.on_toggle_quiet_hz).pack(side="left", padx=(14, 0))

        # Collapsible Activity Log
        log_bar = tk.Frame(parent, bg=BG, padx=14)
        log_bar.pack(fill="x", pady=(6, 0))
        self.log_toggle_btn = self._mk_btn(log_bar, "Show Activity Log ▸", self.toggle_log_drawer, padx=10, pady=4)
        self.log_toggle_btn.pack(side="left")
        self.log_frame = tk.Frame(parent, bg=BG, padx=14, pady=6)
        self.log_text = tk.Text(
            self.log_frame, height=6, state="disabled",
            bg="#0b0d13", fg="#cbd5e1", relief="flat", font=("Consolas", 9),
            highlightbackground=BORDER, highlightthickness=1,
        )
        self.log_text.pack(fill="both", expand=True)

    def toggle_log_drawer(self):
        self._log_visible = not self._log_visible
        if self._log_visible:
            self.log_frame.pack(fill="both", expand=True)
            self.log_toggle_btn.config(text="Hide Activity Log ▾")
        else:
            self.log_frame.pack_forget()
            self.log_toggle_btn.config(text="Show Activity Log ▸")

    # ---------------------------------------------------------------- Page 2: Lighting Studio
    def _build_led_page(self, parent):
        # 1. Master Controls + Independent RGB Presets
        top_card = RoundedCard(parent, "LIGHTING POWER & RGB PRESETS (LIGHTING ONLY — DOES NOT CHANGE PERFORMANCE MODE)",
                               pack_kw={"fill": "x", "padx": 14, "pady": (0, 6)})

        m_row = tk.Frame(top_card, bg=CARD)
        m_row.pack(fill="x", pady=(0, 8))
        self.btn_led_power = self._mk_btn(m_row, "LEDs: ON", self.toggle_led_power, width=12)
        self.btn_led_power.pack(side="left", padx=(0, 12))
        self._mk_check(m_row, "True White Calibration", self.wb_var, self.on_wb_changed).pack(side="left", padx=(0, 14))
        tk.Label(m_row, text="Idle Auto-Dim (min):", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        cb_idle = ttk.Combobox(m_row, textvariable=self.idle_dim_var, values=[0, 1, 3, 5, 10, 15], width=4, state="readonly", style="Dark.TCombobox")
        cb_idle.pack(side="left", padx=5)
        cb_idle.bind("<<ComboboxSelected>>", lambda e: self.on_setting_changed())
        self.fx_status_lbl = tk.Label(m_row, text="Hardware: Static", bg=CARD_ALT, fg=ACCENT, padx=10, pady=3, font=("Segoe UI Semibold", 9))
        self.fx_status_lbl.pack(side="right")

        p_row = tk.Frame(top_card, bg=CARD)
        p_row.pack(fill="x")
        tk.Label(p_row, text="RGB Presets:", bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 6))
        self.rgb_preset_frame = tk.Frame(p_row, bg=CARD)
        self.rgb_preset_frame.pack(side="left")
        self.rgb_preset_btns = {}
        self._rebuild_rgb_preset_pills()

        self._mk_btn(p_row, "Save", self.save_to_active_rgb_preset, padx=8, pady=3).pack(side="left", padx=(8, 2))
        self._mk_btn(p_row, "+ New", self.new_rgb_preset, padx=8, pady=3).pack(side="left", padx=2)
        self._mk_btn(p_row, "Rename", self.rename_rgb_preset, padx=8, pady=3).pack(side="left", padx=2)
        self._mk_btn(p_row, "Delete", self.delete_rgb_preset, padx=8, pady=3).pack(side="left", padx=2)

        # 2. Multi-Zone Interactive Strip
        z_card = RoundedCard(parent, "ZONES & BACK LOGO — CLICK ANY COMBINATION OF ZONES TO COLOR TOGETHER",
                             pack_kw={"fill": "x", "padx": 14, "pady": 6})
        z_row = tk.Frame(z_card, bg=CARD)
        z_row.pack(fill="x")
        self.zone_btns = {}
        self._zone_titles = {0: "Zone 1", 1: "Zone 2", 2: "Zone 3", 3: "Zone 4", "logo": "Back Logo"}
        for key in (0, 1, 2, 3, "logo"):
            b = tk.Button(
                z_row, text=self._zone_titles[key], width=11, height=2, relief="flat",
                cursor="hand2", font=("Segoe UI Semibold", 9), bd=0,
                highlightthickness=2,
                command=lambda z=key: self.toggle_zone_selection(z),
            )
            b.pack(side="left", expand=True, fill="x", padx=3)
            self.zone_btns[key] = b

        sel_tools = tk.Frame(z_row, bg=CARD)
        sel_tools.pack(side="left", padx=(8, 0))
        self.btn_sel_all = self._mk_btn(sel_tools, "Select All", self.select_all_zones, padx=8, pady=2)
        self.btn_sel_all.pack(fill="x", pady=(0, 3))
        self._mk_btn(sel_tools, "Single (Z1)", self.select_solo_zone, padx=8, pady=2).pack(fill="x")

        # 3. Middle Split: Color Studio Picker + Effects / Live FX
        mid = tk.Frame(parent, bg=BG)
        mid.pack(fill="both", expand=True, padx=14, pady=6)

        w_card = RoundedCard(mid, "COLOR PICKER (SQUARE + HUE + DIRECT RGB)",
                             pack_kw={"side": "left", "fill": "both", "expand": True, "padx": (0, 6)})
        self.picker = ColorStudioPicker(w_card, on_change=self.on_picker_color)
        self.picker.pack(anchor="w")
        self.picker.set_hex(self.zone_cols[0], notify=False)

        e_card = RoundedCard(mid, "EFFECTS & LIVE FX",
                             pack_kw={"side": "left", "fill": "both", "expand": True, "padx": (6, 0)})
        tk.Label(e_card, text="Hardware Modes (0% CPU)", bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 4))
        hw_grid = tk.Frame(e_card, bg=CARD)
        hw_grid.pack(fill="x", pady=(0, 10))
        self.hw_eff_btns = {}
        for idx, eff in enumerate(n.EFFECTS.keys()):
            r_i, c_i = divmod(idx, 4)
            b = self._mk_btn(hw_grid, eff.title(), lambda e=eff: self.select_hw_effect(e), padx=6, pady=4)
            b.grid(row=r_i, column=c_i, sticky="ew", padx=2, pady=2)
            hw_grid.columnconfigure(c_i, weight=1)
            self.hw_eff_btns[eff] = b

        tk.Label(e_card, text="Live FX (Music / Screen / Temps)", bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(4, 4))
        fx_grid = tk.Frame(e_card, bg=CARD)
        fx_grid.pack(fill="x")
        self.fx_btns = {}
        for idx, (lbl, fid) in enumerate([
            ("Music EQ", "music_eq"), ("Music Wave", "music_wave"), ("Ambilight", "ambient"),
            ("Temp RGB", "temps"), ("Smooth Wave", "smooth_wave"), ("Cyberpunk", "cyberpunk"),
        ]):
            r_i, c_i = divmod(idx, 3)
            b = self._mk_btn(fx_grid, lbl, lambda m=fid: self.select_live_fx(m), padx=6, pady=5)
            b.grid(row=r_i, column=c_i, sticky="ew", padx=2, pady=2)
            fx_grid.columnconfigure(c_i, weight=1)
            self.fx_btns[fid] = b

        # 4. Sliders Bar: Brightness, Speed, FX Smoothness (FPS), Music Sensitivity
        sl_card = RoundedCard(parent, "BRIGHTNESS, SPEED, SMOOTHNESS (FPS) & MUSIC SENSITIVITY",
                              pack_kw={"fill": "x", "padx": 14, "pady": (0, 8)})
        sl_row = tk.Frame(sl_card, bg=CARD)
        sl_row.pack(fill="x")

        def add_slider(label, var, f_val, t_val, res, color, cmd, width=108):
            col = tk.Frame(sl_row, bg=CARD)
            col.pack(side="left", expand=True, fill="x", padx=6)
            hdr = tk.Frame(col, bg=CARD)
            hdr.pack(fill="x")
            tk.Label(hdr, text=label, bg=CARD, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left")
            val_lbl = tk.Label(hdr, text="", bg=CARD, fg=color, font=("Segoe UI Semibold", 8))
            val_lbl.pack(side="right")
            sc = tk.Scale(
                col, from_=f_val, to=t_val, resolution=res, orient="horizontal", variable=var,
                bg=CARD, fg=color, troughcolor=BTN, activebackground=color,
                highlightthickness=0, bd=0, length=width, showvalue=False, command=cmd,
            )
            sc.pack(fill="x")
            return val_lbl

        self.lbl_br = add_slider("Brightness", self.bright_var, 0, 4, 1, ACCENT, lambda _v: self.on_brightness_slide())
        self.lbl_sp = add_slider("HW Speed", self.speed_var, 1, 4, 1, ACCENT, lambda _v: self.on_speed_slide())
        self.lbl_fps = add_slider("FX Smoothness", self.fx_fps_var, 4, 15, 1, GREEN, lambda _v: self.on_fps_slide())
        self.lbl_sens = add_slider("Music Sensitivity", self.sens_var, 0.5, 3.5, 0.1, NITRO, lambda v: self.on_sens_slide(float(v)))

    # ---------------------------------------------------------------- RGB Presets (Lighting Only)
    def _rebuild_rgb_preset_pills(self):
        for w in self.rgb_preset_frame.winfo_children():
            w.destroy()
        self.rgb_preset_btns.clear()
        for nm in self.store["rgb_preset_order"]:
            b = self._mk_btn(self.rgb_preset_frame, nm, lambda name=nm: self.apply_rgb_preset(name), padx=9, pady=3)
            b.pack(side="left", padx=2)
            self.rgb_preset_btns[nm] = b

    def apply_rgb_preset(self, name):
        preset = self.store["rgb_presets"].get(name)
        if not preset:
            return
        self.store["active_rgb_preset"] = name
        self._load_led_dict_into_ui(preset)
        self._stop_fx_only()
        if not self.led_on:
            self.send_hw_led(force_off=True)
        elif self.fx_mode_val != "off":
            self.select_live_fx(self.fx_mode_val)
            return
        else:
            self.send_hw_led()
        self._mark_custom_and_save()

    def save_to_active_rgb_preset(self):
        name = self.store.get("active_rgb_preset")
        if not name or name not in self.store["rgb_presets"]:
            name = self.store["rgb_preset_order"][0]
        self.store["active_rgb_preset"] = name
        self.store["rgb_presets"][name] = self.current_led_dict()
        self._commit_save()
        self._refresh_all_highlights()
        print(f"Saved RGB preset: {name}")

    def new_rgb_preset(self):
        if len(self.store["rgb_preset_order"]) >= 6:
            messagebox.showinfo("RGB Presets", "You can keep up to 6 RGB presets. Rename or delete an existing one first.")
            return
        name = simpledialog.askstring("New RGB Preset", "Enter a name for this lighting preset:", parent=self)
        if not name:
            return
        name = name.strip()[:16]
        if not name or name in self.store["rgb_presets"]:
            return
        self.store["rgb_preset_order"].append(name)
        self.store["rgb_presets"][name] = self.current_led_dict()
        self.store["active_rgb_preset"] = name
        self._rebuild_rgb_preset_pills()
        self._commit_save()
        self._refresh_all_highlights()
        print(f"Created RGB preset: {name}")

    def rename_rgb_preset(self):
        old = self.store.get("active_rgb_preset")
        if not old or old not in self.store["rgb_presets"]:
            return
        new = simpledialog.askstring("Rename RGB Preset", f"New name for '{old}':", initialvalue=old, parent=self)
        if not new:
            return
        new = new.strip()[:16]
        if not new or new == old or new in self.store["rgb_presets"]:
            return
        self.store["rgb_presets"][new] = self.store["rgb_presets"].pop(old)
        idx = self.store["rgb_preset_order"].index(old)
        self.store["rgb_preset_order"][idx] = new
        self.store["active_rgb_preset"] = new
        self._rebuild_rgb_preset_pills()
        self._commit_save()
        self._refresh_all_highlights()

    def delete_rgb_preset(self):
        cur = self.store.get("active_rgb_preset")
        if len(self.store["rgb_preset_order"]) <= 1:
            messagebox.showinfo("RGB Presets", "Keep at least one RGB preset.")
            return
        if cur in self.store["rgb_presets"]:
            self.store["rgb_presets"].pop(cur)
            self.store["rgb_preset_order"].remove(cur)
            self.store["active_rgb_preset"] = self.store["rgb_preset_order"][0]
            self._rebuild_rgb_preset_pills()
            self._commit_save()
            self._refresh_all_highlights()

    # ---------------------------------------------------------------- Multi-Zone Selection
    def toggle_zone_selection(self, key):
        if key in self.selected_zones:
            if len(self.selected_zones) > 1:
                self.selected_zones.remove(key)
        else:
            self.selected_zones.add(key)
        # Sync picker display to the zone clicked (if selected)
        if key in self.selected_zones:
            hx = self.logo_col if key == "logo" else self.zone_cols[key]
            self.picker.set_hex(hx, notify=False)
        self._refresh_zone_strip()

    def select_all_zones(self):
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self.picker.set_hex(self.zone_cols[0], notify=False)
        self._refresh_zone_strip()

    def select_solo_zone(self):
        self.selected_zones = {0}
        self.picker.set_hex(self.zone_cols[0], notify=False)
        self._refresh_zone_strip()

    def on_picker_color(self, hx):
        for key in self.selected_zones:
            if key == "logo":
                self.logo_col = hx
            else:
                self.zone_cols[key] = hx
        self._refresh_zone_strip()
        if not self.led_on:
            self.led_on = True
        if self.fx_mode_val != "off":
            self._stop_fx_only()
        self.led_soon()

    # ---------------------------------------------------------------- Hardware Connection & Sync
    def connect(self):
        try:
            self.h = n.DryRun() if self.dry else n.Dchu(self.dll_path)
            print("Connected (dry run)" if self.dry else f"DLL loaded: {self.dll_path}")
        except Exception as e:
            self.h = None
            self.stat_lbl.config(text="DLL error")
            messagebox.showerror("InsydeDCHU.dll", str(e))

    def _sync_hw_toggles(self):
        if not self.h or self.dry:
            return
        try:
            self.kbd_locks = n.get_kbd_locks(self.h)
            self.camera_on = n.get_camera(self.h)
            self.quiet_hz_var.set(n.get_quiet_refresh_saver(self.h))
            ch = n.charge_get(self.h)
            if ch["on"]:
                self.charge_state = {"what": "limit", "start": ch["start"], "stop": ch["stop"]}
                self.cs_var.set(ch["start"])
                self.ce_var.set(ch["stop"])
            else:
                self.charge_state = {"what": "full"}
        except Exception as e:
            print("HW toggle read note:", e)

    def _run_hw(self, fn, *args, **kwargs):
        if not self.h:
            return None
        try:
            return fn(self.h, *args, **kwargs)
        except Exception as e:
            print("ERROR:", e)
            return None

    # ---------------------------------------------------------------- Power, Fan & Charge
    def set_power_mode(self, mode):
        self.mode_val = mode
        self.fan_state = "custom" if mode == "perf" else "auto"
        self._run_hw(n.set_mode, mode)
        self._mark_custom_and_save()

    def set_fan_mode(self, fan):
        if fan == "noiseless" and self.mode_val != "ent":
            messagebox.showinfo("Noiseless Fan", "Noiseless fan mode is only supported in Entertainment mode.")
            return
        if fan == "custom" and self.mode_val not in ("ent", "perf"):
            messagebox.showinfo("Custom Fan", "Custom default curve is only supported in Entertainment or Performance mode.")
            return
        self.fan_state = fan
        self._run_hw(n.set_fan, fan, self.mode_val)
        self._mark_custom_and_save()

    def apply_charge_limit(self):
        st, sp = int(self.cs_var.get()), int(self.ce_var.get())
        if st >= sp:
            messagebox.showwarning("Charge Limit", "Start % must be lower than Stop %.")
            return
        self.charge_state = {"what": "limit", "start": st, "stop": sp}
        self._run_hw(n.charge_set, "limit", st, sp)
        self._mark_custom_and_save()

    def apply_charge_full(self):
        self.charge_state = {"what": "full"}
        self._run_hw(n.charge_set, "full")
        self._mark_custom_and_save()

    def read_charge_hw(self):
        res = self._run_hw(n.charge_get)
        if res:
            if res["on"]:
                self.charge_state = {"what": "limit", "start": res["start"], "stop": res["stop"]}
                self.cs_var.set(res["start"])
                self.ce_var.set(res["stop"])
            else:
                self.charge_state = {"what": "full"}
            self._refresh_all_highlights()

    # ---------------------------------------------------------------- Hardware Switches
    def request_gpu_mux(self, target):
        if target == self.gpu_mux_mode:
            messagebox.showinfo("GPU MUX", f"Your laptop is already booted in {target.upper()} mode.")
            return
        label = "Discrete GPU Only (RTX 5050)" if target == "discrete" else "MSHybrid (Intel iGPU + RTX 5050)"
        ok = messagebox.askyesno(
            "Confirm GPU MUX Switch & Restart",
            f"Switch hardware GPU mode to:\n\n  {label}\n\n"
            "Windows MUST restart immediately for the BIOS MUX switch to take effect.\n"
            "Save your work first. Proceed and restart now?",
        )
        if not ok:
            return
        if self._run_hw(n.set_gpu_mux, target):
            if not self.dry:
                subprocess.Popen(["shutdown", "/r", "/t", "2", "/c", "Nitro Control: Applying GPU MUX Switch"])

    def change_refresh(self, hz):
        if n.set_refresh_rate(hz):
            self.cur_hz = hz
            self._refresh_all_highlights()

    def toggle_kbd_lock(self, key):
        self.kbd_locks[key] = not self.kbd_locks[key]
        self._run_hw(n.set_kbd_locks, self.kbd_locks["fn_lock"], self.kbd_locks["win_lock"], self.kbd_locks["swap_win_fn"])
        self._refresh_all_highlights()

    def toggle_camera(self):
        self.camera_on = not self.camera_on
        self._run_hw(n.set_camera, self.camera_on)
        self._refresh_all_highlights()

    def on_toggle_autostart(self):
        ok = n.autostart(self.autostart_var.get(), self.dll_path)
        if not ok:
            self.autostart_var.set(not self.autostart_var.get())

    def on_toggle_boot_led(self):
        self._run_hw(n.set_boot_effect, self.boot_led_var.get())
        self.on_setting_changed()

    def on_toggle_quiet_hz(self):
        self._run_hw(n.set_quiet_refresh_saver, self.quiet_hz_var.get())

    def on_setting_changed(self):
        self.store["settings"].update({
            "block_cc": bool(self.block_cc_var.get()),
            "reapply_on_wake": bool(self.reapply_wake_var.get()),
            "auto_power": bool(self.auto_power_var.get()),
            "ac_mode": self.ac_mode_var.get(),
            "battery_mode": self.bat_mode_var.get(),
            "idle_dim_mins": int(self.idle_dim_var.get()),
            "boot_led": bool(self.boot_led_var.get()),
        })
        self._schedule_autosave()

    # ---------------------------------------------------------------- Lighting & Live FX
    def select_hw_effect(self, eff):
        self.effect_val = eff
        self.led_on = True
        if self.bright_var.get() == 0:
            self.bright_var.set(4)
        self._stop_fx_only()
        self.send_hw_led()
        self._mark_custom_and_save()

    def ensure_fx(self):
        if self.fx:
            return True
        if self.dry or not self.h:
            return False
        try:
            import nitro_fx
            self.fx = nitro_fx.FxController(
                self.h,
                on_preview=lambda *cols: setattr(self, "_fx_preview_slot", cols),
                on_status=lambda txt: setattr(self, "_fx_status_slot", txt),
                on_fn_sync=lambda on, br: setattr(self, "_fx_fn_slot", (on, br)),
            )
            self.fx.brightness = int(self.bright_var.get())
            self.fx.white_balance = bool(self.wb_var.get())
            self.fx.sens = float(self.sens_var.get())
            self.fx.fps = int(self.fx_fps_var.get())
            return True
        except Exception as e:
            print("Live FX load error:", e)
            return False

    def select_live_fx(self, mode):
        if mode == "off":
            self._stop_fx_only()
            if self.led_on:
                self.send_hw_led()
            self._mark_custom_and_save()
            return
        if not self.ensure_fx():
            return
        self.led_on = True
        if self.bright_var.get() == 0:
            self.bright_var.set(4)
        self._run_hw(lambda h: (h.appset(2, 80, 1), h.appset(2, 35, int(self.bright_var.get()))))
        self.fx_mode_val = mode
        self.fx.brightness = int(self.bright_var.get())
        self.fx.white_balance = bool(self.wb_var.get())
        self.fx.sens = float(self.sens_var.get())
        self.fx.fps = int(self.fx_fps_var.get())
        self.fx.set_mode(mode)
        self._start_fx_ui_tick()
        self._mark_custom_and_save()

    def _stop_fx_only(self):
        self.fx_mode_val = "off"
        if self.fx and self.fx.mode != "off":
            self.fx.set_mode("off")
        if self._fx_tick_job:
            self.after_cancel(self._fx_tick_job)
            self._fx_tick_job = None

    def toggle_led_power(self, force_state=None):
        target = (not self.led_on) if force_state is None else bool(force_state)
        self.led_on = target
        if not target:
            if self.fx and self.fx.mode != "off":
                self.fx.set_mode("off")
            self.send_hw_led(force_off=True)
        else:
            if self.bright_var.get() == 0:
                self.bright_var.set(4)
            if self.fx_mode_val != "off" and self.ensure_fx():
                self._run_hw(lambda h: (h.appset(2, 80, 1), h.appset(2, 35, int(self.bright_var.get()))))
                self.fx.brightness = int(self.bright_var.get())
                self.fx.white_balance = bool(self.wb_var.get())
                self.fx.fps = int(self.fx_fps_var.get())
                self.fx.set_mode(self.fx_mode_val)
                self._start_fx_ui_tick()
            else:
                self.send_hw_led()
        self._mark_custom_and_save()

    def set_idle_dim(self, dimmed):
        if not self.led_on:
            return
        if self.fx:
            self.fx.idle_dimmed = dimmed
        if dimmed:
            self.send_hw_led(force_off=True)
        else:
            if self.fx_mode_val != "off" and self.fx:
                self.h.reset_fx_cache()
            else:
                self.send_hw_led()

    def on_wb_changed(self):
        if self.fx:
            self.fx.white_balance = bool(self.wb_var.get())
            self.h.reset_fx_cache()
        if self.led_on and self.fx_mode_val == "off":
            self.send_hw_led()
        self._mark_custom_and_save()

    def on_brightness_slide(self):
        br = int(self.bright_var.get())
        self.led_on = (br > 0)
        self._refresh_slider_labels()
        if self.fx:
            self.fx.brightness = br
            self.h.reset_fx_cache()
        if self.fx_mode_val != "off":
            if br == 0:
                if self.fx:
                    self.fx.set_mode("off")
                self.send_hw_led(force_off=True)
            else:
                self._run_hw(lambda h: (h.appset(2, 80, 1), h.appset(2, 35, br)))
                if self.fx and self.fx.mode == "off":
                    self.fx.set_mode(self.fx_mode_val)
                    self._start_fx_ui_tick()
            self._mark_custom_and_save()
        else:
            self.led_soon()

    def on_speed_slide(self):
        self._refresh_slider_labels()
        self.led_soon()

    def on_fps_slide(self):
        fps = int(self.fx_fps_var.get())
        self._refresh_slider_labels()
        if self.fx:
            self.fx.fps = fps
            if self.fx.mode != "off":
                self.fx_status_lbl.config(text=f"Live FX: {self.fx.mode.replace('_', ' ').title()} ({fps} FPS)")
        self._schedule_autosave()

    def on_sens_slide(self, val):
        self._refresh_slider_labels()
        if self.fx:
            self.fx.sens = val
        self._schedule_autosave()

    def led_soon(self):
        if self._led_job:
            self.after_cancel(self._led_job)
        self._led_job = self.after(120, self._led_commit)

    def _led_commit(self):
        self._led_job = None
        self.send_hw_led()
        self._mark_custom_and_save()

    def send_hw_led(self, force_off=False):
        lvl = 0 if (force_off or not self.led_on) else int(self.bright_var.get())
        self._run_hw(
            n.send_led,
            self.effect_val,
            int(self.speed_var.get()),
            lvl,
            [c.lstrip("#") for c in self.zone_cols],
            self.logo_col.lstrip("#"),
            white_balance=bool(self.wb_var.get()),
        )

    def _start_fx_ui_tick(self):
        if self._fx_tick_job is None:
            self._fx_tick_job = self.after(90, self._fx_ui_tick)

    def _fx_ui_tick(self):
        self._fx_tick_job = None
        if self._fx_status_slot is not None:
            self.fx_status_lbl.config(text=self._fx_status_slot)
            self._fx_status_slot = None
        if self._fx_fn_slot is not None:
            on, br = self._fx_fn_slot
            self._fx_fn_slot = None
            self.led_on = on
            if 1 <= br <= 4:
                self.bright_var.set(br)
            self._refresh_all_highlights()
            if self.on_state_change:
                self.on_state_change()
        # Works in BOTH normal windowed and maximized ("zoomed") full-screen modes
        if self._fx_preview_slot is not None and self._is_shown() and self._active_tab == "led":
            cols = self._fx_preview_slot
            self._fx_preview_slot = None
            for key, rgb_t in zip((0, 1, 2, 3, "logo"), cols):
                hx = f"#{rgb_t[0]:02x}{rgb_t[1]:02x}{rgb_t[2]:02x}"
                fg = "#000000" if (rgb_t[0] + rgb_t[1] + rgb_t[2]) > 380 else "#ffffff"
                self.zone_btns[key].config(bg=hx, fg=fg)
        if self.fx and self.fx.mode != "off":
            self._fx_tick_job = self.after(90, self._fx_ui_tick)

    # ---------------------------------------------------------------- Snapshots & Global Profiles
    def current_led_dict(self):
        return {
            "on": bool(self.led_on),
            "effect": self.effect_val,
            "fx_mode": self.fx_mode_val,
            "speed": int(self.speed_var.get()),
            "brightness": int(self.bright_var.get()),
            "zones": [c.lstrip("#") for c in self.zone_cols],
            "logo": self.logo_col.lstrip("#"),
            "white_balance": bool(self.wb_var.get()),
            "sens": round(float(self.sens_var.get()), 2),
            "fx_fps": int(self.fx_fps_var.get()),
        }

    def current_snapshot(self):
        return {
            "mode": self.mode_val,
            "fan": self.fan_state,
            "led": self.current_led_dict(),
            "charge": dict(self.charge_state),
        }

    def _load_led_dict_into_ui(self, led):
        self.led_on = bool(led.get("on", True))
        self.effect_val = led.get("effect", "static")
        self.fx_mode_val = led.get("fx_mode", "off")
        self.speed_var.set(int(led.get("speed", 3)))
        self.bright_var.set(int(led.get("brightness", 4)))
        self.sens_var.set(float(led.get("sens", 1.5)))
        self.fx_fps_var.set(int(led.get("fx_fps", 10)))
        self.wb_var.set(bool(led.get("white_balance", True)))
        if led.get("zones"):
            self.zone_cols = ["#" + c.lstrip("#") for c in led["zones"]]
        if led.get("logo"):
            self.logo_col = "#" + led["logo"].lstrip("#")
        first_key = next(iter(self.selected_zones), 0)
        hx = self.logo_col if first_key == "logo" else self.zone_cols[first_key]
        self.picker.set_hex(hx, notify=False)

    def _load_snapshot_into_ui(self, snap):
        self.mode_val = snap.get("mode", "ent")
        self.fan_state = snap.get("fan", "auto")
        self._load_led_dict_into_ui(snap.get("led", {}))
        ch = snap.get("charge")
        if ch:
            self.charge_state = dict(ch)
            if ch.get("what") == "limit":
                self.cs_var.set(int(ch.get("start", 70)))
                self.ce_var.set(int(ch.get("stop", 80)))

    def apply_named_profile(self, name):
        prof = self.store["profiles"].get(name)
        if not prof:
            return
        self.store["active_profile"] = name
        self._load_snapshot_into_ui(prof)
        self._stop_fx_only()
        if self.h:
            n.apply_snapshot(self.h, prof, wait=False)
        fx_m = prof.get("led", {}).get("fx_mode", "off")
        if self.led_on and fx_m != "off":
            self.select_live_fx(fx_m)
        self._schedule_autosave()
        self._refresh_all_highlights()

    def save_to_active_profile(self):
        name = self.store.get("active_profile") or self.store["profile_order"][0]
        self.store["active_profile"] = name
        self.store["profiles"][name] = self.current_snapshot()
        self._commit_save()
        self._refresh_all_highlights()
        print(f"Saved global profile: {name}")

    def rename_active_profile(self):
        old = self.store.get("active_profile") or self.store["profile_order"][0]
        new = simpledialog.askstring("Rename Global Profile", f"New name for '{old}':", initialvalue=old, parent=self)
        if not new:
            return
        new = new.strip()[:16]
        if not new or new == old or new in self.store["profiles"]:
            return
        self.store["profiles"][new] = self.store["profiles"].pop(old)
        idx = self.store["profile_order"].index(old)
        self.store["profile_order"][idx] = new
        self.store["active_profile"] = new
        self._rebuild_profile_pills()
        self._commit_save()
        self._refresh_all_highlights()

    def _mark_custom_and_save(self):
        self._refresh_all_highlights()
        self._schedule_autosave()

    def _schedule_autosave(self):
        if self._autosave_job:
            self.after_cancel(self._autosave_job)
        self._autosave_job = self.after(500, self._commit_save)
        if self.on_state_change:
            self.on_state_change()

    def _commit_save(self):
        self._autosave_job = None
        self.store["last_state"] = self.current_snapshot()
        try:
            n.save_state(self.store)
        except Exception as e:
            print("save_state error:", e)

    # ---------------------------------------------------------------- Visual Refresh
    def _refresh_slider_labels(self):
        self.lbl_br.config(text=f"{int(self.bright_var.get())} / 4")
        self.lbl_sp.config(text=f"{int(self.speed_var.get())} / 4")
        fps = int(self.fx_fps_var.get())
        tag = "Low CPU" if fps <= 6 else ("Balanced" if fps <= 10 else "Ultra Smooth")
        self.lbl_fps.config(text=f"{fps} FPS ({tag})")
        self.lbl_sens.config(text=f"{float(self.sens_var.get()):.1f}x")

    def _refresh_zone_strip(self):
        for key in (0, 1, 2, 3, "logo"):
            hx = self.logo_col if key == "logo" else self.zone_cols[key]
            lum = sum(int(hx[j:j + 2], 16) for j in (1, 3, 5))
            fg = "#000000" if lum > 380 else "#ffffff"
            sel = key in self.selected_zones
            prefix = "✓ " if sel else ""
            self.zone_btns[key].config(
                text=f"{prefix}{self._zone_titles[key]}",
                bg=hx, fg=fg,
                highlightbackground=ACCENT if sel else BORDER,
                highlightcolor=ACCENT if sel else BORDER,
                highlightthickness=2 if sel else 1,
            )
        self._style_toggle(self.btn_sel_all, len(self.selected_zones) == 5, active_bg=ACCENT)

    def _refresh_all_highlights(self):
        act_p = self.store.get("active_profile")
        for nm, b in self.prof_btns.items():
            self._style_toggle(b, nm == act_p, active_bg=ACCENT)

        act_rgb = self.store.get("active_rgb_preset")
        for nm, b in self.rgb_preset_btns.items():
            self._style_toggle(b, nm == act_rgb, active_bg=ACCENT)

        mode_colors = {"quiet": GREEN, "ent": ACCENT, "perf": AMBER, "turbo": NITRO}
        for val, b in self.mode_btns.items():
            self._style_toggle(b, val == self.mode_val, active_bg=mode_colors[val])

        for val, b in self.fan_btns.items():
            self._style_toggle(b, val == self.fan_state, active_bg=ACCENT)

        is_lim = (self.charge_state.get("what") == "limit")
        if is_lim:
            self.charge_badge.config(text=f"LIMIT ON: {self.charge_state.get('start', 70)}-{self.charge_state.get('stop', 80)}%", fg=GREEN)
        else:
            self.charge_badge.config(text="FULL CHARGE (100%)", fg=AMBER)
        self._style_toggle(self.btn_ch_limit, is_lim, active_bg=GREEN)
        self._style_toggle(self.btn_ch_full, not is_lim, active_bg=AMBER)

        for val, b in self.mux_btns.items():
            self._style_toggle(b, val == self.gpu_mux_mode, active_bg=NITRO if val == "discrete" else ACCENT)
        for hz, b in self.hz_btns.items():
            self._style_toggle(b, hz == self.cur_hz, active_bg=ACCENT)

        wl, fl, sw = self.kbd_locks["win_lock"], self.kbd_locks["fn_lock"], self.kbd_locks["swap_win_fn"]
        self.btn_win_lock.config(text=f"Win-Key Lock: {'ON' if wl else 'OFF'}")
        self._style_toggle(self.btn_win_lock, wl, active_bg=AMBER)
        self.btn_fn_lock.config(text=f"Fn-Key Lock: {'ON' if fl else 'OFF'}")
        self._style_toggle(self.btn_fn_lock, fl, active_bg=ACCENT)
        self.btn_swap_fn.config(text=f"Swap Win-Fn: {'ON' if sw else 'OFF'}")
        self._style_toggle(self.btn_swap_fn, sw, active_bg=AMBER)
        self.btn_camera.config(text=f"Camera: {'ON' if self.camera_on else 'OFF'}")
        self._style_toggle(self.btn_camera, self.camera_on, active_bg=GREEN)

        self.btn_led_power.config(text="LEDs: ON" if self.led_on else "LEDs: OFF")
        self._style_toggle(self.btn_led_power, self.led_on, active_bg=GREEN)
        if not self.led_on:
            self.btn_led_power.config(bg="#3f1d2b", fg="#fda4af", highlightbackground="#7f1d1d")

        for eff, b in self.hw_eff_btns.items():
            self._style_toggle(b, self.led_on and self.fx_mode_val == "off" and eff == self.effect_val, active_bg=ACCENT)
        for fid, b in self.fx_btns.items():
            self._style_toggle(b, self.led_on and fid == self.fx_mode_val, active_bg=NITRO, active_fg="#ffffff")

        if not self.led_on:
            self.fx_status_lbl.config(text="LEDs Off", fg=MUTED)
        elif self.fx_mode_val != "off":
            self.fx_status_lbl.config(
                text=f"Live FX: {self.fx_mode_val.replace('_', ' ').title()} ({int(self.fx_fps_var.get())} FPS)",
                fg=NITRO,
            )
        else:
            self.fx_status_lbl.config(text=f"Hardware: {self.effect_val.title()}", fg=ACCENT)

        self._refresh_slider_labels()
        self._refresh_zone_strip()

    # ---------------------------------------------------------------- Live Telemetry Polling
    def start_poll(self):
        if self._poll_job is None:
            self.poll()

    def stop_poll(self):
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None

    def poll(self):
        self._poll_job = None
        if self.state() == "withdrawn":
            return
        if self.h and not self.dry and self._is_shown():
            try:
                s = n.status(self.h)
                if s["ret"] == 12:
                    gtxt = f"{s['gpu']}°C" if s["gpu"] is not None else "Sleep"
                    self.stat_lbl.config(
                        text=f"CPU {s['cpu']}°C  •  GPU {gtxt}  •  Fans {s['fan1']} / {s['fan2']} RPM",
                        fg=FG,
                    )
                    changed = False
                    if s["hw_mode"] and s["hw_mode"] != self.mode_val and not (self.mode_val == "turbo" and s["hw_mode"] == "perf"):
                        self.mode_val = s["hw_mode"]
                        changed = True
                    if self.fx_mode_val == "off":
                        hw_led = n.get_led_hw_state(self.h)
                        if hw_led["on"] != self.led_on:
                            self.led_on = hw_led["on"]
                            changed = True
                    if changed:
                        self._refresh_all_highlights()
                        if self.on_state_change:
                            self.on_state_change()
                else:
                    self.stat_lbl.config(text=f"No BIOS access (ret={s['ret']})", fg=NITRO)
            except Exception as e:
                self.stat_lbl.config(text=f"Status error: {e}", fg=NITRO)
        # Keep polling alive even if temporarily minimized to taskbar, stopping only when withdrawn to tray
        self._poll_job = self.after(2000, self.poll)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    App(a.dll or find_dll(), a.dry).mainloop()