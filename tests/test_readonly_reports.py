"""On-demand battery reporting and offline observer comparisons."""

import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "scripts")]
import nitro_observe as observer
import replay_cooling
from nitrozone.backends.windows.battery_info import parse_report


class ReportTests(TestCase):
    def test_battery_ratio_and_cycles_are_independent(self):
        self.assertEqual(parse_report(b'{"cycles":97,"full":42000,"design":48000}'), (97, 87.5))
        self.assertEqual(parse_report(b'{"cycles":0,"full":49000,"design":48000}'), (None, 102.1))
        self.assertEqual(parse_report(b'{"cycles":17,"design":0,"full":356}'), (17, None))

    def test_unavailable_cycles_are_not_a_new_battery(self):
        for payload in (
            b"",
            b"access denied",
            b"[]",
            b'{"cycles":4294967295}',
            b'{"cycles":true}',
            b'{"cycles":-1}',
        ):
            self.assertEqual(parse_report(payload), (None, None))

    def test_turbo_extra_byte_is_only_read_for_turbo_study(self):
        reader = object.__new__(observer.Reader)

        def read(cmd, data):
            data[26] = 0x20
            return 12

        reader._status = read
        reader._shared = Mock(return_value=4096)
        self.assertIn("turbo_candidate", reader.sample("turbo")["shared"])
        self.assertEqual(reader._shared.call_args.args[:3], (4, 8, 1))
        for study in ("modes", "custom", "noiseless"):
            self.assertNotIn("turbo_candidate", reader.sample(study)["shared"])
            self.assertIn(study, observer.ON_AC)

    def test_replay_reports_mismatch_and_skips_ambiguous_labels(self):
        row = {"status_26": "0x20", "shared": {"mode_id": 2, "override": 0, "noiseless": 0}}
        step = {"requested": "Performance / Turbo fan", "observed": "marked_ready", "samples": [row]}
        data = {
            "system": {"model": "Acer Nitro AN516-74G1"},
            "schema": "nitro-windows-observer-3",
            "study": "guided",
            "windows": [
                step,
                dict(step, requested="Performance / Automatic"),
                dict(step, observed="skipped"),
            ],
        }
        self.assertEqual(replay_cooling.replay(data), (1, 2, 1))
        data["system"]["model"] = "Other"
        with self.assertRaises(ValueError):
            replay_cooling.replay(data)
