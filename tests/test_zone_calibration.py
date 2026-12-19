"""Channel mapping, isolation, recovery and persistence with a simulated driver."""

from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.models.an516_74g1 import FACTORY_MAP, MAP_KEY, REVIEW_COLORS, saved_map, valid_mapping


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.core = NitroCore(None, Mock(), demo=True)
        self.addCleanup(self.core.stop)
        self.token = object()
        self.edited = list(FACTORY_MAP)
        self.edited[0] = 1

    def test_isolated_white_channels_and_review_then_cancel(self):
        c = self.core
        before = deepcopy(c.store)
        with patch.object(c.h, "ex", wraps=c.h.ex) as writes, patch.object(c.h, "appset") as shared:
            for step in range(5):
                self.assertTrue(c.test_zone(self.token, step))
                packet = writes.call_args.args[0]
                self.assertEqual(len(packet), 256)
                self.assertEqual(packet[:3], b"\x2c\xff\x01")
                self.assertEqual(packet[16], n.bright_byte(2))
                self.assertEqual(packet[33:36], bytes(3))
                colors = [packet[i : i + 3].hex() for i in (17, 20, 23, 26)]
                expected = ["ffffff" if i == step else "000000" for i in range(4)]
                self.assertEqual(colors, list(REVIEW_COLORS) if step == 4 else expected)
                self.assertEqual(c.store, before)
            self.assertTrue(c.finish_calibration(self.token))
            self.assertEqual(writes.call_args.args[0][16], n.bright_byte(4))
            self.assertEqual(len(writes.call_args_list), 6)
            shared.assert_not_called()
        self.assertEqual(c.store, before)

    def test_map_survives_profile_and_preset_but_is_resettable(self):
        c = self.core
        self.assertTrue(c.test_zone(self.token, 0))
        self.assertTrue(c.finish_calibration(self.token, self.edited))
        c.apply_rgb_preset("Nitro Wave")
        c.apply_global_profile("Gaming")
        self.assertEqual(saved_map(c.view.store["settings"]), tuple(self.edited))
        self.assertTrue(c.test_zone(self.token, 0))
        self.assertTrue(c.finish_calibration(self.token, FACTORY_MAP))
        self.assertNotIn(MAP_KEY, c.view.store["settings"])

    def test_blank_or_invalid_maps_cannot_replace_saved_map(self):
        settings = {MAP_KEY: self.edited}
        self.assertEqual(saved_map(settings), tuple(self.edited))
        for invalid in ([1] * 102, [], self.edited[:-1], [False] + self.edited[1:], [4] + self.edited[1:], {"0": 2}):
            self.assertFalse(valid_mapping(invalid))
            self.assertEqual(saved_map({MAP_KEY: invalid}), FACTORY_MAP)

    def test_round_trip_and_legacy_settings(self):
        state = n.default_state()
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "state.json"
            state["settings"][MAP_KEY] = self.edited
            led = state["last_state"]["led"]
            led.update(lid_mode="pulse", lid_speed=4)
            state["rgb_presets"]["Nitro Red"].update(lid_mode="spectrum", lid_speed=3)
            state["profiles"]["Gaming"]["led"].update(lid_mode="solid")
            n.save_state(state, file)
            loaded = n.load_state(file)
            self.assertEqual(state, loaded)
            del led["lid_mode"]
            del led["lid_speed"]
            state["settings"][MAP_KEY] = [3] * 102
            state["rgb_presets"]["Nitro Red"].update(lid_mode="bad", lid_speed=200)
            n.save_state(state, file)
            loaded = n.load_state(file)
            self.assertNotIn(MAP_KEY, loaded["settings"])
            self.assertEqual(loaded["last_state"]["led"]["lid_mode"], "follow")
            self.assertEqual(loaded["rgb_presets"]["Nitro Red"]["lid_mode"], "follow")
            self.assertEqual(loaded["rgb_presets"]["Nitro Red"]["lid_speed"], 4)

    def test_failed_save_rolls_back_the_map(self):
        c = self.core
        self.assertTrue(c.test_zone(self.token, 0))
        with patch.object(c, "_commit_save", side_effect=OSError("Disk unavailable")), self.assertRaises(OSError):
            c.finish_calibration(self.token, self.edited)
        self.assertNotIn(MAP_KEY, c.store["settings"])
        self.assertIsNone(c.calibration_id)

    def test_timeout_restores_off_and_ignores_stale_session(self):
        c = self.core
        c.update_led_param("brightness", 0)
        with patch.object(c.h, "ex", wraps=c.h.ex) as sends:
            self.assertTrue(c.test_zone(self.token, 0))
            self.assertFalse(c.test_zone(object(), 0))
            self.assertFalse(c.finish_calibration(object(), self.edited))
            c.worker.call(c._expire_calibration, self.token)
            self.assertEqual(sends.call_args.args[0][16], 0)
            self.assertIsNone(c.view.calibration_id)
            self.assertFalse(c.finish_calibration(self.token, self.edited))
            self.assertNotIn(MAP_KEY, c.store["settings"])

    def test_no_test_packet_without_ready_driver(self):
        c = self.core
        with patch.object(c.h, "get_buffer", return_value=(-1, bytes(64))), patch.object(c.h, "ex") as send:
            self.assertFalse(c.test_zone(self.token, 0))
            send.assert_not_called()
            self.assertIsNone(c.calibration_id)

    def test_failed_test_packet_aborts_and_restores_wave(self):
        c = self.core
        c.set_hw_effect("wave")
        with patch.object(c.h, "ex", side_effect=[(False, bytes(64)), (True, bytes(64))]) as send:
            self.assertFalse(c.test_zone(self.token, 0))
            self.assertEqual(send.call_count, 2)
            self.assertEqual(send.call_args.args[0][1], n.EFFECTS["wave"])
            self.assertIsNone(c.calibration_id)

    def test_driver_loss_stops_writes_until_confirmed_ready(self):
        c = self.core
        c.test_zone(self.token, 0)
        c.h.ready = False
        with patch.object(c.h, "ex", wraps=c.h.ex) as writes:
            self.assertFalse(c.finish_calibration(self.token, self.edited))
            self.assertTrue(c._restore_pending)
            self.assertNotIn(MAP_KEY, c.store["settings"])
            writes.assert_not_called()
            c.h.ready = True
            self.assertTrue(c.worker.call(c._try_restore_test))
            self.assertFalse(c._restore_pending)
            self.assertEqual(writes.call_count, 1)

    def test_controls_and_old_frames_cannot_interrupt_test(self):
        c = self.core
        c.set_live_fx("music_eq")
        c.test_zone(self.token, 0)
        with patch.object(c.h, "ex", wraps=c.h.ex) as writes:
            self.assertFalse(c.post(c.set_hw_effect, "blink").result(timeout=1))
            c.worker.call(c.fx._deliver, [(32, 64, 96)] * 5, c.fx.mode, c.fx._generation)
            writes.assert_not_called()
        c.finish_calibration(self.token)
        self.assertFalse(c.fx.idle_dimmed)
        self.assertEqual(c.fx.mode, "music_eq")

    def test_quit_during_calibration_restores_original_lighting(self):
        c = self.core
        c.set_hw_effect("cycle")
        c.test_zone(self.token, 0)
        with patch.object(c.h, "ex", wraps=c.h.ex) as writes:
            c.stop()
            self.assertEqual(writes.call_args.args[0][1], n.EFFECTS["cycle"])
