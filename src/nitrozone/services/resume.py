"""Recover on the device worker, without replaying a pre-sleep AC rule on battery."""

from copy import deepcopy

import nitroctl as n
from nitrozone.backends.windows.cooling_state import Cooling, read_cooling
from nitrozone.modes import needs_review
from nitrozone.services.worker import on_worker


class ResumeMixin:
    @on_worker
    def resume(self):
        if not self.h or self.demo or self._startup_pending or self._wake_pending:
            return
        self.telemetry.invalidate()
        self.cooling = Cooling(reason="Waiting for the driver after sleep.")
        self.h.ready = False
        self._wake_pending = True
        self._wake_source = None
        self._wake_samples = self._probe_count = 0
        if self.calibration_id:
            self._end_test(restore=False)
        self._end_fade()
        self._notify()

    def _probe_wake(self, poll):
        # Called at most once per second. Discard an unfinished pre-sleep
        # transition, but keep the retry limit for a previously failed write.
        poll.power.count = 0
        observed = read_cooling(self.h)
        if not self.h.ready:
            self._wake_source = None
            return False
        if self._hardware_applied and self.store["settings"].get("auto_power"):
            source = self._source()
            self._wake_samples += 1
            if source is None or source != self._wake_source:
                if self._wake_samples < 5:
                    self._wake_source = source
                    self.h.ready = False
                    return False
                # Resume observation even if Windows cannot settle on AC or
                # battery. Only the usual debounced rule may change modes later.
                self._wake_source = None
                print("Power source uncertain. Skipping saved cooling after sleep.")
        self.cooling = observed
        return True

    def _finish_wake(self, poll):
        if self.stop_evt.is_set():
            return
        self._read_switches()
        restoring_test = self._restore_pending
        if restoring_test and not self._try_restore_test():
            return
        cfg = self.store["settings"]
        saved = self._ls()
        if not self._hardware_applied or needs_review(saved.get("mode"), saved.get("fan")):
            return
        if not self.cooling.confirmed or self.cooling.fan == "turbo_fan":
            self.external_cooling = True
            print("Cooling unavailable or Acer Turbo fan active. Skipping wake profile.")
            return
        # If the source changed, only the new rule may choose cooling. Never
        # send the old profile first, even if the new request is rejected.
        auto = cfg.get("auto_power")
        source = self._wake_source
        # A pre-sleep manual override can also conflict with the current
        # rule if the last transition happened before Windows suspended.
        rule_mode = cfg.get("ac_mode" if source else "battery_mode")
        skip_saved = auto and (source is None or source != poll.power.last or rule_mode != saved["mode"])
        matches = (self.cooling.mode, self.cooling.fan) == (saved["mode"], saved["fan"])
        restore = cfg.get("reapply_on_wake", False)
        if not matches and (skip_saved or not restore):
            self.external_cooling = True
        if auto and source is not None:
            self._observe_power(poll, source, confirmed=True)
            if poll.power.last != source:
                return
        if restore:
            self._reapply_after_wake(cooling=not skip_saved and not matches, lighting=not restoring_test)

    def _reapply_after_wake(self, *, cooling=True, lighting=True):
        snap = deepcopy(self._ls())
        if needs_review(snap.get("mode"), snap.get("fan")):
            return
        if self.external_cooling or not cooling:
            snap.pop("mode", None)
            snap.pop("fan", None)
        live = snap["led"]["fx_mode"] != "off"
        if live or not lighting:
            snap.pop("led")
        if ("mode" in snap or "led" in snap) and not n.apply_snapshot(
            self.h, snap, wait=False, stop_event=self.stop_evt, on_result=self._snapshot_result
        ):
            print("Wake restore failed. No further recovery writes.")
            return
        if live and lighting:
            self.h.reset_fx_cache()
