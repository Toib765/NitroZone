"""A lid effect may only replace the fifth RGB triple."""

from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.effects.lid import ANIMATED, lid_color


class LidTests(unittest.TestCase):
    def setUp(self):
        self.core = NitroCore(None, Mock(), demo=True)
        self.addCleanup(self.core.stop)

    def test_palette_and_speed(self):
        source = (1, 2, 3)
        for mode, color in (("follow", source), ("off", (0, 0, 0)), ("solid", (0, 212, 255))):
            self.assertEqual(lid_color(n.default_led(lid_mode=mode), source, 2), color)
        for mode in ANIMATED:
            led = n.default_led(lid_mode=mode)
            colors = [lid_color(led, source, t / 10) for t in range(60)]
            self.assertGreater(len(set(colors)), 12)
            self.assertTrue(all(0 <= v <= 255 for color in colors for v in color))
            led["lid_speed"] = 4
            self.assertNotEqual(colors, [lid_color(led, source, t / 10) for t in range(60)])

    def test_static_frames_only_change_lid_bytes(self):
        c = self.core
        c.set_lid_mode("spectrum")
        with patch.object(c.h, "ex", wraps=c.h.ex) as writes, patch.object(c.h, "appset") as shared:
            deadline = time.monotonic() + 2
            while writes.call_count < 3 and time.monotonic() < deadline:
                time.sleep(0.02)
            frames = [call.args[0] for call in writes.call_args_list]
            self.assertGreaterEqual(len(frames), 3)
            self.assertEqual(len({b[:33] + b[36:] for b in frames}), 1)
            self.assertGreater(len({b[33:36] for b in frames}), 1)
            self.assertEqual(frames[0][17:29], bytes(n.calibrate_rgb_tuple((255, 255, 255))) * 4)
            shared.assert_not_called()

    def test_firmware_animation_pauses_and_static_resumes(self):
        c = self.core
        self.assertTrue(c.set_lid_mode("pulse"))
        self.assertTrue(c._lid_queued)
        c.set_hw_effect("wave")
        self.assertFalse(c._lid_queued)
        with patch.object(c.h, "ex") as writes:
            self.assertFalse(c.set_lid_mode("breathe"))
            c.worker.call(c._lid_frame)
            writes.assert_not_called()
        self.assertEqual(c._led()["lid_mode"], "pulse")
        c.update_led_param("smooth_fade", False)
        c.set_hw_effect("static")
        self.assertTrue(c._lid_queued)

    def test_live_rgb_composition_preserves_keyboard_and_source(self):
        c = self.core
        c.set_hw_effect("wave")
        c.set_live_fx("smooth_wave")
        colors = [(a, 17, 21) for a in range(5)]
        self.assertTrue(c.set_lid_mode("solid"))
        c.set_led_colors(["990000"] * 4, "112233", lid_only=True)
        self.assertEqual(c.fx.mode, "smooth_wave")
        self.assertFalse(c._lid_queued)
        self.assertEqual(c.worker.call(c._compose_live, colors), (*colors[:4], (17, 34, 51)))
        self.assertEqual(c._led()["zones"], ["ffffff"] * 4)
        c.set_lid_mode("off")
        self.assertEqual(c.worker.call(c._compose_live, colors)[4], (0, 0, 0))
        c.set_lid_mode("follow")
        self.assertEqual(c.worker.call(c._compose_live, colors), tuple(colors))
        c.set_live_fx("off")
        self.assertFalse(c._lid_queued)

    def test_animation_pauses_for_calibration_power_and_idle(self):
        c = self.core
        c.update_led_param("smooth_fade", False)
        c.set_lid_mode("pulse")
        session = object()
        c.test_zone(session, 0)
        self.assertFalse(c._lid_queued)
        c.finish_calibration(session)
        self.assertTrue(c._lid_queued)
        c.toggle_led_power(False)
        self.assertFalse(c._lid_queued)
        c.toggle_led_power(True)
        self.assertTrue(c._lid_queued)
        c._idle_dimmed = True
        c.worker.call(c._sync_lid_timer)
        self.assertFalse(c._lid_queued)
        c.worker.call(c._wake_from_idle_dim)
        self.assertTrue(c._lid_queued)

    def test_failed_lid_selection_does_not_save(self):
        c = self.core
        with patch.object(c.h, "ex", return_value=(False, bytes(64))), patch.object(c, "schedule_save") as save:
            self.assertFalse(c.set_lid_mode("breathe"))
            self.assertEqual(c.view._led()["lid_mode"], "follow")
            self.assertFalse(c._lid_queued)
            save.assert_not_called()

    def test_failed_frame_latches_until_reselection(self):
        c = self.core
        with patch.object(c.h, "send_zones_fast", return_value=False) as send:
            c.set_lid_mode("breathe")
            limit = time.monotonic() + 1
            while not c._lid_failed and time.monotonic() < limit:
                time.sleep(0.02)
            c.worker.call(c._sync_lid_timer)
            self.assertTrue(c._lid_failed)
            self.assertFalse(c._lid_queued)
            self.assertEqual(send.call_count, 1)
        c.set_lid_mode("breathe")
        self.assertTrue(c._lid_queued)

    def test_off_lid_survives_snapshot_and_keeps_base_color(self):
        c = self.core
        c.set_lid_mode("off")
        c.save_global_profile()
        c.set_lid_mode("follow")
        with patch.object(c.h, "ex", wraps=c.h.ex) as send:
            c.apply_global_profile("Daily")
            self.assertEqual(send.call_args.args[0][33:36], bytes(3))
        self.assertEqual(c._led()["logo"], "00d4ff")
        self.assertEqual(c._led()["lid_mode"], "off")
