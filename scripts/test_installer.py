"""Destructive lifecycle integration checks. Only run inside a clean GitHub-hosted Windows job."""

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def validate_host():
    require(
        sys.platform == "win32"
        and os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("RUNNER_OS") == "Windows"
        and os.environ.get("CI") == "true",
        "Refusing to run outside a disposable GitHub-hosted Windows runner.",
    )
    require(ctypes.windll.shell32.IsUserAnAdmin(), "An elevated hosted worker is required.")


def run(*args):
    subprocess.run([str(a) for a in args], check=True, timeout=180)


def run_tests():
    validate_host()
    import winreg

    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo / "src"))
    from nitrozone.backends.windows.maintenance import _folder, account_folder
    from nitrozone.backends.windows.protocol import program_files
    from nitrozone.backends.windows.startup import _task_status
    from nitrozone.models.an516_74g1 import FACTORY_MAP, MAP_KEY
    from nitrozone.storage import state
    from nitrozone.storage.lifecycle import CONSENT
    from nitrozone.version import VERSION

    setup = repo / f"release/NitroZone-{VERSION}-windows-x64-setup.exe"
    app = Path(program_files()) / "NitroZone"
    exe = app / "NitroZone.exe"
    data = account_folder()
    state_path = data / "state.json"
    existing = data / "state.before-3.1.4.json"
    backup = data / f"state.before-{VERSION}.json"
    user_link = _folder(0x02, None) / "NitroZone.lnk"
    common_link = _folder(0x17, None) / "NitroZone.lnk"
    demo_link = common_link.with_name("NitroZone Demo.lnk")
    desktop = _folder(0x19, None) / "NitroZone.lnk"
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Toib765.NitroZone_is1"
    silent = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-")

    def registered():
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY
            ) as handle:
                return winreg.QueryValueEx(handle, "DisplayVersion")[0]
        except FileNotFoundError:
            return None

    require(not registered() and _task_status(exe) == "missing", "Existing registration or task.")
    for path in (app, data, user_link, common_link, demo_link, desktop):
        require(not os.path.lexists(path), f"Refusing to overwrite existing path {path}")
    with setup.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    require(setup.with_suffix(".exe.sha256").read_text().strip() == f"{sha}  {setup.name}", "Bad SHA-256.")

    def install(*args):
        run(setup, *silent, *args)
        require(registered() == VERSION, "Installed Apps version mismatch.")
        require(not demo_link.exists(), "Unexpected extra Demo shortcut.")
        for item in (exe, common_link, app / "notices/THIRD-PARTY.txt"):
            require(item.is_file(), f"Missing {item}")
        require(not list(app.rglob("InsydeDCHU.dll")), "Bundled OEM DLL.")
        require(len(list(app.glob("unins*.exe"))) == 1, "Unexpected uninstaller count.")
        require(not (data / CONSENT).exists(), "Setup enabled hardware.")

    def uninstall(*args, keep_sentinel=False):
        (uninstaller,) = app.glob("unins*.exe")
        run(uninstaller, *silent, *args)
        for _ in range(100):
            if not app.exists() or (keep_sentinel and not uninstaller.exists()):
                break
            time.sleep(0.1)
        require(not registered(), "Uninstaller registration was left behind.")
        require(_task_status(exe) == "missing", "Login task was left behind.")
        if keep_sentinel:
            require(sentinel.read_bytes() == b"unrelated", "Untracked runtime file was lost.")
            sentinel.unlink()
            for path in (sentinel.parent, app / "_internal", app):
                path.rmdir()  # Fail on any other leftover.
        for item in (
            app,
            common_link,
            demo_link,
            desktop,
            user_link,
            data / "error.log",
            data / "error.log.old",
            data / CONSENT,
            data / "state-abcdef12.tmp",
        ):
            require(not item.exists(), f"Left behind {item}")

    print("Fresh install / packaged demo", flush=True)
    install()
    require(not desktop.exists() and _task_status(exe) == "missing", "Startup and desktop must be opt-in.")
    run(exe, "--smoke-demo")
    require(not data.exists(), "Fresh setup or demo wrote to user storage.")
    sentinel = app / "_internal/numpy/keep-this.txt"
    sentinel.parent.mkdir(exist_ok=True)
    sentinel.write_bytes(b"unrelated")
    uninstall(keep_sentinel=True)

    print("Repeat with empty package trees from a prior uninstall", flush=True)
    for name in ("numpy", "numpy.libs", "numpy-2.5.5.dist-info", "PIL", "PySide6", "shiboken6"):
        (app / "_internal" / name / "old" / "nested").mkdir(parents=True)
    install()
    uninstall()
    run(sys.executable, "-I", repo / "scripts/check_cleanup.py", "--expect-delete")

    print("Simulate 3.1.4 BAT layout with task and per-user shortcut", flush=True)
    (app / "_internal").mkdir(parents=True)
    for path in ("NitroZone.exe", "_internal/python312.dll"):
        shutil.copyfile(repo / "dist/NitroZone" / path, app / path)
    # No previous executable runs. Model the shortcuts and scheduled action of install.ps1.
    run(
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        r"""
        $ErrorActionPreference = 'Stop'
        $exe = Join-Path $env:ProgramFiles 'NitroZone\NitroZone.exe'
        $path = Join-Path ([Environment]::GetFolderPath('Programs')) 'NitroZone.lnk'
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
        $shortcut.TargetPath = $exe
        $shortcut.Save()
        $action = New-ScheduledTaskAction -Execute $exe -Argument '--minimized'
        $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        Register-ScheduledTask -TaskName NitroZone -Action $action -Trigger $trigger -User $user -RunLevel Highest
    """,
    )
    require(user_link.is_file() and _task_status(exe) == "enabled", "Legacy fixture failed.")
    sample = state.default_state()
    sample["active_profile"] = "Gaming"
    sample["settings"][MAP_KEY] = list(FACTORY_MAP)
    sample["settings"]["reapply_on_wake"] = True
    sample["rgb_presets"][sample["active_rgb_preset"]]["logo"] = "aabbcc"
    state.save_state(sample, state_path)
    state.save_state(state.default_state(), existing)
    legacy = {
        "profile.json": json.dumps({
            "mode": "ent", "fan": "auto", "reapply_on_wake": False, "block_cc": True,
            "auto_power": False, "ac_mode": "ent", "battery_mode": "quiet",
            "led": {"effect": "static", "speed": 1, "brightness": 2, "zones": ["aa11d0"]*4,
                    "logo": "ff0000"},
            "charge": {"what": "limit", "start": 70, "stop": 80}
        }).encode(),
        "apply.log": b"--- 2026-11-16 04:50:46\r\nmode ent OK\r\nled static speed 3 bright 4 OK\r\ncharge limit 70-80 OK\r\n",
    }
    for name, content in legacy.items():
        (data / name).write_bytes(content)
    original = state_path.read_bytes()
    previous = existing.read_bytes()

    def check_kept():
        for name, content in legacy.items():
            require((data / name).read_bytes() == content, "Keep changed legacy data.")
        require(
            state_path.read_bytes() == original and existing.read_bytes() == previous, "Profile bytes changed."
        )
        require(backup.read_bytes() == original, "Pre-upgrade backup was lost or replaced.")

    install()
    require(not user_link.exists(), "Duplicate legacy shortcut.")
    require(_task_status(exe) == "enabled", "The existing sign-in task was lost.")
    require(state_path.read_bytes() == original and not backup.exists(), "Setup rewrote the profile.")
    loaded = state.load_with_backup(state_path, version=VERSION, strict=True)
    require(loaded == sample, "Profile, preset or calibration did not round trip.")
    check_kept()
    print("Simulate the RC1 Demo shortcut, repair, then uninstall with Keep", flush=True)
    run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", r"""
        $ErrorActionPreference = 'Stop'
        $path = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'NitroZone Demo.lnk'
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
        $shortcut.TargetPath = Join-Path $env:ProgramFiles 'NitroZone\NitroZone.exe'
        $shortcut.Arguments = '--demo'
        $shortcut.Save()
    """)
    require(demo_link.is_file(), "RC1 shortcut fixture failed.")
    install()
    check_kept()
    for name in ("error.log", "error.log.old", CONSENT, "state-abcdef12.tmp"):
        (data / name).write_text("sample")
    uninstall()
    run(sys.executable, "-I", repo / "scripts/check_cleanup.py")
    check_kept()
    print("Reinstall / optional startup and shortcut / remove saved settings", flush=True)
    install("/TASKS=desktop,startup")
    require(desktop.exists() and _task_status(exe) == "enabled", "Opt-in tasks failed.")
    check_kept()
    unrelated = data / "keep-this.txt"
    unrelated.write_text("unrelated")
    uninstall("/PURGE=1")
    run(sys.executable, "-I", repo / "scripts/check_cleanup.py", "--expect-delete")
    require(list(data.iterdir()) == [unrelated] and unrelated.read_text() == "unrelated", "Wrong purge scope.")
    unrelated.unlink()
    data.rmdir()
    print("Windows installer checks passed.", flush=True)


if __name__ == "__main__":
    run_tests()
