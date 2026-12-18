import ctypes
from ctypes import wintypes
import os
import queue
import threading
import time

_IS_WIN = os.name == "nt"

if _IS_WIN:
    u32 = ctypes.windll.user32
    g32 = ctypes.windll.gdi32
    k32 = ctypes.windll.kernel32
    dwm = ctypes.windll.dwmapi

    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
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

    class PAINTSTRUCT(ctypes.Structure):
        _fields_ = [
            ("hdc", wintypes.HDC),
            ("fErase", wintypes.BOOL),
            ("rcPaint", wintypes.RECT),
            ("fRestore", wintypes.BOOL),
            ("fIncUpdate", wintypes.BOOL),
            ("rgbReserved", ctypes.c_byte * 32),
        ]

    u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u32.DefWindowProcW.restype = ctypes.c_ssize_t
    u32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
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
    u32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
    u32.BeginPaint.restype = wintypes.HDC
    u32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
    u32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
    u32.DrawTextW.argtypes = [
        wintypes.HDC,
        wintypes.LPCWSTR,
        ctypes.c_int,
        ctypes.POINTER(wintypes.RECT),
        wintypes.UINT,
    ]
    u32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
    u32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL]
    u32.DestroyWindow.argtypes = [wintypes.HWND]
    u32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]

    g32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
    g32.CreateSolidBrush.restype = wintypes.HBRUSH
    g32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
    g32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
    g32.CreateFontW.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPCWSTR,
    ]
    g32.CreateFontW.restype = wintypes.HFONT
    g32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    g32.SelectObject.restype = wintypes.HGDIOBJ
    g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def _bgr(hx):
    hx = hx.lstrip("#")
    r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    return (b << 16) | (g << 8) | r


class ToastManager:
    def __init__(self):
        self.enabled = True
        self._q = queue.Queue()
        self._running = True
        self._title = ""
        self._subtitle = ""
        self._accent = "#00d4ff"
        self._wndproc = None
        if _IS_WIN:
            threading.Thread(target=self._worker, daemon=True).start()

    def show(self, title, subtitle="", accent="#00d4ff"):
        if not self.enabled or not _IS_WIN:
            return
        self._q.put((str(title), str(subtitle), str(accent)))

    def stop(self):
        self._running = False
        self._q.put(None)

    def _worker(self):
        W, H = 268, 62
        cls_name = "NitroZoneToastOSD"
        hinst = k32.GetModuleHandleW(None)

        def wndproc(hwnd, msg, wp, lp):
            if msg == 0x000F:  # WM_PAINT
                ps = PAINTSTRUCT()
                hdc = u32.BeginPaint(hwnd, ctypes.byref(ps))
                try:
                    bg_br = g32.CreateSolidBrush(_bgr("#141923"))
                    border_br = g32.CreateSolidBrush(_bgr("#2a354b"))
                    acc_br = g32.CreateSolidBrush(_bgr(self._accent))

                    rc = wintypes.RECT(0, 0, W, H)
                    u32.FillRect(hdc, ctypes.byref(rc), border_br)
                    rc_in = wintypes.RECT(1, 1, W - 1, H - 1)
                    u32.FillRect(hdc, ctypes.byref(rc_in), bg_br)
                    rc_bar = wintypes.RECT(1, 1, 6, H - 1)
                    u32.FillRect(hdc, ctypes.byref(rc_bar), acc_br)

                    g32.SetBkMode(hdc, 1)  # TRANSPARENT
                    f_title = g32.CreateFontW(-15, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
                    f_sub = g32.CreateFontW(-12, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")

                    old = g32.SelectObject(hdc, f_title)
                    g32.SetTextColor(hdc, _bgr("#f8fafc"))
                    r1 = wintypes.RECT(18, 11, W - 14, 34)
                    u32.DrawTextW(hdc, self._title, -1, ctypes.byref(r1), 0x20 | 0x4)

                    g32.SelectObject(hdc, f_sub)
                    g32.SetTextColor(hdc, _bgr("#94a3b8"))
                    r2 = wintypes.RECT(18, 33, W - 14, H - 8)
                    u32.DrawTextW(hdc, self._subtitle, -1, ctypes.byref(r2), 0x20 | 0x4)

                    g32.SelectObject(hdc, old)
                    g32.DeleteObject(f_title)
                    g32.DeleteObject(f_sub)
                    g32.DeleteObject(bg_br)
                    g32.DeleteObject(border_br)
                    g32.DeleteObject(acc_br)
                finally:
                    u32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
            return u32.DefWindowProcW(hwnd, msg, wp, lp)

        self._wndproc = WNDPROC(wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        u32.RegisterClassExW(ctypes.byref(wc))

        # WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT
        ex_style = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000 | 0x00000020
        hwnd = u32.CreateWindowExW(ex_style, cls_name, "", 0x80000000, 0, 0, W, H, None, None, hinst, None)
        if not hwnd:
            return
        try:
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)  # Win11 rounded corners
        except Exception:
            pass

        msg_buf = wintypes.MSG()
        hwnd_topmost = ctypes.c_void_p(-1)

        def pump():
            while u32.PeekMessageW(ctypes.byref(msg_buf), hwnd, 0, 0, 1):
                u32.TranslateMessage(ctypes.byref(msg_buf))
                u32.DispatchMessageW(ctypes.byref(msg_buf))

        while self._running:
            item = self._q.get()  # 0.0% CPU sleep while idle
            if item is None or not self._running:
                break
            self._title, self._subtitle, self._accent = item

            wa = wintypes.RECT()
            u32.SystemParametersInfoW(48, 0, ctypes.byref(wa), 0)
            x = wa.right - W - 20
            y = wa.bottom - H - 20
            u32.SetWindowPos(hwnd, hwnd_topmost, x, y, W, H, 0x0010)  # SWP_NOACTIVATE
            u32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)
            u32.ShowWindow(hwnd, 8)  # SW_SHOWNA
            u32.InvalidateRect(hwnd, None, True)
            pump()

            for a in range(30, 246, 35):
                u32.SetLayeredWindowAttributes(hwnd, 0, a, 2)
                pump()
                time.sleep(0.015)

            deadline = time.monotonic() + 1.7
            while time.monotonic() < deadline and self._running:
                try:
                    nxt = self._q.get_nowait()
                    if nxt is None:
                        self._running = False
                        break
                    self._title, self._subtitle, self._accent = nxt
                    u32.InvalidateRect(hwnd, None, True)
                    deadline = time.monotonic() + 1.7
                except queue.Empty:
                    pass
                pump()
                time.sleep(0.03)

            for a in range(230, -1, -30):
                u32.SetLayeredWindowAttributes(hwnd, 0, max(0, a), 2)
                pump()
                time.sleep(0.015)
            u32.ShowWindow(hwnd, 0)  # SW_HIDE
            pump()

        u32.DestroyWindow(hwnd)
