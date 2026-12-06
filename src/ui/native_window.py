"""
Native Win32 Frameless Window Integration for Windows 10 and 11.
Provides:
- Native all-edge and corner resizing (HTLEFT, HTRIGHT, HTTOP, HTBOTTOM, corners)
- Aero Snap (dragging title bar to screen edges to snap)
- Windows 11 Snap Layouts flyout on hovering maximize button (HTMAXBUTTON)
- Windows 11 rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE = 33)
- Retains native window animations, minimize/restore, and taskbar integration
"""

import sys
import ctypes
from ctypes import wintypes
from PyQt6.QtCore import QAbstractNativeEventFilter, QPoint, Qt
from PyQt6.QtWidgets import QApplication, QWidget

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    WM_ACTIVATE = 0x0006
    WM_KILLFOCUS = 0x0008
    WM_GETMINMAXINFO = 0x0024
    WM_NCCALCSIZE = 0x0083
    WM_NCHITTEST = 0x0084
    WM_NCMOUSEMOVE = 0x00A0
    WM_NCLBUTTONDOWN = 0x00A1
    WM_NCLBUTTONUP = 0x00A2
    WM_NCLBUTTONDBLCLK = 0x00A3
    WM_CAPTURECHANGED = 0x0215
    WM_NCMOUSELEAVE = 0x02A2

    WVR_ALIGNTOP = 0x0010
    WVR_ALIGNRIGHT = 0x0080
    WVR_ALIGNLEFT = 0x0020
    WVR_ALIGNBOTTOM = 0x0040
    WVR_HREDRAW = 0x0100
    WVR_VREDRAW = 0x0200
    WVR_REDRAW = 0x0300

    TME_LEAVE = 0x00000002
    TME_NONCLIENT = 0x00000010

    HTCLIENT = 1
    HTCAPTION = 2
    HTMINBUTTON = 8
    HTMAXBUTTON = 9
    HTLEFT = 10
    HTRIGHT = 11
    HTTOP = 12
    HTTOPLEFT = 13
    HTTOPRIGHT = 14
    HTBOTTOM = 15
    HTBOTTOMLEFT = 16
    HTBOTTOMRIGHT = 17

    GWL_STYLE = -16
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000
    WS_SYSMENU = 0x00080000

    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_FRAMECHANGED = 0x0020
    MONITOR_DEFAULTTONEAREST = 2

    DWMWA_WINDOW_CORNER_PREFERENCE = 33
    DWMWCP_DONOTROUND = 1
    DWMWCP_ROUND = 2

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("rcMonitor", RECT),
            ("rcWork", RECT),
            ("dwFlags", ctypes.c_ulong),
        ]

    class NCCALCSIZE_PARAMS(ctypes.Structure):
        _fields_ = [
            ("rgrc", RECT * 3),
            ("lppos", ctypes.c_void_p),
        ]

    class MINMAXINFO(ctypes.Structure):
        _fields_ = [
            ("ptReserved", wintypes.POINT),
            ("ptMaxSize", wintypes.POINT),
            ("ptMaxPosition", wintypes.POINT),
            ("ptMinTrackSize", wintypes.POINT),
            ("ptMaxTrackSize", wintypes.POINT),
        ]

    class WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.UINT),
            ("flags", wintypes.UINT),
            ("showCmd", wintypes.UINT),
            ("ptMinPosition", wintypes.POINT),
            ("ptMaxPosition", wintypes.POINT),
            ("rcNormalPosition", RECT),
        ]

    class ACCENTPOLICY(ctypes.Structure):
        _fields_ = [
            ("AccentState", ctypes.c_int),
            ("AccentFlags", ctypes.c_int),
            ("GradientColor", ctypes.c_uint),
            ("AnimationId", ctypes.c_int),
        ]

    class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
        _fields_ = [
            ("Attribute", ctypes.c_int),
            ("Data", ctypes.c_void_p),
            ("SizeOfData", ctypes.c_size_t),
        ]

    WCA_ACCENT_POLICY = 19
    ACCENT_DISABLED = 0
    ACCENT_ENABLE_BLURBEHIND = 3

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", ctypes.c_uint),
            ("wParam", ctypes.c_size_t),
            ("lParam", ctypes.c_ssize_t),
            ("time", ctypes.c_ulong),
            ("pt", ctypes.c_long * 2),
        ]

    class TRACKMOUSEEVENT(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("hwndTrack", wintypes.HWND),
            ("dwHoverTime", wintypes.DWORD),
        ]

    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromRect.restype = wintypes.HMONITOR
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(RECT), wintypes.DWORD]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.IsZoomed.restype = wintypes.BOOL
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.GetWindowPlacement.restype = wintypes.BOOL
    user32.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWPLACEMENT)]
    user32.SetWindowPlacement.restype = wintypes.BOOL
    user32.SetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWPLACEMENT)]

    class WinNativeEventFilter(QAbstractNativeEventFilter):
        """Native Windows event filter for frameless Aero Snap and Snap Layouts integration."""

        def __init__(self, window):
            super().__init__()
            self.win = window
            self.hwnd = None

        def set_hwnd(self, hwnd: int):
            self.hwnd = hwnd

        def _track_leave(self):
            if self.hwnd:
                tme = TRACKMOUSEEVENT()
                tme.cbSize = ctypes.sizeof(TRACKMOUSEEVENT)
                tme.dwFlags = TME_LEAVE | TME_NONCLIENT
                tme.hwndTrack = self.hwnd
                tme.dwHoverTime = 0
                user32.TrackMouseEvent(ctypes.byref(tme))

        def nativeEventFilter(self, eventType, message):
            if eventType == b"windows_generic_MSG" and self.hwnd and self.win and message:
                try:
                    addr = int(message)
                except Exception:
                    return False, 0
                if not addr:
                    return False, 0
                msg = MSG.from_address(addr)
                if (msg.hwnd or 0) == self.hwnd:
                    if msg.message == WM_NCCALCSIZE:
                        if msg.wParam:
                            # Client area == full window rect in every state (removes the native
                            # frame). Do NOT shrink it to the work area when maximized: Qt sizes
                            # the layered-window blit (UpdateLayeredWindowIndirect) from the frame
                            # geometry, so a client rect smaller than the window rect makes every
                            # flush fail and the screen keeps a stale, restored-size image. The
                            # maximize overhang is instead padded with transparent margins by
                            # MainWindow (see get_maximized_overhang).
                            return True, 0
                    elif msg.message == WM_NCHITTEST:
                        x = ctypes.c_short(msg.lParam & 0xFFFF).value
                        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                        res = self.win._handle_nchittest(x, y)
                        if res == HTMAXBUTTON:
                            if not getattr(self.win, "_btn_maximize_hovered", False):
                                self.win._btn_maximize_hovered = True
                                if hasattr(self.win, "_set_btn_maximize_hover"):
                                    self.win._set_btn_maximize_hover(True)
                                self._track_leave()
                        else:
                            if getattr(self.win, "_btn_maximize_hovered", False):
                                self.win._btn_maximize_hovered = False
                                if hasattr(self.win, "_set_btn_maximize_hover"):
                                    self.win._set_btn_maximize_hover(False)
                        if res is not None:
                            return True, res
                    elif msg.message == WM_NCMOUSEMOVE:
                        if msg.wParam == HTMAXBUTTON:
                            if not getattr(self.win, "_btn_maximize_hovered", False):
                                self.win._btn_maximize_hovered = True
                                if hasattr(self.win, "_set_btn_maximize_hover"):
                                    self.win._set_btn_maximize_hover(True)
                                self._track_leave()
                        else:
                            if getattr(self.win, "_btn_maximize_hovered", False):
                                self.win._btn_maximize_hovered = False
                                if hasattr(self.win, "_set_btn_maximize_hover"):
                                    self.win._set_btn_maximize_hover(False)
                    elif msg.message == WM_NCMOUSELEAVE:
                        self.win._btn_maximize_hovered = False
                        self.win._btn_maximize_pressed = False
                        if hasattr(self.win, "_set_btn_maximize_hover"):
                            self.win._set_btn_maximize_hover(False)
                        if hasattr(self.win, "_set_btn_maximize_pressed"):
                            self.win._set_btn_maximize_pressed(False)
                    elif msg.message in (WM_KILLFOCUS, WM_CAPTURECHANGED, WM_ACTIVATE):
                        if getattr(self.win, "_btn_maximize_pressed", False) or getattr(self.win, "_btn_maximize_hovered", False):
                            self.win._btn_maximize_hovered = False
                            self.win._btn_maximize_pressed = False
                            if hasattr(self.win, "_set_btn_maximize_hover"):
                                self.win._set_btn_maximize_hover(False)
                            if hasattr(self.win, "_set_btn_maximize_pressed"):
                                self.win._set_btn_maximize_pressed(False)
                    elif msg.message == WM_NCLBUTTONDOWN and msg.wParam == HTMAXBUTTON:
                        self.win._btn_maximize_pressed = True
                        if hasattr(self.win, "_set_btn_maximize_pressed"):
                            self.win._set_btn_maximize_pressed(True)
                        return True, 0
                    elif msg.message == WM_NCLBUTTONUP:
                        was_pressed = getattr(self.win, "_btn_maximize_pressed", False)
                        self.win._btn_maximize_pressed = False
                        if hasattr(self.win, "_set_btn_maximize_pressed"):
                            self.win._set_btn_maximize_pressed(False)
                        if was_pressed and msg.wParam == HTMAXBUTTON:
                            self.win._toggle_maximize()
                            return True, 0
                    elif msg.message == WM_NCLBUTTONDBLCLK and msg.wParam == HTCAPTION:
                        self.win._toggle_maximize()
                        return True, 0
            return False, 0


def is_windows_11() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 22000
    except Exception:
        return False


def get_maximized_overhang(hwnd: int):
    """
    Returns (left, top, right, bottom) physical-pixel overhang of a maximized window
    beyond its monitor work area (Windows parks the invisible resize border of a
    maximized WS_THICKFRAME window off-screen, typically 8px per edge). Returns
    (0, 0, 0, 0) when the window is not maximized or on any failure.
    """
    if sys.platform != "win32":
        return (0, 0, 0, 0)
    try:
        h = wintypes.HWND(hwnd)
        if not user32.IsZoomed(h):
            return (0, 0, 0, 0)
        win = RECT()
        if not user32.GetWindowRect(h, ctypes.byref(win)):
            return (0, 0, 0, 0)
        monitor = user32.MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST)
        if not monitor:
            return (0, 0, 0, 0)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return (0, 0, 0, 0)
        work = mi.rcWork
        return (
            max(0, work.left - win.left),
            max(0, work.top - win.top),
            max(0, win.right - work.right),
            max(0, win.bottom - work.bottom),
        )
    except Exception:
        return (0, 0, 0, 0)


def set_window_blur(hwnd: int, enabled: bool) -> bool:
    """
    Enables or disables the native DWM blur-behind (frosted glass) effect for a
    top-level window via SetWindowCompositionAttribute (Windows 10 1607+ / 11).
    The tint and opacity come from the widget's own RGBA stylesheet; DWM blurs
    whatever is behind the window's translucent pixels. Returns True on success.
    """
    if sys.platform != "win32":
        return False
    try:
        fn = getattr(user32, "SetWindowCompositionAttribute", None)
        if fn is None:
            return False
        accent = ACCENTPOLICY(ACCENT_ENABLE_BLURBEHIND if enabled else ACCENT_DISABLED, 0, 0, 0)
        data = WINDOWCOMPOSITIONATTRIBDATA(
            WCA_ACCENT_POLICY,
            ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p),
            ctypes.sizeof(accent),
        )
        return bool(fn(wintypes.HWND(hwnd), ctypes.byref(data)))
    except Exception:
        return False


def set_window_corner_preference(hwnd: int, is_maximized: bool) -> None:
    """Sets Windows 11 window corner preference: square when maximized, rounded when restored."""
    if sys.platform != "win32" or not is_windows_11():
        return
    try:
        pref = DWMWCP_DONOTROUND if is_maximized else DWMWCP_ROUND
        val = ctypes.c_int(pref)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(val),
            ctypes.sizeof(val)
        )
    except Exception:
        pass


def apply_native_window_frame(window: QWidget) -> None:
    """Enables Win32 native resizing borders, Aero Snap, and Windows 11 rounded corners."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())

        # Enable standard resizing frame, caption, minimize & maximize boxes
        style = user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_STYLE)
        user32.SetWindowLongW(
            ctypes.c_void_p(hwnd),
            GWL_STYLE,
            style | WS_THICKFRAME | WS_CAPTION | WS_MAXIMIZEBOX | WS_MINIMIZEBOX | WS_SYSMENU
        )

        # Windows 11 rounded corners
        if is_windows_11():
            val = ctypes.c_int(DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(val), ctypes.sizeof(val)
            )

        # Install native Win32 event filter
        if not getattr(window, "_disable_win32_filter_for_testing", False):
            if not hasattr(window, "_native_event_filter") or window._native_event_filter is None:
                window._native_event_filter = WinNativeEventFilter(window)
                window._native_event_filter.set_hwnd(hwnd)
                app = QApplication.instance()
                if app:
                    app.installNativeEventFilter(window._native_event_filter)

        # Trigger WM_NCCALCSIZE
        user32.SetWindowPos(ctypes.c_void_p(hwnd), 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)

        # Explicitly bind native icon to HWND for Windows Taskbar and Alt-Tab
        try:
            from pathlib import Path
            base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
            icon_ico = base_dir / "assets" / "icons" / "app_icon.ico"
            if not icon_ico.exists():
                icon_ico = Path("assets") / "icons" / "app_icon.ico"
            if icon_ico.exists():
                WM_SETICON = 0x0080
                ICON_SMALL = 0
                ICON_BIG = 1
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x00000010
                hicon_big = user32.LoadImageW(None, str(icon_ico.resolve()), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
                hicon_small = user32.LoadImageW(None, str(icon_ico.resolve()), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                if hicon_big:
                    user32.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, ICON_BIG, hicon_big)
                if hicon_small:
                    user32.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, ICON_SMALL, hicon_small)
        except Exception:
            pass
    except Exception:
        pass


def apply_dialog_rounded_corners(dialog: QWidget) -> None:
    """Applies Windows 11 rounded corners to modal dialogs."""
    if sys.platform != "win32":
        return
    try:
        if is_windows_11():
            hwnd = int(dialog.winId())
            val = ctypes.c_int(DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(val), ctypes.sizeof(val)
            )
    except Exception:
        pass
