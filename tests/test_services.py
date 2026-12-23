"""Deterministic queue, telemetry, recovery and migration checks without Qt."""

from contextlib import ExitStack
from pathlib import Path
import json
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.services import background
from nitrozone.services.power import PowerSwitch
from nitrozone.services.worker import HardwareWorker
from nitrozone.services.telemetry import Telemetry
from nitrozone.storage.state import load_with_backup


class ServiceTests(unittest.TestCase):
    def test_worker_runs_commands_before_newest_frame(self):
        worker = HardwareWorker()
        self.addCleanup(worker.close)
        gate, ready, done = threading.Event(), threading.Event(), threading.Event()
        order = []

        def pause():
            ready.set()
            gate.wait(2)

        def frame(i):
            order.append(i)
            done.set()

        worker.submit(pause)
        self.assertTrue(ready.wait(2))
        for i in range(100):
            worker.frame(frame, i)
        worker.submit(order.append, "power")
        worker.submit(order.append, "fan")
        gate.set()
        self.assertTrue(done.wait(2))
        self.assertEqual(order, ["power", "fan", 99])

    def test_replaceable_delays_and_shutdown_cancellation(self):
        worker = HardwareWorker()
        self.addCleanup(worker.close)
        seen = []
        old = worker.submit(seen.append, 1, key="slider", delay=60)
        worker.submit(seen.append, 2, key="slider").result(2)
        pending = worker.submit(seen.append, 3, key="save", delay=60)
        self.assertTrue(worker.close(lambda: seen.append("final")))
        self.assertTrue(old.cancelled())
        self.assertTrue(pending.cancelled())
        self.assertTrue(worker.submit(seen.append, 4).cancelled())
        self.assertEqual(seen, [2, "final"])

    def test_cache_shared_freshness_and_failure(self):
        good = {"ret": 12, "cpu": 47}
        now = [0.0]
        read = Mock(side_effect=[good, {"ret": -1}, good])
        cache = Telemetry(read, clock=lambda: now[0])
        self.assertEqual(cache.poll(), good)
        for i in range(1, 10):
            now[0] = i / 10
            self.assertEqual(cache.poll(), cache.latest())
        self.assertEqual(read.call_count, 1)
        now[0] = 1
        self.assertIsNone(cache.poll())
        self.assertIsNone(cache.latest())
        now[0] = 2
        self.assertEqual(cache.poll(), good)
        now[0] = 5
        self.assertIsNone(cache.latest())

    def test_unverified_gpu_byte_preserved_but_flagged(self):
        h = n.DryRun()
        buf = bytearray(64)
        buf[18], buf[21], buf[25] = 51, 0x94, 1
        h.get_buffer = lambda cmd: (12, bytes(buf))
        data = n.status(h)
        self.assertEqual(data["gpu"], 148)
        self.assertEqual(data["suspect"], ("gpu",))
        buf[21] = 42
        self.assertFalse(n.status(h)["suspect"])

    def test_sleeping_gpu_is_distinct_from_error(self):
        h = n.DryRun()
        buf = bytearray(64)
        buf[18], buf[21], buf[25] = 50, 20, 0
        h.get_buffer = lambda cmd: (12, bytes(buf))
        data = n.status(h)
        self.assertIsNone(data["gpu"])
        self.assertFalse(data["suspect"])
        self.assertEqual(data["cpu"], 50)
        h.get_buffer = lambda cmd: (-1, bytes(64))
        self.assertIsNone(n.status(h)["cpu"])

    def test_power_retry_bound_and_rearm(self):
        policy = PowerSwitch(True)
        fn = Mock(return_value=False)
        for source in [False, True, False, None]:
            policy.observe(source, fn)
        fn.assert_not_called()
        for _ in range(40):
            policy.observe(False, fn)
        self.assertEqual(fn.call_count, 2)
        self.assertTrue(policy.last)
        policy.observe(True, fn)
        fn.return_value = True
        policy.observe(False, fn)
        policy.observe(False, fn)
        self.assertFalse(policy.last)
        self.assertEqual(fn.call_count, 3)

    def test_backup_once_and_legacy_profiles_round_trip(self):
        state = n.default_state()
        state["profiles"]["light-use"] = state["profiles"].pop("Night")
        state["active_profile"] = "light-use"
        state["profile_order"][-1] = "light-use"
        state["rgb_preset_order"].append("Purple")
        state["rgb_presets"]["Purple"] = n.default_led(fx_mode="music_eq", logo="dd55ff")
        state["active_rgb_preset"] = "Purple"
        state["settings"].update(
            auto_power=True,
            idle_dim_secs=180,
            block_cc=True,
            charge_start=50,
            charge_stop=90,
            reapply_on_wake=True,
            extra_ui_pref="compact",
        )
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "state.json"
            raw = json.dumps(state).encode()
            file.write_bytes(raw)
            saved = load_with_backup(file)
            self.assertEqual(saved, state)
            self.assertEqual(file.read_bytes(), raw)
            saved["settings"]["auto_power"] = False
            n.save_state(saved, file)
            self.assertEqual(load_with_backup(file), saved)
            self.assertEqual((file.parent / "state.before-2.1.0.json").read_bytes(), raw)

    def test_fan_override_fields_match_control_center(self):
        h = n.DryRun()
        for fan, override, quiet in [("noiseless", 0, 1), ("auto", 0, 0), ("max", 1, 0), ("custom", 6, 0)]:
            self.assertTrue(n.set_fan(h, fan, "ent"))
            self.assertEqual(h.read_appset(4, 5), bytes([override]))
            self.assertEqual(h.read_appset(4, 9), bytes([quiet]))


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.calls = []
        for obj, names in (
            (
                n,
                [
                    "Dchu",
                    "find_dll",
                    "is_autostart_enabled",
                    "autostart",
                    "detect_gpu_mux",
                    "get_display_refresh_info",
                    "set_refresh_rate",
                    "LaptopKeyboardMonitor",
                    "save_state",
                ],
            ),
            (background, ["kill_control_center", "on_ac", "show_requested"]),
        ):
            for name in names:
                self.calls.append(
                    self.stack.enter_context(
                        patch.object(obj, name, side_effect=AssertionError("Unexpected device access: " + name))
                    )
                )
        self.bridge = Mock()
        self.c = NitroCore(None, self.bridge, demo=True)
        self.addCleanup(self.c.stop)

    def tearDown(self):
        self.c.stop()
        for fn in self.calls:
            fn.assert_not_called()

    def test_demo_isolated_and_session_only(self):
        c = self.c
        c.update_setting("autostart", True)
        c.update_setting("block_cc", True)
        c.set_refresh(60)
        c.set_charge("limit", 50, 90)
        c.switch_gpu_mux("discrete")
        c.save_global_profile()
        c.new_rgb_preset("new")
        c.read_charge_hw()
        self.assertEqual(c.view.cur_hz, 60)
        self.assertEqual(c.view.preferred_charge_window(), (50, 90))
        self.assertEqual(c.view.pending_mux, "discrete")
        self.assertEqual(c.view.gpu_mux, "mshybrid")
        c.start_background()
        self.assertTrue(self.bridge_event("telemetry_ready"))
        self.assertEqual(c.view.preferred_charge_window(), (50, 90))

    def bridge_event(self, name):
        until = time.monotonic() + 3
        while time.monotonic() < until:
            if getattr(self.bridge, name).emit.called:
                return True
            time.sleep(0.01)
        return False

    def test_every_device_call_uses_one_worker_including_live_rgb(self):
        c = self.c
        seen = set()
        names = set()
        worker_tid = c.worker.call(threading.get_ident)

        def watch(name, fn):
            def record(*args, **kwargs):
                seen.add(threading.get_ident())
                names.add(name)
                return fn(*args, **kwargs)

            return record

        for name in ("set", "ex", "get_buffer", "appset", "read_appset", "send_zones_fast"):
            setattr(c.h, name, watch(name, getattr(c.h, name)))
        c.start_background()
        self.assertTrue(self.bridge_event("telemetry_ready"))
        c.set_power_mode("ent")
        c.set_fan_mode("noiseless")
        c.set_live_fx("ambient")
        self.assertTrue(self.bridge_event("fx_preview"))
        c.stop()
        self.assertEqual(seen, {worker_tid})
        self.assertNotEqual(worker_tid, threading.get_ident())
        self.assertTrue({"ex", "set", "get_buffer", "appset", "read_appset", "send_zones_fast"} <= names)

    def test_fan_double_rejection_unconfirmed(self):
        c = self.c
        c.set_fan_mode("max")
        with (
            patch.object(c.h, "ex", return_value=(False, bytes(64))),
            patch.object(c.h, "set", side_effect=[True, False]),
        ):
            self.assertFalse(c.set_fan_mode("custom")[0])
        self.assertEqual(c.view._ls()["fan"], "unknown")

    def test_partial_profile_recovery(self):
        c = self.c
        c.set_fan_mode("max")
        c.store["profiles"]["Gaming"]["fan"] = "custom"
        with patch.object(c.h, "ex", return_value=(False, bytes(64))):
            c.apply_global_profile("Gaming")
        self.assertEqual(c.view._ls()["mode"], "perf")
        self.assertEqual(c.view._ls()["fan"], "auto")
        self.assertEqual(c.store["active_profile"], "Daily")

    def test_demo_preserves_live_effect_and_charge_across_profiles(self):
        c = self.c
        c.set_charge("limit", 60, 90)
        c.set_live_fx("music_eq")
        c.new_rgb_preset("EQ")
        c.apply_global_profile("Night")
        c.apply_rgb_preset("EQ")
        self.assertEqual(c.view._led()["fx_mode"], "music_eq")
        self.assertEqual(c.fx.mode, "music_eq")
        self.assertEqual(c.view.charge_state, {"what": "limit", "start": 60, "stop": 90})

    def test_hidden_tray_refreshes_cooling_without_chart_history(self):
        c = self.c
        c.window_visible = False
        c._hardware_applied = True
        poll = background._PollState(True)
        with patch.object(c.h, "get_buffer", wraps=c.h.get_buffer) as sensor:
            c.worker.call(c._tick, poll)
            c.worker.call(c._tick, poll)
            sensor.assert_called_once_with(12)
            self.assertFalse(c.history)

    def test_resume_waits_for_driver_and_reapplies_once(self):
        c = self.c
        c._hardware_applied = True
        c.store["settings"]["reapply_on_wake"] = True
        poll = background._PollState(True)
        with (
            patch.object(c, "demo", False),
            patch.object(c, "_reapply_after_wake") as restore,
            patch.object(c.h, "get_buffer", side_effect=[(-1, bytes(64)), c.h.get_buffer(12)]),
        ):
            c.resume()
            c.worker.call(c._probe, poll, 1)
            restore.assert_not_called()
            c.worker.call(c._probe, poll, 2)
            restore.assert_called_once()
            self.assertFalse(c._wake_pending)

    def test_late_frame_cannot_overwrite_hardware_effect(self):
        c = self.c
        c.set_live_fx("smooth_wave")
        generation = c.fx._generation
        c.set_hw_effect("wave")
        with patch.object(c.h, "send_zones_fast") as send:
            c.worker.call(c.fx._deliver, [(44, 0, 0)] * 5, "smooth_wave", generation)
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
