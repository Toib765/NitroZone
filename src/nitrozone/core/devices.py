"""Controller actions executed on the device worker."""

import nitroctl as n
from nitrozone import modes as w
from .graphics import switch_target
from nitrozone.services.worker import on_worker


class DeviceActions:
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

    @on_worker
    def set_power_mode(self, mode, notify=True):
        if not self.h or not n.set_mode(self.h, mode):
            if notify:
                self.toast.show("Mode Change Failed", "BIOS driver did not respond", "#ff2a6d")
            self._notify()
            return False
        self._ls().update(mode=mode, fan="auto")
        if hasattr(self, "telemetry"):
            self.telemetry.invalidate()
        if notify:
            lbl, acc, _, _ = w.MODE_META.get(mode, w.MODE_META["ent"])
            self.toast.show(lbl, "Fan: Auto", acc)
        self.schedule_save()
        self._notify()
        return True

    @on_worker
    def set_fan_mode(self, fan, notify=True):
        mode = self._ls().get("mode", "ent")
        if fan == "noiseless" and mode != "ent":
            return False, "Noiseless fan is only supported in Entertainment mode."
        if fan == "custom" and mode not in ("ent", "perf"):
            return False, "Custom fan curve is only supported in Entertainment or Performance mode."
        if not self.h:
            return False, "BIOS driver not connected."
        result = n.apply_fan(self.h, fan, mode)
        self._ls()["fan"] = result.actual
        if not result.ok:
            if notify:
                self.toast.show("Fan Change Failed", result.message, "#ff2a6d")
            self.schedule_save()
            self._notify()
            return False, result.message
        if notify:
            _, acc, _, _ = w.MODE_META.get(mode, w.MODE_META["ent"])
            self.toast.show(f"Fan: {fan.title()}", f"Active in {mode.title()} mode", acc)
        self.schedule_save()
        self._notify()
        return True, ""

    @on_worker
    def set_charge(self, what, start=None, stop=None, notify=True):
        """Manual-only BIOS charge limit write (never invoked by boot, wake, or profiles)."""
        if not self.h:
            return False, "BIOS driver not connected."
        if what == "limit":
            if start is None or stop is None:
                start, stop = self.preferred_charge_window()
            start, stop = int(start), int(stop)
            if not 40 <= start <= 95 or not start < stop <= 100:
                return False, "Start % must be lower than Stop %."
            if not n.charge_set(self.h, "limit", start, stop):
                if notify:
                    self.toast.show("Charge Limit Failed", "BIOS write failed", "#ff2a6d")
                self._notify()
                return False, "BIOS rejected the charge limit command."
            self.charge_state = {"what": "limit", "start": start, "stop": stop}
            self.store["settings"]["charge_start"] = start
            self.store["settings"]["charge_stop"] = stop
            self.schedule_save()
            if notify:
                self.toast.show("Battery Limit ON", f"Charges {start}% – {stop}%", "#22c55e")
        else:
            if what != "full":
                return False, "Unknown charge command."
            if not n.charge_set(self.h, "full"):
                if notify:
                    self.toast.show("Full Charge Failed", "BIOS write failed", "#ff2a6d")
                self._notify()
                return False, "BIOS rejected the full charge command."
            pref_st, pref_sp = self.preferred_charge_window()
            self.charge_state = {"what": "full", "start": pref_st, "stop": pref_sp}
            if notify:
                self.toast.show("Battery Full Charge", "Charging up to 100%", "#f59e0b")
        self._notify()
        return True, ""

    @on_worker
    def read_charge_hw(self):
        if not self.h:
            return
        self._apply_charge_reading(n.charge_get(self.h))
        self._notify()

    @on_worker
    def refresh_graphics(self):
        if not self.demo:
            self.gpu_mux = n.detect_gpu_mux()
            self._notify()

    @on_worker
    def switch_gpu_mux(self, target):
        current = getattr(self, "gpu_mux", "unknown")
        pending = getattr(self, "pending_mux", None)
        if not target or target != switch_target(current, pending):
            return False
        if not self.h or not self.h.ready:
            return False
        if not self.demo:
            # Monitor topology may have changed while the confirmation was open.
            self.gpu_mux = n.detect_gpu_mux()
            if target != switch_target(self.gpu_mux, self.pending_mux):
                self._notify()
                return False
        if not n.set_gpu_mux(self.h, target):
            self.toast.show("GPU MUX Switch Failed", "BIOS driver did not respond", "#ff2a6d")
            self.bridge.notice.emit("GPU mode", "The requested change was not confirmed.")
            return False
        self.pending_mux = target
        self._notify()
        self.toast.show("GPU change pending", "Restart manually when ready.", "#00d4ff")
        return True

    @on_worker
    def simulate_gpu_restart(self):
        """Complete only the simulated GPU transition without touching the OS."""
        if not self.demo or self.pending_mux is None:
            return False
        self.gpu_mux, self.pending_mux = self.pending_mux, None
        self._notify()
        return True

    @on_worker
    def set_refresh(self, hz):
        if self.h and self.h.ready and int(hz) in self.avail_hz and (self.demo or n.set_refresh_rate(int(hz))):
            self.cur_hz = int(hz)
            self.toast.show(f"Display: {hz} Hz", "Panel refresh rate updated", "#00d4ff")
            self._notify()

    @on_worker
    def toggle_kbd_lock(self, key):
        new_locks = dict(self.kbd_locks)
        new_locks[key] = not new_locks[key]
        if not self.h or not n.set_kbd_locks(
            self.h, new_locks["fn_lock"], new_locks["win_lock"], new_locks["swap_win_fn"]
        ):
            self.toast.show("Keyboard Switch Failed", "BIOS driver did not respond", "#ff2a6d")
            self._notify()
            return
        self.kbd_locks = new_locks
        names = {"win_lock": "Win-Key Lock", "fn_lock": "Fn-Key Lock", "swap_win_fn": "Swap Win-Fn"}
        st = "ON" if self.kbd_locks[key] else "OFF"
        self.toast.show(
            f"{names[key]}: {st}", "Hardware keyboard switch", "#f59e0b" if self.kbd_locks[key] else "#94a3b8"
        )
        self._notify()

    @on_worker
    def toggle_camera(self):
        target = not self.camera_on
        if not self.h or not n.set_camera(self.h, target):
            self.toast.show("Camera Switch Failed", "BIOS driver did not respond", "#ff2a6d")
            self._notify()
            return
        self.camera_on = target
        self.toast.show(
            f"Camera: {'ON' if self.camera_on else 'OFF'}",
            "Hardware privacy switch",
            "#22c55e" if self.camera_on else "#ff2a6d",
        )
        self._notify()

    @on_worker
    def update_setting(self, key, val):
        if key == "autostart":
            if self.demo or n.autostart(bool(val), self.dll_path):
                self.autostart_on = bool(val)
            else:
                self.toast.show("Autostart Failed", "Could not update Task Scheduler", "#ff2a6d")
            self._notify()
            return
        if key == "quiet_hz":
            if self.h and n.set_quiet_refresh_saver(self.h, bool(val)):
                self.quiet_hz = bool(val)
            else:
                self.toast.show("Refresh Saver Failed", "AppSettings write failed or unavailable", "#ff2a6d")
            self._notify()
            return
        if key == "boot_led":
            if not self.h or not n.set_boot_effect(self.h, bool(val)):
                self.toast.show("Boot LED Failed", "BIOS driver did not respond", "#ff2a6d")
                self._notify()
                return
            self.store["settings"]["boot_led"] = bool(val)
            self.schedule_save()
            self._notify()
            return
        self.store["settings"][key] = val
        if key == "toast_osd":
            self.toast.enabled = bool(val)
        elif key == "idle_dim_secs":
            self.kbd_mon.touch()
            if int(val) == 0 and self._idle_dimmed:
                self._on_laptop_kbd_activity()
        self.schedule_save()
        self._notify()
