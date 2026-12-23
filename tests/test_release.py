"""Release checks without network, admin privileges, a Windows installation or hardware."""

import hashlib
import json
import os
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import build_windows as build
import test_installer

from nitrozone.services import updates


def release_with_files(version="3.1.5"):
    filename = f"NitroZone-{version}-windows-x64-setup.exe"
    return {
        "tag_name": f"v{version}", "draft": False, "prerelease": False,
        "assets": [{"name": file, "size": 123, "state": "uploaded"} for file in (filename, filename + ".sha256")],
    }


class ReleaseTests(unittest.TestCase):
    def test_checksum_uses_download_filename_and_sha256(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / build.FILENAME
            target.write_bytes(b"fixture")
            actual = build.checksum(target)
            self.assertEqual(actual.suffix, ".sha256")
            self.assertEqual(
                actual.read_bytes(), f"{hashlib.sha256(b'fixture').hexdigest()}  {target.name}\n".encode()
            )

    def test_stable_is_newer_than_rc(self):
        self.assertLess(build.version_numbers("3.1.5-rc.1"), build.version_numbers("3.1.5-rc.2"))
        self.assertLess(build.version_numbers("3.1.5-rc.99"), build.version_numbers("3.1.5"))
        with self.assertRaises(ValueError):
            build.version_numbers("test")

    def test_vendor_and_diagnostic_files_block_packaging(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            internal = folder / "_internal"
            internal.mkdir()
            (folder / "NitroZone.exe").touch()
            (internal / "python312.dll").touch()
            build.verify_payload(folder)
            for name in (
                "InSyDeDCHU.DLL",
                "error.log.old",
                "state.json",
                "profile.json",
                "apply.log",
                "state.before-3.1.5-rc.1.json",
                "nitro-trace.json",
                "personal.pfx",
                "battery-report.xml",
                "dchu_log_12.txt",
            ):
                with self.subTest(name=name):
                    (internal / name).touch()
                    with self.assertRaises(RuntimeError):
                        build.verify_payload(folder)
                    (internal / name).unlink()

    def test_destructive_test_rejects_normal_machines(self):
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(RuntimeError):
            test_installer.validate_host()

    def test_inno_layout_and_no_implicit_launch(self):
        script = (ROOT / "installer/NitroZone.iss").read_text()
        self.assertIn("AppId=Toib765.NitroZone", script)
        self.assertIn("AppMutex=Local\\NitroZoneTray", script)
        self.assertIn("Action := 'keep'", script)
        self.assertNotIn("[Run]", script)
        self.assertNotIn("[InstallDelete]", script)
        self.assertNotIn("filesandordirs", script)
        self.assertNotIn("taskkill", script.lower())

    def test_pascal_line_breaks_cannot_start_preprocessor_directives(self):
        code = (ROOT / "installer/NitroZone.iss").read_text().split("[Code]", 1)[1]
        self.assertNotRegex(code, r"(?m)^\s*#\d")
        self.assertIn("mbConfirmation, MB_YESNO", code)
        self.assertIn("['Keep profiles'", code)
        self.assertIn("'Delete profiles'", code)
        self.assertIn("], 0) = IDNO then\n        Action := 'remove';", code)
        self.assertIn("{param:PURGE|0}", code)

    def test_pascal_array_cannot_be_read_as_a_section_tag(self):
        script = (ROOT / "installer/NitroZone.iss").read_text()
        for number, line in enumerate(script.splitlines(), 1):
            text = line.lstrip()
            if text.startswith("["):
                self.assertRegex(
                    text.rstrip(), r"^\[[A-Za-z][A-Za-z0-9]*\]$", f"Invalid Inno section at line {number}"
                )

    def test_uninstall_prunes_only_empty_real_package_folders(self):
        script = (ROOT / "installer/NitroZone.iss").read_text()
        self.assertIn("usPostUninstall", script)
        self.assertIn("RemoveEmptyPackageDirs(Dest + '\\_internal', 0)", script)
        self.assertIn("(Item.Attributes and $410) = $10", script)
        self.assertNotIn("DelTree", script)
        self.assertIn("RemoveDir(Dir)", script)
        for name in ("numpy", "numpy.libs", "numpy-2.5.5.dist-info", "shiboken6", "PIL", "PySide6"):
            self.assertIn(f"Item.Name = '{name}'", script)

    def test_only_one_start_entry_and_check_legacy_link_target(self):
        script = (ROOT / "installer/NitroZone.iss").read_text()
        icons = script.split("[Icons]", 1)[1].split("[UninstallDelete]", 1)[0]
        self.assertEqual(icons.count("{commonprograms}"), 1)
        self.assertNotIn("Demo", icons)
        self.assertIn("NitroZone Demo.lnk'), '--demo'", script)
        self.assertIn("Shortcut.TargetPath", script)
        self.assertIn("Shortcut.Arguments = ExpectedArgs", script)

    def test_app_size_report_includes_nested_libraries_and_exe(self):
        with TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "_internal/PySide6").mkdir(parents=True)
            (app / "_internal/python312.dll").write_bytes(b"core")
            (app / "_internal/PySide6/QtCore.pyd").write_bytes(b"Qt")
            (app / "NitroZone.exe").write_bytes(b"nz")
            self.assertEqual(build.verify_payload(app), {"PySide6": 2, "_internal": 4, "NitroZone.exe": 2})

    def test_retry_requires_matching_version_and_current_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "dist/NitroZone"
            for path in (
                "requirements-build.txt",
                "assets/nitro.ico",
                "src/example.py",
                "dist/NitroZone/_internal/python312.dll",
                "dist/NitroZone/notices/THIRD-PARTY.txt",
                "dist/NitroZone/NitroZone.exe",
            ):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).touch()
            version = ".".join(map(str, build.version_numbers(build.VERSION)))
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "REQUIREMENTS", root / "requirements-build.txt"),
                patch.object(build, "APP", folder),
                patch.object(build.runpy, "run_path", return_value={"file_version": lambda _: version}),
            ):
                build.verify_retry()
                version = "3.1.4.0"
                with self.assertRaisesRegex(RuntimeError, "version"):
                    build.verify_retry()
                version = ".".join(map(str, build.version_numbers(build.VERSION)))
                os.utime(folder / "NitroZone.exe", (1_600_000_000, 1_600_000_000))
                with self.assertRaisesRegex(RuntimeError, "changed"):
                    build.verify_retry()
                (folder / "notices/THIRD-PARTY.txt").unlink()
                with self.assertRaisesRegex(RuntimeError, "Missing"):
                    build.verify_retry()

    def test_installer_only_reaches_compiler_and_emits_matching_checksum(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)

            def compiler_run(title, *args):
                self.assertEqual(title, "Installer")
                (root / "build/setup" / build.FILENAME).write_bytes(b"test fixture")

            with (
                patch.object(sys, "argv", ["build_windows.py", "--release", "--installer-only"]),
                patch.object(sys, "platform", "win32"),
                patch.object(build.platform, "machine", return_value="AMD64"),
                patch.object(build, "BUILD", root / "build"),
                patch.object(build, "RELEASE", root / "release"),
                patch.object(build, "compiler", return_value="ISCC.exe"),
                patch.object(build, "run", side_effect=compiler_run) as run,
                patch.object(build, "verify_retry") as verify,
                patch.object(build, "environment") as dependencies,
                patch.object(build, "package") as package,
            ):
                build.main()
                verify.assert_called_once()
                dependencies.assert_not_called()
                package.assert_not_called()
                run.assert_called_once()
                expected = hashlib.sha256(b"test fixture").hexdigest()
                target = root / "release" / build.FILENAME
                self.assertEqual(target.read_bytes(), b"test fixture")
                self.assertEqual(target.with_suffix(".exe.sha256").read_text(), f"{expected}  {target.name}\n")

    def test_build_keeps_cache_unless_releasing(self):
        with (
            TemporaryDirectory() as temp,
            patch.object(build, "BUILD", Path(temp)),
            patch.object(build, "run") as run,
            patch.object(build, "verify_payload"),
        ):
            build.package(False)
            args = run.call_args_list[0].args
            self.assertNotIn("--clean", args)
            self.assertIn("--onedir", args)
            self.assertIn("--uac-admin", args)
            self.assertNotIn("InsydeDCHU.dll", " ".join(map(str, args)))
            build.package(True)
            self.assertIn("--clean", run.call_args_list[2].args)

    def test_manual_updates_compare_numbers_and_rc(self):
        release = release_with_files()
        for version, expected in (("3.1.4", True), ("3.1.5-rc.1", True), ("3.1.5-rc.2", True), ("3.1.5", False), ("3.1.10", False)):
            self.assertEqual(updates.update_message(release, version)[1], expected)
        for change in (
            {"tag_name": "v3.1.6-rc.1"},
            {"draft": True},
            {"prerelease": True},
            {"tag_name": "https://example.org"},
            {"tag_name": None},
        ):
            with self.assertRaises(ValueError):
                updates.update_message(dict(release, **change))

    def test_lookup_uses_github_only_and_ignores_release_urls(self):
        release = dict(release_with_files("99.0.1"), html_url="untrusted")
        with patch("urllib.request.urlopen", return_value=BytesIO(json.dumps(release).encode())) as get:
            message, available = updates.check_latest()
            self.assertTrue(available)
            self.assertNotIn("untrusted", message)
            self.assertEqual(get.call_args.args[0].full_url, updates.API)
            self.assertEqual(get.call_args.kwargs["timeout"], 6)

    def test_no_release_timeouts_and_invalid_responses(self):
        with patch("urllib.request.urlopen", side_effect=HTTPError(updates.API, 404, "", {}, None)):
            self.assertIn("No public", updates.check_latest()[0])
        with patch("urllib.request.urlopen", side_effect=TimeoutError):
            self.assertFalse(updates.check_latest()[1])
        with patch("urllib.request.urlopen", return_value=BytesIO(b"{bad")):
            self.assertFalse(updates.check_latest()[1])


    def test_missing_or_incomplete_package_never_offers_update(self):
        release = release_with_files("9.0.0")
        setup, digest = release["assets"]
        for assets in ([], [setup], [digest], [None, False, 1], [dict(setup, size=True), digest],
                       [dict(setup, state="new"), digest], [setup, dict(digest, size=0)],
                       [dict(setup, name="different.exe"), digest]):
            with self.subTest(assets=assets):
                msg, available = updates.update_message(dict(release, assets=assets))
                self.assertFalse(available)
                self.assertIn("missing", msg)

    def test_failed_update_check_is_bounded_and_does_not_retry(self):
        for code in (429, 403):
            err = HTTPError(updates.API, code, "", {}, BytesIO())
            with patch("urllib.request.urlopen", side_effect=err) as request:
                self.assertIn("declined", updates.check_latest()[0])
                request.assert_called_once()
                self.assertTrue(err.closed)
        for body in (b"a" * 600000, b'{"tag_name": "9"}', b"[]"):
            with patch("urllib.request.urlopen", return_value=BytesIO(body)):
                self.assertFalse(updates.check_latest()[1])
