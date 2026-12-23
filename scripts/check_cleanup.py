"""Read-only Windows check after uninstall. Does not start NitroZone or delete anything."""

import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nitrozone.backends.windows.maintenance import _folder, account_folder
from nitrozone.backends.windows.protocol import program_files
from nitrozone.backends.windows.startup import _task_status
from nitrozone.storage import lifecycle


def inventory(root):
    """Report only counts and a small sample of names. Never descend into a link."""
    lifecycle.ensure_plain_folder(root)
    try:
        root.stat()
    except FileNotFoundError:
        return None
    stack = [root]
    dirs = files = links = size = 0
    names = []
    while stack:
        folder = stack.pop()
        for item in folder.iterdir():
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                links += 1
            elif stat.S_ISDIR(info.st_mode):
                dirs += 1
                stack.append(item)
            else:
                files += 1
                size += info.st_size
                if len(names) < 20:
                    names.append(str(item.relative_to(root)))
    return dirs, files, links, size, names


def inspect_data(folder, expect_delete):
    lifecycle.ensure_plain_folder(folder)
    try:
        entries = list(folder.iterdir())
    except FileNotFoundError:
        print("Roaming data folder   Absent")
        return True
    saved, temporary, other = [], [], 0
    for item in entries:
        name = item.name
        if lifecycle.profile_file(name) or name in ("apply.log", "profile.json"):
            saved.append(name)
        elif lifecycle.transient_file(name):
            temporary.append(name)
        else:
            other += 1
    print("Profile or legacy names   " + (", ".join(sorted(saved)) or "None"))
    print("Temporary files or consent   " + (", ".join(sorted(temporary)) or "None"))
    print(f"Other entries left alone   {other}")
    return not temporary and not (expect_delete and saved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-delete", action="store_true", help="Also flag remaining profile filenames.")
    opts = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize < 2**32:
        parser.error("Use 64-bit Python on Windows.")
    import winreg

    app = Path(program_files()) / "NitroZone"
    result = inventory(app)
    clean = result is None
    if clean:
        print("Program folder   Absent")
    else:
        dirs, files, links, size, names = result
        print(f"Program folder   {dirs} subfolders, {files} files ({size:,} bytes), {links} links")
        for name in sorted(names):
            print("  ", name)
        if files > len(names):
            print(f"   ... and {files - len(names)} more files")
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Toib765.NitroZone_is1"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY):
            print("Installed apps   Still registered")
            clean = False
    except FileNotFoundError:
        print("Installed apps   Absent")
    task = _task_status(app / "NitroZone.exe")
    print("Sign-in task  ", task)
    links = [
        _folder(location, None) / name
        for location, name in ((0x17, "NitroZone.lnk"), (0x17, "NitroZone Demo.lnk"),
                               (0x02, "NitroZone.lnk"), (0x19, "NitroZone.lnk"))
    ]
    count = sum(os.path.lexists(path) for path in links)
    print("Shortcut names found  ", count)
    data_ok = inspect_data(account_folder(), opts.expect_delete)
    if clean and task == "missing" and count == 0 and data_ok:
        print("Uninstall checks passed.")
        return 0
    print("Review the items above. A matching name alone does not prove ownership. Nothing was deleted.")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Could not verify cleanup ({type(exc).__name__}). Nothing was deleted.") from None
