"""Manage only the installed NitroZone login action. Never replace a foreign task."""

import ntpath
import os
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from nitrozone.storage.lifecycle import ensure_plain_folder

from .protocol import program_files


def installed_exe():
    exe = Path(program_files()) / "NitroZone" / "NitroZone.exe"
    ensure_plain_folder(exe)
    return getattr(sys, "frozen", False) and Path(sys.executable) == exe


def classify_task(xml, executable):
    try:
        if isinstance(xml, bytes):
            xml = xml.decode("utf-16" if b"\0" in xml[:20] else "mbcs" if os.name == "nt" else "utf-8")
        root = ET.fromstring(xml.lstrip("\ufeff \r\n"))
        actions = root.find("{*}Actions")
        if actions is None or len(actions) != 1 or actions.find("{*}Exec") is None:
            return "foreign"
        action = actions[0]
        path = action.findtext("{*}Command", "").strip().strip('"')
        args = action.findtext("{*}Arguments", "").strip()
        if ntpath.normcase(path) != ntpath.normcase(str(executable)) or args != "--minimized":
            return "foreign"
        if root.findtext("{*}Settings/{*}Enabled") == "false":
            return "disabled"
        return "enabled"
    except (ValueError, ET.ParseError, UnicodeError):
        return "foreign"


def _run(*args):
    from ctypes import create_unicode_buffer, windll

    buf = create_unicode_buffer(260)
    if not 0 < windll.kernel32.GetSystemDirectoryW(buf, len(buf)) < len(buf):
        raise OSError("Cannot find Windows System32.")
    return subprocess.run(
        [str(Path(buf.value) / "schtasks.exe"), *args],
        capture_output=True,
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=15,
        stdin=subprocess.DEVNULL,
    )


def _task_status(exe, *, confirm_missing=True):
    result = _run("/query", "/tn", "NitroZone", "/xml")
    if result.returncode == 0:
        return classify_task(result.stdout, exe)
    if not confirm_missing:
        return "unknown"
    # A broken scheduler or denied query also produces a nonzero exit code.
    # Confirm absence without depending on the language of Windows error text.
    import csv

    listing = _run("/query", "/fo", "CSV", "/nh")
    if listing.returncode or listing.stderr.strip():
        return "unknown"
    raw = listing.stdout
    text = raw.decode("utf-16" if b"\0" in raw[:20] else "ascii", errors="replace")
    found_rows = False
    try:
        for row in csv.reader(text.lstrip("\ufeff").splitlines(), strict=True):
            if not row:
                continue
            name = row[0].strip().casefold()
            if name.lstrip("\\") == "nitrozone":
                return "unknown"
            if len(row) >= 3 and name.startswith("\\"):
                found_rows = True
    except csv.Error:
        return "unknown"
    return "missing" if found_rows else "unknown"


def is_autostart_enabled():
    if os.name != "nt":
        return False
    try:
        exe = Path(program_files()) / "NitroZone" / "NitroZone.exe"
        return _task_status(exe, confirm_missing=False) == "enabled"
    except (OSError, subprocess.SubprocessError):
        return False


def autostart(on, dll=None):
    if os.name != "nt":
        return False
    try:
        if not installed_exe():
            return False
        exe = Path(sys.executable)
        status = _task_status(exe)
        if status not in ("missing", "enabled", "disabled"):
            return False
        if not on:
            if status == "missing":
                return True
            deleted = _run("/delete", "/tn", "NitroZone", "/f")
            return deleted.returncode == 0 and _task_status(exe) == "missing"
        if status == "disabled":
            return _run("/change", "/tn", "NitroZone", "/enable").returncode == 0
        return status == "enabled" or _create(str(exe), "--minimized", str(exe.parent))
    except (OSError, subprocess.SubprocessError):
        return False


def _create(exe, args, here):
    import tempfile
    from xml.sax.saxutils import escape as xml_escape

    dom = os.environ.get("USERDOMAIN", "")
    usr = os.environ.get("USERNAME", "")
    user_id = f"{dom}\\{usr}" if dom else usr

    task_xml = (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        "  <Triggers>\n"
        "    <LogonTrigger>\n"
        "      <Enabled>true</Enabled>\n"
        "      <Delay>PT3S</Delay>\n"
        f"      <UserId>{xml_escape(user_id)}</UserId>\n"
        "    </LogonTrigger>\n"
        "  </Triggers>\n"
        "  <Principals>\n"
        '    <Principal id="Author">\n'
        f"      <UserId>{xml_escape(user_id)}</UserId>\n"
        "      <LogonType>InteractiveToken</LogonType>\n"
        "      <RunLevel>HighestAvailable</RunLevel>\n"
        "    </Principal>\n"
        "  </Principals>\n"
        "  <Settings>\n"
        "    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n"
        "    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n"
        "    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n"
        "    <StartWhenAvailable>true</StartWhenAvailable>\n"
        "    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n"
        "    <Enabled>true</Enabled>\n"
        "  </Settings>\n"
        '  <Actions Context="Author">\n'
        "    <Exec>\n"
        f"      <Command>{xml_escape(exe)}</Command>\n"
        f"      <Arguments>{xml_escape(args)}</Arguments>\n"
        f"      <WorkingDirectory>{xml_escape(here)}</WorkingDirectory>\n"
        "    </Exec>\n"
        "  </Actions>\n"
        "</Task>\n"
    )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=here, mode="w", suffix=".xml", encoding="utf-16", delete=False
        ) as tf:
            tf.write(task_xml)
            tmp_path = tf.name
        # No /f. A task created between query and creation must survive.
        return _run("/create", "/tn", "NitroZone", "/xml", tmp_path).returncode == 0
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
