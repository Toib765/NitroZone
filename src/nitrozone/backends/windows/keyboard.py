"""Laptop keyboard idle detection."""

import os
import time
import threading
import ctypes
from ctypes import wintypes


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", ctypes.c_ushort),
        ("usUsage", ctypes.c_ushort),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class _RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class LaptopKeyboardMonitor:
    """
    Tracks idle time strictly from the built-in laptop keyboard via Win32 Raw Input (WM_INPUT).
    Ignores mouse, touchpad, gamepad, and external USB/BT keyboards (when an ACPI built-in keyboard exists).
    Never reads key codes (header-only) and blocks in GetMessageW at 0.0% CPU when idle.
    """

    def __init__(self, on_activity=None):
        self._on_activity = on_activity
        self._last_key_t = time.monotonic()
        self._hwnd = None
        self._wndproc = None
        self._has_acpi_kbd = False
        self._dev_cache = {}
        self.mode_desc = "unavailable"
        if os.name == "nt":
            threading.Thread(target=self._run, daemon=True).start()

    def touch(self):
        self._last_key_t = time.monotonic()

    def idle_seconds(self):
        return max(0.0, time.monotonic() - self._last_key_t)

    def stop(self):
        if os.name == "nt" and self._hwnd:
            try:
                u32 = ctypes.windll.user32
                u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                u32.PostMessageW(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass

    @staticmethod
    def _dev_name(u32, hdev):
        cnt = wintypes.UINT(512)
        buf = ctypes.create_unicode_buffer(512)
        r = u32.GetRawInputDeviceInfoW(ctypes.c_void_p(hdev), 0x20000007, buf, ctypes.byref(cnt))
        if r == 0xFFFFFFFF or r == 0:
            return ""
        return buf.value.upper()

    @staticmethod
    def _is_acpi_path(name):
        return ("ACPI#" in name) or ("PNP0303" in name) or ("I8042" in name)

    def _is_laptop_kbd(self, u32, hdev):
        if not hdev:
            return False
        key = int(hdev)
        cached = self._dev_cache.get(key)
        if cached is not None:
            return cached
        name = self._dev_name(u32, key)
        if self._has_acpi_kbd:
            ok = self._is_acpi_path(name)
        else:
            ok = bool(name) and ("ROOT#" not in name) and ("RDP_" not in name)
        self._dev_cache[key] = ok
        return ok

    def _scan_devices(self, u32):
        cnt = wintypes.UINT(0)
        sz = ctypes.sizeof(_RAWINPUTDEVICELIST)
        u32.GetRawInputDeviceList(None, ctypes.byref(cnt), sz)
        if cnt.value == 0:
            return
        arr = (_RAWINPUTDEVICELIST * cnt.value)()
        got = u32.GetRawInputDeviceList(arr, ctypes.byref(cnt), sz)
        if got == 0xFFFFFFFF:
            return
        acpi_found = False
        for i in range(got):
            if arr[i].dwType == 1:
                nm = self._dev_name(u32, arr[i].hDevice)
                if self._is_acpi_path(nm):
                    acpi_found = True
                    break
        self._has_acpi_kbd = acpi_found
        self.mode_desc = "built-in ACPI laptop keyboard" if acpi_found else "hardware keyboards (no ACPI PS/2 found)"
        print(f"keyboard idle tracker: {self.mode_desc}")

    def _run(self):
        try:
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            )

            class _WNDCLASSEXW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT),
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                    ("hIconSm", wintypes.HICON),
                ]

            u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            u32.DefWindowProcW.restype = ctypes.c_ssize_t
            u32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
            u32.RegisterClassExW.restype = wintypes.ATOM
            u32.CreateWindowExW.argtypes = [
                wintypes.DWORD,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.DWORD,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.HWND,
                wintypes.HMENU,
                wintypes.HINSTANCE,
                ctypes.c_void_p,
            ]
            u32.CreateWindowExW.restype = wintypes.HWND
            u32.DestroyWindow.argtypes = [wintypes.HWND]
            u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            u32.GetMessageW.restype = wintypes.BOOL
            u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
            u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
            u32.PostQuitMessage.argtypes = [ctypes.c_int]
            u32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
            u32.RegisterRawInputDevices.restype = wintypes.BOOL
            u32.GetRawInputDeviceList.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
            u32.GetRawInputDeviceList.restype = wintypes.UINT
            u32.GetRawInputData.argtypes = [
                ctypes.c_void_p,
                wintypes.UINT,
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.UINT),
                wintypes.UINT,
            ]
            u32.GetRawInputData.restype = wintypes.UINT
            u32.GetRawInputDeviceInfoW.argtypes = [
                ctypes.c_void_p,
                wintypes.UINT,
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.UINT),
            ]
            u32.GetRawInputDeviceInfoW.restype = wintypes.UINT
            k32.GetModuleHandleW.restype = wintypes.HMODULE

            self._scan_devices(u32)

            hdr = _RAWINPUTHEADER()
            hdr_sz = ctypes.sizeof(_RAWINPUTHEADER)

            def wndproc(hwnd, msg, wp, lp):
                if msg == 0x00FF:  # WM_INPUT
                    sz = wintypes.UINT(hdr_sz)
                    res = u32.GetRawInputData(
                        ctypes.c_void_p(lp), 0x10000005, ctypes.byref(hdr), ctypes.byref(sz), hdr_sz
                    )
                    if res != 0xFFFFFFFF and hdr.dwType == 1 and self._is_laptop_kbd(u32, hdr.hDevice):
                        self._last_key_t = time.monotonic()
                        if self._on_activity:
                            self._on_activity()
                    return 0
                if msg == 0x0010:  # WM_CLOSE
                    u32.DestroyWindow(hwnd)
                    return 0
                if msg == 0x0002:  # WM_DESTROY
                    u32.PostQuitMessage(0)
                    return 0
                return u32.DefWindowProcW(hwnd, msg, wp, lp)

            self._wndproc = WNDPROC(wndproc)
            hinst = k32.GetModuleHandleW(None)
            cls_name = "NitroZoneKbdRawInput"
            wc = _WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            u32.RegisterClassExW(ctypes.byref(wc))

            hwnd_msg = ctypes.c_void_p(-3)  # HWND_MESSAGE
            hwnd = u32.CreateWindowExW(0, cls_name, "", 0, 0, 0, 0, 0, hwnd_msg, None, hinst, None)
            if not hwnd:
                return
            self._hwnd = hwnd

            rid = _RAWINPUTDEVICE(0x01, 0x06, 0x00000100, hwnd)
            u32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE))

            msg_buf = wintypes.MSG()
            while u32.GetMessageW(ctypes.byref(msg_buf), None, 0, 0) > 0:
                u32.TranslateMessage(ctypes.byref(msg_buf))
                u32.DispatchMessageW(ctypes.byref(msg_buf))
        except Exception as e:
            print("keyboard monitor error:", e)
