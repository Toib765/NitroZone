"""Background orchestration. Timers only enqueue work, the device worker owns state."""

from concurrent.futures import CancelledError
from copy import deepcopy
import threading
import time

import nitroctl as n
from nitrozone.modes import LEGACY_NOTE, needs_review
from nitrozone.backends.windows.cooling_state import Cooling, raw_status
from nitrozone.backends.windows.system import on_ac, power_status, kill_control_center, show_requested, CC_CHECK_SECS
from nitrozone.services.worker import on_worker
from nitrozone.services.power import PowerSwitch
from nitrozone.services.resume import ResumeMixin


class _PollState:
    def __init__(self, source):
        self.power = PowerSwitch(source)
        self.ac = self.tele = self.hidden = self.idle = self.guard = self.fn = self.probe = 0.0
        self.stale = False
        self.battery = 0.0
        self.last_power = None
        self.visible = None


class BackgroundMixin(ResumeMixin):
    def start_background(self):
        self._startup_pending = bool(self.h)
        self._supervisor = threading.Thread(target=self._supervisor_loop, daemon=True)
        self._supervisor.start()

    def _source(self):
        return True if getattr(self, "demo", False) else on_ac()

    def _apply_source(self, source):
        cfg = self.store["settings"]
        mode = cfg.get("ac_mode", "ent") if source else cfg.get("battery_mode", "quiet")
        return self.set_power_mode(mode, notify=True)

    def _observe_power(self, poll, source, *, confirmed=False):
        self._lid_battery = source is False
        if self.fx:
            self.fx.on_battery = source is False
        if self.store["settings"].get("auto_power"):
            self.cooling_attempted = False
            poll.power.observe(source, self._apply_source, confirmed=confirmed)
            if self.cooling_attempted and poll.power.failures:
                # Never resend a possibly accepted request on a mismatch.
                poll.power.failures = 2

    def _startup(self, poll):
        snap = deepcopy(self._ls())
        auto = self.store["settings"].get("auto_power", False)
        source = self._source() if auto else None
        if needs_review(snap.get("mode"), snap.get("fan")):
            self._lid_failed = True
            self.fx_status = "Startup profile paused"
            print(LEGACY_NOTE)
            self.bridge.notice.emit("Startup profile paused", LEGACY_NOTE)
            self._notify()
            return
        if source is not None:
            # Verify the selected AC/battery mode before any lighting writes.
            snap.update(mode=self.store["settings"]["ac_mode" if source else "battery_mode"], fan="auto")
            poll.power = PowerSwitch(source)
        if not n.apply_snapshot(
            self.h, snap, wait=False, stop_event=self.stop_evt, on_result=self._snapshot_result
        ):
            self._lid_failed = True
            print("Startup profile failed. Automatic actions paused.")
            self._notify()
            return
        self._hardware_applied = True
        if source is not None:
            self._ls().update(mode=snap["mode"], fan="auto")
            self.schedule_save()
        if self.stop_evt.is_set():
            return
        led = snap["led"]
        if led["on"] and led["fx_mode"] != "off":
            self.set_live_fx(led["fx_mode"], notify=False)
        else:
            self.fx_status = f"Hardware: {led['effect'].title()}" if led["on"] else "LEDs Off"
        self._last_led_sent = self._current_led_state()
        self._sync_hw_toggles()
        self._notify()

    def _probe(self, poll, now):
        if now < poll.probe:
            return
        poll.probe = now + 1
        self._probe_count += 1
        startup = self._startup_pending
        if self.stop_evt.is_set():
            return
        if startup:
            ready = raw_status(self.h) is not None
        else:
            ready = self._probe_wake(poll)
        if not ready and self._probe_count < 45:
            return
        self._startup_pending = self._wake_pending = False
        self._probe_count = 0
        if not ready:
            print("Driver timed out. Profile application skipped.")
            self._notify()
        elif startup:
            self._startup(poll)
        else:
            self._finish_wake(poll)
            self._notify()

    @on_worker
    def sync_led_from_hw(self):
        if (
            self.calibration_id
            or self._restore_pending
            or self._lid_failed
            or not self.h
            or self._idle_dimmed
            or self._led().get("fx_mode", "off") != "off"
        ):
            return False
        if getattr(self, "_led_pending", False) or getattr(self, "_fading", False):
            return False
        try:
            hw = n.get_led_hw_state(self.h)
        except n.AppSettingsError:
            return False
        led = self._led()
        changed = hw["on"] != led["on"] or (hw["on"] and hw["brightness"] != led["brightness"])
        if changed:
            led["on"] = hw["on"]
            if hw["on"]:
                led["brightness"] = hw["brightness"]
            self._last_led_sent = self._current_led_state()
            self.schedule_save()
            self._notify()
        return changed

    def _read_led_once(self, poll, now):
        # The dashboard and the animated lid can be due on the same tick.
        if now >= poll.fn:
            poll.fn = now + 0.5
            self.sync_led_from_hw()

    def _sample(self, poll, now):
        temp_fx = self.fx and self.fx.mode == "temps" and not self._idle_dimmed
        if not self.window_visible and not temp_fx and now < poll.hidden:
            return
        interval = 1.0 if temp_fx else (2.0 if self.window_visible else 5.0)
        sample = self.telemetry.poll(interval)
        if not sample:
            if not poll.stale or self.cooling.confirmed:
                poll.stale = True
                self.external_cooling = True
                self.cooling = Cooling(reason="Device status unavailable.")
                self.bridge.stale.emit()
                self._notify()
            return
        if poll.stale or not self.view.connected:
            poll.stale = False
            self._notify()
        if not self.window_visible and now >= poll.hidden:
            self._sync_mode(sample["cooling"])
        if self.window_visible and now >= poll.tele:
            poll.tele = now + 2
            pt = {k: sample[k] for k in ("cpu", "gpu", "fan1", "fan2", "duty1", "duty2")}
            pt["suspect"] = list(sample.get("suspect", ()))
            chart_pt = dict(pt, timestamp=now)
            for key in pt["suspect"]:
                chart_pt[key] = None
            if getattr(self, "demo", False) and not self.history:
                self.history = self.h.history(now)
            self.history = [p for p in self.history[-29:] if now - p["timestamp"] < 60] + [chart_pt]
            self.bridge.telemetry_ready.emit(pt, list(self.history))
            self._sync_mode(sample["cooling"])
            if not self.fx or self.fx.mode == "off":
                self._read_led_once(poll, now)

    def _idle(self):
        seconds = self.store["settings"].get("idle_dim_secs", 0)
        if self._fading or self._led_pending or self._lid_failed:
            return
        if not seconds or self._idle_dimmed or not self._led()["on"] or self.demo:
            return
        if self.kbd_mon.idle_seconds() < seconds:
            return
        self._idle_dimmed = True
        self._end_fade()
        if self.fx:
            self.fx.idle_dimmed = True
        prev = self._last_led_sent
        n.smooth_fade_led(
            self.h,
            prev["zones"],
            prev["logo"],
            prev["level"],
            prev["zones"],
            prev["logo"],
            0,
            worker=self.worker,
            white_balance=self._led()["white_balance"],
            update_appset=False,
        )
        self._last_led_sent["level"] = 0

    def _tick(self, poll):
        if self.stop_evt.is_set():
            return
        now = time.monotonic()
        demo = getattr(self, "demo", False)
        if self.window_visible and poll.visible is False:
            # Bypass the old background cache once on restore, on this worker.
            self.telemetry.invalidate()
            poll.tele = poll.battery = 0.0
        poll.visible = self.window_visible
        if self.window_visible and now >= poll.battery and hasattr(self, "worker"):
            poll.battery = now + 5
            status = (True, 78) if demo else power_status()
            if status != poll.last_power:
                self.bridge.power_changed.emit(*status)
                poll.last_power = status
        if not demo and show_requested():
            self.bridge.show_window.emit()
        if not self.h:
            return
        if getattr(self, "_startup_pending", False) or getattr(self, "_wake_pending", False):
            self._probe(poll, now)
            return
        self._sample(poll, now)
        if self.calibration_id and not self.h.ready:
            self._end_test(restore=False)
            return
        if not self.window_visible and now >= poll.hidden:
            poll.hidden = now + 5
            if self.h.ready and (not self.fx or self.fx.mode == "off"):
                self._read_led_once(poll, now)
        if not self.h.ready or not self._hardware_applied:
            return
        if self._restore_pending:
            self._try_restore_test()
            self._notify()
            return
        cfg = self.store["settings"]
        if now >= poll.ac:
            poll.ac = now + 3
            if cfg.get("auto_power") or (self.fx and self.fx.mode != "off") or self._lid_queued:
                source = self._source()
                self._observe_power(poll, source)
        if not self.calibration_id and now >= poll.idle:
            poll.idle = now + 1
            self._idle()
        if now >= poll.fn and not self.calibration_id:
            if self.fx and self.fx.mode != "off":
                poll.fn = now + 0.5
                self.fx.sync_keyboard()
            elif self._lid_queued:
                self._read_led_once(poll, now)
        if not demo and hasattr(self, "worker") and now >= poll.guard:
            poll.guard = now + CC_CHECK_SECS
            # Acer must stay available to exit Turbo or resolve a conflict.
            if cfg.get("block_cc", False) and self.cooling.confirmed and self.cooling.fan != "turbo_fan":
                kill_control_center()

    def _supervisor_loop(self):
        worker = getattr(self, "worker", None)
        try:
            poll = _PollState(worker.call(self._source) if worker else self._source())
        except CancelledError:
            return
        while not self.stop_evt.is_set():
            try:
                if worker:
                    worker.call(self._tick, poll)
                else:
                    self._tick(poll)
            except CancelledError:
                return
            except Exception as exc:
                print("Background update failed:", exc)
            # The fastest recurring check is Fn brightness at 500 ms. Live
            # frames, delayed commits and direct user actions have their own queue.
            if self.stop_evt.wait(0.5):
                break
