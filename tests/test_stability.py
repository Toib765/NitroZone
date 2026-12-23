"""Device-free regressions for the 3.1.4 control and polling paths."""

import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.services.background import _PollState
from nitrozone.services.telemetry import Telemetry


class ControllerCase(TestCase):
    def setUp(self):
        self.c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(self.c.stop)
        self.c.schedule_save = Mock()
        self.c.toast.show = Mock()


class CoolingClicks(ControllerCase):
    def test_reselect_performance_and_max_read_only(self):
        c = self.c
        self.assertTrue(c.set_power_mode("perf"))
        self.assertTrue(c.set_fan_mode("max")[0])
        before, last = deepcopy(c.store), c.last_check
        c.schedule_save.reset_mock()
        c.toast.show.reset_mock()
        with (
            patch.object(c.h, "get_buffer", wraps=c.h.get_buffer) as sensor,
            patch.object(c.h, "set") as send,
            patch.object(c.h, "appset") as publish,
        ):
            self.assertTrue(c.set_power_mode("perf"))
            self.assertTrue(c.set_fan_mode("max")[0])
        self.assertEqual(sensor.call_count, 2)
        self.assertEqual(c.view._ls()["fan"], "max")
        self.assertEqual((c.store, c.last_check), (before, last))
        for fn in (send, publish, c.schedule_save, c.toast.show):
            fn.assert_not_called()

    def test_stale_selection_follows_fresh_external_custom_without_adopting_it(self):
        c = self.c
        self.assertTrue(n.set_fan(c.h, "custom", "ent"))
        self.assertEqual(c.view.cooling.fan, "auto")
        with patch.object(c.h, "set") as send, patch.object(c.h, "ex") as table:
            self.assertTrue(c.set_power_mode("ent"))
            self.assertTrue(c.set_fan_mode("custom")[0])
            send.assert_not_called()
            table.assert_not_called()
        self.assertTrue(c.view.external_cooling)
        self.assertEqual(c.view.cooling.fan, "custom")
        self.assertEqual(c._ls()["fan"], "auto")
        self.assertFalse(c.save_global_profile()[0])
        c.schedule_save.assert_not_called()

    def test_repeat_rechecks_driver_and_turbo_before_success(self):
        c = self.c
        c.set_power_mode("perf")
        with patch.object(c.h, "set") as send:
            with patch.object(c.h, "_dry_code", return_value=0x20):
                self.assertFalse(c.set_power_mode("perf"))
                self.assertEqual(c.view.cooling.fan, "turbo_fan")
            with patch.object(c.h, "get_buffer", return_value=(-1, bytes(64))):
                self.assertFalse(c.set_power_mode("perf"))
                self.assertFalse(c.view.connected)
            send.assert_not_called()

    def test_explicit_profile_still_requests_its_own_fan_policy(self):
        c = self.c
        c.set_power_mode("perf")
        c.set_fan_mode("max")
        c.apply_global_profile("Gaming")
        self.assertEqual((c.view.cooling.mode, c.view.cooling.fan), ("perf", "auto"))


class Switches(ControllerCase):
    def test_external_fn_and_swap_survive_win_lock(self):
        c = self.c
        c.h._mem[1, 36] = bytes([1, 1, 1])
        with patch.object(c.h, "ex", wraps=c.h.ex) as send:
            self.assertTrue(c.toggle_kbd_lock("win_lock"))
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0][:4], bytes([0x19, 1, 2, 1]))
        self.assertEqual(c.view.kbd_locks, {"fn_lock": False, "win_lock": True, "swap_win_fn": True})
        self.assertEqual(n.get_kbd_locks(c.h), c.view.kbd_locks)

    def test_repeated_ui_targets_do_not_toggle_or_publish(self):
        c = self.c
        c.h._mem[1, 36] = bytes([1, 2, 2])
        c.h._mem[1, 6] = bytes([0])
        with (
            patch.object(c.h, "set") as send,
            patch.object(c.h, "ex") as command,
            patch.object(c.h, "appset") as publish,
        ):
            self.assertTrue(c.toggle_kbd_lock("win_lock", True))
            self.assertTrue(c.toggle_camera(False))
            c.update_setting("quiet_hz", False)
            for fn in (send, command, publish):
                fn.assert_not_called()
        self.assertFalse(c.view.camera_on)
        self.assertTrue(c.view.kbd_locks["win_lock"])

    def test_invalid_or_incomplete_fields_block_entire_packet(self):
        c = self.c
        for raw in (b"", bytes([1, 2]), bytes(3), bytes([1, 1, 3])):
            c.h._mem[1, 36] = raw
            with self.subTest(raw=raw), patch.object(c.h, "ex") as send, patch.object(c.h, "appset") as write:
                self.assertFalse(c.toggle_kbd_lock("win_lock"))
                self.assertTrue(all(v is None for v in c.view.kbd_locks.values()))
                send.assert_not_called()
                write.assert_not_called()
        c.h._mem[1, 36] = bytes([2, 1, 2])
        c.refresh_switches()
        self.assertIs(c.view.kbd_locks["fn_lock"], True)

    def test_failed_or_stale_echo_never_retries_or_reports_success(self):
        c = self.c
        for reply in (False, True):
            with (
                self.subTest(reply=reply),
                patch.object(c.h, "ex", wraps=c.h.ex) as send,
                patch.object(c.h, "appset", return_value=reply) as publish,
            ):
                self.assertFalse(c.toggle_kbd_lock("win_lock"))
                send.assert_called_once()
                publish.assert_called_once()
                self.assertFalse(c.view.kbd_locks["win_lock"])
                self.assertIn("unconfirmed", c.toast.show.call_args.args[0])

    def test_each_failed_read_is_isolated(self):
        c = self.c
        c.h._mem[1, 6] = bytes([0])
        c.h._mem[1, 28] = bytes([1])
        for name in ("get_kbd_locks", "get_camera", "get_quiet_refresh_saver", "charge_get"):
            with self.subTest(failed=name), patch.object(n, name, side_effect=n.AppSettingsError("missing")):
                c.charge_state = None
                c.worker.call(c._sync_hw_toggles)
                self.assertIs(c.kbd_locks["fn_lock"], None if name == "get_kbd_locks" else True)
                self.assertIs(c.camera_on, None if name == "get_camera" else False)
                self.assertIs(c.quiet_hz, None if name == "get_quiet_refresh_saver" else True)
                self.assertEqual(c.charge_state is None, name == "charge_get")


class Polling(ControllerCase):
    def test_minute_of_polling_and_live_temperature_override(self):
        c = self.c
        for visible, temps, expected in ((True, False, 30), (False, False, 12), (False, True, 60)):
            with self.subTest(visible=visible, temps=temps):
                clock = SimpleNamespace(monotonic=Mock())
                c.history = []
                c.window_visible = visible
                c.telemetry = Telemetry(lambda: n.status(c.h), clock=clock.monotonic)
                poll = _PollState(True)
                with (
                    patch("nitrozone.services.background.time", clock),
                    patch.object(c, "fx", Mock(mode="temps") if temps else None),
                    patch.object(c.h, "get_buffer", wraps=c.h.get_buffer) as sensor,
                ):
                    for step in range(240):
                        clock.monotonic.return_value = 100 + step / 4
                        c.worker.call(c._tick, poll)
                    self.assertEqual(sensor.call_count, expected)
                    self.assertEqual(bool(c.history), visible)

    def test_restore_forces_fresh_sample_even_with_cached_data(self):
        c = self.c
        poll = _PollState(True)
        with patch.object(c.h, "get_buffer", wraps=c.h.get_buffer) as sensor:
            c.window_visible = False
            c.worker.call(c._tick, poll)
            c.window_visible = True
            poll.tele = float("inf")
            c.worker.call(c._tick, poll)
            self.assertEqual(sensor.call_count, 2)
        c.bridge.telemetry_ready.emit.assert_called_once()

    def test_supervisor_runs_twice_a_second_without_changing_sensor_cadence(self):
        c = self.c
        clock = SimpleNamespace(monotonic=Mock(return_value=100.0))
        for visible, temps, expected in ((True, False, 30), (False, False, 12), (False, True, 60)):
            with self.subTest(visible=visible, temps=temps):
                c.history = []
                c.window_visible = visible
                c.telemetry = Telemetry(lambda: n.status(c.h), clock=clock.monotonic)
                clock.monotonic.return_value = 100.0

                def wait(seconds):
                    clock.monotonic.return_value += seconds
                    return clock.monotonic.return_value >= 160

                with (
                    patch("nitrozone.services.background.time", clock),
                    patch.object(c.stop_evt, "wait", side_effect=wait) as sleeps,
                    patch.object(c, "fx", Mock(mode="temps") if temps else None),
                    patch.object(c.h, "get_buffer", wraps=c.h.get_buffer) as sensor,
                ):
                    c._supervisor_loop()
                    self.assertEqual(sleeps.call_count, 120)
                    self.assertEqual(sensor.call_count, expected)
                    self.assertEqual(len(c.history), 30 if visible else 0)

    def test_lid_and_dashboard_share_one_keyboard_read_per_tick(self):
        c = self.c
        c._hardware_applied = True
        for visible in (True, False):
            c.window_visible = visible
            poll = _PollState(True)
            with patch.object(c, "_lid_queued", True), patch.object(c, "sync_led_from_hw") as read:
                c.worker.call(c._tick, poll)
                read.assert_called_once_with()

    def test_fx_object_that_is_off_needs_no_power_query(self):
        c = self.c
        c._hardware_applied = True
        c.store["settings"]["auto_power"] = False
        with patch.object(c, "fx", Mock(mode="off")), patch.object(c, "_source") as read:
            c.worker.call(c._tick, _PollState(True))
            read.assert_not_called()

    def test_hidden_preview_keeps_latest_live_frame_and_resumes_without_device_write(self):
        c = self.c
        c.preview_enabled = False
        frame = [(5, 6, 7)] * 5
        with (
            patch.object(c, "fx", Mock(mode="temps", _generation=1, paused_by_fn=False)),
            patch.object(c.h, "send_zones_fast") as send,
        ):
            c.worker.call(c._on_fx_preview, *frame)
            c.bridge.fx_preview.emit.assert_not_called()
            c.preview_enabled = True
            c.worker.call(c.replay_preview)
            c.bridge.fx_preview.emit.assert_called_once_with(["#050607"] * 5)
            c.fx._generation += 1
            c.worker.call(c.replay_preview)
            c.bridge.fx_preview.emit.assert_called_once()
            send.assert_not_called()
