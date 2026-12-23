"""Windows resume scenarios using the simulated transport and real device worker."""

import sys
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.services.background import _PollState


class WakeTests(TestCase):
    def setUp(self):
        self.c = c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(c.stop)
        c.schedule_save = Mock()
        c.window_visible = False
        c.store["settings"].update(auto_power=True, ac_mode="perf", battery_mode="quiet", reapply_on_wake=True)
        self.assertTrue(c.set_power_mode("perf"))
        self.assertTrue(c.set_fan_mode("max")[0])
        self.before = deepcopy(c._ls())
        self.poll = _PollState(True)
        self.time = 0

    def wake(self):
        # The real resume handler ignores demo events. Only open this gate for
        # the event itself. Neither the supervisor nor an OS driver is started.
        with patch.object(self.c, "demo", False):
            self.c.post(self.c.resume, key="resume").result(timeout=3)
        self.assertTrue(self.c._wake_pending)
        self.assertFalse(self.c.view.connected)

    def probe(self, source):
        self.time += 1
        with patch.object(self.c, "_source", return_value=source):
            self.c.worker.call(self.c._probe, self.poll, self.time)

    def tick(self, source):
        self.poll.ac = self.poll.hidden = 0
        with patch.object(self.c, "_source", return_value=source):
            self.c.worker.call(self.c._tick, self.poll)

    def test_unplug_asleep_applies_only_quiet_once(self):
        c = self.c
        self.wake()
        with patch.object(c.h, "set", wraps=c.h.set) as send, patch.object(c.h, "ex", wraps=c.h.ex) as ex:
            self.probe(False)
            self.assertTrue(c._wake_pending)
            self.assertFalse(c.h.ready)
            send.assert_not_called()
            ex.assert_not_called()
            self.probe(False)
            self.assertFalse(c._wake_pending)
            self.assertFalse(self.poll.power.last)
            for _ in range(4):
                self.tick(False)
            self.assertEqual([call.args[1][3] for call in send.call_args_list], [0x19, 0x0E, 1])
            self.assertEqual(send.call_args_list[0].args[1][0], n.MODES["quiet"][1])
            self.assertNotIn(0x1F, [call.args[0][0] for call in ex.call_args_list])
        self.assertEqual((c.cooling.mode, c.cooling.fan), ("quiet", "auto"))
        self.assertEqual((c._ls()["mode"], c._ls()["fan"]), ("quiet", "auto"))

    def test_already_quiet_after_unplug_skips_all_cooling_writes(self):
        c = self.c
        n.set_mode(c.h, "quiet")
        self.wake()
        with patch.object(c.h, "set") as send:
            self.probe(False)
            self.probe(False)
            self.tick(False)
            self.assertTrue(c.view.connected)
            self.assertEqual(c.view.cooling.mode, "quiet")
            send.assert_not_called()

    def test_pre_sleep_clicks_cannot_bypass_source_check(self):
        c = self.c
        self.wake()
        self.probe(False)
        with patch.object(c.h, "set") as send, patch.object(c.h, "get_buffer") as read:
            for fn, value in ((c.set_power_mode, "perf"), (c.set_fan_mode, "max"), (c.apply_global_profile, "Gaming")):
                self.assertFalse(c.post(fn, value).result(timeout=3))
            send.assert_not_called()
            read.assert_not_called()
        self.assertFalse(c.h.ready)

    def test_manual_override_is_not_replayed_over_correct_battery_rule(self):
        c = self.c
        self.poll = _PollState(False)
        n.set_mode(c.h, "quiet")
        self.wake()
        with patch.object(c.h, "set") as send:
            self.probe(False)
            self.probe(False)
            send.assert_not_called()
        self.assertEqual(c.view.cooling.mode, "quiet")
        self.assertEqual(c._ls(), self.before)

    def test_plug_in_during_sleep_applies_ac_rule(self):
        c = self.c
        self.poll = _PollState(False)
        c.set_power_mode("quiet")
        self.wake()
        with patch.object(c.h, "set", wraps=c.h.set) as send:
            self.probe(True)
            self.probe(True)
            self.assertEqual(send.call_count, 3)
            self.assertTrue(self.poll.power.last)
            self.assertEqual(c.cooling.mode, "perf")

    def test_driver_loss_discards_unfinished_power_transition(self):
        c = self.c
        self.poll.power.observe(False, Mock())
        self.wake()
        with patch.object(c.h, "set") as send:
            self.probe(False)
            with patch.object(c.h, "get_buffer", return_value=(-1, bytes(64))):
                self.probe(False)
            self.probe(False)
            self.assertTrue(c._wake_pending)
            self.probe(True)
            self.probe(True)
            self.assertFalse(c._wake_pending)
            self.assertEqual(c.cooling.fan, "max")
            send.assert_not_called()

    def test_unstable_source_expires_then_requires_two_fresh_polls(self):
        c = self.c
        n.set_mode(c.h, "ent")
        self.wake()
        with patch.object(c.h, "set", wraps=c.h.set) as send:
            for source in (None, True, False, None, False):
                self.probe(source)
            self.assertFalse(c._wake_pending)
            self.assertTrue(c.view.connected)
            self.assertEqual(c.cooling.mode, "ent")
            self.tick(False)
            send.assert_not_called()
            self.tick(False)
            self.assertEqual(send.call_count, 3)
            self.assertEqual(c.cooling.mode, "quiet")

    def test_failure_does_not_replay_or_retry_accepted_command(self):
        c = self.c
        self.wake()
        with patch.object(c.h, "set", return_value=False) as send, patch.object(c.h, "ex") as ex:
            self.probe(False)
            self.probe(False)
            for _ in range(6):
                self.tick(False)
            send.assert_called_once()
            ex.assert_not_called()
            self.assertEqual(self.poll.power.failures, 2)
        self.assertEqual(c._ls(), self.before)

    def test_driver_timeout_never_restores(self):
        c = self.c
        self.wake()
        with (
            patch.object(c.h, "get_buffer", return_value=(-1, bytes(64))),
            patch.object(c.h, "set") as send,
            patch.object(c.h, "appset") as publish,
            patch.object(c.h, "ex") as ex,
        ):
            for _ in range(45):
                self.probe(False)
            self.assertFalse(c._wake_pending)
            self.assertFalse(c.view.connected)
            for action in (send, publish, ex):
                action.assert_not_called()

    def test_external_choice_before_sleep_survives_same_source(self):
        c = self.c
        n.set_mode(c.h, "ent")
        c.refresh_cooling()
        self.assertTrue(c.external_cooling)
        self.wake()
        with patch.object(c.h, "set") as send:
            self.probe(True)
            self.probe(True)
            send.assert_not_called()
            self.assertEqual(c.view.cooling.mode, "ent")
            self.assertEqual(c._ls(), self.before)

    def test_restore_opt_in_still_restores_reset_on_same_source(self):
        c = self.c
        n.set_mode(c.h, "ent")
        self.wake()
        self.probe(True)
        self.probe(True)
        self.assertEqual((c.cooling.mode, c.cooling.fan), ("perf", "max"))
        self.assertEqual(c._ls(), self.before)

    def test_current_turbo_or_ambiguous_reading_stops_wake_writes(self):
        c = self.c
        c.h._mem[4, 5] = bytes([0])
        for code in (0x20, 0x28):
            self.wake()
            with (
                self.subTest(code=code),
                patch.object(c.h, "_dry_code", return_value=code),
                patch.object(c.h, "set") as send,
                patch.object(c.h, "ex") as ex,
                patch.object(c.h, "appset") as publish,
            ):
                self.probe(False)
                self.probe(False)
                for action in (send, ex, publish):
                    action.assert_not_called()

    def test_wake_without_automation_or_restoration_is_read_only(self):
        c = self.c
        c.store["settings"].update(auto_power=False, reapply_on_wake=False)
        n.set_mode(c.h, "ent")
        self.wake()
        with patch.object(c.h, "set") as send, patch.object(c.h, "ex") as ex:
            self.probe(None)
            send.assert_not_called()
            ex.assert_not_called()
        self.assertEqual(c.view.cooling.mode, "ent")
        self.assertTrue(c.view.external_cooling)

    def test_resume_during_calibration_restores_lighting_once(self):
        c = self.c
        self.assertTrue(c.test_zone(object(), 0))
        self.wake()
        self.assertIsNone(c.calibration_id)
        with patch.object(c, "_restore_base_light", return_value=True) as light, patch.object(n, "apply_snapshot") as snap:
            self.probe(True)
            self.probe(True)
            light.assert_called_once()
            snap.assert_not_called()
        self.assertFalse(c._restore_pending)
