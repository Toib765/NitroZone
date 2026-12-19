"""Lighting control rules and simulated frames do not require Qt or a driver."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.effects.colors import demo_frame
from nitrozone.ui.effect_controls import slider_hints


def enabled(**values):
    state = dict(on=True, brightness=2, effect="static", fx_mode="off")
    state.update(values)
    before = dict(state)
    hints = slider_hints(state)
    assert state == before
    return {key for key, reason in hints.items() if not reason}


class LightingControlTests(unittest.TestCase):
    def test_static_has_no_effect_sliders(self):
        self.assertEqual(enabled(), set())

    def test_animated_hardware_uses_only_speed(self):
        for effect in n.EFFECTS.keys() - {"static"}:
            with self.subTest(effect=effect):
                self.assertEqual(enabled(effect=effect), {"speed"})

    def test_music_uses_rate_and_sensitivity_even_over_an_animated_preset(self):
        for mode in ("music_eq", "music_wave", "music_pulse", "music_bars"):
            self.assertEqual(enabled(effect="wave", fx_mode=mode), {"fx_fps", "sens"})

    def test_non_audio_animation_uses_only_rate(self):
        for mode in ("ambient", "smooth_wave", "cyberpunk"):
            self.assertEqual(enabled(effect="blink", fx_mode=mode), {"fx_fps"})

    def test_temperature_has_a_fixed_poll_interval(self):
        self.assertEqual(enabled(effect="wave", fx_mode="temps"), set())

    def test_lighting_off_disables_all_effects_even_with_a_stored_brightness(self):
        for mode in ("off", "music_eq", "ambient"):
            self.assertEqual(enabled(on=False, brightness=4, effect="blink", fx_mode=mode), set())
            self.assertEqual(enabled(brightness=0, effect="blink", fx_mode=mode), set())

    def test_simulated_frames_respond_to_time_and_music_gain(self):
        for music in (True, False):
            self.assertNotEqual(demo_frame(0, music), demo_frame(0.2, music))
        self.assertNotEqual(demo_frame(1, True, 0.5), demo_frame(1, True, 2))
        self.assertEqual(demo_frame(1, False, 0.5), demo_frame(1, False, 2))


if __name__ == "__main__":
    unittest.main()
