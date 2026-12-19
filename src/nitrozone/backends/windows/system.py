"""Tray instance, power source and OEM guard."""

import ctypes
import os

_IS_WIN = os.name == "nt"

CC_PROCS = ["cc40.exe"]
CC_CHECK_SECS = 10
_mutex = None
_show_evt = None


def _k32():
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateEventW.restype = ctypes.c_void_p
    k.OpenEventW.restype = ctypes.c_void_p
    k.OpenProcess.restype = ctypes.c_void_p
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    return k


def single_instance():
    global _mutex, _show_evt
    if not _IS_WIN:
        return True
    try:
        k = _k32()
        _mutex = k.CreateMutexW(None, False, "Local\\NitroZoneTray")
        if k.GetLastError() in (183, 5):
            h = k.OpenEventW(0x0002, False, "Local\\NitroZoneShow")
            if h:
                k.SetEvent(ctypes.c_void_p(h))
                k.CloseHandle(ctypes.c_void_p(h))
            return False
        _show_evt = k.CreateEventW(None, False, False, "Local\\NitroZoneShow")
    except Exception:
        pass
    return True


def show_requested():
    if not (_IS_WIN and _show_evt):
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(_show_evt), 0) == 0
    except Exception:
        return False


class _PE32(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _list_processes():
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return
    try:
        pe = _PE32()
        pe.dwSize = ctypes.sizeof(pe)
        ok = k.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(pe))
        while ok:
            yield pe.th32ProcessID, pe.szExeFile
            ok = k.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(pe))
    finally:
        k.CloseHandle(ctypes.c_void_p(snap))


def kill_control_center():
    if not _IS_WIN:
        return 0
    k = _k32()
    killed = 0
    try:
        for pid, name in _list_processes():
            if name.lower() in CC_PROCS:
                h = k.OpenProcess(0x0001, False, pid)
                if h:
                    k.TerminateProcess(ctypes.c_void_p(h), 1)
                    k.CloseHandle(ctypes.c_void_p(h))
                    killed += 1
    except Exception:
        pass
    return killed


class _SPS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def power_status():
    """Windows supplies AC state and charge level independently of the BIOS driver."""
    s = _SPS()
    if not _IS_WIN or not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None, None
    percent = s.BatteryLifePercent if s.BatteryLifePercent <= 100 and s.BatteryFlag != 128 else None
    return {0: False, 1: True}.get(s.ACLineStatus), percent


def on_ac():
    return power_status()[0]
