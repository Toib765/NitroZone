"""Temporary white-zone tests. Only the reviewed preview map can be persisted."""

import nitroctl as n

from nitrozone.models.an516_74g1 import MAP_KEY, FACTORY_MAP, test_colors, valid_mapping
from nitrozone.services.worker import on_worker

TEST_TIMEOUT = 180


class CalibrationMixin:
    calibration_id = None
    _restore_pending = False

    def _end_test(self, *, restore=True):
        self.worker.cancel("zone-timeout")
        self.calibration_id = None
        self._restore_pending = True
        restored = restore and self._try_restore_test()
        if self._restore_pending:
            self.fx_status = "Test stopped. Lighting restoration pending."
        if not self._stopped:
            self._notify()
        return restored

    def _try_restore_test(self):
        """At most one restoration attempt per ready connection."""
        if not self._restore_pending:
            return True
        if not self.h or not self.h.ready or not n.wait_ready(self.h, wait=False):
            return False
        self._restore_pending = False
        try:
            ok = self._restore_base_light()
        except Exception as exc:
            print("Lighting restoration failed", exc)
            ok = False
        finally:
            if self.fx:
                self.fx.idle_dimmed = False
        self._lid_failed = not ok
        if not ok:
            self.fx_status = "Lighting restore failed. Reselect your effect."
        else:
            self.fx_status = self._previous_light_status
        return ok

    def _expire_calibration(self, session):
        if session is self.calibration_id:
            self._end_test()
            print("Zone test timed out. Draft discarded.")

    @on_worker
    def test_zone(self, session, step):
        colors = test_colors(step)
        if self.calibration_id is None:
            if not session or step != 0 or self._stopped or self._startup_pending or self._wake_pending:
                return False
            if not self.h or not self.h.ready or (not self.demo and not self._hardware_applied):
                return False
            if not self._try_restore_test() or not n.wait_ready(self.h, wait=False):
                self._notify()
                return False
            self._reset_idle_for_manual_led()
            # Finish an outstanding *user* color edit first. No test color ever
            # enters the store, the fade destination or OEM shared settings.
            if self._fading:
                self.bridge.notice.emit("Calibration", "Let the lighting fade finish first.")
                return False
            if self._led_pending and not self._commit_led_appset():
                self._notify()
                return False
            self._previous_light_status = self.fx_status
            self.calibration_id = session
            n.cancel_fade()
            self.worker.cancel("fade")
            if self.fx:
                self.fx.idle_dimmed = True
            self._sync_lid_timer()
        elif self.calibration_id is not session:
            return False
        try:
            if not self.h.ready or not n.wait_ready(self.h, wait=False):
                self._end_test(restore=False)
                return False
            if not n.send_led(self.h, "static", 1, 2, colors, "000000", white_balance=False, update_appset=False):
                self._end_test()
                return False
        except Exception:
            if self.calibration_id is session:
                self._end_test()
            raise
        self.worker.submit(self._expire_calibration, session, key="zone-timeout", delay=TEST_TIMEOUT)
        self._notify()
        return True

    @on_worker
    def finish_calibration(self, session, mapping=None):
        if not session or session is not self.calibration_id:
            return False
        restored = self._end_test()
        if mapping is None:
            return restored
        if not restored or not valid_mapping(mapping):
            return False
        settings = self.store["settings"]
        old = settings.get(MAP_KEY)
        if tuple(mapping) == FACTORY_MAP:
            settings.pop(MAP_KEY, None)
        else:
            settings[MAP_KEY] = list(mapping)
        try:
            self._commit_save()
        except Exception:
            if old is None:
                settings.pop(MAP_KEY, None)
            else:
                settings[MAP_KEY] = old
            self._notify()
            raise
        self._notify()
        return True
