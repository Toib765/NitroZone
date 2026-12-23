"""The standalone observer must never initialize the app or a hardware writer."""

import contextlib
import ctypes as C
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitro_observe as obs
import nitro_tray
from nitrozone.backends.windows.compat import SUPPORTED_MODELS


def context():
    return {"ac": True, "battery_pct": 70, "display_count": 1}


class FakeLib:
    """Deliberately has no set, write, or arbitrary command interface."""

    def __init__(self):
        self.GetDCHU_Data_Buffer = Mock(side_effect=self.status)
        self.ReadAppSettings = Mock(return_value=4096)

    @staticmethod
    def status(code, buf):
        if code != 12:
            raise AssertionError("Unexpected request")
        buf[2:6] = bytes([4, 0, 5, 0])
        buf[18], buf[21], buf[25], buf[26] = 50, 20, 0, 32
        return 12


class Observer(unittest.TestCase):
    def setUp(self):
        self.lib = FakeLib()
        with patch.object(C, "CDLL", return_value=self.lib):
            self.reader = obs.Reader("stub")

    def test_exact_vendor_model_only(self):
        self.assertEqual(obs.MODELS, SUPPORTED_MODELS)
        for vendor, model in [
            ("Other", "AN516-74G1"),
            ("Acer", "AN516-74G1-B"),
            ("", ""),
        ]:
            with self.assertRaises(obs.StopStudy):
                obs.check_model(
                    {"SystemManufacturer": vendor, "SystemProductName": model}
                )
        obs.check_model(
            {"SystemManufacturer": "Acer", "SystemProductName": "Nitro AN516-74G1"}
        )

    def test_unavailable_read_blocks_all_shared_queries(self):
        for code in (1, -1, 12):
            self.lib.GetDCHU_Data_Buffer.side_effect = None
            self.lib.GetDCHU_Data_Buffer.return_value = code
            with self.assertRaises(obs.StopStudy):
                self.reader.sample("idle")
        self.lib.ReadAppSettings.assert_not_called()

    def test_sleep_marker_and_missing_settings_are_not_zero(self):
        self.lib.ReadAppSettings.return_value = -1
        row = self.reader.sample("modes")
        self.assertEqual((row["fan1_rpm"], row["fan2_rpm"]), (2106, 1685))
        self.assertIsNone(row["gpu_c"])
        self.assertTrue(row["gpu_sleep_marker"])
        self.assertEqual(row["status_26"], "0x20")
        self.assertEqual(
            [c.args[:3] for c in self.lib.ReadAppSettings.call_args_list],
            list(obs.COOLING.values()),
        )
        self.assertIsNone(row["shared"]["mode_id"])
        self.assertNotIn("raw", row)

    def test_unsupported_temperature(self):
        data = bytearray(64)
        data[21], data[25] = 0x94, 1
        row = obs.decode(data)
        self.assertIsNone(row["cpu_c"])
        self.assertIsNone(row["gpu_c"])
        self.assertFalse(row["gpu_sleep_marker"])

    def test_no_lighting_data_in_cooling_test(self):
        self.assertEqual(set(self.reader.sample("fans")["shared"]), set(obs.COOLING))
        self.assertEqual(
            set(self.reader.sample("lid")["shared"]), set(obs.LIGHT) | set(obs.COLORS)
        )

    def test_three_power_modes_with_consistent_automatic_fans(self):
        report = {"study": "modes", "windows": []}
        values = ["0x08", "0x02", "0x08", "0x01", "0x08"]

        def read(_):
            code = values[len(report["windows"]) - 1]
            return {"status_26": code, "shared": {}, "fan1_rpm": 1200, "fan2_rpm": 1300}

        reader = Mock()
        reader.sample.side_effect = read
        obs.collect(report, reader, 1, Mock(side_effect=["", "y"] * 5), Mock(), context)
        self.assertEqual(reader.sample.call_count, 25)
        self.assertEqual(
            [w["requested"] for w in report["windows"]],
            [
                m + " / Automatic"
                for m in (
                    "Performance",
                    "Entertainment",
                    "Performance",
                    "Quiet",
                    "Performance",
                )
            ],
        )
        patterns = {
            "Entertainment / Automatic | 0x08 -> 0x02 -> 0x08": 1,
            "Quiet / Automatic | 0x08 -> 0x01 -> 0x08": 1,
        }
        self.assertEqual(obs.summarize(report)["candidate_patterns"], patterns)
        report["windows"][1]["samples"][1]["status_26"] = "0x03"
        self.assertEqual(len(obs.summarize(report)["candidate_patterns"]), 1)
        report["windows"][2]["observed"] = "different"
        self.assertFalse(obs.summarize(report)["candidate_patterns"])

    def test_turbo_is_a_separate_fan_study(self):
        report = {"study": "turbo", "windows": []}
        answers = ["wrong", "", "Y", "s", "", "?"]
        obs.collect(report, self.reader, 1, Mock(side_effect=answers), Mock(), context)
        self.assertEqual(self.lib.GetDCHU_Data_Buffer.call_count, 10)
        self.assertEqual(
            [w["requested"] for w in report["windows"]],
            [
                "Performance / Automatic",
                "Performance / Turbo fan",
                "Performance / Automatic",
            ],
        )
        self.assertEqual(report["windows"][1]["observed"], "skipped")
        self.assertFalse(obs.summarize(report)["candidate_patterns"])

    def test_turbo_requires_ac_and_quit_at_verdict_is_incomplete(self):
        report = {"study": "turbo", "windows": []}
        with self.assertRaises(obs.StopStudy):
            obs.collect(report, self.reader, 1, Mock(), Mock(), lambda: {"ac": None})
        self.lib.GetDCHU_Data_Buffer.assert_not_called()
        with self.assertRaises(obs.StopStudy):
            obs.collect(
                report, self.reader, 1, Mock(side_effect=["", "q"]), Mock(), context
            )
        self.assertEqual(report["windows"][0]["observed"], "unconfirmed")
        self.assertFalse(obs.summarize(report)["candidate_patterns"])

    def test_lid_requires_unchanged_keyboard(self):
        report = {"study": "lid", "windows": []}

        def read(_):
            shared = {
                "effect": 1,
                "enabled": 1,
                "level": 4,
                "lid": "0000ff" if len(report["windows"]) == 2 else "ff0000",
            }
            shared.update({f"z{i}": "ffffff" for i in range(1, 5)})
            return {
                "status_26": "0x08",
                "shared": shared,
                "fan1_rpm": 1100,
                "fan2_rpm": 1200,
            }

        reader = Mock()
        reader.sample.side_effect = read
        obs.collect(report, reader, 1, Mock(side_effect=["", "y"] * 3), Mock(), context)
        self.assertTrue(obs.summarize(report)["candidate_patterns"])
        report["windows"][0]["samples"][2]["shared"]["z3"] = "000000"
        self.assertFalse(obs.summarize(report)["candidate_patterns"])

    def test_skipping_unsupported_step_never_reads(self):
        report = {"study": "fans", "windows": []}
        obs.collect(report, self.reader, 1, Mock(return_value="s"), Mock(), context)
        self.lib.GetDCHU_Data_Buffer.assert_not_called()
        self.assertFalse(obs.summarize(report)["candidate_patterns"])

    def test_stop_if_ac_is_lost(self):
        reader = Mock()
        with self.assertRaises(obs.StopStudy):
            obs.collect(
                {"study": "modes", "windows": []},
                reader,
                1,
                Mock(return_value=""),
                Mock(),
                Mock(side_effect=[context(), {"ac": False}]),
            )
        reader.sample.assert_not_called()

    def test_inventory_never_loads_native_reader_and_emits_only_report(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),
            patch.object(
                obs, "inventory", return_value=({"model": "AN516-74G1"}, "unused.dll")
            ),
            patch.object(obs, "power", side_effect=context),
            patch.object(obs, "Reader") as reader,
            patch.object(obs, "reserve_session") as reserve,
        ):
            self.assertEqual(obs.main([]), 0)
            reader.assert_not_called()
            reserve.assert_not_called()
            (path,) = Path(tmp).iterdir()
            data = json.loads(path.read_text())
            self.assertEqual(data["windows"], [])
            self.assertNotIn("unused.dll", path.read_text())

    def test_no_controller_startup_from_observe(self):
        with (
            patch.object(sys, "argv", ["nitro_tray.py", "--observe"]),
            patch.object(nitro_tray, "_run") as run,
            patch.object(obs, "main", return_value=0) as main,
            patch.object(sys, "stdin", Mock()),
        ):
            self.assertEqual(nitro_tray.main(), 0)
            main.assert_called_once_with(["--study", "idle"])
            run.assert_not_called()
