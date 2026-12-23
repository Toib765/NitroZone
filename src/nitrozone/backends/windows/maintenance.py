"""Installer-only actions. Never initialize Qt, a device or the profile loader."""

import ctypes
import os
from pathlib import Path

from nitrozone.storage.lifecycle import clean_user_data

from .startup import autostart, installed_exe


def _owner_sid(process):
    """Return the user SID buffer of a process. Compare identities across UAC elevation."""
    from ctypes import wintypes

    api = ctypes.windll.advapi32
    token = wintypes.HANDLE()
    if not api.OpenProcessToken(process, 8, ctypes.byref(token)):
        raise OSError("Cannot identify the Windows account.")
    try:
        size = wintypes.DWORD()
        api.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        if not size.value:
            raise OSError("Cannot read the Windows account.")
        info = ctypes.create_string_buffer(size.value)
        if not api.GetTokenInformation(token, 1, info, size, ctypes.byref(size)):
            raise OSError("Cannot read the Windows account.")
        # TOKEN_USER starts with SID_AND_ATTRIBUTES.Sid, a pointer into this buffer.
        sid = ctypes.c_void_p.from_buffer(info)
        length = api.GetLengthSid(sid)
        if not 0 < length <= 68:
            raise OSError("Invalid Windows account.")
        return ctypes.string_at(sid, length)
    finally:
        ctypes.windll.kernel32.CloseHandle(token)


def account_folder():
    """Only work on the current account. Refuse a different interactive desktop user."""
    shell = ctypes.windll.user32
    shell.GetShellWindow.restype = ctypes.c_void_p
    hwnd = shell.GetShellWindow()
    if hwnd:
        from ctypes import wintypes

        pid = wintypes.DWORD()
        shell.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        process = kernel.OpenProcess(0x1000, False, pid.value)
        if not process:
            raise OSError("Cannot identify the desktop account.")
        try:
            if _owner_sid(wintypes.HANDLE(process)) != _owner_sid(wintypes.HANDLE(-1)):
                raise OSError("Different Windows accounts.")
        finally:
            kernel.CloseHandle(wintypes.HANDLE(process))
    folder = _folder(0x1A, None) / "nitro"
    if folder != Path(os.environ.get("APPDATA", "")) / "nitro":
        raise OSError("Roaming data location differs from Windows.")
    return folder


def _folder(csidl, token):
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, token, 0, buf) or not buf.value:
        raise OSError("Cannot identify the Windows folder.")
    return Path(buf.value)


def maintain(action):
    try:
        if action not in ("start", "keep", "remove") or not installed_exe():
            return 2
        if action == "start":
            account_folder()
            return 0 if autostart(True) else 3
        folder = account_folder()
        task_ok = autostart(False)
        skipped = clean_user_data(folder, remove_profiles=action == "remove")
        return 0 if task_ok and not skipped else 3
    except (OSError, RuntimeError, ValueError):
        return 4
