r"""
nitro_tray.py - Nitro Control v2.1: Crash-Safe Dynamic Tray + Fast Auto-Resume.
"""
import ctypes
import faulthandler
import os
import queue
import sys
import threading
import time
import traceback

import pystray
from PIL import Image, ImageDraw

import nitro_gui
import nitroctl as n

VERSION = "2.1"
HERE = n.app_dir()
DLL_PATH = os.path.join(HERE, "InsydeDCHU.dll")
DATA_DIR = n.DATA_DIR

_IS_WINDOWS = os.name == "nt"
CC_PROCS = ["cc40.exe"]
CC_CHECK_SECS = 10
POWER_TICK_MS = 3000
UI_TICK_MS = 250
_mutex = None
_show_evt = None

MODE_ICON_COLORS = {
    "quiet": ((34, 197, 94), (134, 239, 172)),
    "ent": ((0, 212, 255), (125, 249, 255)),
    "perf": ((245, 158, 11), (253, 224, 71)),
    "turbo": ((255, 42, 109), (255, 150, 180)),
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
    if not _IS_WINDOWS:
        return True
    try:
        k = _k32()
        _mutex = k.CreateMutexW(None, False, "Local\\NitroCtlTray")
        if k.GetLastError() in (183, 5):
            h = k.OpenEventW(0x0002, False, "Local\\NitroCtlShow")
            if h:
                k.SetEvent(ctypes.c_void_p(h))
                k.CloseHandle(ctypes.c_void_p(h))
            return False
        _show_evt = k.CreateEventW(None, False, False, "Local\\NitroCtlShow")
    except Exception:
        pass
    return True


def show_requested():
    if not (_IS_WINDOWS and _show_evt):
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


def _terminate(pid):
    k = _k32()
    h = k.OpenProcess(0x0001, False, pid)
    if h:
        k.TerminateProcess(ctypes.c_void_p(h), 1)
        k.CloseHandle(ctypes.c_void_p(h))


def kill_control_center():
    if not _IS_WINDOWS:
        return 0
    killed = 0
    try:
        for pid, name in _list_processes():
            if name.lower() in CC_PROCS:
                _terminate(pid)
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
    if not _IS_WINDOWS:
        return None
    s = _SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    return {0: False, 1: True}.get(s.ACLineStatus)


_ICON_CACHE = {}


def make_icon(mode="ent"):
    if mode in _ICON_CACHE:
        return _ICON_CACHE[mode]
    ring, bolt = MODE_ICON_COLORS.get(mode, MODE_ICON_COLORS["ent"])
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, 60, 60), radius=14, fill=(15, 18, 25), outline=ring, width=5)
    d.polygon([(36, 12), (20, 36), (32, 36), (26, 52), (44, 28), (32, 28)], fill=bolt)
    _ICON_CACHE[mode] = img
    return img


def make_tray(app, start_hidden):
    q = queue.Queue()
    post = q.put
    icon_ref = [None]
    last_icon_mode = [app.mode_val]
    tray_sync_job = [None]

    def _do_tray_sync():
        tray_sync_job[0] = None
        ic = icon_ref[0]
        if not ic:
            return
        if app.mode_val != last_icon_mode[0]:
            last_icon_mode[0] = app.mode_val
            try:
                ic.icon = make_icon(app.mode_val)
                ic.title = f"Nitro Control v{VERSION} ({app.mode_val.title()})"
            except Exception:
                pass
        try:
            ic.update_menu()
        except Exception:
            pass

    def schedule_tray_sync():
        # Debounce tray Win32 menu rebuilds so rapid slider drags never crash pystray
        if tray_sync_job[0] is not None:
            app.after_cancel(tray_sync_job[0])
        tray_sync_job[0] = app.after(300, _do_tray_sync)

    app.on_state_change = schedule_tray_sync

    def show_window():
        def _go():
            app.deiconify()
            app.lift()
            app.focus_force()
            app.start_poll()
        post(_go)

    def hide_window():
        app.stop_poll()
        app.withdraw()

    def drain():
        while True:
            try:
                fn = q.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as e:
                print("tray action error:", e)
        if show_requested():
            app.deiconify()
            app.lift()
            app.focus_force()
            app.start_poll()
        app.after(UI_TICK_MS, drain)

    # Auto-resume last state on startup
    if app.h:
        def startup_apply():
            snap = dict(app.store["last_state"])
            auto_p = bool(app.auto_power_var.get())
            n.apply_snapshot(app.h, snap, wait=start_hidden, skip_mode=auto_p)
            if auto_p:
                ac = on_ac()
                if ac is not None:
                    m = app.ac_mode_var.get() if ac else app.bat_mode_var.get()
                    post(lambda: app.set_power_mode(m))
            fx_m = snap.get("led", {}).get("fx_mode", "off")
            if snap.get("led", {}).get("on", True) and fx_m != "off":
                post(lambda: app.select_live_fx(fx_m))
        threading.Thread(target=startup_apply, daemon=True).start()

    last_ts = [time.time()]
    idle_dimmed = [False]

    def watch():
        now = time.time()
        if now - last_ts[0] > 30 and app.reapply_wake_var.get() and app.h and app.fx_mode_val == "off":
            snap = app.current_snapshot()
            print("Woke from sleep -> re-applying last state")
            threading.Thread(target=lambda: n.apply_snapshot(app.h, snap, wait=True), daemon=True).start()
        last_ts[0] = now

        dim_mins = int(app.idle_dim_var.get())
        if dim_mins > 0 and app.led_on:
            idle_s = n.get_idle_seconds()
            if idle_s >= dim_mins * 60 and not idle_dimmed[0]:
                idle_dimmed[0] = True
                app.set_idle_dim(True)
            elif idle_s < 3.0 and idle_dimmed[0]:
                idle_dimmed[0] = False
                app.set_idle_dim(False)
        elif idle_dimmed[0]:
            idle_dimmed[0] = False
            app.set_idle_dim(False)

        if app.h and app.state() == "withdrawn":
            try:
                hw_id = app.h.read_appset(1, 1, 1)[0]
                hw_mode = n.ID_TO_MODE.get(hw_id)
                if hw_mode and hw_mode != app.mode_val and not (app.mode_val == "turbo" and hw_mode == "perf"):
                    app.mode_val = hw_mode
                    app._refresh_all_highlights()
                    schedule_tray_sync()
            except Exception:
                pass

        app.after(5000, watch)

    pw = {"last": on_ac(), "cand": None, "n": 0}

    def power_tick():
        if app.auto_power_var.get():
            cur = on_ac()
            if cur is not None and cur != pw["last"]:
                pw["n"] = pw["n"] + 1 if cur == pw["cand"] else 1
                pw["cand"] = cur
                if pw["n"] >= 2:
                    pw["last"], pw["cand"], pw["n"] = cur, None, 0
                    m = app.ac_mode_var.get() if cur else app.bat_mode_var.get()
                    print(f"Power source: {'AC' if cur else 'Battery'} -> {m}")
                    app.set_power_mode(m)
            else:
                pw["cand"], pw["n"] = None, 0
        app.after(POWER_TICK_MS, power_tick)

    stop_evt = threading.Event()

    def cc_guard():
        while True:
            if app.block_cc_var.get():
                kill_control_center()
            if stop_evt.wait(CC_CHECK_SECS):
                break

    threading.Thread(target=cc_guard, daemon=True).start()

    def quit_app(icon, item):
        stop_evt.set()
        icon.stop()
        if app.fx:
            app.fx.stop()
        post(app.destroy)

    app.protocol("WM_DELETE_WINDOW", hide_window)
    if start_hidden:
        hide_window()
    else:
        app.start_poll()

    app.after(UI_TICK_MS, drain)
    app.after(5000, watch)
    app.after(POWER_TICK_MS, power_tick)

    I = pystray.MenuItem

    def profile_items():
        return [
            I(
                nm,
                (lambda name: lambda icon, item: post(lambda: app.apply_named_profile(name)))(nm),
                checked=(lambda name: lambda item: app.store.get("active_profile") == name)(nm),
                radio=True,
            )
            for nm in app.store["profile_order"]
        ]

    def rgb_preset_items():
        return [
            I(
                nm,
                (lambda name: lambda icon, item: post(lambda: app.apply_rgb_preset(name)))(nm),
                checked=(lambda name: lambda item: app.store.get("active_rgb_preset") == name)(nm),
                radio=True,
            )
            for nm in app.store["rgb_preset_order"]
        ]

    fx_menu = pystray.Menu(
        I("Off (Hardware Effect)", lambda icon, item: post(lambda: app.select_live_fx("off")),
          checked=lambda item: app.fx_mode_val == "off", radio=True),
        I("Music EQ", lambda icon, item: post(lambda: app.select_live_fx("music_eq")),
          checked=lambda item: app.fx_mode_val == "music_eq", radio=True),
        I("Music Wave", lambda icon, item: post(lambda: app.select_live_fx("music_wave")),
          checked=lambda item: app.fx_mode_val == "music_wave", radio=True),
        I("Smooth Wave", lambda icon, item: post(lambda: app.select_live_fx("smooth_wave")),
          checked=lambda item: app.fx_mode_val == "smooth_wave", radio=True),
        I("Screen Ambilight", lambda icon, item: post(lambda: app.select_live_fx("ambient")),
          checked=lambda item: app.fx_mode_val == "ambient", radio=True),
        I("CPU/GPU Temp", lambda icon, item: post(lambda: app.select_live_fx("temps")),
          checked=lambda item: app.fx_mode_val == "temps", radio=True),
        I("Cyberpunk", lambda icon, item: post(lambda: app.select_live_fx("cyberpunk")),
          checked=lambda item: app.fx_mode_val == "cyberpunk", radio=True),
    )

    menu = pystray.Menu(
        I("Open Nitro Control", lambda icon, item: show_window(), default=True),
        I("Global Profiles", pystray.Menu(profile_items)),
        I("RGB Presets", pystray.Menu(rgb_preset_items)),
        pystray.Menu.SEPARATOR,
        I("Mode: Quiet", lambda icon, item: post(lambda: app.set_power_mode("quiet")),
          checked=lambda item: app.mode_val == "quiet", radio=True),
        I("Mode: Entertainment", lambda icon, item: post(lambda: app.set_power_mode("ent")),
          checked=lambda item: app.mode_val == "ent", radio=True),
        I("Mode: Performance", lambda icon, item: post(lambda: app.set_power_mode("perf")),
          checked=lambda item: app.mode_val == "perf", radio=True),
        I("Mode: Turbo", lambda icon, item: post(lambda: app.set_power_mode("turbo")),
          checked=lambda item: app.mode_val == "turbo", radio=True),
        pystray.Menu.SEPARATOR,
        I("Fan: Auto", lambda icon, item: post(lambda: app.set_fan_mode("auto")),
          checked=lambda item: app.fan_state == "auto", radio=True),
        I("Fan: Maximum", lambda icon, item: post(lambda: app.set_fan_mode("max")),
          checked=lambda item: app.fan_state == "max", radio=True),
        pystray.Menu.SEPARATOR,
        I("LEDs On", lambda icon, item: post(app.toggle_led_power),
          checked=lambda item: app.led_on),
        I("Live FX", fx_menu),
        pystray.Menu.SEPARATOR,
        I("Charge Limit (70-80%)", lambda icon, item: post(lambda: (app.cs_var.set(70), app.ce_var.set(80), app.apply_charge_limit())),
          checked=lambda item: app.charge_state.get("what") == "limit", radio=True),
        I("Full Charge (100%)", lambda icon, item: post(app.apply_charge_full),
          checked=lambda item: app.charge_state.get("what") == "full", radio=True),
        pystray.Menu.SEPARATOR,
        I("Quit", quit_app),
    )

    icon = pystray.Icon("NitroCtl", make_icon(app.mode_val), f"Nitro Control v{VERSION} ({app.mode_val.title()})", menu)
    icon_ref[0] = icon
    return icon, post


def _run():
    if not single_instance():
        return
    start_hidden = "--minimized" in sys.argv
    app = nitro_gui.App(DLL_PATH, False, auto_poll=not start_hidden)
    icon, _ = make_tray(app, start_hidden)
    threading.Thread(target=icon.run, daemon=True).start()
    app.mainloop()


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    err_fp = None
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