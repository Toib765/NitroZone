"""Fast local build and a separate, tested release path for Windows x64."""

import argparse
from collections import Counter
import hashlib
import os
import platform
import re
import runpy
import shutil
import subprocess
import sys
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = runpy.run_path(str(ROOT / "src/nitrozone/version.py"))["VERSION"]
APP = ROOT / "dist/NitroZone"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
FILENAME = f"NitroZone-{VERSION}-windows-x64-setup.exe"
ENV = ROOT / ".venv-nitro"
PYTHON = ENV / "Scripts/python.exe"
REQUIREMENTS = ROOT / "requirements-build.txt"


def run(title, *args):
    start = time.perf_counter()
    print(f"\n--- {title} ---", flush=True)
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True)
    print(f"{title} took {time.perf_counter() - start:.1f}s", flush=True)


def environment(release):
    if not PYTHON.exists():
        print("Preparing an isolated build environment...", flush=True)
        venv.create(ENV, with_pip=True)
    fingerprint = hashlib.sha256(REQUIREMENTS.read_bytes() + sys.version.encode()).hexdigest()
    marker = ENV / ".requirements"
    if release or not marker.is_file() or marker.read_text() != fingerprint:
        run(
            "Dependencies",
            PYTHON,
            "-I",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--only-binary=:all:",
            "-r",
            REQUIREMENTS,
        )
        run("Verify packages", PYTHON, "-I", "-m", "pip", "check")
        marker.write_text(fingerprint)
    else:
        print("Reusing build dependencies.")


def compiler():
    candidates = [
        Path(os.environ.get(name, "")) / "Inno Setup 6/ISCC.exe"
        for name in ("ProgramFiles(x86)", "ProgramFiles")
        if os.environ.get(name)
    ]
    if os.environ.get("LOCALAPPDATA"):
        candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe")
    for path in candidates:
        if path.is_file():
            return path
    found = shutil.which("ISCC.exe")
    if found:
        return Path(found)
    raise RuntimeError("Install Inno Setup 6.6+ from https://jrsoftware.org/isdl.php and rerun release.bat.")


def version_numbers(version):
    matched = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", version)
    if not matched:
        raise ValueError(f"Unexpected version {version}")
    numbers = tuple(int(v) if v else 65535 for v in matched.groups())
    if any(n > 65535 for n in numbers):
        raise ValueError("Version exceeds the Windows file version range.")
    return numbers


def write_version():
    numbers = version_numbers(VERSION)
    items = {
        "FileDescription": "NitroZone",
        "ProductName": "NitroZone",
        "FileVersion": VERSION,
        "ProductVersion": VERSION,
        "OriginalFilename": "NitroZone.exe",
    }
    table = ", ".join(f"StringStruct({key!r}, {value!r})" for key, value in items.items())
    dest = BUILD / "version-info.txt"
    dest.write_text(
        f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=63, flags={2 if "-rc." in VERSION else 0},
                      OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904B0', [{table}])]),
          VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""",
        encoding="utf-8",
    )
    return dest


def package(clean):
    BUILD.mkdir(exist_ok=True)
    args = [
        "--noconfirm",
        "--onedir",
        "--noconsole",
        "--uac-admin",
        "--noupx",
        "--name",
        "NitroZone",
        "--icon",
        ROOT / "assets/nitro.ico",
        "--version-file",
        write_version(),
        "--log-level",
        "WARN",
        "--workpath",
        BUILD,
        "--specpath",
        BUILD,
        "--distpath",
        ROOT / "dist",
        "--paths",
        ROOT / "src",
        "--add-data",
        f"{ROOT / 'assets/nitro.ico'};.",
        "--collect-binaries",
        "pyaudiowpatch",
    ]
    if clean:
        args.append("--clean")
    for module in ("nitrozone.ui.components", "nitrozone.effects.engine", "nitrozone.backends.windows.toast"):
        args.extend(["--hidden-import", module])
    for module in (
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
        "PySide6.QtSql",
        "tkinter",
        "webview",
        "pythonnet",
        "pystray",
    ):
        args.extend(["--exclude-module", module])
    run("Package", PYTHON, "-I", "-m", "PyInstaller", *args, ROOT / "src/nitro_tray.py")
    run("Third-party notices", PYTHON, "-I", "scripts/collect_notices.py")
    verify_payload(APP)


def verify_payload(folder):
    if not (folder / "NitroZone.exe").is_file() or not (folder / "_internal/python312.dll").is_file():
        raise RuntimeError("Incomplete x64 application folder.")
    sizes = Counter()
    for file in folder.rglob("*"):
        name = file.name.casefold()
        if (
            file.is_symlink()
            or file.is_junction()
            or name == "profile.json"
            or name.startswith(
                (
                    "insydedchu",
                    "state.",
                    "nitro-",
                    "dchu_log_",
                    "error.log",
                    "hardware-opt-in",
                    "battery-report",
                )
            )
            or name.endswith((".evtx", ".log", ".dmp", ".patch", ".pfx", ".key", ".tmp"))
        ):
            raise RuntimeError(f"Unexpected release file: {file.relative_to(folder)}")
        if file.is_file():
            path = file.relative_to(folder).parts
            group = path[1] if path[0] == "_internal" and len(path) > 2 else path[0]
            sizes[group] += file.stat().st_size
    biggest = ", ".join(f"{key} {size / 2**20:.1f} MiB" for key, size in sizes.most_common(5))
    print(f"App size {sizes.total() / 2**20:.1f} MiB ({biggest})", flush=True)
    return sizes


def verify_retry():
    """Reuse only the local bundle from a completed packaging step."""
    exe = APP / "NitroZone.exe"
    if APP.is_symlink() or APP.is_junction() or not (APP / "notices/THIRD-PARTY.txt").is_file():
        raise RuntimeError("Missing or redirected package. Run release.bat without arguments.")
    verify_payload(APP)
    # Read the PE version resource without starting the elevated app or accessing hardware.
    file_version = runpy.run_path(str(ROOT / "src/nitro_observe.py"))["file_version"]
    if file_version(exe) != ".".join(map(str, version_numbers(VERSION))):
        raise RuntimeError("Packaged version does not match. Run release.bat without arguments.")
    built = exe.stat().st_mtime_ns
    inputs = [REQUIREMENTS, ROOT / "assets/nitro.ico", *(ROOT / "src").rglob("*.py")]
    if any(path.stat().st_mtime_ns > built for path in inputs):
        raise RuntimeError("App files have changed. Run release.bat without arguments.")
    print(f"Reusing {exe}. Skipping dependency installation, app tests and packaging.", flush=True)


def checksum(installer):
    with installer.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    target = installer.with_suffix(".exe.sha256")
    target.write_text(f"{digest}  {installer.name}\n", encoding="ascii", newline="\n")
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--installer-only", action="store_true", help="Retry Setup using this local build")
    options = parser.parse_args()
    if options.installer_only and not options.release:
        parser.error("Use release.bat --installer-only to retry a failed installer build.")
    if (
        sys.platform != "win32"
        or sys.version_info[:2] != (3, 12)
        or sys.maxsize < 2**32
        or platform.machine().upper() != "AMD64"
    ):
        raise RuntimeError("Use 64-bit Python 3.12 on Windows x64.")
    print(f"NitroZone {VERSION}", flush=True)
    if options.release:
        iscc = compiler()
        RELEASE.mkdir(exist_ok=True)
        target = RELEASE / FILENAME
        staging = BUILD / "setup"
        staging.mkdir(parents=True, exist_ok=True)
        candidate = staging / FILENAME
        candidate.unlink(missing_ok=True)
    if options.installer_only:
        verify_retry()
    else:
        environment(options.release)
        run("Device-free tests", PYTHON, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-b")
        run("Qt checks", PYTHON, "-E", "-s", "-B", "scripts/check_demo.py")
        package(options.release)
    if options.release:
        numeric = ".".join(map(str, version_numbers(VERSION)))
        run(
            "Installer",
            iscc,
            "/Qp",
            f"/O{staging}",
            f"/DAppVersion={VERSION}",
            f"/DFileVersion={numeric}",
            ROOT / "installer/NitroZone.iss",
        )
        print(f"Installer size {candidate.stat().st_size / 2**20:.1f} MiB", flush=True)
        digest = checksum(candidate)
        candidate.replace(target)
        final_digest = digest.replace(target.with_suffix(".exe.sha256"))
        print(f"\nReady for testing\n{target}\n{final_digest}")
    else:
        print(f"\nReady for local testing\n{APP / 'NitroZone.exe'} --demo")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"\nBUILD STOPPED. {exc}", file=sys.stderr)
        sys.exit(1)
