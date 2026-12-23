"""Exercise RC2 cleanup in temporary directories without a Windows installer."""

import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import check_cleanup
from nitrozone.backends.windows import startup
from nitrozone.storage import lifecycle, state


def profile():
    return {
        "mode": "ent", "fan": "auto", "reapply_on_wake": False, "block_cc": True,
        "auto_power": False, "ac_mode": "ent", "battery_mode": "quiet",
        "led": {"effect": "static", "speed": 1, "brightness": 2, "zones": ["aa11d0"] * 4, "logo": "ff0000"},
        "charge": {"what": "limit", "start": 70, "stop": 80},
    }


RECORD = "--- 2026-11-16 04:50:46\r\nmode ent OK\r\nled static speed 3 bright 4 OK\r\ncharge limit 70-80 OK\r\n"


class LegacyData(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.dir = self.base / "nitro"
        self.dir.mkdir()
        self.old = self.dir / "profile.json"
        self.log = self.dir / "apply.log"

    def test_keep_then_purge_mixed_generations(self):
        self.old.write_bytes(json.dumps(profile(), indent=2).replace("\n", "\r\n").encode("utf-8-sig"))
        self.log.write_bytes((RECORD * 3).encode())
        for name in ("state.json", "state.before-3.1.5-rc.1.json", "state.before-3.1.5-rc.2.json"):
            state.save_state(state.default_state(), self.dir / name)
        kept = {p: p.read_bytes() for p in self.dir.iterdir()}
        lifecycle.remember_choice(self.dir)
        self.assertEqual(lifecycle.clean_user_data(self.dir), [])
        self.assertEqual({p: p.read_bytes() for p in self.dir.iterdir()}, kept)
        self.assertEqual(lifecycle.clean_user_data(self.dir, remove_profiles=True), [])
        self.assertFalse(self.dir.exists())

    def test_unknown_or_damaged_files_survive_delete(self):
        other = self.dir / "state.before-4.0.0.json"
        other.write_text(json.dumps(dict(state.default_state(), version=99)))
        for contents in (b'{"mode":"ent"}', b'{', b'""', b'\xff', b'x' * 16385,
                         json.dumps(dict(profile(), photos=[])).encode(),
                         json.dumps(dict(profile(), led={"speed": 1})).encode(),
                         json.dumps(dict(profile(), charge=None)).encode(),
                         json.dumps(dict(profile(), block_cc=1)).encode(),
                         json.dumps(profile()).replace('{"mode":', '{"mode":"x","mode":').encode()):
            self.old.write_bytes(contents)
            self.assertEqual(set(lifecycle.clean_user_data(self.dir, remove_profiles=True)), {self.old.name, other.name})
            self.assertEqual(self.old.read_bytes(), contents)
            self.assertTrue(other.exists())

    def test_partial_or_mixed_logs_are_preserved(self):
        for text in ("", "my log", RECORD + "private", RECORD[:-5], RECORD * 15000):
            self.log.write_bytes(text.encode())
            self.assertEqual(lifecycle.clean_user_data(self.dir, remove_profiles=True), ["apply.log"])
            self.assertEqual(self.log.read_bytes(), text.encode())

    def test_same_name_directory_or_link_is_never_read(self):
        self.old.mkdir()
        self.log.write_bytes(RECORD.encode())
        with patch.object(lifecycle, "linked", side_effect=lambda p: p == self.log):
            self.assertEqual(set(lifecycle.clean_user_data(self.dir, remove_profiles=True)), {"apply.log", "profile.json"})
        self.assertTrue(self.old.is_dir())
        self.assertTrue(self.log.exists())

    def test_cleanup_inventory_distinguishes_empty_folders_and_files(self):
        self.assertIsNone(check_cleanup.inventory(self.dir / "missing"))
        for name in ("numpy", "numpy.libs", "numpy-2.5.5.dist-info", "PIL", "PySide6", "shiboken6"):
            (self.dir / "_internal" / name).mkdir(parents=True)
        self.assertEqual(check_cleanup.inventory(self.dir), (7, 0, 0, 0, []))
        left = self.dir / "_internal/numpy/extra.bin"
        left.write_bytes(b"untouched")
        self.assertEqual(check_cleanup.inventory(self.dir)[:4], (7, 1, 0, 9))
        self.assertEqual(left.read_bytes(), b"untouched")

    def test_all_ten_residual_files_are_listed(self):
        qt = self.dir / "_internal/PySide6"
        qt.mkdir(parents=True)
        for index in range(10):
            (qt / f"runtime-{index}.dll").write_bytes(b"fixture")
        _, count, _, size, names = check_cleanup.inventory(self.dir)
        self.assertEqual((count, size, len(names)), (10, 70, 10))
        self.assertTrue(all((self.dir / name).read_bytes() == b"fixture" for name in names))

    def test_check_reports_by_name_only_and_is_read_only(self):
        self.old.write_text("private content")
        report = StringIO()
        with redirect_stdout(report):
            self.assertTrue(check_cleanup.inspect_data(self.dir, False))
            self.assertFalse(check_cleanup.inspect_data(self.dir, True))
            lifecycle.remember_choice(self.dir)
            self.assertFalse(check_cleanup.inspect_data(self.dir, False))
        self.assertNotIn("private content", report.getvalue())
        self.assertEqual(self.old.read_text(), "private content")


class TaskChecks(unittest.TestCase):
    def test_check_without_modification_needs_only_one_query(self):
        with patch.object(startup, "_run", return_value=SimpleNamespace(returncode=1)) as runner:
            self.assertEqual(startup._task_status("app", confirm_missing=False), "unknown")
            runner.assert_called_once()

    def test_broken_scheduler_is_not_a_successful_uninstall(self):
        other = '"\\Windows\\Example","N/A","Ready"\r\n'
        for rows, error, code, status in (
            ("", "", 1, "unknown"),
            ("", "", 0, "unknown"),
            (other, "access denied", 0, "unknown"),
            (other + '"\\NiTrOzOnE","N/A","Ready"', "", 0, "unknown"),
            (other, "", 0, "missing"),
        ):
            listing = SimpleNamespace(returncode=code, stderr=error.encode(), stdout=rows.encode())
            with patch.object(startup, "_run", side_effect=[SimpleNamespace(returncode=1), listing]):
                self.assertEqual(startup._task_status("app"), status)

    def test_delete_verifies_sign_in_task_is_really_gone(self):
        for final in ("missing", "unknown", "foreign", "enabled"):
            with (
                patch.object(startup, "os") as system,
                patch.object(startup, "installed_exe", return_value=True),
                patch.object(startup, "_task_status", side_effect=["enabled", final]),
                patch.object(startup, "_run", return_value=SimpleNamespace(returncode=0)) as run,
            ):
                system.name = "nt"
                self.assertEqual(startup.autostart(False), final == "missing")
                run.assert_called_once_with("/delete", "/tn", "NitroZone", "/f")
