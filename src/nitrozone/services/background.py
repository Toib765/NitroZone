"""Background orchestration. Timers only enqueue work, the device worker owns state."""

from concurrent.futures import CancelledError
from copy import deepcopy
import threading
import time

import nitroctl as n
from nitrozone.modes import MODE_META
from nitrozone.backends.windows.system import on_ac, power_status, kill_control_center, show_requested, CC_CHECK_SECS
from nitrozone.services.worker import on_worker
from nitrozone.services.power import PowerSwitch


class _PollState:
    def __init__(self, source):
        self.power = PowerSwitch(source)
        self.ac = self.tele = self.hidden = self.idle = self.guard = self.fn = self.probe = 0.0
        self.stale = False
        self.battery = 0.0
        self.last_power = None


class BackgroundMixin:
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

    def _startup(self, poll):
        snap = deepcopy(self._ls())
        auto = self.store["settings"].get("auto_power", False)
        source = self._source() if auto else None
        if not n.apply_snapshot(
            self.h,
            snap,
            wait=False,
            skip_mode=source is not None,
            stop_event=self.stop_evt,
            on_cooling=self._remember_cooling,
        ):
            self._lid_failed = True
            print("Startup profile failed. Automatic actions paused.")
            self._notify()
            return
        self._hardware_applied = True
        if source is not None:
            # Retry a failed startup mode once after two stable power observations.
            if self.set_power_mode(self.store["settings"]["ac_mode" if source else "battery_mode"], notify=False):
                poll.power = PowerSwitch(source)
            else:
                poll.power = PowerSwitch(None)
                poll.power.candidate = source
                poll.power.failures = 1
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

    @on_worker
    def resume(self):
        """Called only on an actual OS resume notification."""
        if not self.h or self.demo or self._startup_pending:
            return
        self.telemetry.invalidate()
        if self.calibration_id:
            self._end_test(restore=False)
        self._cancel_led_commit()
        n.cancel_fade()
        self._end_fade()
        self.h.ready = False
        self._wake_pending = True
        self._probe_count = 0
        self._notify()

    def _reapply_after_wake(self):
        snap = deepcopy(self._ls())
        live = snap["led"]["fx_mode"] != "off"
        if live:
            snap.pop("led")
        if n.apply_snapshot(self.h, snap, wait=False, stop_event=self.stop_evt, on_cooling=self._remember_cooling):
            if live:
                self.h.reset_fx_cache()
        else:
            print("Wake restore failed. No further recovery writes.")

    def _probe(self, poll, now):
        if now < poll.probe:
            return
        poll.probe = now + 1
        self._probe_count += 1
        ready = not self.stop_evt.is_set() and self.h.get_buffer(0x0C)[0] == 12
        if not ready and self._probe_count < 45:
            return
        startup = self._startup_pending
        self._startup_pending = self._wake_pending = False
        self._probe_count = 0
        if not ready:
            print("Driver timed out. Profile application skipped.")
            self._notify()
        elif startup:
            self._startup(poll)
        else:
            if self._restore_pending:
                self._try_restore_test()
            if self._hardware_applied and self.store["settings"].get("reapply_on_wake", False):
                self._reapply_after_wake()
            self._notify()

    @on_worker
    def sync_led_from_hw(self):
        if (
            self.calibration_id
            or self._restore_pending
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

    def _sync_mode(self, mode):
        ls = self._ls()
        if not mode or mode == ls["mode"]:
            return
        # The OEM ID 2 is shared by Turbo and Performance.
        if ls["mode"] == "turbo" and mode == "perf":
            return
        ls["mode"] = mode
        if (ls["fan"] == "noiseless" and mode != "ent") or (ls["fan"] == "custom" and mode not in ("ent", "perf")):
            # There is no reliable fan readback for this transition.
            ls["fan"] = "unknown"
        self.schedule_save()
        label, accent, _, _ = MODE_META[mode]
        self.toast.show(label, "Changed via Fn hotkey", accent)
        self._notify()

    def _sample(self, poll, now):
        temp_fx = self.fx and self.fx.mode == "temps" and not self._idle_dimmed
        if not self.window_visible and not temp_fx:
            return
        interval = 1.0 if temp_fx else 2.0
        sample = self.telemetry.poll(interval)
        if not sample:
            if not poll.stale:
                poll.stale = True
                self.bridge.stale.emit()
                self._notify()
            return
        if poll.stale or not self.view.connected:
            poll.stale = False
            self._notify()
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
            self._sync_mode(sample["hw_mode"])
            self.sync_led_from_hw()

    def _idle(self):
        seconds = self.store["settings"].get("idle_dim_secs", 0)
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
            if not self.h.ready:
                n.wait_ready(self.h, wait=False)
                self._notify()
            if self.h.ready:
                try:
                    self._sync_mode(n.ID_TO_MODE.get(self.h.read_appset(1, 1, 1)[0]))
                    self.sync_led_from_hw()
                except n.AppSettingsError:
                    pass
        if not self.h.ready or not self._hardware_applied:
            return
        if self._restore_pending:
            self._try_restore_test()
            self._notify()
            return
        cfg = self.store["settings"]
        if now >= poll.ac:
            poll.ac = now + 3
            if cfg.get("auto_power") or self.fx or self._lid_queued:
                source = self._source()
                self._lid_battery = source is False
                if self.fx:
                    self.fx.on_battery = source is False
                if cfg.get("auto_power"):
                    poll.power.observe(source, self._apply_source)
        if not self.calibration_id and now >= poll.idle:
            poll.idle = now + 1
            self._idle()
        if now >= poll.fn and not self.calibration_id:
            poll.fn = now + 0.5
            if self.fx and self.fx.mode != "off":
                self.fx.sync_keyboard()
            elif self._lid_queued:
                self.sync_led_from_hw()
        if not demo and hasattr(self, "worker") and now >= poll.guard:
            poll.guard = now + CC_CHECK_SECS
            if cfg.get("block_cc", False):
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
            if self.stop_evt.wait(0.25):
                break
