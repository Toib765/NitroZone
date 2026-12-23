"""Controller failure cases. All actions use an in-memory device on the real worker."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.backends.windows.fade import start_fade
from nitrozone.core.controller import NitroCore
from nitrozone.services.background import _PollState


class Reliability(unittest.TestCase):
    def setUp(self):
        self.c = c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(c.stop)
        self.before = deepcopy(c.store)
        c.toast.show = Mock()
        c.schedule_save = Mock()

    def assert_no_commit(self):
        self.assertEqual(self.c.store, self.before)
        self.assertEqual(self.c.view.store, self.before)
        self.c.schedule_save.assert_not_called()
        self.c.toast.show.assert_not_called()

    def test_rejected_wave_does_not_replace_static(self):
        c = self.c
        with patch.object(c.h, "ex", return_value=(False, bytes(64))), patch.object(c.h, "appset") as app:
            self.assertFalse(c.set_hw_effect("wave"))
        self.assert_no_commit()
        app.assert_not_called()
        self.assertIn("failed", c.view.fx_status)

    def test_no_false_preset_toast(self):
        c = self.c
        c.store["rgb_presets"]["Nitro Red"]["smooth_fade"] = False
        self.before = deepcopy(c.store)
        with patch.object(c.h, "ex", return_value=(False, bytes(64))):
            self.assertFalse(c.apply_rgb_preset("Nitro Red"))
        self.assert_no_commit()

    def test_shared_failure_is_distinct_and_does_not_leak_through_fn_poll(self):
        c = self.c
        with patch.object(c.h, "appset", side_effect=[True, False]) as shared:
            self.assertFalse(c.update_led_param("brightness", 2))
        self.assertEqual(shared.call_count, 2)
        self.assertIn("sync failed", c.view.fx_status)
        with patch.object(n, "get_led_hw_state", return_value={"on": True, "brightness": 2}):
            self.assertFalse(c.sync_led_from_hw())
        self.assert_no_commit()

    def test_live_preset_rejected_before_activation(self):
        c = self.c
        c.store["rgb_presets"]["Music"] = n.default_led(fx_mode="music_eq")
        self.before = deepcopy(c.store)
        with patch.object(c.h, "appset", return_value=False):
            self.assertFalse(c.apply_rgb_preset("Music"))
        self.assertEqual(c.fx.mode, "off")
        self.assert_no_commit()

    def test_failed_drag_commit_never_saves_preview(self):
        c = self.c
        c.set_led_colors(["012345"] * 4, "abc123")
        self.assertEqual(c.view._led()["logo"], "abc123")
        self.assertEqual(c.store, self.before)
        with patch.object(c.h, "appset", return_value=False):
            self.assertFalse(c.worker.call(c._commit_led_appset))
        self.assert_no_commit()

    def test_replacement_invalidates_both_callbacks(self):
        c = self.c
        with patch.object(n, "smooth_fade_led") as fade:
            c.apply_rgb_preset("Nitro Red")
            self.assertTrue(c._fading)
            self.assert_no_commit()
            self.assertFalse(c.save_rgb_preset())
            c.set_hw_effect("wave")
            c.worker.call(fade.call_args.kwargs["on_done"])
            c.worker.call(fade.call_args.kwargs["on_error"])
        self.assertEqual(c.view._led()["effect"], "wave")
        self.assertEqual(c.store["active_rgb_preset"], "Pure White")
        self.assertFalse(c._lid_failed)
        c.schedule_save.assert_called_once()
        c.toast.show.assert_not_called()

    def test_preset_only_commits_after_done(self):
        c = self.c
        with patch.object(n, "smooth_fade_led") as fade:
            c.apply_rgb_preset("Nitro Red")
            self.assert_no_commit()
            for _ in range(2):
                c.worker.call(fade.call_args.kwargs["on_done"])
        self.assertEqual(c.view.store["active_rgb_preset"], "Nitro Red")
        c.schedule_save.assert_called_once()
        c.toast.show.assert_called_once()

    def test_shutdown_during_fade_discards_pending_request(self):
        c = self.c
        with patch.object(n, "smooth_fade_led") as fade:
            c.apply_rgb_preset("Nitro Red")
            c.stop()
            fade.call_args.kwargs["on_done"]()
        self.assert_no_commit()

    def test_rejected_intermediate_frame_aborts_fade(self):
        c = self.c
        with patch.object(c.h, "send_zones_fast", return_value=False), patch.object(c.h, "appset") as app:
            self.assertFalse(c.apply_rgb_preset("Nitro Red"))
        self.assertFalse(c._fading)
        app.assert_not_called()
        self.assert_no_commit()

    def test_last_frame_failure_has_no_success_callback(self):
        events = []
        start_fade(
            self.c.h,
            lambda h, **kwargs: events.append("send") or False,
            lambda: True,
            (["ffffff"] * 5, 4),
            (["010101"] * 5, 4),
            {},
            2,
            0,
            True,
            None,
            lambda: events.append("fail"),
            lambda: events.append("success"),
        )
        self.assertEqual(events, ["send", "fail"])

    def test_acknowledged_but_unchanged_uses_one_read_only(self):
        c = self.c
        c.read_charge_hw()
        original = c.h.ex
        with patch.object(
            c.h, "ex", side_effect=lambda b: (True, bytes(64)) if b[0] == 31 else original(b)
        ) as ex:
            ok, detail = c.set_charge("limit", 60, 75)
        self.assertFalse(ok)
        self.assertIn("unconfirmed", detail)
        self.assertEqual([call.args[0][0] for call in ex.call_args_list], [0x1F, 0x1E])
        self.assertEqual(c.preferred_charge_window(), (70, 80))
        self.assertEqual(c.view.charge_state["stop"], 80)
        c.schedule_save.assert_not_called()

    def test_failed_write_is_never_retried(self):
        c = self.c
        c.read_charge_hw()
        with patch.object(c.h, "ex", return_value=(False, bytes(64))) as ex:
            self.assertFalse(c.set_charge("full")[0])
            ex.assert_called_once()
        self.assertIsNone(c.view.charge_state)

    def test_empty_or_invalid_read_never_confirms_full(self):
        c = self.c
        for reply in [bytes(64), bytes([3, 95, 100]), bytes([1, 80, 70]), b"", OSError()]:
            with (
                self.subTest(reply=reply),
                patch.object(
                    c.h,
                    "ex",
                    side_effect=[(True, bytes(64)), reply if isinstance(reply, OSError) else (True, reply)],
                ) as ex,
            ):
                self.assertFalse(c.set_charge("full")[0])
                self.assertIsNone(c.view.charge_state)
                self.assertEqual(ex.call_count, 2)

    def test_verified_limit_then_full_preserves_preference(self):
        c = self.c
        with patch.object(c.h, "ex", wraps=c.h.ex) as ex:
            self.assertTrue(c.set_charge("limit", 50, 90)[0])
            self.assertTrue(c.set_charge("full")[0])
        self.assertEqual([call.args[0][0] for call in ex.call_args_list], [31, 30, 31, 30])
        self.assertEqual(c.view.charge_state["what"], "full")
        self.assertEqual(c.preferred_charge_window(), (50, 90))

    def test_legacy_auto_requires_explicit_power_selection(self):
        c = self.c
        c._ls().update(mode="turbo", fan="auto")
        c.store["settings"]["auto_power"] = True
        c.store["profiles"]["old"] = deepcopy(c._ls())
        with (
            patch.object(c.h, "set") as send,
            patch.object(c.h, "ex") as ex,
            patch.object(c.h, "appset") as app,
        ):
            self.assertFalse(c.set_power_mode("turbo"))
            self.assertFalse(c.update_setting("ac_mode", "turbo")[0])
            self.assertFalse(c.apply_global_profile("old")[0])
            self.assertFalse(c.save_global_profile()[0])
            c.worker.call(c._startup, _PollState(True))
            c.worker.call(c._sync_mode, n.status(c.h)["cooling"])
            c.worker.call(c._reapply_after_wake)
            self.assertEqual(c.view._ls()["mode"], "unknown")
            self.assertEqual(c._ls()["mode"], "turbo")
            for fn in (send, ex, app):
                fn.assert_not_called()
        self.assertTrue(c.set_power_mode("perf"))
        self.assertEqual(c.view._ls()["mode"], "perf")
        self.assertEqual(c.view._ls()["fan"], "auto")
        self.assertEqual(c.store["profiles"]["old"]["mode"], "turbo")
        self.assertTrue(c._hardware_applied)

    def test_repair_only_edits_selected_legacy_profile(self):
        c = self.c
        c.store["profiles"]["Gaming"].update(mode="turbo", fan="max")
        expected = deepcopy(c.store)
        with (
            patch.object(c.h, "set") as send,
            patch.object(c.h, "ex") as ex,
            patch.object(c.h, "appset") as app,
        ):
            self.assertFalse(c.repair_turbo_profile("Daily", "perf")[0])
            self.assertFalse(c.repair_turbo_profile("Gaming", "turbo")[0])
            with patch.object(c, "_commit_save", side_effect=OSError("disk full")), self.assertRaises(OSError):
                c.repair_turbo_profile("Gaming", "ent")
            self.assertEqual(c.store, expected)
            self.assertTrue(c.repair_turbo_profile("Gaming", "perf"))
            expected["profiles"]["Gaming"].update(mode="perf", fan="auto")
            self.assertEqual(c.store, expected)
            self.assertEqual(c.view.store, expected)
            for fn in (send, ex, app):
                fn.assert_not_called()

    def test_unverified_fan_does_not_mutate_valid_selection(self):
        c = self.c
        with patch.object(c.h, "set") as send, patch.object(c.h, "appset") as app:
            self.assertFalse(c.set_fan_mode("turbo_fan")[0])
            self.assertFalse(c.set_fan_mode("turbo")[0])
            send.assert_not_called()
            app.assert_not_called()
        self.assert_no_commit()

    def test_turbo_max_direct_profile_startup_and_wake(self):
        c = self.c
        snap = n.default_snapshot("turbo", "max")
        c.store["profiles"]["old"] = deepcopy(snap)
        c._ls().update(mode="turbo", fan="auto")
        with (
            patch.object(c.h, "set") as send,
            patch.object(c.h, "ex") as ex,
            patch.object(c.h, "appset") as app,
        ):
            self.assertFalse(c.set_fan_mode("max")[0])
            self.assertEqual(c._ls()["fan"], "auto")
            self.assertFalse(c.apply_global_profile("old")[0])
            self.assertFalse(n.apply_snapshot(c.h, snap, wait=False))
            c._ls()["fan"] = "max"
            c.worker.call(c._reapply_after_wake)
            c.worker.call(c._startup, _PollState(True))
            self.assertEqual(c.store["profiles"]["old"], snap)
            self.assertEqual(c._ls()["fan"], "max")
            self.assertEqual(c.view._ls()["fan"], "unknown")
            for fn in (send, ex, app):
                fn.assert_not_called()

    def test_global_live_sync_failure_does_not_claim_profile_success(self):
        c = self.c
        c.store["profiles"]["Gaming"]["led"]["fx_mode"] = "music_eq"
        with patch.object(n, "write_appsettings", return_value=False):
            self.assertFalse(c.apply_global_profile("Gaming"))
        self.assertEqual(c.store["active_profile"], "Daily")
        self.assertEqual(c._led()["fx_mode"], "off")
        self.assertEqual(c.toast.show.call_args.args[0], "Profile incomplete")

    def test_lost_driver_before_final_does_not_commit(self):
        c = self.c
        with patch.object(n, "smooth_fade_led") as fade:
            c.apply_rgb_preset("Nitro Red")
            c.demo = False
            try:
                c.resume()
                c.worker.call(fade.call_args.kwargs["on_done"])
                self.assertEqual(c.store, self.before)
                self.assertEqual(c.view._led(), self.before["last_state"]["led"])
                self.assertEqual(c.view._ls()["fan"], "unknown")
                c.schedule_save.assert_not_called()
                c.toast.show.assert_not_called()
            finally:
                c.demo = True
