"""Recorded status values and scripted replies, independent of the demo encoder."""

import sys
from copy import deepcopy
from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import nitroctl as n
from nitrozone.backends.windows import cooling_state as state
from nitrozone.core.controller import NitroCore
from nitrozone.services.background import _PollState


def packet(code):
    buf = bytearray(64)
    buf[18], buf[26] = 52, code
    return 12, bytes(buf)


def device(*codes):
    h = n.DryRun()
    h.get_buffer = Mock(side_effect=[packet(code) if isinstance(code, int) else code for code in codes])
    h.set = Mock(return_value=True)
    h.appset = Mock(wraps=h.appset)
    h.ex = Mock(return_value=(True, bytes(64)))
    return h


class EvidenceTests(TestCase):
    def test_exact_pairs(self):
        rows = [
            (0x08, 2, 0, 0, "perf", "auto"),
            (0x02, 3, 0, 0, "ent", "auto"),
            (0x80, 4, 0, 0, "quiet", "auto"),
            (0x20, 2, 0, 0, "perf", "turbo_fan"),
            (0x10, 2, 1, 0, "perf", "max"),
            (0x10, 3, 1, 0, "ent", "max"),
            (0x04, 2, 6, 0, "perf", "custom"),
            (0x04, 3, 6, 0, "ent", "custom"),
            (0x40, 3, 0, 1, "ent", "noiseless"),
        ]
        for *inputs, mode, fan in rows:
            with self.subTest(inputs=inputs):
                reading = state.decode(*inputs)
                self.assertTrue(reading.confirmed)
                self.assertEqual((reading.mode, reading.fan), (mode, fan))

    def test_ambiguous_rows_do_not_guess(self):
        for fields in [
            (0x04, 3, 6, 1),
            (0x04, 4, 6, 0),
            (0x10, 2, 0, 0),
            (0x20, 3, 0, 0),
            (0x20, 2, 1, 0),
            (0x40, 2, 0, 1),
            (0x02, 2, 0, 0),
            (0x00, 3, 9, 0),
            (0x28, 2, 0, 0),
            (0x10, None, 1, 0),
            (0x08, 2, None, 0),
            (0x08, 2, 0, None),
        ]:
            with self.subTest(fields=fields):
                reading = state.decode(*fields)
                self.assertFalse(reading.confirmed)
                self.assertEqual(reading.fan, "unknown")
                self.assertTrue(reading.reason)

    def test_sensor_uses_one_status_and_three_settings(self):
        h = device(0x02)
        h.read_appset = Mock(wraps=h.read_appset)
        data = n.status(h)
        self.assertEqual((data["hw_mode"], data["hw_fan"]), ("ent", "auto"))
        h.get_buffer.assert_called_once_with(12)
        self.assertEqual([c.args for c in h.read_appset.call_args_list], [(1, 1, 1), (4, 5, 1), (4, 9, 1)])
        h.set.assert_not_called()
        h.appset.assert_not_called()

    def test_invalid_status_blocks_reads_and_changes(self):
        for reply in ((12, bytes(64)), (12, bytes([5]) * 26), (-1, packet(2)[1]), OSError("gone")):
            h = device(reply)
            h.read_appset = Mock()
            self.assertFalse(n.apply_mode(h, "perf").attempted)
            self.assertFalse(h.ready)
            h.read_appset.assert_not_called()
            h.set.assert_not_called()
            h.appset.assert_not_called()

    def test_failed_shared_read_is_not_zero(self):
        h = device(0x02)
        h.read_appset = Mock(side_effect=[bytes([3]), n.AppSettingsError("missing"), bytes(1)])
        result = n.apply_fan(h, "max")
        self.assertFalse(result.ok or result.attempted)
        self.assertIsNone(result.reading.override)
        h.set.assert_not_called()

    def test_turbo_rejects_power_fan_and_snapshot(self):
        h = device(*([0x20] * 6))
        h._mem[1, 1] = bytes([2])
        self.assertFalse(n.apply_mode(h, "ent").attempted)
        self.assertFalse(n.apply_fan(h, "max", "perf").attempted)
        self.assertFalse(n.apply_snapshot(h, n.default_snapshot(), wait=False))
        h.set.assert_not_called()
        h.appset.assert_not_called()
        h.ex.assert_not_called()

    def test_mode_changed_before_or_during_request(self):
        h = device(0x02)
        self.assertFalse(n.apply_fan(h, "max", "perf").attempted)
        h.set.assert_not_called()
        h = device(0x02, 0x10)
        h.read_appset = Mock(side_effect=[bytes([3]), bytes(1), bytes(1), bytes([2])])
        self.assertFalse(n.apply_fan(h, "max").ok)
        h.appset.assert_not_called()


class VerificationTests(TestCase):
    def test_only_reads_are_retried(self):
        h = device(0x02, 0x02, 0x02, 0x10, 0x10)
        with patch("nitrozone.backends.windows.cooling.time.sleep"):
            result = n.apply_fan(h, "max")
        self.assertTrue(result.ok)
        self.assertEqual(result.reading.fan, "max")
        h.set.assert_called_once_with(0x79, bytes([1, 0, 0, 1]))
        self.assertEqual(h.get_buffer.call_count, 5)

    def test_accepted_transport_without_changed_status_never_publishes(self):
        h = device(*([0x02] * 5))
        with patch("nitrozone.backends.windows.cooling.time.sleep"):
            result = n.apply_mode(h, "perf")
        self.assertTrue(result.attempted)
        self.assertEqual(h.set.call_count, 3)
        self.assertFalse(result.ok or result.reading.confirmed)
        h.appset.assert_not_called()

    def test_missing_post_write_reply_stops_profile_before_lighting(self):
        h = device(2, (-1, bytes(64)))
        self.assertFalse(n.apply_snapshot(h, n.default_snapshot("perf", "max"), wait=False))
        self.assertEqual(h.set.call_count, 3)
        self.assertFalse(h.ready)
        h.appset.assert_not_called()
        h.ex.assert_not_called()

    def test_shared_sync_error_or_stale_echo_cannot_confirm(self):
        for published in (True, False):
            h = device(2, 0x10, 0x10)
            h.appset = Mock(return_value=published)  # no change to backing memory
            result = n.apply_fan(h, "max")
            self.assertFalse(result.ok or result.reading.confirmed)
            h.set.assert_called_once()

    def test_final_check_can_detect_a_new_external_choice(self):
        h = device(2, 0x08, 0x20)
        result = n.apply_mode(h, "perf")
        self.assertFalse(result.ok)
        self.assertEqual(result.reading.fan, "turbo_fan")
        self.assertEqual(h.set.call_count, 3)

    def test_lost_driver_after_table_rejection_blocks_recovery(self):
        h = device(2, (-1, bytes(64)))
        h.ex.return_value = (False, bytes(64))
        self.assertFalse(n.apply_fan(h, "custom").ok)
        h.set.assert_called_once_with(0x79, bytes([6, 0, 0, 1]))
        h.appset.assert_not_called()

    def test_cancel_between_command_and_readback(self):
        h = device(2)
        stop = Event()
        h.set.side_effect = lambda *_: stop.set() or True
        self.assertFalse(n.apply_fan(h, "max", stop_event=stop).ok)
        h.get_buffer.assert_called_once()
        h.appset.assert_not_called()


class ControllerTests(TestCase):
    def setUp(self):
        self.c = c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(c.stop)
        c.schedule_save = Mock()
        self.before = deepcopy(c.store)

    def test_external_fan_change_updates_visible_and_hidden_without_saving(self):
        c = self.c
        with patch.object(c.h, "set") as send, patch.object(c.h, "appset") as publish:
            for visible, code, flag, name in ((True, 0x10, 1, "max"), (False, 0x04, 6, "custom")):
                c.window_visible = visible
                c.h._mem[4, 5] = bytes([flag])
                c.telemetry.invalidate()
                with patch.object(c.h, "_dry_code", return_value=code):
                    c.worker.call(c._sample, _PollState(True), 55)
                    self.assertEqual(c.view._ls()["fan"], name)
                    self.assertTrue(c.view.external_cooling)
                    if name == "custom":
                        self.assertFalse(c.save_global_profile()[0])
            self.assertEqual(c.store, self.before)
            send.assert_not_called()
            publish.assert_not_called()
            c.schedule_save.assert_not_called()

    def test_turbo_does_not_become_a_preference_or_wake_command(self):
        c = self.c
        c.h._mem[1, 1] = bytes([2])
        with patch.object(c.h, "_dry_code", return_value=0x20), patch.object(c.h, "set") as send:
            c.refresh_cooling()
            self.assertEqual(c.view._ls()["fan"], "turbo_fan")
            self.assertFalse(c.save_global_profile()[0])
            c.worker.call(c._reapply_after_wake)
            self.assertEqual(c.store, self.before)
            send.assert_not_called()

    def test_rejected_profile_preserves_last_state_after_partial_change(self):
        c = self.c
        c.store["profiles"]["Gaming"]["fan"] = "custom"
        with patch.object(c.h, "ex", return_value=(False, bytes(64))):
            c.apply_global_profile("Gaming")
        self.assertEqual(c.store["last_state"], self.before["last_state"])
        self.assertEqual(c.view._ls()["mode"], "perf")
        self.assertEqual(c.view._ls()["fan"], "auto")
        self.assertIn("rejected", c.view.last_check)
        c.schedule_save.assert_not_called()

    def test_stale_and_recovery_drop_old_display_without_replaying(self):
        c = self.c
        c.window_visible = True
        poll = _PollState(True)
        with patch.object(c.h, "get_buffer", return_value=(12, bytes(64))):
            c.worker.call(c._sample, poll, 1)
            self.assertEqual(c.view._ls()["fan"], "unknown")
            self.assertFalse(c.view.connected)
        c.telemetry.invalidate()
        c.worker.call(c._sample, poll, 4)
        self.assertTrue(c.view.connected)
        self.assertEqual(c.view._ls()["fan"], "auto")

    def test_startup_with_automation_cannot_write_before_confirmed_cooling(self):
        c = self.c
        c.store["settings"]["auto_power"] = True
        with (
            patch.object(c.h, "_dry_code", return_value=0x00),
            patch.object(c.h, "set") as send,
            patch.object(c.h, "ex") as ex,
        ):
            c.worker.call(c._startup, _PollState(True))
            send.assert_not_called()
            ex.assert_not_called()
            self.assertFalse(c._hardware_applied)

    def test_unconfirmed_auto_switch_is_not_resent(self):
        c = self.c
        c.window_visible = False
        c._hardware_applied = True
        c.store["settings"].update(auto_power=True, battery_mode="quiet")
        poll = _PollState(True)
        with (
            patch.object(c, "_source", return_value=False),
            patch.object(c.h, "set", return_value=False) as send,
        ):
            for _ in range(7):
                poll.ac = 0
                c.worker.call(c._tick, poll)
            send.assert_called_once()
            self.assertEqual(poll.power.failures, 2)
        self.assertEqual(c.store["last_state"], self.before["last_state"])
