"""Behaviour tests for NitroZone v2.0.5 and v2.0.6. Standard library only.

Put this file beside src/ or in tests/ and run it with Python 3. It also
accepts the project root as the NITROZONE_ROOT environment variable.
Several tests deliberately fail on the reviewed snapshots. Failed assertions
describe the desired behaviour, including two suggested product policies
(retry after an AC switch fails, and no forced reboot after a MUX change).
These tests simulate Qt, time, Windows processes and the hardware transport.
They do not launch the app, call a vendor DLL, restart Windows or save profiles.
"""
import importlib
import os
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def load_core():
    here = Path(__file__).resolve().parent
    roots = [Path(os.environ["NITROZONE_ROOT"])] if "NITROZONE_ROOT" in os.environ else [here, here.parent, Path.cwd()]
    src = next((p / "src" for p in roots if (p / "src" / "nitroctl.py").is_file()), None)
    if src is None:
        raise RuntimeError("Place the test beside src/ or in the project's tests/ directory.")
    mocks = {k: Mock() for k in ("PySide6", "PySide6.QtCore", "PySide6.QtGui",
                                 "PySide6.QtWidgets", "nitro_toast", "nitro_widgets")}
    mocks.update({key: Mock() for key in ("pyaudiowpatch", "PIL", "numpy")})
    mocks["PySide6.QtCore"].QObject = object
    mocks["PySide6.QtWidgets"].QMainWindow = object
    mocks["nitro_widgets"].MODE_META = {k: (k, "", "", "") for k in ("quiet", "ent", "perf")}
    module = "nitro_core" if (src / "nitro_core.py").exists() else "nitro_tray"
    with patch.object(sys, "path", [str(src), *sys.path]), patch.dict(sys.modules, mocks):
        api = importlib.import_module("nitroctl")
        with patch.object(api, "find_dll", return_value="mock"):
            controller = importlib.import_module(module).NitroCore
        # The standalone runner drops the temporary source path after this block.
        telemetry = importlib.import_module("nitrozone.services.telemetry")
        return api, controller, importlib.import_module("nitro_fx"), telemetry.Telemetry


n, NitroCore, effects, Telemetry = load_core()


class BehaviourTests(unittest.TestCase):
    def setUp(self):
        # Skip __init__ entirely to isolate the real action handlers.
        c = self.c = NitroCore.__new__(NitroCore)
        c.store = n.default_state()
        c.bridge, c.toast, c.kbd_mon = Mock(), Mock(), Mock()
        c.fx, c.h = None, n.DryRun()
        c.telemetry = Telemetry(lambda: n.status(c.h))
        c.cooling = n.status(c.h)["cooling"]
        c.view = SimpleNamespace(connected=True)
        c.schedule_save = Mock()
        c._action_lock = threading.RLock()
        c._hardware_applied = True
        c._stopped = False
        c._idle_dimmed = False
        c.window_visible = False
        c.stop_evt = threading.Event()

    def simulate(self, ticks, power=True, jump=0):
        """One simulated 3.1 s step per poll. No wall time elapses."""
        c = self.c
        now = 10.0
        remaining = ticks

        def wait(_):
            nonlocal now, remaining
            remaining -= 1
            now += 3.1
            return remaining <= 0

        c.stop_evt = SimpleNamespace(wait=wait, is_set=lambda: remaining <= 0)
        clock = SimpleNamespace(monotonic=lambda: now, time=lambda: now + (jump if now > 10 else 0))
        helpers = dict(time=clock, on_ac=lambda: True if now == 10 else power, show_requested=lambda: False)
        with patch.dict(c._supervisor_loop.__globals__, helpers):
            c._supervisor_loop()

    def test_driver_timeout_stops_the_snapshot(self):
        h = self.c.h
        h.get_buffer = Mock(return_value=(-1, bytes(64)))
        h.set, h.ex, h.appset = Mock(return_value=True), Mock(return_value=(True, bytes(64))), Mock(return_value=True)
        with patch("time.sleep"):
            result = n.apply_snapshot(h, n.default_snapshot(), wait=True)
        self.assertEqual((result, h.set.call_count, h.ex.call_count, h.appset.call_count),
                         (False, 0, 0, 0), "A failed readiness check must prevent every write.")

    def test_missing_driver_leaves_the_acer_ui_alone(self):
        c = self.c
        c.h = None
        c._hardware_applied = False
        c.store["settings"]["block_cc"] = True
        c._supervisor_loop = Mock()
        c.stop_evt = SimpleNamespace(is_set=lambda: False, wait=lambda _: True)
        terminate = Mock()
        # Execute one pass of the real guard with its OS action replaced.
        inline = SimpleNamespace(Thread=lambda target, **kw: SimpleNamespace(start=target))
        with patch.dict(c.start_background.__globals__, threading=inline, kill_control_center=terminate):
            c.start_background()
        terminate.assert_not_called()

    def test_turbo_max_never_sends_performance(self):
        h = self.c.h
        h.set = Mock(return_value=True)
        self.assertFalse(n.set_fan(h, "max", "turbo"))
        h.set.assert_not_called()
        self.assertNotIn(bytes([2, 0, 0, 0x19]), [call.args[1] for call in h.set.call_args_list])

    def test_rejected_fan_table_never_publishes_custom(self):
        h = self.c.h
        self.assertTrue(n.set_mode(h, "perf"))
        h.ex = Mock(return_value=(False, bytes(64)))
        self.assertFalse(n.set_fan(h, "custom", "perf"))
        h.ex.assert_called_once()
        self.assertNotEqual(h.read_appset(4, 5), bytes([6]))

    def test_auto_recovery_is_reflected_in_the_ui(self):
        c = self.c
        c._ls().update(mode="perf", fan="max")
        c.h.ex = Mock(return_value=(False, bytes(64)))
        self.assertTrue(n.set_mode(c.h, "perf"))
        self.assertTrue(n.set_fan(c.h, "max", "perf"))
        c.cooling = n.status(c.h)["cooling"]
        c.h.set = Mock(wraps=c.h.set)
        self.assertFalse(c.set_fan_mode("custom", notify=False)[0])
        c.h.set.assert_called_with(0x79, bytes([0, 0, 0, 1]))
        self.assertEqual(c.cooling.fan, "auto")
        self.assertEqual(c._ls()["fan"], "max", "Do not replace a saved choice on rejection.")

    def test_live_preset_restarts_the_saved_effect(self):
        c = self.c
        c.store["rgb_presets"]["Music"] = n.default_led(fx_mode="music_eq")
        c._apply_hw_led, c.set_live_fx = Mock(), Mock()
        c.apply_rgb_preset("Music")
        self.assertEqual(c._led()["fx_mode"], "music_eq", "Preset activation erased the selected effect.")
        self.assertEqual(c.set_live_fx.call_args.args[0], "music_eq")

    def test_failed_battery_mode_change_retries(self):
        c = self.c
        c.sync_led_from_hw = Mock(return_value=False)  # Isolate power-source decisions.
        c.store["settings"].update(auto_power=True, battery_mode="quiet")
        c.set_power_mode = Mock(side_effect=[False, True])
        self.simulate(15, power=False)
        self.assertEqual(c.set_power_mode.call_count, 2, "Recheck stable battery power after a failed apply.")

    def test_hotkey_change_clears_incompatible_fan(self):
        c = self.c
        c._ls().update(mode="ent", fan="noiseless")
        self.assertTrue(n.set_mode(c.h, "quiet"))
        c.sync_led_from_hw = Mock(return_value=False)
        self.simulate(1)
        self.assertEqual((c.cooling.mode, c.cooling.fan), ("quiet", "auto"))
        self.assertEqual(c._ls()["fan"], "noiseless", "An external event must not rewrite a preference.")

    def test_clock_correction_is_not_resume(self):
        c = self.c
        c.store["settings"]["reapply_on_wake"] = True
        c._reapply_after_wake = Mock()
        c.sync_led_from_hw = Mock(return_value=False)
        self.simulate(4, jump=90)
        c._reapply_after_wake.assert_not_called()

    def test_mux_does_not_force_close_apps(self):
        c = self.c
        processes = Mock()
        with patch.dict(c.switch_gpu_mux.__globals__, subprocess=processes), patch.object(n, "set_gpu_mux", return_value=True):
            c.switch_gpu_mux("discrete")
        for call in processes.Popen.call_args_list:
            args = [str(v).lower() for v in call.args[0]]
            if args[0] in ("shutdown", "shutdown.exe"):
                self.assertNotIn("/f", args)
                self.assertIn("/t", args)
                self.assertEqual(args[args.index("/t") + 1], "0",
                                 "Windows implies forced closure when the shutdown timeout is positive.")

    def test_failed_temperature_read_cannot_colour_the_keyboard(self):
        # Run exactly one animation tick. No audio, display capture or IO.
        engine = effects.FxController.__new__(effects.FxController)
        engine.h = self.c.h
        engine.h.get_buffer = Mock(return_value=(-1, bytes(64)))
        engine._anim_evt = threading.Event()
        engine._anim_evt.set()
        engine.running, engine.mode, engine.fps = True, "temps", 10
        engine._check_fn_sync = Mock(return_value=True)
        engine._apply, engine._emit_status = Mock(), Mock()

        def finish(_):
            engine.running = False

        clock = SimpleNamespace(monotonic=lambda: 1.0, sleep=finish)
        with patch.object(effects, "time", clock):
            engine._anim_loop()
        self.assertFalse(engine._apply.called,
                         "A failed read led to an RGB frame. Status was " + str(engine._emit_status.call_args))

    def test_profiles_do_not_write_charge_limits(self):
        h = self.c.h
        h.ex = Mock(return_value=(True, bytes(64)))
        snap = n.default_snapshot()
        snap["charge"] = {"on": True}
        with patch("time.sleep"):
            self.assertTrue(n.apply_snapshot(h, snap, wait=False))
        self.assertNotIn(0x1F, [call.args[0][0] for call in h.ex.call_args_list])


if __name__ == "__main__":
    unittest.main(verbosity=2, buffer=True)
