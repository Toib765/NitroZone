"""Windows battery reporting, including unavailable counters and the powercfg fallback."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "scripts")]
import check_battery
from nitrozone.backends.windows import battery_info as battery


def xml(full=58080, design=60000, cycles=0, relative=0, *, count=1):
    pack = f"""<Battery>
        <SerialNumber>never-display</SerialNumber>
        <RelativeCapacity>{relative}</RelativeCapacity>
        <DesignCapacity>{design}</DesignCapacity>
        <FullChargeCapacity>{full}</FullChargeCapacity>
        <CycleCount>{cycles}</CycleCount>
    </Battery>"""
    return f"""<BatteryReport xmlns="urn:windows:battery">
    <Batteries>{pack * count}</Batteries>
    <History><Battery><DesignCapacity>42</DesignCapacity><CycleCount>70</CycleCount></Battery></History>
    </BatteryReport>"""


class BatteryInfoTests(TestCase):
    def parse(self, data):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.xml"
            path.write_bytes(data.encode("utf-16"))
            return battery.parse_powercfg(path)

    def test_namespaced_report_with_no_counter(self):
        result = self.parse(xml())
        self.assertEqual(result.health, 96.8)
        self.assertIsNone(result.cycles)
        self.assertEqual(result.capacity_text, "58.08 / 60.00 Wh")
        self.assertNotIn("never-display", repr(result))

    def test_unqualified_elements_and_relative_units(self):
        data = xml(4387, 4550, 17, 1).replace(' xmlns="urn:windows:battery"', "")
        result = self.parse(data)
        self.assertEqual((result.health, result.cycles), (96.4, 17))
        self.assertNotIn("Wh", result.capacity_text)

    def test_multiple_or_absent_pack_and_unrelated_history(self):
        for count in (0, 2):
            report = self.parse(xml(count=count))
            self.assertIsNone(report.health)
            self.assertIsNone(report.cycles)

    def test_empty_invalid_or_unknown_capacity(self):
        for bad in ("", "N/A", "0", "-1", "4294967295", "abc"):
            result = self.parse(xml(full=bad, cycles=13))
            self.assertIsNone(result.health)
            self.assertEqual(result.cycles, 13)
        for bad in ("", "<html/>", "<broken", xml().replace("BatteryReport", "Other")):
            self.assertIsNone(self.parse(bad).health)

    def test_zero_cycles_never_hide_usable_wmi_capacity(self):
        with (
            patch.object(battery, "_system_dir", return_value=Path("system")),
            patch.object(battery, "_run", return_value=b'{"cycles":0,"full":4406,"design":4550}') as run,
        ):
            result = battery.read_battery()
        self.assertEqual((result.source, result.cycles, result.health), ("WMI", None, 96.8))
        self.assertNotIn("Wh", result.capacity_text)
        run.assert_called_once()

    def test_powercfg_fallback_cleanup_on_all_paths(self):
        for status in ("valid", "invalid", "timeout", "denied", "nonzero"):
            files = []

            def run(exe, *args):
                if exe.name == "powershell.exe":
                    raise FileNotFoundError
                self.assertEqual(exe.name, "powercfg.exe")
                self.assertEqual(args[:2], ("/batteryreport", "/output"))
                self.assertEqual(args[3:], ("/xml",))
                path = Path(args[2])
                files.append(path)
                path.write_text(xml() if status != "invalid" else "<broken", encoding="utf-8")
                if status == "timeout":
                    raise subprocess.TimeoutExpired("powercfg", 10)
                if status == "denied":
                    raise PermissionError
                if status == "nonzero":
                    raise subprocess.CalledProcessError(2, "powercfg")

            with (
                patch.object(battery, "_system_dir", return_value=Path("system")),
                patch.object(battery, "_run", side_effect=run),
            ):
                result = battery.read_battery()
            self.assertEqual(len(files), 1)
            self.assertFalse(files[0].parent.exists())
            self.assertEqual(result.health, 96.8 if status == "valid" else None)
            if status != "valid":
                self.assertTrue(result.issue)
            self.assertNotIn(str(files[0]), result.description)

    def test_partial_sources_cannot_form_a_capacity_pair(self):
        with (
            patch.object(battery, "_system_dir", return_value=Path("system")),
            patch.object(battery, "_read_wmi", return_value=battery.BatteryReport("WMI", 19, full=50000)),
            patch.object(
                battery, "_read_powercfg", return_value=battery.BatteryReport("powercfg", design=60000)
            ),
        ):
            report = battery.read_battery()
        self.assertIsNone(report.health)
        self.assertEqual(report.cycles, 19)

    def test_separate_cycle_count_is_kept(self):
        with (
            patch.object(battery, "_system_dir", return_value=Path("system")),
            patch.object(battery, "_read_wmi", return_value=battery.BatteryReport("WMI", 71)),
            patch.object(battery, "_read_powercfg", return_value=self.parse(xml())),
        ):
            report = battery.read_battery()
        self.assertEqual((report.cycles, report.health), (71, 96.8))
        self.assertIn("cycles from WMI", report.description)

    def test_console_rejects_unrecognized_model_before_query(self):
        with (
            patch.object(check_battery.compat, "read_identity", return_value={"SystemManufacturer": "Other"}),
            patch.object(battery, "read_battery") as read,
        ):
            self.assertEqual(check_battery.main(), 2)
        read.assert_not_called()
