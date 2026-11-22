r"""
nitro_tray.py - NitroZone v1.1 Entry Point (WebView2 UI + Dynamic Tray + Win32 OSD Toast).
"""
import ctypes
import faulthandler
import json
import os
import subprocess
import sys
import threading
import time
import traceback

import pystray
from PIL import Image, ImageDraw
import webview

import nitroctl as n
import nitro_toast

VERSION = "1.1"
DLL_PATH = n.find_dll()
DATA_DIR = n.DATA_DIR
_IS_WIN = (os.name == "nt")

CC_PROCS = ["cc40.exe"]
CC_CHECK_SECS = 10
_mutex = None
_show_evt = None

MODE_META = {
    "quiet": ("Quiet Mode", "#22c55e", (34, 197, 94), (134, 239, 172)),
    "ent": ("Entertainment Mode", "#00d4ff", (0, 212, 255), (125, 249, 255)),
    "perf": ("Performance Mode", "#f59e0b", (245, 158, 11), (253, 224, 71)),
    "turbo": ("Turbo Mode", "#ff2a6d", (255, 42, 109), (255, 150, 180)),
}


def _k32():
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateEventW.restype = ctypes.c_void_p
    k.OpenEventW.restype = ctypes.c_void_p
    k.OpenProcess.restype = ctypes.c_void_p
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    return k


def single_instance():
    global _mutex, _show_evt
    if not _IS_WIN:
        return True
    try:
        k = _k32()
        _mutex = k.CreateMutexW(None, False, "Local\\NitroZoneTray")
        if k.GetLastError() in (183, 5):
            h = k.OpenEventW(0x0002, False, "Local\\NitroZoneShow")
            if h:
                k.SetEvent(ctypes.c_void_p(h))
                k.CloseHandle(ctypes.c_void_p(h))
            return False
        _show_evt = k.CreateEventW(None, False, False, "Local\\NitroZoneShow")
    except Exception:
        pass
    return True


def show_requested():
    if not (_IS_WIN and _show_evt):
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(_show_evt), 0) == 0
    except Exception:
        return False


class _PE32(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong), ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long), ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _list_processes():
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return
    try:
        pe = _PE32()
        pe.dwSize = ctypes.sizeof(pe)
        ok = k.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(pe))
        while ok:
            yield pe.th32ProcessID, pe.szExeFile
            ok = k.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(pe))
    finally:
        k.CloseHandle(ctypes.c_void_p(snap))


def kill_control_center():
    if not _IS_WIN:
        return 0
    k = _k32()
    killed = 0
    try:
        for pid, name in _list_processes():
            if name.lower() in CC_PROCS:
                h = k.OpenProcess(0x0001, False, pid)
                if h:
                    k.TerminateProcess(ctypes.c_void_p(h), 1)
                    k.CloseHandle(ctypes.c_void_p(h))
                    killed += 1
    except Exception:
        pass
    return killed


class _SPS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def on_ac():
    if not _IS_WIN:
        return None
    s = _SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    return {0: False, 1: True}.get(s.ACLineStatus)


_ICON_CACHE = {}


def make_icon(mode="ent"):
    if mode in _ICON_CACHE:
        return _ICON_CACHE[mode]
    _, _, ring, bolt = MODE_META.get(mode, MODE_META["ent"])
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, 60, 60), radius=14, fill=(13, 17, 24), outline=ring, width=5)
    d.polygon([(36, 12), (20, 36), (32, 36), (26, 52), (44, 28), (32, 28)], fill=bolt)
    _ICON_CACHE[mode] = img
    return img


class LogCapture:
    """Captures print() output into a ring buffer for the collapsible Activity Log."""
    def __init__(self, core):
        self._core = core
        self._lines = []
        self._lock = threading.Lock()

    def write(self, s):
        if not s:
            return
        with self._lock:
            self._lines.append(s)
            if len(self._lines) > 300:
                self._lines = self._lines[-180:]
        if "\n" in s:
            self._core.push_js("window.onLogLine", s)

    def flush(self):
        pass

    def dump(self):
        with self._lock:
            return "".join(self._lines)


class NitroCore:
    def __init__(self, dll_path, start_hidden=False):
        self.dll_path = dll_path
        self.start_hidden = start_hidden
        self.window_visible = not start_hidden
        self.quitting = False
        self.win = None
        self.icon = None
        self.fx = None
        self.h = None
        self.stop_evt = threading.Event()
        self.toast = nitro_toast.ToastManager()
        self.logger = LogCapture(self)
        sys.stdout = self.logger

        self.store = n.load_state()
        self.toast.enabled = bool(self.store["settings"].get("toast_osd", True))

        # Hardware state
        self.kbd_locks = {"fn_lock": True, "win_lock": False, "swap_win_fn": False}
        self.camera_on = True
        self.quiet_hz = False
        self.autostart_on = n.is_autostart_enabled()
        self.gpu_mux = n.detect_gpu_mux()
        self.cur_hz, self.avail_hz = n.get_display_refresh_info()
        self.fx_status = "Hardware: Static"

        # 60-second telemetry history (30 points @ 2s)
        self.history = []
        self._last_led_sent = self._current_led_state()
        self._save_timer = None
        self._tray_timer = None
        self._last_icon_mode = None
        self._idle_dimmed = False

        try:
            self.h = n.Dchu(self.dll_path)
            print(f"NitroZone v{VERSION} connected: {self.dll_path}")
            self._sync_hw_toggles()
        except Exception as e:
            print(f"DLL connection error: {e}")

    def _ls(self):
        return self.store["last_state"]

    def _led(self):
        return self.store["last_state"]["led"]

    def _current_led_state(self):
        led = self._led()
        return {
            "zones": list(led.get("zones", ["ffffff"] * 4)),
            "logo": led.get("logo", "00d4ff"),
            "level": int(led.get("brightness", 4)) if led.get("on", True) else 0,
        }

    def _sync_hw_toggles(self):
        if not self.h:
            return
        try:
            self.kbd_locks = n.get_kbd_locks(self.h)
            self.camera_on = n.get_camera(self.h)
            self.quiet_hz = n.get_quiet_refresh_saver(self.h)
            ch = n.charge_get(self.h)
            if ch["on"]:
                self._ls()["charge"] = {"what": "limit", "start": ch["start"], "stop": ch["stop"]}
            else:
                self._ls()["charge"] = {"what": "full"}
        except Exception as e:
            print("HW toggle sync note:", e)

    # ---------------------------------------------------------------- JS & Tray Sync
    def push_js(self, fn_name, payload):
        if not self.window_visible or not self.win or self.quitting:
            return
        try:
            data = json.dumps(payload)
            self.win.evaluate_js(f"if (typeof {fn_name} === 'function') {fn_name}({data});")
        except Exception:
            pass

    def push_full_state(self):
        self.push_js("window.onStateUpdate", self.get_state_payload())

    def schedule_save(self):
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.45, self._commit_save)
        self._save_timer.daemon = True
        self._save_timer.start()
        self.schedule_tray_sync()

    def _commit_save(self):
        try:
            n.save_state(self.store)
        except Exception as e:
            print("save_state error:", e)

    def schedule_tray_sync(self):
        if self._tray_timer:
            self._tray_timer.cancel()
        self._tray_timer = threading.Timer(0.25, self._sync_tray)
        self._tray_timer.daemon = True
        self._tray_timer.start()

    def _sync_tray(self):
        ic = self.icon
        if not ic or self.quitting:
            return
        mode = self._ls().get("mode", "ent")
        if mode != self._last_icon_mode:
            self._last_icon_mode = mode
            try:
                ic.icon = make_icon(mode)
                ic.title = f"NitroZone v{VERSION} ({mode.title()})"
            except Exception:
                pass
        try:
            ic.update_menu()
        except Exception:
            pass

    def get_state_payload(self):
        display_rates = [r for r in self.avail_hz if r in (60, 120, 144, 165, 240)] or self.avail_hz[:2]
        return {
            "version": VERSION,
            "connected": self.h is not None,
            "store": self.store,
            "hw": {
                "kbd_locks": self.kbd_locks,
                "camera": self.camera_on,
                "quiet_hz": self.quiet_hz,
                "gpu_mux": self.gpu_mux,
                "cur_hz": self.cur_hz,
                "avail_hz": display_rates,
                "autostart": self.autostart_on,
            },
            "fx_status": self.fx_status,
            "history": self.history[-30:],
            "log": self.logger.dump(),
        }

    # ---------------------------------------------------------------- Actions
    def set_power_mode(self, mode, notify=True):
        ls = self._ls()
        ls["mode"] = mode
        ls["fan"] = "custom" if mode == "perf" else "auto"
        if self.h:
            n.set_mode(self.h, mode)
        if notify:
            lbl, acc, _, _ = MODE_META.get(mode, MODE_META["ent"])
            self.toast.show(lbl, f"Fan: {ls['fan'].title()}", acc)
        self.schedule_save()
        self.push_full_state()

    def set_fan_mode(self, fan, notify=True):
        mode = self._ls().get("mode", "ent")
        if fan == "noiseless" and mode != "ent":
            return {"ok": False, "msg": "Noiseless fan is only supported in Entertainment mode."}
        if fan == "custom" and mode not in ("ent", "perf"):
            return {"ok": False, "msg": "Custom fan curve is only supported in Entertainment or Performance mode."}
        self._ls()["fan"] = fan
        if self.h:
            n.set_fan(self.h, fan, mode)
        if notify:
            _, acc, _, _ = MODE_META.get(mode, MODE_META["ent"])
            self.toast.show(f"Fan: {fan.title()}", f"Active in {mode.title()} mode", acc)
        self.schedule_save()
        self.push_full_state()
        return {"ok": True}

    def set_charge(self, what, start=70, stop=80, notify=True):
        if what == "limit":
            start, stop = int(start), int(stop)
            if start >= stop:
                return {"ok": False, "msg": "Start % must be below Stop %."}
            self._ls()["charge"] = {"what": "limit", "start": start, "stop": stop}
            if self.h:
                n.charge_set(self.h, "limit", start, stop)
            if notify:
                self.toast.show("Battery Limit ON", f"Charges {start}% – {stop}%", "#22c55e")
        else:
            self._ls()["charge"] = {"what": "full"}
            if self.h:
                n.charge_set(self.h, "full")
            if notify:
                self.toast.show("Battery Full Charge", "Charging up to 100%", "#f59e0b")
        self.schedule_save()
        self.push_full_state()
        return {"ok": True}

    def read_charge_hw(self):
        if self.h:
            ch = n.charge_get(self.h)
            if ch["on"]:
                self._ls()["charge"] = {"what": "limit", "start": ch["start"], "stop": ch["stop"]}
            else:
                self._ls()["charge"] = {"what": "full"}
            self.push_full_state()
        return self._ls()["charge"]

    def switch_gpu_mux(self, target):
        if not self.h:
            return {"ok": False, "msg": "DLL not connected."}
        ok = n.set_gpu_mux(self.h, target)
        if ok:
            subprocess.Popen(["shutdown", "/r", "/t", "2", "/c", "NitroZone: Applying GPU MUX Switch"])
        return {"ok": ok}

    def set_refresh(self, hz):
        if n.set_refresh_rate(int(hz)):
            self.cur_hz = int(hz)
            self.toast.show(f"Display: {hz} Hz", "Panel refresh rate updated", "#00d4ff")
            self.push_full_state()
            return True
        return False

    def toggle_kbd_lock(self, key):
        self.kbd_locks[key] = not self.kbd_locks[key]
        if self.h:
            n.set_kbd_locks(self.h, self.kbd_locks["fn_lock"], self.kbd_locks["win_lock"], self.kbd_locks["swap_win_fn"])
        names = {"win_lock": "Win-Key Lock", "fn_lock": "Fn-Key Lock", "swap_win_fn": "Swap Win-Fn"}
        st = "ON" if self.kbd_locks[key] else "OFF"
        self.toast.show(f"{names[key]}: {st}", "Hardware keyboard switch", "#f59e0b" if self.kbd_locks[key] else "#94a3b8")
        self.push_full_state()

    def toggle_camera(self):
        self.camera_on = not self.camera_on
        if self.h:
            n.set_camera(self.h, self.camera_on)
        self.toast.show(f"Camera: {'ON' if self.camera_on else 'OFF'}", "Hardware privacy switch", "#22c55e" if self.camera_on else "#ff2a6d")
        self.push_full_state()

    def update_setting(self, key, val):
        if key == "autostart":
            ok = n.autostart(bool(val), self.dll_path)
            if ok:
                self.autostart_on = bool(val)
            self.push_full_state()
            return ok
        if key == "quiet_hz":
            self.quiet_hz = bool(val)
            if self.h:
                n.set_quiet_refresh_saver(self.h, self.quiet_hz)
            self.push_full_state()
            return True
        if key == "boot_led":
            self.store["settings"]["boot_led"] = bool(val)
            if self.h:
                n.set_boot_effect(self.h, bool(val))
            self.schedule_save()
            self.push_full_state()
            return True
        self.store["settings"][key] = val
        if key == "toast_osd":
            self.toast.enabled = bool(val)
        self.schedule_save()
        self.push_full_state()
        return True

    # ---------------------------------------------------------------- Lighting & Live FX
    def _ensure_fx(self):
        if self.fx:
            return True
        if not self.h:
            return False
        try:
            import nitro_fx
            self.fx = nitro_fx.FxController(
                self.h,
                on_preview=self._on_fx_preview,
                on_status=self._on_fx_status,
                on_fn_sync=self._on_fx_fn_sync,
            )
            led = self._led()
            self.fx.brightness = int(led.get("brightness", 4))
            self.fx.white_balance = bool(led.get("white_balance", True))
            self.fx.sens = float(led.get("sens", 1.5))
            self.fx.fps = int(led.get("fx_fps", 10))
            return True
        except Exception as e:
            print("Live FX load error:", e)
            return False

    def _on_fx_preview(self, z1, z2, z3, z4, logo):
        if not self.window_visible:
            return
        cols = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in (z1, z2, z3, z4, logo)]
        self.push_js("window.onFxPreview", cols)

    def _on_fx_status(self, txt):
        self.fx_status = txt
        self.push_js("window.onFxStatus", txt)

    def _on_fx_fn_sync(self, hw_on, hw_br):
        led = self._led()
        led["on"] = bool(hw_on)
        if 1 <= hw_br <= 4:
            led["brightness"] = int(hw_br)
        self.toast.show(f"LEDs: {'ON' if hw_on else 'OFF'}", f"Brightness {led['brightness']}/4 (Fn Key)", "#00d4ff" if hw_on else "#94a3b8")
        self.schedule_tray_sync()
        self.push_full_state()

    def _stop_fx_only(self):
        self._led()["fx_mode"] = "off"
        if self.fx and self.fx.mode != "off":
            self.fx.set_mode("off")

    def _apply_hw_led(self, fade=False):
        if not self.h:
            return
        led = self._led()
        lvl = int(led.get("brightness", 4)) if led.get("on", True) else 0
        zones = [c.lstrip("#") for c in led["zones"]]
        logo = led["logo"].lstrip("#")
        eff = led.get("effect", "static")
        sp = int(led.get("speed", 3))
        wb = bool(led.get("white_balance", True))

        prev = self._last_led_sent
        use_fade = fade and bool(led.get("smooth_fade", True))
        if use_fade:
            n.smooth_fade_led(
                self.h, prev["zones"], prev["logo"], prev["level"],
                zones, logo, lvl, effect=eff, speed=sp, white_balance=wb,
            )
        else:
            n.send_led(self.h, eff, sp, lvl, zones, logo, white_balance=wb)

        self._last_led_sent = {"zones": list(zones), "logo": logo, "level": lvl}
        self.fx_status = "LEDs Off" if lvl == 0 else f"Hardware: {eff.title()}"

    def set_led_colors(self, zones, logo, smooth=False):
        led = self._led()
        led["zones"] = [c.lstrip("#").lower() for c in zones]
        led["logo"] = logo.lstrip("#").lower()
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        if led.get("fx_mode", "off") != "off":
            self._stop_fx_only()
        self._apply_hw_led(fade=smooth)
        self.schedule_save()
        if smooth:
            self.push_full_state()

    def set_hw_effect(self, eff):
        led = self._led()
        led["effect"] = eff
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        self._stop_fx_only()
        self._apply_hw_led(fade=(eff == "static"))
        self.schedule_save()
        self.push_full_state()

    def set_live_fx(self, mode, notify=False):
        led = self._led()
        if mode == "off":
            self._stop_fx_only()
            self._apply_hw_led(fade=True)
            if notify:
                self.toast.show("Live FX Stopped", f"Restored {led['effect'].title()}", "#00d4ff")
            self.schedule_save()
            self.push_full_state()
            return
        if not self._ensure_fx():
            return
        n.cancel_fade()
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        led["fx_mode"] = mode
        if self.h:
            self.h.appset(2, 80, 1)
            self.h.appset(2, 35, int(led["brightness"]))
        self.fx.brightness = int(led["brightness"])
        self.fx.white_balance = bool(led.get("white_balance", True))
        self.fx.sens = float(led.get("sens", 1.5))
        self.fx.fps = int(led.get("fx_fps", 10))
        self.fx.set_mode(mode)
        self.fx_status = f"Live FX: {mode.replace('_', ' ').title()} ({self.fx.fps} FPS)"
        if notify:
            self.toast.show(f"Live FX: {mode.replace('_', ' ').title()}", f"Smoothness {self.fx.fps} FPS", "#ff2a6d")
        self.schedule_save()
        self.push_full_state()

    def toggle_led_power(self, force_state=None, notify=True):
        led = self._led()
        target = (not led["on"]) if force_state is None else bool(force_state)
        led["on"] = target
        if not target:
            if self.fx and self.fx.mode != "off":
                self.fx.set_mode("off")
            self._apply_hw_led(fade=True)
        else:
            if led["brightness"] == 0:
                led["brightness"] = 4
            if led.get("fx_mode", "off") != "off" and self._ensure_fx():
                if self.h:
                    self.h.appset(2, 80, 1)
                    self.h.appset(2, 35, int(led["brightness"]))
                self.fx.brightness = int(led["brightness"])
                self.fx.white_balance = bool(led.get("white_balance", True))
                self.fx.fps = int(led.get("fx_fps", 10))
                self.fx.set_mode(led["fx_mode"])
                self.fx_status = f"Live FX: {led['fx_mode'].replace('_', ' ').title()} ({self.fx.fps} FPS)"
            else:
                self._apply_hw_led(fade=True)
        if notify:
            self.toast.show(f"LEDs: {'ON' if target else 'OFF'}", "Keyboard & Back Logo", "#22c55e" if target else "#94a3b8")
        self.schedule_save()
        self.push_full_state()

    def update_led_param(self, key, val):
        led = self._led()
        if key == "brightness":
            br = max(0, min(4, int(val)))
            led["brightness"] = br
            led["on"] = (br > 0)
            if self.fx:
                self.fx.brightness = br
                self.h.reset_fx_cache()
            if led.get("fx_mode", "off") != "off":
                if br == 0:
                    if self.fx:
                        self.fx.set_mode("off")
                    self._apply_hw_led(fade=False)
                else:
                    if self.h:
                        self.h.appset(2, 80, 1)
                        self.h.appset(2, 35, br)
                    if self.fx and self.fx.mode == "off":
                        self.fx.set_mode(led["fx_mode"])
            else:
                self._apply_hw_led(fade=False)
        elif key == "speed":
            led["speed"] = max(1, min(4, int(val)))
            if led.get("fx_mode", "off") == "off" and led["on"]:
                self._apply_hw_led(fade=False)
        elif key == "white_balance":
            led["white_balance"] = bool(val)
            if self.fx:
                self.fx.white_balance = bool(val)
                self.h.reset_fx_cache()
            if led.get("fx_mode", "off") == "off" and led["on"]:
                self._apply_hw_led(fade=False)
        elif key == "smooth_fade":
            led["smooth_fade"] = bool(val)
        elif key == "fx_fps":
            fps = max(4, min(15, int(val)))
            led["fx_fps"] = fps
            if self.fx:
                self.fx.fps = fps
                if self.fx.mode != "off":
                    self.fx_status = f"Live FX: {self.fx.mode.replace('_', ' ').title()} ({fps} FPS)"
                    self.push_js("window.onFxStatus", self.fx_status)
        elif key == "sens":
            led["sens"] = round(float(val), 2)
            if self.fx:
                self.fx.sens = float(val)
        self.schedule_save()
        if key in ("brightness", "white_balance", "smooth_fade"):
            self.push_full_state()

    # ---------------------------------------------------------------- Global Profiles & RGB Presets
    def apply_global_profile(self, name):
        prof = self.store["profiles"].get(name)
        if not prof:
            return
        self.store["active_profile"] = name
        prev_led = self._current_led_state()
        self.store["last_state"] = json.loads(json.dumps(prof))
        self._stop_fx_only()
        if self.h:
            n.apply_snapshot(self.h, prof, wait=False)
        led = self._led()
        fx_m = led.get("fx_mode", "off")
        if led.get("on", True) and fx_m != "off":
            self.set_live_fx(fx_m, notify=False)
        elif led.get("smooth_fade", True) and led.get("effect") == "static":
            self._last_led_sent = prev_led
            self._apply_hw_led(fade=True)
        _, acc, _, _ = MODE_META.get(prof.get("mode", "ent"), MODE_META["ent"])
        self.toast.show(f"Profile: {name}", f"{prof.get('mode','ent').title()} • Fan {prof.get('fan','auto').title()}", acc)
        self.schedule_save()
        self.push_full_state()

    def save_global_profile(self):
        name = self.store.get("active_profile") or self.store["profile_order"][0]
        self.store["active_profile"] = name
        self.store["profiles"][name] = json.loads(json.dumps(self._ls()))
        self._commit_save()
        self.toast.show(f"Saved: {name}", "Global profile updated", "#00d4ff")
        self.push_full_state()

    def rename_global_profile(self, new_name):
        old = self.store.get("active_profile") or self.store["profile_order"][0]
        new_name = (new_name or "").strip()[:16]
        if not new_name or new_name == old or new_name in self.store["profiles"]:
            return False
        self.store["profiles"][new_name] = self.store["profiles"].pop(old)
        idx = self.store["profile_order"].index(old)
        self.store["profile_order"][idx] = new_name
        self.store["active_profile"] = new_name
        self._commit_save()
        self.schedule_tray_sync()
        self.push_full_state()
        return True

    def apply_rgb_preset(self, name):
        preset = self.store["rgb_presets"].get(name)
        if not preset:
            return
        self.store["active_rgb_preset"] = name
        self._ls()["led"] = json.loads(json.dumps(preset))
        self._stop_fx_only()
        led = self._led()
        if not led.get("on", True):
            self._apply_hw_led(fade=True)
        elif led.get("fx_mode", "off") != "off":
            self.set_live_fx(led["fx_mode"], notify=False)
        else:
            self._apply_hw_led(fade=True)
        acc = "#" + led["logo"].lstrip("#")
        self.toast.show(f"RGB Preset: {name}", f"{led.get('effect','static').title()} lighting applied", acc)
        self.schedule_save()
        self.push_full_state()

    def save_rgb_preset(self):
        name = self.store.get("active_rgb_preset") or self.store["rgb_preset_order"][0]
        self.store["active_rgb_preset"] = name
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self._commit_save()
        self.toast.show(f"RGB Saved: {name}", "Lighting preset updated", "#00d4ff")
        self.push_full_state()

    def new_rgb_preset(self, name):
        name = (name or "").strip()[:16]
        if not name or name in self.store["rgb_presets"] or len(self.store["rgb_preset_order"]) >= 6:
            return False
        self.store["rgb_preset_order"].append(name)
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self.store["active_rgb_preset"] = name
        self._commit_save()
        self.schedule_tray_sync()
        self.push_full_state()
        return True

    def rename_rgb_preset(self, new_name):
        old = self.store.get("active_rgb_preset")
        new_name = (new_name or "").strip()[:16]
        if not old or not new_name or new_name == old or new_name in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"][new_name] = self.store["rgb_presets"].pop(old)
        idx = self.store["rgb_preset_order"].index(old)
        self.store["rgb_preset_order"][idx] = new_name
        self.store["active_rgb_preset"] = new_name
        self._commit_save()
        self.schedule_tray_sync()
        self.push_full_state()
        return True

    def delete_rgb_preset(self):
        cur = self.store.get("active_rgb_preset")
        if len(self.store["rgb_preset_order"]) <= 1 or cur not in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"].pop(cur)
        self.store["rgb_preset_order"].remove(cur)
        self.store["active_rgb_preset"] = self.store["rgb_preset_order"][0]
        self._commit_save()
        self.schedule_tray_sync()
        self.push_full_state()
        return True

    # ---------------------------------------------------------------- Window & Lifecycle
    def show_window(self):
        self.window_visible = True
        if self.win:
            try:
                self.win.show()
                self.win.restore()
            except Exception:
                pass
        self.push_full_state()

    def hide_window(self):
        self.window_visible = False
        if self.win:
            try:
                self.win.hide()
            except Exception:
                pass

    def quit_app(self):
        self.quitting = True
        self.stop_evt.set()
        n.cancel_fade()
        if self.fx:
            self.fx.stop()
        self.toast.stop()
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass
        if self.win:
            try:
                self.win.destroy()
            except Exception:
                pass

    # ---------------------------------------------------------------- Background Loops
    def on_webview_ready(self):
        self.icon = self._build_tray_icon()
        threading.Thread(target=self.icon.run, daemon=True).start()

        if self.h:
            def _startup():
                snap = json.loads(json.dumps(self._ls()))
                auto_p = bool(self.store["settings"].get("auto_power", False))
                n.apply_snapshot(self.h, snap, wait=self.start_hidden, skip_mode=auto_p)
                if auto_p:
                    ac = on_ac()
                    if ac is not None:
                        m = self.store["settings"].get("ac_mode", "ent") if ac else self.store["settings"].get("battery_mode", "quiet")
                        self.set_power_mode(m, notify=False)
                led = snap.get("led", {})
                fx_m = led.get("fx_mode", "off")
                if led.get("on", True) and fx_m != "off":
                    self.set_live_fx(fx_m, notify=False)
                self._last_led_sent = self._current_led_state()
                self.push_full_state()
            threading.Thread(target=_startup, daemon=True).start()

        def _cc_guard():
            while not self.stop_evt.is_set():
                if self.store["settings"].get("block_cc", True):
                    kill_control_center()
                if self.stop_evt.wait(CC_CHECK_SECS):
                    break
        threading.Thread(target=_cc_guard, daemon=True).start()

        threading.Thread(target=self._supervisor_loop, daemon=True).start()

    def _supervisor_loop(self):
        last_wall = time.time()
        last_tele = 0.0
        last_5s = 0.0
        last_ac_chk = 0.0
        pw = {"last": on_ac(), "cand": None, "n": 0}

        while not self.stop_evt.is_set():
            now_mono = time.monotonic()

            if show_requested():
                self.show_window()

            # Live telemetry + 60s sparklines ONLY while window is visible (0% CPU in tray)
            if self.window_visible and self.h and (now_mono - last_tele) >= 2.0:
                last_tele = now_mono
                try:
                    s = n.status(self.h)
                    if s["ret"] == 12:
                        pt = {
                            "cpu": s["cpu"], "gpu": s["gpu"],
                            "fan1": s["fan1"], "fan2": s["fan2"],
                            "duty1": s["duty1"], "duty2": s["duty2"],
                        }
                        self.history.append(pt)
                        if len(self.history) > 30:
                            self.history = self.history[-30:]
                        self.push_js("window.onTelemetry", {"now": pt, "history": self.history})

                        changed = False
                        cur_m = self._ls().get("mode", "ent")
                        if s["hw_mode"] and s["hw_mode"] != cur_m and not (cur_m == "turbo" and s["hw_mode"] == "perf"):
                            self._ls()["mode"] = s["hw_mode"]
                            lbl, acc, _, _ = MODE_META.get(s["hw_mode"], MODE_META["ent"])
                            self.toast.show(lbl, "Changed via Fn Hotkey", acc)
                            changed = True
                        if self._led().get("fx_mode", "off") == "off":
                            hw_led = n.get_led_hw_state(self.h)
                            if hw_led["on"] != self._led().get("on", True):
                                self._led()["on"] = hw_led["on"]
                                changed = True
                        if changed:
                            self.schedule_tray_sync()
                            self.push_full_state()
                except Exception:
                    pass

            if (now_mono - last_ac_chk) >= 3.0:
                last_ac_chk = now_mono
                if self.store["settings"].get("auto_power", False):
                    cur = on_ac()
                    if cur is not None and cur != pw["last"]:
                        pw["n"] = pw["n"] + 1 if cur == pw["cand"] else 1
                        pw["cand"] = cur
                        if pw["n"] >= 2:
                            pw["last"], pw["cand"], pw["n"] = cur, None, 0
                            m = self.store["settings"].get("ac_mode", "ent") if cur else self.store["settings"].get("battery_mode", "quiet")
                            self.set_power_mode(m, notify=True)
                    else:
                        pw["cand"], pw["n"] = None, 0

            if (now_mono - last_5s) >= 5.0:
                last_5s = now_mono
                now_wall = time.time()
                if (now_wall - last_wall) > 30 and self.store["settings"].get("reapply_on_wake", False) and self.h and self._led().get("fx_mode", "off") == "off":
                    print("Woke from sleep -> re-applying last state")
                    n.apply_snapshot(self.h, self._ls(), wait=True)
                last_wall = now_wall

                dim_mins = int(self.store["settings"].get("idle_dim_mins", 0))
                if dim_mins > 0 and self._led().get("on", True):
                    idle_s = n.get_idle_seconds()
                    if idle_s >= dim_mins * 60 and not self._idle_dimmed:
                        self._idle_dimmed = True
                        if self.fx:
                            self.fx.idle_dimmed = True
                        if self.h:
                            prev = self._last_led_sent
                            n.smooth_fade_led(self.h, prev["zones"], prev["logo"], prev["level"],
                                              prev["zones"], prev["logo"], 0,
                                              white_balance=bool(self._led().get("white_balance", True)))
                            self._last_led_sent["level"] = 0
                    elif idle_s < 3.0 and self._idle_dimmed:
                        self._idle_dimmed = False
                        if self.fx:
                            self.fx.idle_dimmed = False
                            self.h.reset_fx_cache()
                        if self._led().get("fx_mode", "off") == "off":
                            self._apply_hw_led(fade=True)
                elif self._idle_dimmed:
                    self._idle_dimmed = False
                    if self.fx:
                        self.fx.idle_dimmed = False

                if not self.window_visible and self.h:
                    try:
                        hw_id = self.h.read_appset(1, 1, 1)[0]
                        hw_mode = n.ID_TO_MODE.get(hw_id)
                        cur_m = self._ls().get("mode", "ent")
                        if hw_mode and hw_mode != cur_m and not (cur_m == "turbo" and hw_mode == "perf"):
                            self._ls()["mode"] = hw_mode
                            lbl, acc, _, _ = MODE_META.get(hw_mode, MODE_META["ent"])
                            self.toast.show(lbl, "Changed via Fn Hotkey", acc)
                            self.schedule_tray_sync()
                    except Exception:
                        pass

            self.stop_evt.wait(0.25)

    def _build_tray_icon(self):
        I = pystray.MenuItem
        c = self

        def profile_items():
            return [
                I(nm, (lambda name: lambda ic, it: c.apply_global_profile(name))(nm),
                  checked=(lambda name: lambda it: c.store.get("active_profile") == name)(nm), radio=True)
                for nm in c.store["profile_order"]
            ]

        def rgb_items():
            return [
                I(nm, (lambda name: lambda ic, it: c.apply_rgb_preset(name))(nm),
                  checked=(lambda name: lambda it: c.store.get("active_rgb_preset") == name)(nm), radio=True)
                for nm in c.store["rgb_preset_order"]
            ]

        fx_menu = pystray.Menu(
            I("Off (Hardware Effect)", lambda ic, it: c.set_live_fx("off", notify=True),
              checked=lambda it: c._led().get("fx_mode", "off") == "off", radio=True),
            I("Music EQ", lambda ic, it: c.set_live_fx("music_eq", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "music_eq", radio=True),
            I("Music Wave", lambda ic, it: c.set_live_fx("music_wave", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "music_wave", radio=True),
            I("Smooth Wave", lambda ic, it: c.set_live_fx("smooth_wave", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "smooth_wave", radio=True),
            I("Screen Ambilight", lambda ic, it: c.set_live_fx("ambient", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "ambient", radio=True),
            I("CPU/GPU Temp", lambda ic, it: c.set_live_fx("temps", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "temps", radio=True),
            I("Cyberpunk", lambda ic, it: c.set_live_fx("cyberpunk", notify=True),
              checked=lambda it: c._led().get("fx_mode") == "cyberpunk", radio=True),
        )

        menu = pystray.Menu(
            I("Open NitroZone", lambda ic, it: c.show_window(), default=True),
            I("Global Profiles", pystray.Menu(profile_items)),
            I("RGB Presets", pystray.Menu(rgb_items)),
            pystray.Menu.SEPARATOR,
            I("Mode: Quiet", lambda ic, it: c.set_power_mode("quiet"),
              checked=lambda it: c._ls().get("mode") == "quiet", radio=True),
            I("Mode: Entertainment", lambda ic, it: c.set_power_mode("ent"),
              checked=lambda it: c._ls().get("mode") == "ent", radio=True),
            I("Mode: Performance", lambda ic, it: c.set_power_mode("perf"),
              checked=lambda it: c._ls().get("mode") == "perf", radio=True),
            I("Mode: Turbo", lambda ic, it: c.set_power_mode("turbo"),
              checked=lambda it: c._ls().get("mode") == "turbo", radio=True),
            pystray.Menu.SEPARATOR,
            I("Fan: Auto", lambda ic, it: c.set_fan_mode("auto"),
              checked=lambda it: c._ls().get("fan") == "auto", radio=True),
            I("Fan: Maximum", lambda ic, it: c.set_fan_mode("max"),
              checked=lambda it: c._ls().get("fan") == "max", radio=True),
            pystray.Menu.SEPARATOR,
            I("LEDs On", lambda ic, it: c.toggle_led_power(),
              checked=lambda it: c._led().get("on", True)),
            I("Live FX", fx_menu),
            pystray.Menu.SEPARATOR,
            I("Charge Limit (70-80%)", lambda ic, it: c.set_charge("limit", 70, 80),
              checked=lambda it: c._ls().get("charge", {}).get("what") == "limit", radio=True),
            I("Full Charge (100%)", lambda ic, it: c.set_charge("full"),
              checked=lambda it: c._ls().get("charge", {}).get("what") == "full", radio=True),
            pystray.Menu.SEPARATOR,
            I("Quit", lambda ic, it: c.quit_app()),
        )
        mode = c._ls().get("mode", "ent")
        self._last_icon_mode = mode
        return pystray.Icon("NitroZone", make_icon(mode), f"NitroZone v{VERSION} ({mode.title()})", menu)


class BridgeApi:
    """Clean JS-exposed API surface for WebView2."""
    def __init__(self, core):
        self._c = core

    def get_state(self): return self._c.get_state_payload()
    def set_power_mode(self, m): self._c.set_power_mode(m); return True
    def set_fan_mode(self, f): return self._c.set_fan_mode(f)
    def set_charge(self, w, st=70, sp=80): return self._c.set_charge(w, st, sp)
    def read_charge(self): return self._c.read_charge_hw()
    def switch_gpu_mux(self, t): return self._c.switch_gpu_mux(t)
    def set_refresh(self, hz): return self._c.set_refresh(hz)
    def toggle_kbd_lock(self, k): self._c.toggle_kbd_lock(k); return True
    def toggle_camera(self): self._c.toggle_camera(); return True
    def update_setting(self, k, v): return self._c.update_setting(k, v)
    def set_led_colors(self, zones, logo, smooth=False): self._c.set_led_colors(zones, logo, smooth); return True
    def set_hw_effect(self, eff): self._c.set_hw_effect(eff); return True
    def set_live_fx(self, mode): self._c.set_live_fx(mode, notify=False); return True
    def toggle_led_power(self): self._c.toggle_led_power(notify=False); return True
    def update_led_param(self, k, v): self._c.update_led_param(k, v); return True
    def apply_global_profile(self, nm): self._c.apply_global_profile(nm); return True
    def save_global_profile(self): self._c.save_global_profile(); return True
    def rename_global_profile(self, nm): return self._c.rename_global_profile(nm)
    def apply_rgb_preset(self, nm): self._c.apply_rgb_preset(nm); return True
    def save_rgb_preset(self): self._c.save_rgb_preset(); return True
    def new_rgb_preset(self, nm): return self._c.new_rgb_preset(nm)
    def rename_rgb_preset(self, nm): return self._c.rename_rgb_preset(nm)
    def delete_rgb_preset(self): return self._c.delete_rgb_preset()


def _run():
    if not single_instance():
        return
    start_hidden = "--minimized" in sys.argv
    core = NitroCore(DLL_PATH, start_hidden=start_hidden)
    api = BridgeApi(core)

    ui_path = os.path.join(n.resource_dir(), "ui", "index.html")
    if os.path.exists(ui_path):
        with open(ui_path, "r", encoding="utf-8") as f:
            ui_html = f.read()
    else:
        ui_html = (
            "<body style='background:#0b0e14;color:#ff2a6d;font-family:Segoe UI;padding:24px'>"
            f"<h2>UI file missing</h2><p>Expected: {ui_path}</p></body>"
        )

    win = webview.create_window(
        f"NitroZone v{VERSION}",
        html=ui_html,
        js_api=api,
        width=980,
        height=740,
        min_size=(840, 620),
        background_color="#0b0e14",
        hidden=start_hidden,
    )
    core.win = win

    def on_closing():
        if core.quitting:
            return True
        core.hide_window()
        return False

    win.events.closing += on_closing
    webview.start(func=core.on_webview_ready, gui="edgechromium")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    if getattr(sys, "frozen", False):
        try:
            err_fp = open(os.path.join(DATA_DIR, "error.log"), "a", encoding="utf-8")
            sys.stderr = err_fp
            faulthandler.enable(file=err_fp, all_threads=True)
        except Exception:
            pass
    try:
        _run()
    except Exception:
        with open(os.path.join(DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write("\n--- " + time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc())
        raise


if __name__ == "__main__":
    main()