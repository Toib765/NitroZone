"""Exercise the Windows lifecycle policy against isolated files, never the real installer."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nitrozone.backends.windows import maintenance, protocol, startup
from nitrozone.backends.windows.cooling_state import Cooling, decode
from nitrozone.models.an516_74g1 import FACTORY_MAP, MAP_KEY
from nitrozone.storage import lifecycle, state
from nitrozone.ui import first_run
from nitrozone.version import VERSION


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "nitro"
        self.file = self.folder / "state.json"
        self.backup = self.folder / f"state.before-{VERSION}.json"
        self.settings = state.default_state()
        self.settings["profile_order"].append("Daily-2")
        self.settings["profiles"]["Daily-2"] = state.default_snapshot("perf", "max")
        self.settings["active_profile"] = "Daily-2"
        self.settings["settings"][MAP_KEY] = [(zone + 1) % 4 for zone in FACTORY_MAP]
        self.settings["settings"]["auto_power"] = True
        self.settings["rgb_presets"][self.settings["active_rgb_preset"]]["logo"] = "12ef67"
        state.save_state(self.settings, self.file)
        self.source = self.file.read_bytes()
        for name, path in (("DATA_DIR", self.folder), ("STATE_PATH", self.file)):
            override = patch.object(state, name, str(path))
            override.start()
            self.addCleanup(override.stop)
        self.core = SimpleNamespace(h=Mock(), worker=Mock(), store=self.settings, connection_error="")
        self.core.worker.call.return_value = decode(2, 3, 0, 0)

    def load(self):
        return state.load_with_backup(self.file, version=VERSION, strict=True)

    def test_314_preserves_rgb_profiles_and_reassigned_keys(self):
        self.assertEqual(self.load(), self.settings)
        self.assertEqual(self.backup.read_bytes(), self.source)
        self.assertEqual(self.file.read_bytes(), self.source)

    def test_repair_does_not_overwrite_first_backup(self):
        self.load()
        self.settings["settings"]["boot_led"] = False
        state.save_state(self.settings, self.file)
        self.assertEqual(self.load(), self.settings)
        self.assertEqual(self.backup.read_bytes(), self.source)

    def test_broken_or_future_profile_is_never_replaced_by_defaults(self):
        for content in (
            "{",
            "[]",
            "{}",
            json.dumps(dict(self.settings, version=50)),
            json.dumps(dict(self.settings, last_state={"mode": "other", "fan": "auto", "led": {}})),
        ):
            with self.subTest(content=content[:10]):
                self.file.write_text(content)
                with self.assertRaises(ValueError):
                    self.load()
                self.assertEqual(self.file.read_text(), content)

    def test_keep_deletes_only_transient_files_and_authorization(self):
        self.load()
        lifecycle.remember_choice(self.folder)
        for name in ("state-0x_i3xxz.tmp", "error.log", "error.log.old", "state.json.tmp"):
            (self.folder / name).write_text("transient")
        self.assertEqual(lifecycle.clean_user_data(self.folder), [])
        self.assertEqual(set(self.folder.iterdir()), {self.file, self.backup})
        self.assertFalse(lifecycle.approved(self.folder))
        self.assertEqual(self.file.read_bytes(), self.source)
        self.assertEqual(self.load(), self.settings)

    def test_remove_only_recognized_profiles_and_nonrecursive(self):
        self.load()
        state.save_state(self.settings, self.folder / "state.before-3.1.4.json")
        for name in ("photos.txt", "state.before-me.json", "state-draft.tmp", "other.log"):
            (self.folder / name).write_text("private")
        subfolder = self.folder / "subfolder"
        subfolder.mkdir()
        nested = subfolder / "state.json"
        nested.write_bytes(self.source)
        self.assertEqual(lifecycle.clean_user_data(self.folder, remove_profiles=True), [])
        self.assertEqual(nested.read_bytes(), self.source)
        self.assertEqual(
            {p.name for p in self.folder.iterdir()},
            {"photos.txt", "state.before-me.json", "state-draft.tmp", "other.log", "subfolder"},
        )

    def test_purge_unrecognized_file_reports_it_and_keeps_it(self):
        self.file.write_text('{"other":true}')
        self.assertEqual(lifecycle.clean_user_data(self.folder, remove_profiles=True), ["state.json"])
        self.assertTrue(self.file.exists())

    def test_purge_removes_empty_directory_and_can_repeat(self):
        self.load()
        for _ in range(2):
            self.assertEqual(lifecycle.clean_user_data(self.folder, remove_profiles=True), [])
            self.assertFalse(self.folder.exists())

    def test_redirected_folder_stops_cleanup(self):
        with (
            patch.object(lifecycle, "linked", side_effect=lambda p: p == self.folder),
            self.assertRaises(OSError),
        ):
            lifecycle.clean_user_data(self.folder, remove_profiles=True)
        self.assertEqual(self.file.read_bytes(), self.source)

    def test_linked_file_is_untouched(self):
        with patch.object(lifecycle, "linked", side_effect=lambda p: p == self.file):
            self.assertEqual(lifecycle.clean_user_data(self.folder, remove_profiles=True), ["state.json"])
        self.assertTrue(self.file.exists())

    def test_silent_login_before_consent_exits_without_reading_device(self):
        with patch.object(first_run, "prompt") as prompt:
            self.assertEqual(first_run.first_launch(self.core, True), "exit")
        prompt.assert_not_called()
        self.core.worker.call.assert_not_called()

    def test_cancel_and_try_demo_do_not_authorize_or_write(self):
        for choice in ("exit", "demo"):
            with patch.object(first_run, "prompt", return_value=choice):
                self.assertEqual(first_run.first_launch(self.core, False), choice)
            self.core.worker.call.assert_called_with(first_run.read_cooling, self.core.h)
            self.assertFalse(lifecycle.approved(self.folder))
            self.assertEqual(self.file.read_bytes(), self.source)

    def test_enable_authorizes_without_overwriting_legacy_state(self):
        with patch.object(first_run, "prompt", return_value="enable") as prompt:
            self.assertEqual(first_run.first_launch(self.core, False), "enable")
            self.assertTrue(lifecycle.approved(self.folder))
            self.assertEqual(first_run.first_launch(self.core, True), "enable")
            prompt.assert_called_once()
        self.assertEqual(self.file.read_bytes(), self.source)
        self.file.unlink()
        self.assertFalse(lifecycle.approved(self.folder))

    def test_no_driver_or_unconfirmed_cooling_or_turbo_never_offers_enable(self):
        for reading in (Cooling(), decode(32, 2, 0, 0), None):
            self.core.worker.call.return_value = reading
            self.core.connection_error = "" if reading else "missing"
            with patch.object(first_run, "prompt", return_value="demo") as prompt:
                self.assertEqual(first_run.first_launch(self.core, False), "demo")
                self.assertIs(prompt.call_args.args[1], False)
            self.assertFalse(lifecycle.approved(self.folder))

    def test_dll_must_come_from_control_center(self):
        with patch.object(protocol, "program_files", return_value=str(self.root)):
            (self.root / "InsydeDCHU.dll").touch()
            self.assertIsNone(protocol.find_dll())
            for path in ("ControlCenter", "ControlCenter/DCHU"):
                dll = self.root / path / "InsydeDCHU.dll"
                dll.parent.mkdir(exist_ok=True)
                dll.touch()
                self.assertEqual(protocol.find_dll(), str(dll))

    def test_installed_maintenance_never_starts_the_hardware_app(self):
        with (
            patch.object(maintenance, "installed_exe", return_value=True),
            patch.object(maintenance, "account_folder", return_value=self.folder),
            patch.object(maintenance, "autostart", return_value=True) as startup_task,
            patch.object(protocol, "Dchu", side_effect=AssertionError("Unexpected device access")),
        ):
            self.assertEqual(maintenance.maintain("start"), 0)
            startup_task.assert_called_once_with(True)
            self.assertEqual(maintenance.maintain("keep"), 0)
            self.assertEqual(self.file.read_bytes(), self.source)
            self.assertEqual(maintenance.maintain("remove"), 0)
            self.assertFalse(self.folder.exists())
            startup_task.assert_called_with(False)

    def test_other_account_or_uninstalled_copy_does_not_purge(self):
        with patch.object(maintenance, "installed_exe", return_value=False):
            self.assertNotEqual(maintenance.maintain("remove"), 0)
        with (
            patch.object(maintenance, "installed_exe", return_value=True),
            patch.object(maintenance, "autostart", return_value=True),
            patch.object(maintenance, "account_folder", side_effect=OSError("Other account")),
        ):
            self.assertNotEqual(maintenance.maintain("remove"), 0)
        self.assertEqual(self.file.read_bytes(), self.source)


class ScheduledTaskTests(unittest.TestCase):
    path = r"C:\Program Files\NitroZone\NitroZone.exe"
    action = f"<Exec><Command>{path}</Command><Arguments>--minimized</Arguments></Exec>"

    def xml(self, action, enabled="true"):
        return (
            '<?xml version="1.0" encoding="UTF-16"?><Task xmlns="urn:windows">'
            f"<Settings><Enabled>{enabled}</Enabled></Settings><Actions>{action}</Actions></Task>"
        )

    def test_task_xml_encodings_and_disabled_state(self):
        for encoding in ("utf-16", "utf-16-le", "utf-8"):
            self.assertEqual(
                startup.classify_task(self.xml(self.action).encode(encoding), self.path), "enabled"
            )
        self.assertEqual(startup.classify_task(self.xml(self.action, "false"), self.path), "disabled")

    def test_foreign_and_multi_action_tasks_are_not_ours(self):
        for action in (
            "",
            self.action * 2,
            self.action.replace("minimized", "x"),
            self.action.replace("Program Files", "Users"),
        ):
            self.assertEqual(startup.classify_task(self.xml(action), self.path), "foreign")
        self.assertEqual(startup.classify_task(b"invalid!", self.path), "foreign")

    def test_no_action_against_conflicting_task(self):
        with (
            patch.object(startup, "os", name="nt") as system,
            patch.object(startup, "installed_exe", return_value=True),
            patch.object(startup, "_task_status", return_value="foreign"),
            patch.object(startup, "_run") as run,
        ):
            system.name = "nt"
            for enabled in (True, False):
                self.assertFalse(startup.autostart(enabled))
            run.assert_not_called()
