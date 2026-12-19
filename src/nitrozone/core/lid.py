"""Lid timing and composition on the same worker as all other lighting writes."""

import time

import nitroctl as n
from nitrozone.effects.lid import ANIMATED, LID_MODES, lid_active, lid_color, static_logo
from nitrozone.services.worker import on_worker


class LidMixin:
    _lid_queued = False
    _lid_failed = False
    _lid_battery = False
    _last_live_frame = None

    def _lighting_ready(self):
        return bool(
            self.h
            and self.h.ready
            and not self._stopped
            and not self._startup_pending
            and not self._wake_pending
            and not self._restore_pending
            and not self.calibration_id
            and not self._idle_dimmed
        )

    def _compose_live(self, colors):
        # Called inside FxController._deliver, after generation and Fn checks.
        # Never queue a second writer that could put stale keyboard colors back.
        led = self._led()
        if not self._lighting_ready() or not led["on"] or led["fx_mode"] == "off":
            return None
        return (*colors[:4], lid_color(led, colors[4], time.monotonic()))

    def _run_lid(self):
        led = self._led()
        return (
            self._lighting_ready()
            and not self._fading
            and not self._lid_failed
            and led["fx_mode"] == "off"
            and lid_active(led)
            and led.get("lid_mode") in ANIMATED
        )

    def _sync_lid_timer(self):
        if not self._run_lid():
            if self._lid_queued:
                self.worker.cancel("lid-frame")
                self._lid_queued = False
        elif not self._lid_queued:
            self._lid_queued = True
            self.worker.submit(self._lid_frame, key="lid-frame", delay=1 / (6 if self._lid_battery else 10))

    def _lid_frame(self):
        self._lid_queued = False
        if not self._run_lid():
            return
        led = self._led()
        zones = [n.hex_to_tuple(c) for c in led["zones"]]
        logo = lid_color(led, n.hex_to_tuple(led["logo"]), time.monotonic())
        # The timer already bounds the frame rate. Force distinguishes a rejected
        # command from the normal deduplication result in send_zones_fast.
        if not self.h.send_zones_fast(
            *zones, logo, brightness_idx=led["brightness"], white_balance=led["white_balance"], force=True
        ):
            self._lid_failed = True
            self.fx_status = "Lid paused. Lighting write failed."
            self._notify()
            return
        self._on_fx_preview(*zones, logo)
        self._sync_lid_timer()

    def _restore_base_light(self):
        """Discard a transient frame without publishing it in Acer AppSettings."""
        led = self._led()
        level = led["brightness"] if led["on"] else 0
        live = led["fx_mode"] != "off" and level
        self.h.reset_fx_cache()
        if live and self.fx and self._last_live_frame and self._last_live_frame[0] == self.fx._generation:
            return self.h.send_zones_fast(
                *self._last_live_frame[1], brightness_idx=level, white_balance=led["white_balance"], force=True
            )
        return n.send_led(
            self.h,
            "static" if live else led["effect"],
            led["speed"],
            level,
            led["zones"],
            "000000" if live and led.get("lid_mode") == "off" else static_logo(led),
            white_balance=led["white_balance"],
            update_appset=False,
        )

    @on_worker
    def set_lid_mode(self, mode):
        led = self._led()
        if mode not in LID_MODES or not lid_active(led) or self.calibration_id:
            self._notify()
            return False
        if not self.h or not self.h.ready or self._startup_pending or self._wake_pending or self._restore_pending:
            self._notify()
            return False
        self._reset_idle_for_manual_led()
        previous = led.get("lid_mode", "follow")
        led["lid_mode"] = mode
        if led["fx_mode"] == "off" and self._apply_hw_led() is False:
            led["lid_mode"] = previous
            self._notify()
            return False
        self._lid_failed = False
        self.h.reset_fx_cache()
        self.schedule_save()
        self._notify()
        return True

    @on_worker
    def set_lid_speed(self, value):
        led = self._led()
        if self.calibration_id or not lid_active(led) or led.get("lid_mode") not in ANIMATED:
            return
        led["lid_speed"] = max(1, min(4, int(value)))
        self.schedule_save()
        self._notify()
