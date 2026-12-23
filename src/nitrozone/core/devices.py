"""Controller actions executed on the device worker."""

import nitroctl as n
from .graphics import switch_target
from nitrozone.services.worker import on_worker


class DeviceActions:
    def _apply_charge_reading(self, ch):
        if ch is None:
            self.charge_state = None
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
        self._read_switches()
        self._apply_charge_reading(self._read_charge_once())

    @on_worker
    def set_charge(self, what, start=None, stop=None, notify=True):
        """Manual-only BIOS charge limit write (never invoked by boot, wake, or profiles)."""
        if not self.h:
            return False, "BIOS driver not connected."
        if what not in ("limit", "full"):
            return False, "Unknown charge command."
        if what == "limit":
            if start is None and stop is None:
                start, stop = self.preferred_charge_window()
            try:
                start, stop = int(start), int(stop)
            except (TypeError, ValueError):
                return False, "Choose a valid start and stop percentage."
            if not 40 <= start <= 95 or not start < stop <= 100:
                return False, "Start % must be lower than Stop %."

        # One requested write, at most one read. Never retry a BIOS write here.
        args = (start, stop) if what == "limit" else ()
        try:
            accepted = n.charge_set(self.h, what, *args)
        except OSError:
            accepted = False
        observed = self._read_charge_once() if accepted else None
        if observed is None:
            message = (
                "Charge change unconfirmed. Use Refresh to read it again."
                if accepted
                else "Charge command failed. Current limit unconfirmed."
            )
            self.charge_state = None
        elif observed["on"] != (what == "limit") or (
            what == "limit" and (observed["start"], observed["stop"]) != (start, stop)
        ):
            self._apply_charge_reading(observed)
            message = "Charge change unconfirmed. The BIOS reported a different setting."
        else:
            self._apply_charge_reading(observed)
            if notify:
                detail = f"{start}% – {stop}%" if what == "limit" else "Full charge (100%)"
                self.toast.show("Charge setting verified", detail, "#22c55e")
            self._notify()
            return True, ""
        if notify:
            self.toast.show("Charge setting", message, "#ff2a6d")
        self._notify()
        return False, message

    def _read_charge_once(self):
        try:
            return n.charge_get(self.h)
        except (OSError, n.AppSettingsError):
            return None

    @on_worker
    def read_charge_hw(self):
        self._apply_charge_reading(self._read_charge_once() if self.h else None)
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
    def update_setting(self, key, val):
        if key in ("ac_mode", "battery_mode") and val not in n.ALL_MODES:
            self._notify()
            return False, "Select a supported power mode."
        if key == "autostart":
            if self.demo or n.autostart(bool(val), self.dll_path):
                self.autostart_on = bool(val)
            else:
                self.toast.show("Autostart Failed", "Could not update Task Scheduler", "#ff2a6d")
            self._notify()
            return
        if key == "quiet_hz":
            self._change_switch(key, bool(val))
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
