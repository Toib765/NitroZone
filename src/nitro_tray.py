r"""
nitro_tray.py - NitroZone v2.0.5 (PySide6 Qt UI + QSystemTrayIcon + Built-in Laptop Kbd Idle Dim).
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

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

import nitroctl as n
import nitro_toast
import nitro_widgets as w

VERSION = "2.0.5"
DLL_PATH = n.find_dll()
DATA_DIR = n.DATA_DIR
ERROR_LOG_MAX_BYTES = 512 * 1024
_IS_WIN = (os.name == "nt")

CC_PROCS = ["cc40.exe"]
CC_CHECK_SECS = 10
_mutex = None
_show_evt = None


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


def _rotate_error_log(log_path):
    try:
        if os.path.exists(log_path) and os.path.getsize(log_path) >= ERROR_LOG_MAX_BYTES:
            os.replace(log_path, log_path + ".old")
    except OSError:
        pass


class SignalBridge(QObject):
    state_changed = Signal()
    telemetry_ready = Signal(dict, list)
    fx_preview = Signal(list)
    fx_status = Signal(str)
    log_line = Signal(str)
    show_window = Signal()


class LogCapture:
    """Line-buffered, timestamped stdout capture for the Activity Log terminal."""
    def __init__(self, bridge):
        self._bridge = bridge
        self._lines = []
        self._partial = ""
        self._lock = threading.Lock()

    def write(self, s):
        if not s:
            return
        emitted = []
        with self._lock:
            self._partial += s
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                if line.strip():
                    stamped = f"[{time.strftime('%H:%M:%S')}] {line}\n"
                    self._lines.append(stamped)
                    emitted.append(stamped)
            if len(self._lines) > 400:
                self._lines = self._lines[-250:]
        for line in emitted:
            self._bridge.log_line.emit(line)

    def flush(self):
        pass

    def clear(self):
        with self._lock:
            self._lines.clear()
            self._partial = ""

    def dump(self):
        with self._lock:
            return "".join(self._lines)


class NitroCore:
    def __init__(self, dll_path, bridge, start_hidden=False):
        self.dll_path = dll_path
        self.bridge = bridge
        self.start_hidden = start_hidden
        self.window_visible = not start_hidden
        self.quitting = False
        self._stopped = False
        self.fx = None
        self.h = None
        self.stop_evt = threading.Event()
        self.toast = nitro_toast.ToastManager()
        self.logger = LogCapture(bridge)
        sys.stdout = self.logger

        self.store = n.load_state()
        self.toast.enabled = bool(self.store["settings"].get("toast_osd", True))

        # Charge limit stays None until BIOS answers cleanly (manual-only, never touched on boot/profiles)
        self.charge_state = None
        self.kbd_locks = {"fn_lock": True, "win_lock": False, "swap_win_fn": False}
        self.camera_on = True
        self.quiet_hz = False
        self.autostart_on = n.is_autostart_enabled()
        self.gpu_mux = n.detect_gpu_mux()
        self.cur_hz, self.avail_hz = n.get_display_refresh_info()
        self.fx_status = "Hardware: Static"

        self.history = []
        self._last_led_sent = self._current_led_state()
        self._save_timer = None
        self._save_pending = False
        self._save_lock = threading.Lock()
        self._appset_timer = None  # debounced LED AppSettings commit after a colour drag settles
        self._appset_lock = threading.Lock()
        self._profile_gen = 0
        self._profile_lock = threading.Lock()
        self._idle_dimmed = False
        self._idle_lock = threading.Lock()

        # Built-in laptop keyboard Raw Input monitor (0% idle CPU, instant wake)
        self.kbd_mon = n.LaptopKeyboardMonitor(on_activity=self._on_laptop_kbd_activity)

        try:
            self.h = n.Dchu(self.dll_path)
            print(f"NitroZone v{VERSION} (Qt) connected: {self.dll_path}")
            self._sync_hw_toggles()
        except Exception as e:
            print(f"DLL connection error: {e}")

    def _ls(self):
        return self.store["last_state"]

    def _led(self):
        return self.store["last_state"]["led"]

    def preferred_charge_window(self):
        cfg = self.store["settings"]
        st = int(cfg.get("charge_start", 70))
        sp = int(cfg.get("charge_stop", 80))
        if not (40 <= st <= 95 and st < sp <= 100):
            return 70, 80
        return st, sp

    def _current_led_state(self):
        led = self._led()
        return {
            "zones": list(led.get("zones", ["ffffff"] * 4)),
            "logo": led.get("logo", "00d4ff"),
            "level": int(led.get("brightness", 4)) if led.get("on", True) else 0,
        }

    def _apply_charge_reading(self, ch):
        if ch is None:
            return
        pref_st, pref_sp = self.preferred_charge_window()
        if ch["on"]:
            st, sp = ch["start"], ch["stop"]
            self.charge_state = {"what": "limit", "start": st, "stop": sp}
            if 40 <= st <= 95 and st < sp <= 100 and (st != pref_st or sp != pref_sp):
                self.store["settings"]["charge_start"] = st
                self.store["settings"]["charge_stop"] = sp
                self.schedule_save()
        else:
            self.charge_state = {"what": "full", "start": pref_st, "stop": pref_sp}

    def _sync_hw_toggles(self):
        if not self.h:
            return
        try:
            self.kbd_locks = n.get_kbd_locks(self.h)
            self.camera_on = n.get_camera(self.h)
            self.quiet_hz = n.get_quiet_refresh_saver(self.h)
            self._apply_charge_reading(n.charge_get(self.h))
        except Exception as e:
            print("HW toggle sync note:", e)

    def schedule_save(self):
        with self._save_lock:
            self._save_pending = True
            if self._save_timer:
                self._save_timer.cancel()
            self._save_timer = threading.Timer(0.45, self._commit_save)
            self._save_timer.daemon = True
            self._save_timer.start()

    def _commit_save(self):
        with self._save_lock:
            if self._save_timer:
                self._save_timer.cancel()
                self._save_timer = None
            self._save_pending = False
        # Another thread may be mutating the store (RuntimeError: dict changed size during iteration): retry a few times.
        snapshot = None
        for _ in range(5):
            try:
                snapshot = json.loads(json.dumps(self.store))
                break
            except RuntimeError:
                time.sleep(0.02)
            except Exception as e:
                print("save_state snapshot error:", e)
                return
        if snapshot is None:
            print("save_state skipped: store busy (will save on next change)")
            return
        try:
            n.save_state(snapshot)
        except Exception as e:
            print("save_state error:", e)

    # ---------------------------------------------------------------- Built-in Laptop Keyboard Idle Wake
    def _on_laptop_kbd_activity(self):
        if not self._idle_dimmed:
            return
        with self._idle_lock:
            if not self._idle_dimmed:
                return
            self._idle_dimmed = False
        threading.Thread(target=self._wake_from_idle_dim, daemon=True).start()

    def _wake_from_idle_dim(self):
        if not self.h or not self._led().get("on", True):
            return
        print("laptop keyboard activity -> waking backlight")
        if self.fx:
            self.fx.idle_dimmed = False
            self.h.reset_fx_cache()
        if self._led().get("fx_mode", "off") == "off":
            self._apply_hw_led(fade=True, update_appset=False)

    # ---------------------------------------------------------------- Hardware Actions (Validated)
    def set_power_mode(self, mode, notify=True):
        if not self.h or not n.set_mode(self.h, mode):
            if notify:
                self.toast.show("Mode Change Failed", "BIOS driver did not respond", "#ff2a6d")
            self.bridge.state_changed.emit()
            return False
        ls = self._ls()
        ls["mode"] = mode
        ls["fan"] = "auto"
        if notify:
            lbl, acc, _, _ = w.MODE_META.get(mode, w.MODE_META["ent"])
            self.toast.show(lbl, "Fan: Auto", acc)
        self.schedule_save()
        self.bridge.state_changed.emit()
        return True

    def set_fan_mode(self, fan, notify=True):
        mode = self._ls().get("mode", "ent")
        if fan == "noiseless" and mode != "ent":
            return False, "Noiseless fan is only supported in Entertainment mode."
        if fan == "custom" and mode not in ("ent", "perf"):
            return False, "Custom fan curve is only supported in Entertainment or Performance mode."
        if not self.h or not n.set_fan(self.h, fan, mode):
            if notify:
                self.toast.show("Fan Change Failed", "BIOS driver did not respond", "#ff2a6d")
            self.bridge.state_changed.emit()
            return False, "BIOS rejected or failed the fan command."
        self._ls()["fan"] = fan
        if notify:
            _, acc, _, _ = w.MODE_META.get(mode, w.MODE_META["ent"])
            self.toast.show(f"Fan: {fan.title()}", f"Active in {mode.title()} mode", acc)
        self.schedule_save()
        self.bridge.state_changed.emit()
        return True, ""

    def set_charge(self, what, start=None, stop=None, notify=True):
        """Manual-only BIOS charge limit write (never invoked by boot, wake, or profiles)."""
        if not self.h:
            return False, "BIOS driver not connected."
        if what == "limit":
            if start is None or stop is None:
                start, stop = self.preferred_charge_window()
            start, stop = int(start), int(stop)
            if start >= stop:
                return False, "Start % must be lower than Stop %."
            if not n.charge_set(self.h, "limit", start, stop):
                if notify:
                    self.toast.show("Charge Limit Failed", "BIOS write failed", "#ff2a6d")
                self.bridge.state_changed.emit()
                return False, "BIOS rejected the charge limit command."
            self.charge_state = {"what": "limit", "start": start, "stop": stop}
            self.store["settings"]["charge_start"] = start
            self.store["settings"]["charge_stop"] = stop
            self.schedule_save()
            if notify:
                self.toast.show("Battery Limit ON", f"Charges {start}% – {stop}%", "#22c55e")
        else:
            if not n.charge_set(self.h, "full"):
                if notify:
                    self.toast.show("Full Charge Failed", "BIOS write failed", "#ff2a6d")
                self.bridge.state_changed.emit()
                return False, "BIOS rejected the full charge command."
            pref_st, pref_sp = self.preferred_charge_window()
            self.charge_state = {"what": "full", "start": pref_st, "stop": pref_sp}
            if notify:
                self.toast.show("Battery Full Charge", "Charging up to 100%", "#f59e0b")
        self.bridge.state_changed.emit()
        return True, ""

    def read_charge_hw(self):
        if not self.h:
            return
        self._apply_charge_reading(n.charge_get(self.h))
        self.bridge.state_changed.emit()

    def switch_gpu_mux(self, target):
        if not self.h:
            return False
        ok = n.set_gpu_mux(self.h, target)
        if ok:
            subprocess.Popen(["shutdown", "/r", "/t", "2", "/c", "NitroZone: Applying GPU MUX Switch"])
        else:
            self.toast.show("GPU MUX Switch Failed", "BIOS driver did not respond", "#ff2a6d")
        return ok

    def set_refresh(self, hz):
        if n.set_refresh_rate(int(hz)):
            self.cur_hz = int(hz)
            self.toast.show(f"Display: {hz} Hz", "Panel refresh rate updated", "#00d4ff")
            self.bridge.state_changed.emit()

    def toggle_kbd_lock(self, key):
        new_locks = dict(self.kbd_locks)
        new_locks[key] = not new_locks[key]
        if not self.h or not n.set_kbd_locks(self.h, new_locks["fn_lock"], new_locks["win_lock"], new_locks["swap_win_fn"]):
            self.toast.show("Keyboard Switch Failed", "BIOS driver did not respond", "#ff2a6d")
            self.bridge.state_changed.emit()
            return
        self.kbd_locks = new_locks
        names = {"win_lock": "Win-Key Lock", "fn_lock": "Fn-Key Lock", "swap_win_fn": "Swap Win-Fn"}
        st = "ON" if self.kbd_locks[key] else "OFF"
        self.toast.show(f"{names[key]}: {st}", "Hardware keyboard switch", "#f59e0b" if self.kbd_locks[key] else "#94a3b8")
        self.bridge.state_changed.emit()

    def toggle_camera(self):
        target = not self.camera_on
        if not self.h or not n.set_camera(self.h, target):
            self.toast.show("Camera Switch Failed", "BIOS driver did not respond", "#ff2a6d")
            self.bridge.state_changed.emit()
            return
        self.camera_on = target
        self.toast.show(f"Camera: {'ON' if self.camera_on else 'OFF'}", "Hardware privacy switch", "#22c55e" if self.camera_on else "#ff2a6d")
        self.bridge.state_changed.emit()

    def update_setting(self, key, val):
        if key == "autostart":
            def _do_auto():
                ok = n.autostart(bool(val), self.dll_path)
                if ok:
                    self.autostart_on = bool(val)
                else:
                    self.toast.show("Autostart Failed", "Could not update Task Scheduler", "#ff2a6d")
                self.bridge.state_changed.emit()
            threading.Thread(target=_do_auto, daemon=True).start()
            return
        if key == "quiet_hz":
            self.quiet_hz = bool(val)
            if self.h:
                n.set_quiet_refresh_saver(self.h, self.quiet_hz)
            self.bridge.state_changed.emit()
            return
        if key == "boot_led":
            if self.h and not n.set_boot_effect(self.h, bool(val)):
                self.toast.show("Boot LED Failed", "BIOS driver did not respond", "#ff2a6d")
                self.bridge.state_changed.emit()
                return
            self.store["settings"]["boot_led"] = bool(val)
            self.schedule_save()
            self.bridge.state_changed.emit()
            return
        self.store["settings"][key] = val
        if key == "toast_osd":
            self.toast.enabled = bool(val)
        elif key == "idle_dim_secs":
            self.kbd_mon.touch()
            if int(val) == 0 and self._idle_dimmed:
                self._on_laptop_kbd_activity()
        self.schedule_save()
        self.bridge.state_changed.emit()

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
        if not self.window_visible or self._led().get("fx_mode", "off") == "off":
            return
        cols = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in (z1, z2, z3, z4, logo)]
        self.bridge.fx_preview.emit(cols)

    def _on_fx_status(self, txt):
        if self._led().get("fx_mode", "off") == "off":
            return
        self.fx_status = txt
        self.bridge.fx_status.emit(txt)

    def _on_fx_fn_sync(self, hw_on, hw_br):
        led = self._led()
        led["on"] = bool(hw_on)
        if 1 <= hw_br <= 4:
            led["brightness"] = int(hw_br)
        self.toast.show(f"LEDs: {'ON' if hw_on else 'OFF'}", f"Brightness {led['brightness']}/4 (Fn Key)", "#00d4ff" if hw_on else "#94a3b8")
        self.schedule_save()
        self.bridge.state_changed.emit()

    def _stop_fx_only(self):
        self._led()["fx_mode"] = "off"
        if self.fx and self.fx.mode != "off":
            self.fx.set_mode("off")

    def _apply_hw_led(self, fade=False, update_appset=True):
        if not self.h:
            return
        if update_appset:  # a full write (effect, preset, power, fade) supersedes a pending post-drag commit
            self._cancel_led_commit()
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
                update_appset=update_appset,
            )
        else:
            n.send_led(self.h, eff, sp, lvl, zones, logo, white_balance=wb, update_appset=update_appset)

        self._last_led_sent = {"zones": list(zones), "logo": logo, "level": lvl}
        self.fx_status = "LEDs Off" if lvl == 0 else f"Hardware: {eff.title()}"

    def _reset_idle_for_manual_led(self):
        self._idle_dimmed = False
        self.kbd_mon.touch()
        if self.fx:
            self.fx.idle_dimmed = False

    def set_led_colors(self, zones, logo, smooth=False):
        self._reset_idle_for_manual_led()
        led = self._led()
        was_on = led.get("on", True)
        led["zones"] = [c.lstrip("#").lower() for c in zones]
        led["logo"] = logo.lstrip("#").lower()
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        if led.get("fx_mode", "off") != "off":
            self._stop_fx_only()
        # Drag tick (smooth=False): send just the frame; AppSettings are written once when the drag settles
        # (the picker's drag paths never send a final smooth=True commit, so a debounced commit does it).
        # If the LEDs were off, the very first tick must also write the 'on' flag, otherwise the Fn-sync poll reads
        # the stale 0 mid-drag, flips the UI back to OFF and the debounced commit aborts.
        commit_now = smooth or not was_on
        self._apply_hw_led(fade=smooth, update_appset=commit_now)
        if commit_now:
            self._cancel_led_commit()
        else:
            self._schedule_led_commit()
        self.schedule_save()
        self.bridge.state_changed.emit()

    def _schedule_led_commit(self):
        with self._appset_lock:
            if self._appset_timer:
                self._appset_timer.cancel()
            self._appset_timer = threading.Timer(0.5, self._commit_led_appset)
            self._appset_timer.daemon = True
            self._appset_timer.start()

    def _cancel_led_commit(self):
        with self._appset_lock:
            if self._appset_timer:
                self._appset_timer.cancel()
                self._appset_timer = None

    def _commit_led_appset(self):
        with self._appset_lock:
            self._appset_timer = None
        led = self._led()
        if not self.h or self._idle_dimmed or not led.get("on", True) or led.get("fx_mode", "off") != "off":
            return
        self._apply_hw_led(fade=False, update_appset=True)

    def set_hw_effect(self, eff):
        self._reset_idle_for_manual_led()
        led = self._led()
        led["effect"] = eff
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        self._stop_fx_only()
        self._apply_hw_led(fade=(eff == "static"))
        self.schedule_save()
        self.bridge.state_changed.emit()

    def set_live_fx(self, mode, notify=False):
        self._reset_idle_for_manual_led()
        led = self._led()
        if mode == "off":
            self._stop_fx_only()
            self._apply_hw_led(fade=True)
            if notify:
                self.toast.show("Live FX Stopped", f"Restored {led['effect'].title()}", "#00d4ff")
            self.schedule_save()
            self.bridge.state_changed.emit()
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
        self.bridge.state_changed.emit()

    def toggle_led_power(self, force_state=None, notify=True):
        self._reset_idle_for_manual_led()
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
        self.bridge.state_changed.emit()

    def update_led_param(self, key, val):
        led = self._led()
        if key == "brightness":
            self._reset_idle_for_manual_led()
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
            if led.get("fx_mode", "off") == "off" and led["on"] and not self._idle_dimmed:
                self._apply_hw_led(fade=False)
        elif key == "white_balance":
            led["white_balance"] = bool(val)
            if self.fx:
                self.fx.white_balance = bool(val)
                self.h.reset_fx_cache()
            if led.get("fx_mode", "off") == "off" and led["on"] and not self._idle_dimmed:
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
                    self.bridge.fx_status.emit(self.fx_status)
        elif key == "sens":
            led["sens"] = round(float(val), 2)
            if self.fx:
                self.fx.sens = float(val)
        self.schedule_save()
        if key in ("brightness", "white_balance", "smooth_fade"):
            self.bridge.state_changed.emit()

    # ---------------------------------------------------------------- Global Profiles (Serialized) & RGB Presets
    def apply_global_profile(self, name):
        prof = self.store["profiles"].get(name)
        if not prof:
            return
        self._profile_gen += 1
        gen = self._profile_gen
        snap = json.loads(json.dumps(prof))
        snap.pop("charge", None)

        def _apply_worker():
            with self._profile_lock:
                if gen != self._profile_gen:
                    return
                if not self.h:
                    self.toast.show(f"Profile Failed: {name}", "BIOS driver not connected", "#ff2a6d")
                    self.bridge.state_changed.emit()
                    return
                self._reset_idle_for_manual_led()
                prev_fx = self._led().get("fx_mode", "off")
                prev_on = self._led().get("on", True)
                self._stop_fx_only()
                ok = n.apply_snapshot(self.h, snap, wait=False)
                if gen != self._profile_gen:
                    return
                if not ok:
                    if prev_fx != "off":  # failed apply: put the Live FX that was running back instead of leaving it stopped
                        if prev_on:
                            self.set_live_fx(prev_fx, notify=False)
                        else:  # LEDs were switched off: keep them off, just remember the FX mode
                            self._led()["fx_mode"] = prev_fx
                    self.toast.show(f"Profile Failed: {name}", "BIOS driver did not respond", "#ff2a6d")
                    self.bridge.state_changed.emit()
                    return
                self.store["active_profile"] = name
                self.store["last_state"] = snap
                self._last_led_sent = self._current_led_state()
                led = self._led()
                fx_m = led.get("fx_mode", "off")
                if led.get("on", True) and fx_m != "off":
                    self.set_live_fx(fx_m, notify=False)
                else:
                    lvl = int(led.get("brightness", 4)) if led.get("on", True) else 0
                    self.fx_status = "LEDs Off" if lvl == 0 else f"Hardware: {led.get('effect', 'static').title()}"
                _, acc, _, _ = w.MODE_META.get(snap.get("mode", "ent"), w.MODE_META["ent"])
                self.toast.show(f"Profile: {name}", f"{snap.get('mode','ent').title()} • Fan {snap.get('fan','auto').title()}", acc)
                self.schedule_save()
                self.bridge.state_changed.emit()

        threading.Thread(target=_apply_worker, daemon=True).start()

    def save_global_profile(self):
        name = self.store.get("active_profile") or self.store["profile_order"][0]
        self.store["active_profile"] = name
        snap = json.loads(json.dumps(self._ls()))
        snap.pop("charge", None)
        self.store["profiles"][name] = snap
        self._commit_save()
        self.toast.show(f"Saved: {name}", "Global profile updated", "#00d4ff")
        self.bridge.state_changed.emit()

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
        self.bridge.state_changed.emit()
        return True

    def apply_rgb_preset(self, name):
        preset = self.store["rgb_presets"].get(name)
        if not preset:
            return
        self._reset_idle_for_manual_led()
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
        self.bridge.state_changed.emit()

    def save_rgb_preset(self):
        name = self.store.get("active_rgb_preset") or self.store["rgb_preset_order"][0]
        self.store["active_rgb_preset"] = name
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self._commit_save()
        self.toast.show(f"RGB Saved: {name}", "Lighting preset updated", "#00d4ff")
        self.bridge.state_changed.emit()

    def new_rgb_preset(self, name):
        name = (name or "").strip()[:16]
        if not name or name in self.store["rgb_presets"] or len(self.store["rgb_preset_order"]) >= 6:
            return False
        self.store["rgb_preset_order"].append(name)
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self.store["active_rgb_preset"] = name
        self._commit_save()
        self.bridge.state_changed.emit()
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
        self.bridge.state_changed.emit()
        return True

    def delete_rgb_preset(self):
        cur = self.store.get("active_rgb_preset")
        if len(self.store["rgb_preset_order"]) <= 1 or cur not in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"].pop(cur)
        self.store["rgb_preset_order"].remove(cur)
        self.store["active_rgb_preset"] = self.store["rgb_preset_order"][0]
        self._commit_save()
        self.bridge.state_changed.emit()
        return True

    # ---------------------------------------------------------------- Background Threads
    def start_background(self):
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
                if self.charge_state is None:
                    self._sync_hw_toggles()
                self.bridge.state_changed.emit()
            threading.Thread(target=_startup, daemon=True).start()

        def _cc_guard():
            while not self.stop_evt.is_set():
                if self.store["settings"].get("block_cc", True):
                    kill_control_center()
                if self.stop_evt.wait(CC_CHECK_SECS):
                    break
        threading.Thread(target=_cc_guard, daemon=True).start()
        threading.Thread(target=self._supervisor_loop, daemon=True).start()

    def sync_led_from_hw(self):
        """Pull LED on/off and brightness changed with the Fn keys into app state (hardware-effect mode only;
        Live FX syncs itself). Returns True when something changed."""
        if not self.h or self._idle_dimmed or self._led().get("fx_mode", "off") != "off":
            return False
        hw = n.get_led_hw_state(self.h)
        led = self._led()
        changed = False
        if hw["on"] != led.get("on", True):
            led["on"] = hw["on"]
            changed = True
        if hw["on"] and 1 <= hw["brightness"] <= 4 and hw["brightness"] != led.get("brightness", 4):
            led["brightness"] = hw["brightness"]
            changed = True
        if changed:
            self._last_led_sent = self._current_led_state()
            self.schedule_save()  # keep Fn-key changes across a reboot (boot re-applies the saved state)
        return changed

    def _reapply_after_wake(self):
        """Re-apply state after sleep. With Live FX running only power/fan are re-sent (the FX keeps painting the LEDs)."""
        if not self.h:
            return
        snap = self._ls()
        if self._led().get("fx_mode", "off") == "off":
            print("Woke from sleep -> re-applying last state")
            n.apply_snapshot(self.h, snap, wait=True)
        else:
            print("Woke from sleep -> re-applying power/fan (Live FX keeps running)")
            n.apply_snapshot(self.h, {"mode": snap.get("mode"), "fan": snap.get("fan")}, wait=True)
            self.h.reset_fx_cache()

    def _supervisor_loop(self):
        last_wall = time.time()
        last_tele = 0.0
        last_1s = 0.0
        last_5s = 0.0
        last_ac_chk = 0.0
        pw = {"last": on_ac(), "cand": None, "n": 0}

        while not self.stop_evt.is_set():
            now_mono = time.monotonic()

            if show_requested():
                self.bridge.show_window.emit()

            if (now_mono - last_1s) >= 1.0:
                last_1s = now_mono
                dim_secs = int(self.store["settings"].get("idle_dim_secs", 0))
                if dim_secs > 0 and self._led().get("on", True):
                    if self.kbd_mon.idle_seconds() >= dim_secs and not self._idle_dimmed:
                        with self._idle_lock:
                            if not self._idle_dimmed:
                                self._idle_dimmed = True
                                print(f"laptop keyboard idle ({dim_secs}s) -> dimming backlight")
                                if self.fx:
                                    self.fx.idle_dimmed = True
                                if self.h:
                                    prev = self._last_led_sent
                                    n.smooth_fade_led(
                                        self.h, prev["zones"], prev["logo"], prev["level"],
                                        prev["zones"], prev["logo"], 0,
                                        white_balance=bool(self._led().get("white_balance", True)),
                                        update_appset=False,
                                    )
                                    self._last_led_sent["level"] = 0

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
                        self.bridge.telemetry_ready.emit(pt, list(self.history))

                        changed = False
                        cur_m = self._ls().get("mode", "ent")
                        if s["hw_mode"] and s["hw_mode"] != cur_m and not (cur_m == "turbo" and s["hw_mode"] == "perf"):
                            self._ls()["mode"] = s["hw_mode"]
                            self.schedule_save()
                            lbl, acc, _, _ = w.MODE_META.get(s["hw_mode"], w.MODE_META["ent"])
                            self.toast.show(lbl, "Changed via Fn Hotkey", acc)
                            changed = True
                        if self.sync_led_from_hw():
                            changed = True
                        if changed:
                            self.bridge.state_changed.emit()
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
                if (now_wall - last_wall) > 30 and self.store["settings"].get("reapply_on_wake", False) and self.h:
                    self._reapply_after_wake()
                last_wall = now_wall

                if not self.window_visible and self.h:
                    try:
                        hw_id = self.h.read_appset(1, 1, 1)[0]
                        hw_mode = n.ID_TO_MODE.get(hw_id)
                        cur_m = self._ls().get("mode", "ent")
                        if hw_mode and hw_mode != cur_m and not (cur_m == "turbo" and hw_mode == "perf"):
                            self._ls()["mode"] = hw_mode
                            self.schedule_save()
                            lbl, acc, _, _ = w.MODE_META.get(hw_mode, w.MODE_META["ent"])
                            self.toast.show(lbl, "Changed via Fn Hotkey", acc)
                            self.bridge.state_changed.emit()
                        if self.sync_led_from_hw():  # Fn LED on/off + brightness while hidden (two cheap reads / 5 s)
                            self.bridge.state_changed.emit()
                    except Exception:
                        pass

            self.stop_evt.wait(0.25)

    def stop(self):
        with self._save_lock:
            if self._stopped:
                return
            self._stopped = True
            self.quitting = True
            pending = self._save_pending
            if self._save_timer:
                self._save_timer.cancel()
                self._save_timer = None
        self.stop_evt.set()
        with self._appset_lock:
            pending_led = self._appset_timer is not None
            if self._appset_timer:
                self._appset_timer.cancel()
                self._appset_timer = None
        if pending_led:  # quit right after a colour drag: still write the LED AppSettings
            self._commit_led_appset()
        if pending:
            self._commit_save()
        n.cancel_fade()
        self.kbd_mon.stop()
        if self.fx:
            self.fx.stop()
        self.toast.stop()


class NitroWindow(QMainWindow):
    def __init__(self, core, bridge):
        super().__init__()
        self.core = core
        self.bridge = bridge
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self._dark_bar_applied = False
        self._syncing_ui = False
        self._last_tray_mode = None

        self.setWindowTitle(f"NitroZone v{VERSION}")
        self.resize(980, 740)
        self.setMinimumSize(840, 620)
        self.setWindowIcon(w.make_tray_icon(core._ls().get("mode", "ent")))

        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(90)
        self._drag_timer.timeout.connect(self._flush_drag_color)
        self._pending_color = None

        self._pill_sig = {}
        self._tray_sig = None
        self._build_ui()
        self._no_wheel = w.install_no_wheel(self)
        self._build_tray()

        bridge.state_changed.connect(self.refresh_all)
        bridge.telemetry_ready.connect(self.on_telemetry)
        bridge.fx_preview.connect(self.on_fx_preview)
        bridge.fx_status.connect(self.on_fx_status)
        bridge.log_line.connect(self.on_log_line)
        bridge.show_window.connect(self.bring_to_front)

        self.log_box.setPlainText(self.core.logger.dump())
        self.log_box.moveCursor(QTextCursor.MoveOperation.End)
        self.refresh_all()

    def showEvent(self, event):
        super().showEvent(event)
        self.core.window_visible = True
        if not self._dark_bar_applied:
            self._dark_bar_applied = True
            w.apply_dark_titlebar(self)

    def closeEvent(self, event):
        if self.core.quitting or QApplication.instance().closingDown():
            event.accept()
        else:
            event.ignore()
            self.core.window_visible = False
            self.hide()

    def prepare_shutdown(self, _manager=None):
        self.core.stop()
        self.tray.hide()
        self.close()

    def bring_to_front(self):
        self.core.window_visible = True
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.core.sync_led_from_hw()
        self.refresh_all()

    def quit_app(self):
        self.core.stop()
        self.tray.hide()
        QApplication.instance().quit()

    # ---------------------------------------------------------------- UI Layout
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("rootBg")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top = QFrame()
        top.setObjectName("topBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 10, 16, 10)
        tl.setSpacing(10)

        logo = QLabel("⚡")
        logo.setFixedSize(28, 28)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #00d4ff,stop:1 #ff2a6d);"
            "color: #090c12; font-weight: 900; font-size: 14px; border-radius: 8px;"
        )
        title = QLabel("NITROZONE")
        title.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 0.8px;")
        ver = QLabel(f"v{VERSION}")
        ver.setObjectName("badge")
        ver.setStyleSheet("color: #94a3b8; border-radius: 10px; padding: 2px 7px;")

        pill = QFrame()
        pill.setObjectName("pill")
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(10, 4, 12, 4)
        pl.setSpacing(8)
        self.conn_dot = QLabel("●")
        self.conn_dot.setStyleSheet("color: #22c55e; font-size: 10px;")
        self.hdr_tele = QLabel("CPU --°C  |  GPU --°C  |  Fans -- / -- RPM")
        self.hdr_tele.setStyleSheet("font-size: 12px; font-weight: 600;")
        pl.addWidget(self.conn_dot)
        pl.addWidget(self.hdr_tele)

        tl.addWidget(logo)
        tl.addWidget(title)
        tl.addWidget(ver)
        tl.addWidget(pill)
        tl.addStretch(1)

        p_lbl = QLabel("Profiles")
        p_lbl.setObjectName("muted")
        tl.addWidget(p_lbl)
        self.prof_layout = QHBoxLayout()
        self.prof_layout.setSpacing(5)
        tl.addLayout(self.prof_layout)
        self.prof_btns = {}

        btn_psave = QPushButton("Save")
        btn_psave.setProperty("size", "sm")
        btn_psave.clicked.connect(self.core.save_global_profile)
        btn_pren = QPushButton("Rename")
        btn_pren.setProperty("size", "sm")
        btn_pren.clicked.connect(self.rename_global_dialog)
        tl.addWidget(btn_psave)
        tl.addWidget(btn_pren)
        outer.addWidget(top)

        nav = QHBoxLayout()
        nav.setContentsMargins(16, 10, 16, 4)
        nav.setSpacing(8)
        self.btn_tab_perf = QPushButton("⚡  Performance && System")
        self.btn_tab_perf.setObjectName("tabBtn")
        self.btn_tab_perf.clicked.connect(lambda: self.switch_tab(0))
        self.btn_tab_led = QPushButton("✦  Lighting Studio")
        self.btn_tab_led.setObjectName("tabBtn")
        self.btn_tab_led.clicked.connect(lambda: self.switch_tab(1))
        nav.addWidget(self.btn_tab_perf)
        nav.addWidget(self.btn_tab_led)
        nav.addStretch(1)
        outer.addLayout(nav)

        self.stack = QStackedWidget()
        self.perf_scroll = self._wrap_scroll(self._build_perf_page())
        self.led_scroll = self._wrap_scroll(self._build_led_page())
        self.stack.addWidget(self.perf_scroll)
        self.stack.addWidget(self.led_scroll)
        outer.addWidget(self.stack, 1)
        self.switch_tab(0)

    def _wrap_scroll(self, widget):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(widget)
        return sc

    def switch_tab(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate((self.btn_tab_perf, self.btn_tab_led)):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    # ---------------------------------------------------------------- Page 1: Performance & System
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
            b.clicked.connect(lambda _=False, m=key: self.core.set_power_mode(m))
            p_row.addWidget(b, 1)
            self.mode_btns[key] = b
        p_lay.addLayout(p_row)
        r1.addWidget(p_card, 1)

        f_card, f_lay = w.make_card("Fan Control")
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
        self.temp_chart = w.SparklineChart([
            ("cpu", "#00d4ff", QColor(0, 212, 255, 65)),
            ("gpu", "#ff2a6d", QColor(255, 42, 109, 60)),
        ], 25, 100)
        tl.addWidget(self.temp_chart)
        r2.addWidget(tc, 1)

        self.lbl_g_fan = QLabel("CPU -- RPM  •  GPU -- RPM")
        self.lbl_g_fan.setStyleSheet("font-size: 11px; font-weight: 700; color: #22c55e;")
        fc, fl = w.make_card("Fan Speeds (Last 60s)", bullet_color="#22c55e", right_widget=self.lbl_g_fan)
        self.fan_chart = w.SparklineChart([
            ("fan1", "#22c55e", QColor(34, 197, 94, 60)),
            ("fan2", "#f59e0b", QColor(245, 158, 11, 55)),
        ], 0, 5600)
        fl.addWidget(self.fan_chart)
        r2.addWidget(fc, 1)
        lay.addLayout(r2)

        cc, cl = w.make_card("Battery Charge Limit (Manual Only — Saved Directly in BIOS)")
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
        btn_ch_read = QPushButton("Read Hardware")
        btn_ch_read.setProperty("size", "sm")
        btn_ch_read.clicked.connect(self.core.read_charge_hw)

        crow.addWidget(self.charge_badge)
        l1 = QLabel("Start below"); l1.setObjectName("muted")
        l2 = QLabel("Stop at"); l2.setObjectName("muted")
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

        hc, hl = w.make_card("Hardware Switches (Verified)")
        mux_row = QHBoxLayout()
        mux_row.setSpacing(8)
        mux_lbl = QLabel("GPU MUX (Reboot):")
        mux_lbl.setStyleSheet("font-weight: 600;")
        self.btn_mux_disc = QPushButton("Discrete GPU Only")
        self.btn_mux_disc.clicked.connect(lambda: self.confirm_mux("discrete"))
        self.btn_mux_hyb = QPushButton("MSHybrid (iGPU + RTX)")
        self.btn_mux_hyb.clicked.connect(lambda: self.confirm_mux("mshybrid"))
        mux_row.addWidget(mux_lbl)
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
            b.clicked.connect(lambda _=False, hz=r: self.core.set_refresh(hz))
            mux_row.addWidget(b)
            self.hz_btns[r] = b
        hl.addLayout(mux_row)

        tog_row = QHBoxLayout()
        tog_row.setSpacing(8)
        self.btn_win_lock = QPushButton("Win-Key Lock: OFF")
        self.btn_win_lock.clicked.connect(lambda: self.core.toggle_kbd_lock("win_lock"))
        self.btn_fn_lock = QPushButton("Fn-Key Lock: ON")
        self.btn_fn_lock.clicked.connect(lambda: self.core.toggle_kbd_lock("fn_lock"))
        self.btn_swap_fn = QPushButton("Swap Win-Fn: OFF")
        self.btn_swap_fn.clicked.connect(lambda: self.core.toggle_kbd_lock("swap_win_fn"))
        self.btn_camera = QPushButton("Camera: ON")
        self.btn_camera.clicked.connect(self.core.toggle_camera)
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
        self.cb_bat_mode.currentIndexChanged.connect(lambda: self._upd_setting("battery_mode", self.cb_bat_mode.currentData()))
        self.sw_quiet_hz = w.ToggleSwitch("Quiet 60Hz on battery (Acer FnKey)")
        self.sw_quiet_hz.toggled.connect(lambda v: self._upd_setting("quiet_hz", v))

        sr2.addWidget(self.sw_auto_pow)
        la = QLabel("AC:"); la.setObjectName("muted")
        lb = QLabel("Battery:"); lb.setObjectName("muted")
        sr2.addWidget(la); sr2.addWidget(self.cb_ac_mode)
        sr2.addWidget(lb); sr2.addWidget(self.cb_bat_mode)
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

    # ---------------------------------------------------------------- Page 2: Lighting Studio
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
        self.btn_led_power.clicked.connect(lambda: self.core.toggle_led_power(notify=False))
        self.sw_wb = w.ToggleSwitch("True White Calibration")
        self.sw_wb.toggled.connect(lambda v: self._upd_led("white_balance", v))
        self.sw_fade = w.ToggleSwitch("Smooth Color Fade")
        self.sw_fade.toggled.connect(lambda v: self._upd_led("smooth_fade", v))
        ilbl = QLabel("Laptop Kbd Idle Dim:")
        ilbl.setObjectName("muted")
        self.cb_idle_dim = QComboBox()
        for val, lbl in ((0, "Off"), (30, "30 sec"), (60, "1 min"), (180, "3 min"),
                         (300, "5 min"), (600, "10 min"), (900, "15 min")):
            self.cb_idle_dim.addItem(lbl, val)
        self.cb_idle_dim.currentIndexChanged.connect(lambda: self._upd_setting("idle_dim_secs", int(self.cb_idle_dim.currentData())))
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

        for txt, fn in (("Save", self.core.save_rgb_preset), ("+ New", self.new_rgb_dialog),
                        ("Rename", self.rename_rgb_dialog), ("Delete", self.core.delete_rgb_preset)):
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
        for key, title, sub in ((0, "Zone 1", "Sub"), (1, "Zone 2", "Bass"), (2, "Zone 3", "Mids"),
                                (3, "Zone 4", "Highs"), ("logo", "Back Logo", "Lid")):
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

        ec, el = w.make_card("Hardware Modes (0% CPU)")
        hw_grid = QGridLayout()
        hw_grid.setSpacing(6)
        self.hw_eff_btns = {}
        for idx, eff in enumerate(n.EFFECTS.keys()):
            b = QPushButton(eff.title())
            b.setProperty("size", "sm")
            b.clicked.connect(lambda _=False, e=eff: self.core.set_hw_effect(e))
            hw_grid.addWidget(b, idx // 4, idx % 4)
            self.hw_eff_btns[eff] = b
        el.addLayout(hw_grid)

        el.addSpacing(8)
        fx_hdr = QHBoxLayout()
        d2 = QLabel("●"); d2.setStyleSheet("color: #ff2a6d; font-size: 9px;")
        l2 = QLabel("LIVE FX (MUSIC / SCREEN / TEMPS)"); l2.setObjectName("cardTitle")
        fx_hdr.addWidget(d2); fx_hdr.addWidget(l2); fx_hdr.addStretch(1)
        el.addLayout(fx_hdr)

        fx_grid = QGridLayout()
        fx_grid.setSpacing(6)
        self.fx_btns = {}
        for idx, (lbl, fid) in enumerate([
            ("Music EQ", "music_eq"), ("Music Wave", "music_wave"), ("Ambilight", "ambient"),
            ("Temp RGB", "temps"), ("Smooth Wave", "smooth_wave"), ("Cyberpunk", "cyberpunk"),
        ]):
            b = QPushButton(lbl)
            b.setProperty("size", "sm")
            b.clicked.connect(lambda _=False, m=fid: self.core.set_live_fx(m))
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
            ln = QLabel(name); ln.setObjectName("muted")
            lv = QLabel(""); lv.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 11px;")
            h.addWidget(ln); h.addStretch(1); h.addWidget(lv)
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            if tint:
                s.setProperty("tint", tint)
            s.valueChanged.connect(on_val)
            col.addLayout(h)
            col.addWidget(s)
            sl_row.addLayout(col, 1)
            return s, lv

        self.sl_br, self.lbl_br = mk_slider("Brightness", 0, 4, "", "#00d4ff", lambda v: self._on_slider("brightness", v))
        self.sl_sp, self.lbl_sp = mk_slider("HW Effect Speed", 1, 4, "", "#00d4ff", lambda v: self._on_slider("speed", v))
        self.sl_fps, self.lbl_fps = mk_slider("FX Smoothness", 4, 15, "green", "#22c55e", lambda v: self._on_slider("fx_fps", v))
        self.sl_sens, self.lbl_sens = mk_slider("Music Sensitivity", 5, 35, "nitro", "#ff2a6d", lambda v: self._on_slider("sens", v / 10.0))
        sll.addLayout(sl_row)
        lay.addWidget(slc)
        lay.addStretch(1)
        return page

    # ---------------------------------------------------------------- Native Qt System Tray
    def _build_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray_menu = QMenu()
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            self.bring_to_front()

    def _rebuild_tray_menu(self):
        c = self.core
        ls = c._ls()
        led = c._led()
        sig = (tuple(c.store["profile_order"]), c.store.get("active_profile"),
               tuple(c.store["rgb_preset_order"]), c.store.get("active_rgb_preset"),
               ls.get("mode"), ls.get("fan"), bool(led.get("on", True)), led.get("fx_mode", "off"),
               (c.charge_state or {}).get("what"), c.preferred_charge_window())
        if sig == self._tray_sig:  # menu would be identical: don't tear it down on every colour-drag tick
            return
        self._tray_sig = sig
        m = self.tray_menu
        m.clear()

        act_open = QAction("Open NitroZone", m)
        font = act_open.font(); font.setBold(True); act_open.setFont(font)
        act_open.triggered.connect(self.bring_to_front)
        m.addAction(act_open)

        pm = m.addMenu("Global Profiles")
        pg = QActionGroup(pm)
        for nm in c.store["profile_order"]:
            a = QAction(nm, pm, checkable=True)
            a.setChecked(c.store.get("active_profile") == nm)
            a.triggered.connect(lambda _=False, name=nm: c.apply_global_profile(name))
            pg.addAction(a); pm.addAction(a)

        rm = m.addMenu("RGB Presets")
        rg = QActionGroup(rm)
        for nm in c.store["rgb_preset_order"]:
            a = QAction(nm, rm, checkable=True)
            a.setChecked(c.store.get("active_rgb_preset") == nm)
            a.triggered.connect(lambda _=False, name=nm: c.apply_rgb_preset(name))
            rg.addAction(a); rm.addAction(a)

        m.addSeparator()
        mg = QActionGroup(m)
        for lbl, key in (("Mode: Quiet", "quiet"), ("Mode: Entertainment", "ent"),
                         ("Mode: Performance", "perf"), ("Mode: Turbo", "turbo")):
            a = QAction(lbl, m, checkable=True)
            a.setChecked(ls.get("mode") == key)
            a.triggered.connect(lambda _=False, k=key: c.set_power_mode(k))
            mg.addAction(a); m.addAction(a)

        m.addSeparator()
        fg = QActionGroup(m)
        for lbl, key in (("Fan: Auto", "auto"), ("Fan: Maximum", "max")):
            a = QAction(lbl, m, checkable=True)
            a.setChecked(ls.get("fan") == key)
            a.triggered.connect(lambda _=False, k=key: c.set_fan_mode(k))
            fg.addAction(a); m.addAction(a)

        m.addSeparator()
        a_led = QAction("LEDs On", m, checkable=True)
        a_led.setChecked(bool(led.get("on", True)))
        a_led.triggered.connect(lambda: c.toggle_led_power())
        m.addAction(a_led)

        fxm = m.addMenu("Live FX")
        fxg = QActionGroup(fxm)
        for lbl, key in (("Off (Hardware Effect)", "off"), ("Music EQ", "music_eq"), ("Music Wave", "music_wave"),
                         ("Smooth Wave", "smooth_wave"), ("Screen Ambilight", "ambient"),
                         ("CPU/GPU Temp", "temps"), ("Cyberpunk", "cyberpunk")):
            a = QAction(lbl, fxm, checkable=True)
            a.setChecked(led.get("fx_mode", "off") == key)
            a.triggered.connect(lambda _=False, k=key: c.set_live_fx(k, notify=True))
            fxg.addAction(a); fxm.addAction(a)

        m.addSeparator()
        cg = QActionGroup(m)
        ch_w = (c.charge_state or {}).get("what")
        ch_st, ch_sp = c.preferred_charge_window()
        a_lim = QAction(f"Charge Limit ({ch_st}-{ch_sp}%)", m, checkable=True)
        a_lim.setChecked(ch_w == "limit")
        a_lim.triggered.connect(lambda _=False, st=ch_st, sp=ch_sp: c.set_charge("limit", st, sp))
        a_full = QAction("Full Charge (100%)", m, checkable=True)
        a_full.setChecked(ch_w == "full")
        a_full.triggered.connect(lambda: c.set_charge("full"))
        cg.addAction(a_lim); cg.addAction(a_full)
        m.addAction(a_lim); m.addAction(a_full)

        m.addSeparator()
        a_quit = QAction("Quit", m)
        a_quit.triggered.connect(self.quit_app)
        m.addAction(a_quit)

        mode = ls.get("mode", "ent")
        if mode != self._last_tray_mode:
            self._last_tray_mode = mode
            ic = w.make_tray_icon(mode)
            self.tray.setIcon(ic)
            self.setWindowIcon(ic)
            self.tray.setToolTip(f"NitroZone v{VERSION} ({mode.title()})")

    # ---------------------------------------------------------------- Handlers & Dialogs
    def _upd_setting(self, key, val):
        if not self._syncing_ui:
            self.core.update_setting(key, val)

    def _upd_led(self, key, val):
        if not self._syncing_ui:
            self.core.update_led_param(key, val)

    def _on_slider(self, key, val):
        self._refresh_slider_labels()
        if not self._syncing_ui:
            self.core.update_led_param(key, val)

    def on_fan_click(self, fan):
        ok, msg = self.core.set_fan_mode(fan)
        if not ok:
            QMessageBox.information(self, "Fan Mode", msg)

    def on_charge_limit(self):
        st = int(self.cb_ch_start.currentText())
        sp = int(self.cb_ch_stop.currentText())
        ok, msg = self.core.set_charge("limit", st, sp)
        if not ok:
            QMessageBox.warning(self, "Charge Limit", msg)

    def on_charge_full(self):
        ok, msg = self.core.set_charge("full")
        if not ok:
            QMessageBox.warning(self, "Charge Limit", msg)

    def confirm_mux(self, target):
        if self.core.gpu_mux == target:
            QMessageBox.information(self, "GPU MUX Switch", f"Already running in {target.upper()} mode.")
            return
        lbl = "Discrete GPU Only (RTX 5050)" if target == "discrete" else "MSHybrid (Intel iGPU + RTX 5050)"
        res = QMessageBox.question(
            self,
            "Confirm GPU MUX Switch & Restart",
            f"Switch hardware GPU mode to {lbl}?\n\nWindows will restart immediately for the BIOS switch to take effect. Save open work first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if res == QMessageBox.StandardButton.Yes:
            self.core.switch_gpu_mux(target)

    def rename_global_dialog(self):
        cur = self.core.store.get("active_profile", "Daily")
        txt, ok = QInputDialog.getText(self, "Rename Global Profile", f"New name for '{cur}':", text=cur)
        if ok and txt.strip():
            self.core.rename_global_profile(txt.strip())

    def new_rgb_dialog(self):
        txt, ok = QInputDialog.getText(self, "New RGB Preset", "Enter name for lighting preset (lighting only):")
        if ok and txt.strip():
            self.core.new_rgb_preset(txt.strip())

    def rename_rgb_dialog(self):
        cur = self.core.store.get("active_rgb_preset", "Preset")
        txt, ok = QInputDialog.getText(self, "Rename RGB Preset", f"New name for '{cur}':", text=cur)
        if ok and txt.strip():
            self.core.rename_rgb_preset(txt.strip())

    def toggle_log(self):
        vis = not self.log_box.isVisible()
        self.log_box.setVisible(vis)
        self.btn_log_clear.setVisible(vis)
        self.btn_log_toggle.setText("Hide Activity Log ▾" if vis else "Show Activity Log ▸")
        if vis:
            self.log_box.moveCursor(QTextCursor.MoveOperation.End)
            self.log_box.ensureCursorVisible()
            QTimer.singleShot(30, lambda: self.perf_scroll.verticalScrollBar().setValue(
                self.perf_scroll.verticalScrollBar().maximum()
            ))

    def clear_log(self):
        self.core.logger.clear()
        self.log_box.clear()

    # ---------------------------------------------------------------- Multi-Zone & Color Picker
    def toggle_zone(self, key):
        if key in self.selected_zones:
            if len(self.selected_zones) > 1:
                self.selected_zones.remove(key)
        else:
            self.selected_zones.add(key)
        led = self.core._led()
        if key in self.selected_zones:
            hx = led["logo"] if key == "logo" else led["zones"][key]
            self.picker.set_hex(hx, notify=False)
        self._refresh_zone_strip()

    def select_all_zones(self):
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self.picker.set_hex(self.core._led()["zones"][0], notify=False)
        self._refresh_zone_strip()

    def select_solo_zone(self):
        self.selected_zones = {0}
        self.picker.set_hex(self.core._led()["zones"][0], notify=False)
        self._refresh_zone_strip()

    def on_color_picked(self, hx, smooth):
        led = self.core._led()
        zones = list(led["zones"])
        logo = led["logo"]
        clean = hx.lstrip("#").lower()
        for z in self.selected_zones:
            if z == "logo":
                logo = clean
            else:
                zones[z] = clean
        led["zones"], led["logo"] = zones, logo
        self._refresh_zone_strip()
        if smooth:
            self._drag_timer.stop()
            self.core.set_led_colors(zones, logo, smooth=True)
        else:
            self._pending_color = (zones, logo)
            if not self._drag_timer.isActive():
                self._drag_timer.start()

    def _flush_drag_color(self):
        if self._pending_color:
            zones, logo = self._pending_color
            self._pending_color = None
            self.core.set_led_colors(zones, logo, smooth=False)

    # ---------------------------------------------------------------- Live Signal Slots
    def on_telemetry(self, pt, hist):
        gtxt = "Sleep" if pt["gpu"] is None else f"{pt['gpu']}°C"
        self.hdr_tele.setText(f"CPU {pt['cpu']}°C  |  GPU {gtxt}  |  Fans {pt['fan1']} / {pt['fan2']} RPM")
        self.lbl_g_temp.setText(f"CPU {pt['cpu']}°C  •  GPU {gtxt}")
        self.lbl_g_fan.setText(f"CPU {pt['fan1']} RPM  •  GPU {pt['fan2']} RPM")
        self.temp_chart.set_history(hist)
        self.fan_chart.set_history(hist)

    def on_fx_preview(self, cols):
        if not self.isVisible() or self.stack.currentIndex() != 1:
            return
        if self.core._led().get("fx_mode", "off") == "off":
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

    # ---------------------------------------------------------------- Full UI Sync
    def _refresh_slider_labels(self):
        self.lbl_br.setText(f"{self.sl_br.value()} / 4")
        self.lbl_sp.setText(f"{self.sl_sp.value()} / 4")
        fps = self.sl_fps.value()
        tag = "Low CPU" if fps <= 6 else ("Balanced" if fps <= 10 else "Ultra Smooth")
        self.lbl_fps.setText(f"{fps} FPS ({tag})")
        self.lbl_sens.setText(f"{self.sl_sens.value() / 10.0:.1f}x")

    def _refresh_zone_strip(self):
        led = self.core._led()
        for key in (0, 1, 2, 3, "logo"):
            hx = led["logo"] if key == "logo" else led["zones"][key]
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
            c = self.core
            st = c.store
            ls = c._ls()
            led = c._led()
            cfg = st["settings"]

            self.conn_dot.setStyleSheet(f"color: {'#22c55e' if c.h else '#ff2a6d'}; font-size: 10px;")

            self._rebuild_pills(self.prof_layout, self.prof_btns, st["profile_order"],
                                st.get("active_profile"), c.apply_global_profile)
            self._rebuild_pills(self.rgb_preset_layout, self.rgb_preset_btns, st["rgb_preset_order"],
                                st.get("active_rgb_preset"), c.apply_rgb_preset)

            mode_acc = {"quiet": "green", "ent": "cyan", "perf": "amber", "turbo": "nitro"}
            for k, b in self.mode_btns.items():
                w.set_accent(b, mode_acc[k] if ls.get("mode") == k else "")
            for k, b in self.fan_btns.items():
                w.set_accent(b, "cyan" if ls.get("fan") == k else "")

            ch = c.charge_state
            pref_st, pref_sp = c.preferred_charge_window()
            if ch is None:
                self.charge_badge.setText("BIOS NOT READY")
                self.charge_badge.setStyleSheet("color: #94a3b8;")
                self.cb_ch_start.setCurrentText(str(pref_st))
                self.cb_ch_stop.setCurrentText(str(pref_sp))
                w.set_accent(self.btn_ch_lim, "")
                w.set_accent(self.btn_ch_full, "")
            else:
                is_lim = (ch.get("what") == "limit")
                if is_lim:
                    self.charge_badge.setText(f"LIMIT ON: {ch.get('start', pref_st)}% – {ch.get('stop', pref_sp)}%")
                    self.charge_badge.setStyleSheet("color: #22c55e;")
                    self.cb_ch_start.setCurrentText(str(ch.get("start", pref_st)))
                    self.cb_ch_stop.setCurrentText(str(ch.get("stop", pref_sp)))
                else:
                    self.charge_badge.setText("FULL CHARGE (100%)")
                    self.charge_badge.setStyleSheet("color: #f59e0b;")
                    self.cb_ch_start.setCurrentText(str(pref_st))
                    self.cb_ch_stop.setCurrentText(str(pref_sp))
                w.set_accent(self.btn_ch_lim, "green" if is_lim else "")
                w.set_accent(self.btn_ch_full, "amber" if not is_lim else "")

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
            if idx_ac >= 0: self.cb_ac_mode.setCurrentIndex(idx_ac)
            idx_bat = self.cb_bat_mode.findData(cfg.get("battery_mode", "quiet"))
            if idx_bat >= 0: self.cb_bat_mode.setCurrentIndex(idx_bat)
            idx_dim = self.cb_idle_dim.findData(int(cfg.get("idle_dim_secs", 0)))
            if idx_dim >= 0: self.cb_idle_dim.setCurrentIndex(idx_dim)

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

            self.sl_br.setValue(int(led.get("brightness", 4)))
            self.sl_sp.setValue(int(led.get("speed", 3)))
            self.sl_fps.setValue(int(led.get("fx_fps", 10)))
            self.sl_sens.setValue(int(round(float(led.get("sens", 1.5)) * 10)))
            self._refresh_slider_labels()
            self._refresh_zone_strip()

            first_z = next(iter(self.selected_zones), 0)
            target = (led["logo"] if first_z == "logo" else led["zones"][first_z]).lstrip("#").lower()
            if self.picker.current_hex() != "#" + target:  # equal -> skip: set_hex re-derives HSV from 8-bit RGB and nudges the cursor
                self.picker.set_hex(target, notify=False)
            self._rebuild_tray_menu()
        finally:
            self._syncing_ui = False


def _run():
    if not single_instance():
        return
    start_hidden = "--minimized" in sys.argv
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(w.DARK_QSS)

    bridge = SignalBridge()
    core = NitroCore(DLL_PATH, bridge, start_hidden=start_hidden)
    win = NitroWindow(core, bridge)
    app.commitDataRequest.connect(win.prepare_shutdown)
    app.aboutToQuit.connect(core.stop)
    core.start_background()

    if not start_hidden:
        win.show()

    sys.exit(app.exec())


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    err_path = os.path.join(DATA_DIR, "error.log")
    if getattr(sys, "frozen", False):
        try:
            _rotate_error_log(err_path)
            err_fp = open(err_path, "a", encoding="utf-8")
            sys.stderr = err_fp
            faulthandler.enable(file=err_fp, all_threads=True)
        except Exception:
            pass
    try:
        _run()
    except Exception:
        _rotate_error_log(err_path)
        with open(err_path, "a", encoding="utf-8") as f:
            f.write("\n--- " + time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc())
        raise


if __name__ == "__main__":
    main()