"""Live observations and saved settings have deliberately separate lifetimes."""

import nitroctl as n
from nitrozone import modes
from nitrozone.backends.windows.cooling_state import Cooling, read_cooling
from nitrozone.services.worker import on_worker


class CoolingActions:
    cooling = Cooling()
    last_check = "No cooling request this session."
    cooling_attempted = False
    external_cooling = False

    def _snapshot_result(self, mode, fan, result):
        # Profiles commit as a whole in apply_global_profile. A partial change
        # still needs to be visible, including an intermediate switch to Auto.
        self._cooling_result(mode, fan, result, save=False)

    def _cooling_result(self, mode, fan, result, *, save=True):
        self.cooling_attempted = result.attempted
        self.cooling = result.reading
        requested = f"{modes.POWER_LABELS[mode]} / {modes.FAN_LABELS[fan]}"
        self.last_check = f"{requested}  ·  {result.message}"
        print(self.last_check)
        if hasattr(self, "telemetry"):
            self.telemetry.invalidate()
        if result.ok:
            self.external_cooling = False
            if save:
                self._ls().update(mode=mode, fan=fan)
                self.schedule_save()
        else:
            # Keep the last verified preference. A recovery can display Auto
            # without replacing a user's profile or replaying a failed request.
            self.external_cooling = True

    def _sync_mode(self, observed, *, force=False):
        if observed == self.cooling and not force:
            return
        previous = self.cooling
        self.cooling = observed
        # Keep external choices out of saved state and wake restoration.
        if not observed.confirmed or (observed.mode, observed.fan) != (self._ls()["mode"], self._ls()["fan"]):
            self.external_cooling = True
        if (
            previous.confirmed
            and observed.confirmed
            and (previous.mode, previous.fan) != (observed.mode, observed.fan)
            and not modes.needs_review(self._ls().get("mode"), self._ls().get("fan"))
        ):
            label, accent, _, _ = modes.MODE_META[observed.mode]
            self.toast.show(label, f"Detected · {modes.FAN_LABELS[observed.fan]}", accent)
        self._notify()

    def _already_active(self, result):
        if not result.ok or result.attempted:
            return False
        # A repeated click is a read. Never adopt an external curve as a
        # built-in preset or replace the last actual request in Diagnostics.
        self.cooling_attempted = False
        self.telemetry.invalidate()
        self._sync_mode(result.reading, force=True)
        return True

    @on_worker
    def refresh_cooling(self):
        if not self.h or self._startup_pending or self._wake_pending or self.stop_evt.is_set():
            return
        self.telemetry.invalidate()
        observed = read_cooling(self.h)
        self._sync_mode(observed, force=True)

    @on_worker
    def set_power_mode(self, mode, notify=True):
        self.cooling_attempted = False
        if not self.h or mode not in n.ALL_MODES:
            self._notify()
            return False
        recovering = modes.needs_review(self._ls().get("mode"), self._ls().get("fan"))
        result = n.apply_mode(self.h, mode, stop_event=self.stop_evt, skip_active=not recovering)
        if self._already_active(result):
            return True
        self._cooling_result(mode, "auto", result)
        if result.ok:
            self._hardware_applied = True
            if recovering:
                self.fx_status = "Choose a lighting preset to resume lighting"
            if notify:
                label, accent, _, _ = modes.MODE_META[mode]
                self.toast.show(label, "Fan: Auto", accent)
        elif notify:
            self.toast.show("Mode change unconfirmed", result.message, "#ff2a6d")
        self._notify()
        return result.ok

    @on_worker
    def set_fan_mode(self, fan, notify=True):
        saved = self._ls()
        if modes.needs_review(saved.get("mode"), saved.get("fan")):
            self._notify()
            return False, modes.LEGACY_NOTE
        if fan in ("turbo", "turbo_fan"):
            return False, modes.TURBO_FAN_NOTE
        if not self.h:
            return False, "BIOS driver not connected."
        mode = self.cooling.mode
        if mode not in n.ALL_MODES or not modes.fan_available(mode, fan):
            return False, "Check the current mode in Diagnostics."
        result = n.apply_fan(self.h, fan, mode, stop_event=self.stop_evt, skip_active=True)
        if self._already_active(result):
            return True, ""
        self._cooling_result(mode, fan, result)
        if result.ok and notify:
            self.toast.show(
                f"Fan: {modes.FAN_LABELS[fan]}", modes.POWER_LABELS[mode], modes.MODE_META[mode][1]
            )
        self._notify()
        return result.ok, "" if result.ok else result.message
