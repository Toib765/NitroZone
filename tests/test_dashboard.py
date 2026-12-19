"""Power readings, history and preservation of the previous installation."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.backends.windows import system
from nitrozone.core.controller import NitroCore
from nitrozone.services.background import _PollState
from nitrozone.storage.state import load_with_backup
from nitrozone.version import VERSION


class DashboardTests(unittest.TestCase):
    def test_power_source_and_battery_percentage_are_independent(self):
        fake = Mock()

        def status(ac, battery, flags=0):
            def read(dest):
                data = dest._obj
                data.ACLineStatus = ac
                data.BatteryLifePercent = battery
                data.BatteryFlag = flags
                return 1

            fake.kernel32.GetSystemPowerStatus.side_effect = read
            return system.power_status()

        with patch.object(system, "_IS_WIN", True), patch.object(system.ctypes, "windll", fake, create=True):
            self.assertEqual(status(1, 78), (True, 78))
            self.assertEqual(status(0, 0), (False, 0))
            self.assertEqual(status(255, 55), (None, 55))
            self.assertEqual(status(1, 255), (True, None))
            self.assertEqual(status(1, 75, 128), (True, None))
            fake.kernel32.GetSystemPowerStatus.side_effect = None
            fake.kernel32.GetSystemPowerStatus.return_value = 0
            self.assertEqual(system.power_status(), (None, None))

    def test_demo_has_its_own_power_reading_and_graph_data(self):
        c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(c.stop)
        with patch("nitrozone.services.background.power_status", side_effect=AssertionError) as native:
            c.worker.call(c._tick, _PollState(True))
            c.bridge.power_changed.emit.assert_called_once_with(True, 78)
            native.assert_not_called()
            self.assertEqual(len(c.history), 30)
            self.assertAlmostEqual(c.history[-1]["timestamp"] - c.history[0]["timestamp"], 58)

    def test_live_graph_has_no_demo_points_and_drops_stale_history(self):
        c = NitroCore(None, Mock(), demo=True)
        self.addCleanup(c.stop)
        poll = _PollState(True)
        with patch.object(c, "demo", False), patch.object(c, "_sync_mode"):
            c.worker.call(c._sample, poll, 10)
            c.worker.call(c._sample, poll, 12)
            self.assertEqual([p["timestamp"] for p in c.history], [10, 12])
            c.worker.call(c._sample, poll, 71)
            self.assertEqual([p["timestamp"] for p in c.history], [12, 71])

    def test_upgrade_creates_a_separate_backup_and_keeps_user_profiles(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            old = path.with_name("state.before-2.1.0.json")
            old.write_bytes(b"old backup")
            state = n.default_state()
            state["profiles"]["Focus"] = state["profiles"].pop("Daily")
            state["profile_order"][0] = state["active_profile"] = "Focus"
            state["settings"].update(charge_start=50, charge_stop=90)
            raw = json.dumps(state).encode()
            path.write_bytes(raw)
            self.assertEqual(load_with_backup(path, version=VERSION), state)
            path.write_text(json.dumps(n.default_state()))
            load_with_backup(path, version=VERSION)
            self.assertEqual(path.with_name(f"state.before-{VERSION}.json").read_bytes(), raw)
            self.assertEqual(old.read_bytes(), b"old backup")
