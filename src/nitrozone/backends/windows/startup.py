"""Task Scheduler integration."""

import os
import sys
import subprocess
from .protocol import app_dir


def is_autostart_enabled():
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(
            ["schtasks", "/query", "/tn", "NitroZone"], capture_output=True, text=True, creationflags=flags
        )
        return r.returncode == 0
    except Exception:
        return False


def autostart(on, dll=None):
    if os.name != "nt":
        return False
    import tempfile
    from xml.sax.saxutils import escape as xml_escape

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for old_task in ("NitroApply", "NitroControl"):
        subprocess.run(["schtasks", "/delete", "/tn", old_task, "/f"], capture_output=True, creationflags=flags)

    if not on:
        r = subprocess.run(
            ["schtasks", "/delete", "/tn", "NitroZone", "/f"], capture_output=True, text=True, creationflags=flags
        )
        ok = r.returncode == 0 or not is_autostart_enabled()
        print(f"autostart OFF {'OK' if ok else 'FAILED: ' + (r.stderr or r.stdout).strip()}")
        return ok

    if getattr(sys, "frozen", False):
        exe, args, here = sys.executable, "--minimized", app_dir()
    else:
        exe = sys.executable
        pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pw):
            exe = pw
        here = app_dir()
        args = f'"{os.path.join(here, "nitro_tray.py")}" --minimized'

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
        with tempfile.NamedTemporaryFile(mode="w", suffix=".xml", encoding="utf-16", delete=False) as tf:
            tf.write(task_xml)
            tmp_path = tf.name
        r = subprocess.run(
            ["schtasks", "/create", "/tn", "NitroZone", "/xml", tmp_path, "/f"],
            capture_output=True,
            text=True,
            creationflags=flags,
        )
        ok = r.returncode == 0
        print(f"autostart ON {'OK' if ok else 'FAILED: ' + (r.stderr or r.stdout).strip()}")
        return ok
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
