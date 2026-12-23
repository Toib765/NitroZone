"""Publish detached UI snapshots so Qt never reads an in-flight transaction."""

from copy import deepcopy

from nitrozone.modes import needs_review


def charge_window(store):
    cfg = store["settings"]
    start, stop = int(cfg.get("charge_start", 70)), int(cfg.get("charge_stop", 80))
    if 40 <= start <= 95 and start < stop <= 100:
        return start, stop
    return 70, 80


class ViewState:
    def __init__(self, core):
        self.store = deepcopy(core.store)
        self.cooling = core.cooling
        self.last_check = core.last_check
        self.external_cooling = core.external_cooling
        self.bios = (getattr(core.h, "identity", {}) or {}).get("BIOSVersion") or "Unknown"
        if needs_review(self._ls().get("mode"), self._ls().get("fan")):
            self._ls().update(mode="unknown", fan="unknown")
        else:
            self._ls().update(mode=self.cooling.mode, fan=self.cooling.fan)
        # The picker can preview a drag. A saved profile only sees committed colors.
        if core._drag_led is not None:
            self.store["last_state"]["led"] = deepcopy(core._drag_led)
        self.calibration_id = core.calibration_id
        self.connected = bool(core.h and core.h.ready)
        self.connection_error = core.connection_error
        self.charge_state = deepcopy(core.charge_state)
        self.kbd_locks = dict(core.kbd_locks)
        self.camera_on = core.camera_on
        self.quiet_hz = core.quiet_hz
        self.autostart_on = core.autostart_on
        self.gpu_mux = core.gpu_mux
        self.pending_mux = core.pending_mux
        self.cur_hz = core.cur_hz
        self.fx_status = core.fx_status

    def preferred_charge_window(self):
        return charge_window(self.store)

    def _ls(self):
        return self.store["last_state"]

    def _led(self):
        return self._ls()["led"]
