"""Thin, dependency-free Win32/DWM/GDI bindings used by EVE Sequencer.

The module deliberately exposes only what the application needs: window
discovery, focus, the preview wall, keyboard observation and hotkeys.  It does
not send keyboard or mouse input to any game window.
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

HWND = wintypes.HWND
HDC = wintypes.HANDLE
HBRUSH = wintypes.HANDLE
HGDIOBJ = wintypes.HANDLE
HMONITOR = wintypes.HANDLE
HHOOK = wintypes.HANDLE
LRESULT = ctypes.c_ssize_t
WPARAM = wintypes.WPARAM
LPARAM = wintypes.LPARAM

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
LWA_COLORKEY = 0x00000001
LWA_ALPHA = 0x00000002
HTCLIENT = 1
HTTRANSPARENT = -1

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

MONITOR_DEFAULTTONEAREST = 2
MONITORINFOF_PRIMARY = 0x00000001

WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_HOTKEY = 0x0312
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C
WM_ERASEBKGND = 0x0014
WM_NCHITTEST = 0x0084
WM_MOUSEACTIVATE = 0x0021

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
LLKHF_INJECTED = 0x10
LLKHF_UP = 0x80
LLMHF_INJECTED = 0x01

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_ESCAPE = 0x1B

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

DWM_TNP_RECTDESTINATION = 0x00000001
DWM_TNP_RECTSOURCE = 0x00000002
DWM_TNP_OPACITY = 0x00000004
DWM_TNP_VISIBLE = 0x00000008
DWM_TNP_SOURCECLIENTAREAONLY = 0x00000010

TRANSPARENT = 1
DT_LEFT = 0x0000
DT_CENTER = 0x0001
DT_RIGHT = 0x0002
DT_VCENTER = 0x0004
DT_SINGLELINE = 0x0020
DT_END_ELLIPSIS = 0x8000


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class DWM_THUMBNAIL_PROPERTIES(ctypes.Structure):
    _fields_ = [
        ("dwFlags", wintypes.DWORD),
        ("rcDestination", RECT),
        ("rcSource", RECT),
        ("opacity", ctypes.c_ubyte),
        ("fVisible", wintypes.BOOL),
        ("fSourceClientAreaOnly", wintypes.BOOL),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HWND, LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HMONITOR, HDC, ctypes.POINTER(RECT), LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, WPARAM, LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)


def _proto(func, argtypes, restype):
    func.argtypes = argtypes
    func.restype = restype
    return func


_proto(user32.EnumWindows, [WNDENUMPROC, LPARAM], wintypes.BOOL)
_proto(user32.GetWindowThreadProcessId, [HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
_proto(user32.IsWindow, [HWND], wintypes.BOOL)
_proto(user32.IsWindowVisible, [HWND], wintypes.BOOL)
_proto(user32.IsIconic, [HWND], wintypes.BOOL)
_proto(user32.GetClassNameW, [HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
_proto(user32.GetWindowTextW, [HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
_proto(user32.GetWindowRect, [HWND, ctypes.POINTER(RECT)], wintypes.BOOL)
_proto(user32.GetClientRect, [HWND, ctypes.POINTER(RECT)], wintypes.BOOL)
_proto(user32.GetForegroundWindow, [], HWND)
_proto(user32.SetForegroundWindow, [HWND], wintypes.BOOL)
_proto(user32.BringWindowToTop, [HWND], wintypes.BOOL)
_proto(user32.SetFocus, [HWND], HWND)
_proto(user32.ShowWindow, [HWND, ctypes.c_int], wintypes.BOOL)
_proto(user32.SetWindowPos, [HWND, HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL)
_proto(user32.AttachThreadInput, [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL], wintypes.BOOL)
_proto(user32.InvalidateRect, [HWND, ctypes.POINTER(RECT), wintypes.BOOL], wintypes.BOOL)
_proto(user32.SetLayeredWindowAttributes, [HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD], wintypes.BOOL)
_proto(user32.RegisterHotKey, [HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT], wintypes.BOOL)
_proto(user32.UnregisterHotKey, [HWND, ctypes.c_int], wintypes.BOOL)
_proto(user32.SetWindowsHookExW, [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD], HHOOK)
_proto(user32.CallNextHookEx, [HHOOK, ctypes.c_int, WPARAM, LPARAM], LRESULT)
_proto(user32.UnhookWindowsHookEx, [HHOOK], wintypes.BOOL)
_proto(user32.GetAsyncKeyState, [ctypes.c_int], ctypes.c_short)
_proto(user32.GetKeyNameTextW, [ctypes.c_long, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
_proto(user32.RegisterClassExW, [ctypes.POINTER(WNDCLASSEXW)], wintypes.ATOM)
_proto(user32.UnregisterClassW, [wintypes.LPCWSTR, wintypes.HINSTANCE], wintypes.BOOL)
_proto(user32.CreateWindowExW, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID], HWND)
_proto(user32.DefWindowProcW, [HWND, wintypes.UINT, WPARAM, LPARAM], LRESULT)
_proto(user32.DestroyWindow, [HWND], wintypes.BOOL)
_proto(user32.GetMessageW, [ctypes.POINTER(wintypes.MSG), HWND, wintypes.UINT, wintypes.UINT], wintypes.BOOL)
_proto(user32.TranslateMessage, [ctypes.POINTER(wintypes.MSG)], wintypes.BOOL)
_proto(user32.DispatchMessageW, [ctypes.POINTER(wintypes.MSG)], LRESULT)
_proto(user32.PostQuitMessage, [ctypes.c_int], None)
_proto(user32.PostThreadMessageW, [wintypes.DWORD, wintypes.UINT, WPARAM, LPARAM], wintypes.BOOL)
_proto(user32.BeginPaint, [HWND, ctypes.POINTER(PAINTSTRUCT)], HDC)
_proto(user32.EndPaint, [HWND, ctypes.POINTER(PAINTSTRUCT)], wintypes.BOOL)
_proto(user32.MonitorFromWindow, [HWND, wintypes.DWORD], HMONITOR)
_proto(user32.MonitorFromPoint, [POINT, wintypes.DWORD], HMONITOR)
_proto(user32.GetMonitorInfoW, [HMONITOR, ctypes.POINTER(MONITORINFO)], wintypes.BOOL)
_proto(user32.EnumDisplayMonitors, [HDC, ctypes.POINTER(RECT), MONITORENUMPROC, LPARAM], wintypes.BOOL)
_proto(user32.LoadCursorW, [wintypes.HINSTANCE, ctypes.c_void_p], wintypes.HANDLE)
_proto(user32.GetCursorPos, [ctypes.POINTER(POINT)], wintypes.BOOL)
_switch_to_this_window = getattr(user32, "SwitchToThisWindow", None)
if _switch_to_this_window is not None:
    _switch_to_this_window.argtypes = [HWND, wintypes.BOOL]
    _switch_to_this_window.restype = None

_proto(kernel32.GetModuleHandleW, [wintypes.LPCWSTR], wintypes.HINSTANCE)
_proto(kernel32.GetCurrentThreadId, [], wintypes.DWORD)
_proto(kernel32.GetLastError, [], wintypes.DWORD)

_proto(dwmapi.DwmRegisterThumbnail, [HWND, HWND, ctypes.POINTER(ctypes.c_void_p)], ctypes.c_long)
_proto(dwmapi.DwmUnregisterThumbnail, [ctypes.c_void_p], ctypes.c_long)
_proto(dwmapi.DwmUpdateThumbnailProperties, [ctypes.c_void_p, ctypes.POINTER(DWM_THUMBNAIL_PROPERTIES)], ctypes.c_long)

_proto(gdi32.CreateSolidBrush, [wintypes.COLORREF], HBRUSH)
_proto(gdi32.DeleteObject, [HGDIOBJ], wintypes.BOOL)
_proto(user32.FillRect, [HDC, ctypes.POINTER(RECT), HBRUSH], ctypes.c_int)
_proto(user32.FrameRect, [HDC, ctypes.POINTER(RECT), HBRUSH], ctypes.c_int)
_proto(gdi32.SetBkMode, [HDC, ctypes.c_int], ctypes.c_int)
_proto(gdi32.SetTextColor, [HDC, wintypes.COLORREF], wintypes.COLORREF)
_proto(gdi32.SelectObject, [HDC, HGDIOBJ], HGDIOBJ)
_proto(gdi32.CreateFontW, [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                           wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                           wintypes.LPCWSTR], wintypes.HANDLE)
_proto(user32.DrawTextW, [HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(RECT), wintypes.UINT], ctypes.c_int)


def rgb(r: int, g: int, b: int) -> int:
    return r | (g << 8) | (b << 16)


def get_last_error_message() -> str:
    return f"Win32 error {kernel32.GetLastError()}"


def _thread_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    return int(user32.GetWindowThreadProcessId(HWND(hwnd), ctypes.byref(pid)))


def get_window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(HWND(hwnd), buf, len(buf))
    return buf.value


def get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(HWND(hwnd), buf, len(buf))
    return buf.value


def get_window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = RECT()
    if not user32.GetWindowRect(HWND(hwnd), ctypes.byref(r)):
        return (0, 0, 0, 0)
    return (r.left, r.top, r.right, r.bottom)


def get_client_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = RECT()
    if not user32.GetClientRect(HWND(hwnd), ctypes.byref(r)):
        return (0, 0, 0, 0)
    return (r.left, r.top, r.right, r.bottom)


def is_window(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindow(HWND(hwnd)))


def is_window_visible(hwnd: int) -> bool:
    return is_window(hwnd) and bool(user32.IsWindowVisible(HWND(hwnd)))


def is_iconic(hwnd: int) -> bool:
    return is_window(hwnd) and bool(user32.IsIconic(HWND(hwnd)))


def get_foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0)


def find_client_window(pid: int) -> int:
    """Find the visible top-level ``trinityWindow`` owned by ``pid``."""
    return find_client_windows().get(pid, 0)


def find_client_windows() -> dict[int, int]:
    """One EnumWindows pass: map PID -> visible top-level trinityWindow."""
    result: dict[int, int] = {}

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid_out = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
        if not pid_out.value:
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, len(cls))
        if cls.value == "trinityWindow":
            result[int(pid_out.value)] = int(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return result



def enum_windows() -> list[int]:
    result: list[int] = []

    def callback(hwnd, _lparam):
        result.append(int(hwnd))
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return result


def focus_window(hwnd: int, fast: bool = False) -> bool:
    """Bring a window to the foreground without sending input or moving it."""
    if not is_window(hwnd):
        return False
    if is_iconic(hwnd):
        user32.ShowWindow(HWND(hwnd), SW_RESTORE)
    if get_foreground_window() == hwnd:
        return True

    # SwitchToThisWindow is asynchronous: it returns immediately and Windows
    # performs the activation a few milliseconds later.  SetForegroundWindow
    # can block for ~500 ms on DWM-composited EVE clients, so try this first.
    if _switch_to_this_window is not None:
        try:
            _switch_to_this_window(HWND(hwnd), True)
            deadline = time.perf_counter() + (0.02 if fast else 0.08)
            while time.perf_counter() < deadline:
                if get_foreground_window() == hwnd:
                    return True
                time.sleep(0.002)
        except Exception:
            log.debug("SwitchToThisWindow failed", exc_info=True)

    # Fast fallback: attach, raise without resizing/moving, and set focus.
    # SetFocus is effectively instant on EVE once the input queues are attached.
    target_thread = _thread_id(hwnd)
    foreground = get_foreground_window()
    foreground_thread = _thread_id(foreground) if foreground else 0
    current_thread = int(kernel32.GetCurrentThreadId())
    attached: list[int] = []
    switched = False
    try:
        for tid in (foreground_thread, target_thread):
            if tid and tid != current_thread and tid not in attached:
                if user32.AttachThreadInput(current_thread, tid, True):
                    attached.append(tid)
        user32.SetWindowPos(HWND(hwnd), HWND(0), 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        user32.SetFocus(HWND(hwnd))
        if get_foreground_window() == hwnd:
            return True
        switched = bool(user32.SetForegroundWindow(HWND(hwnd)))
    finally:
        for tid in attached:
            user32.AttachThreadInput(current_thread, tid, False)

    if switched:
        return True
    time.sleep(0.001 if fast else 0.005)
    if get_foreground_window() == hwnd:
        return True

    # Last-resort fallback for foreground-lock cases.
    if _switch_to_this_window is not None:
        try:
            _switch_to_this_window(HWND(hwnd), True)
            time.sleep(0.005 if fast else 0.02)
        except Exception:
            log.debug("SwitchToThisWindow fallback failed", exc_info=True)
    return get_foreground_window() == hwnd


@dataclass(frozen=True)
class Monitor:
    handle: int
    rect: tuple[int, int, int, int]
    work: tuple[int, int, int, int]
    primary: bool

    @property
    def width(self) -> int:
        return self.rect[2] - self.rect[0]

    @property
    def height(self) -> int:
        return self.rect[3] - self.rect[1]


def get_monitors() -> list[Monitor]:
    monitors: list[Monitor] = []

    def callback(hmonitor, _hdc, _rect, _lparam):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            monitors.append(Monitor(
                handle=int(hmonitor or 0),
                rect=(info.rcMonitor.left, info.rcMonitor.top, info.rcMonitor.right, info.rcMonitor.bottom),
                work=(info.rcWork.left, info.rcWork.top, info.rcWork.right, info.rcWork.bottom),
                primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
            ))
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(callback), 0)
    # Primary first, then left/top order; this makes "monitor 1/2/3" stable.
    monitors.sort(key=lambda m: (not m.primary, m.rect[0], m.rect[1]))
    return monitors


def monitor_for_window(hwnd: int, monitors: list[Monitor] | None = None) -> int:
    """1-based monitor index for a window, or 0 when unknown."""
    monitors = monitors if monitors is not None else get_monitors()
    if not monitors or not hwnd:
        return 0
    handle = int(user32.MonitorFromWindow(HWND(hwnd), MONITOR_DEFAULTTONEAREST) or 0)
    for index, monitor in enumerate(monitors, start=1):
        if monitor.handle == handle:
            return index
    return 1


def get_monitor(index: int) -> Monitor:
    monitors = get_monitors()
    if not monitors:
        return Monitor(0, (0, 0, 1920, 1080), (0, 0, 1920, 1080), True)
    if 1 <= index <= len(monitors):
        return monitors[index - 1]
    return monitors[0]


def mods_down() -> int:
    mods = 0
    if int(user32.GetAsyncKeyState(VK_CONTROL)) & 0x8000:
        mods |= MOD_CONTROL
    if int(user32.GetAsyncKeyState(VK_MENU)) & 0x8000:
        mods |= MOD_ALT
    if int(user32.GetAsyncKeyState(VK_SHIFT)) & 0x8000:
        mods |= MOD_SHIFT
    if (int(user32.GetAsyncKeyState(VK_LWIN)) | int(user32.GetAsyncKeyState(VK_RWIN))) & 0x8000:
        mods |= MOD_WIN
    return mods


def get_key_name(vk: int, scan: int = 0) -> str:
    if vk == VK_ESCAPE:
        return "Esc"
    buf = ctypes.create_unicode_buffer(64)
    lparam = (scan & 0xFF) << 16
    if lparam and user32.GetKeyNameTextW(lparam, buf, len(buf)):
        return buf.value
    if 0x30 <= vk <= 0x5A:
        return chr(vk).upper()
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    names = {VK_CONTROL: "Ctrl", VK_MENU: "Alt", VK_SHIFT: "Shift", 0x20: "Space", 0x0D: "Enter", 0x09: "Tab"}
    return names.get(vk, f"VK {vk:02X}")


def mods_label(mods: int) -> str:
    parts = []
    if mods & MOD_CONTROL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    if mods & MOD_WIN:
        parts.append("Win")
    return "+".join(parts)


def binding_label(vk: int, scan: int, mods: int) -> str:
    if not vk:
        return ""
    prefix = mods_label(mods)
    key = get_key_name(vk, scan)
    return f"{prefix}+{key}" if prefix else key


@dataclass(frozen=True)
class KeyEvent:
    vk: int
    scan: int
    mods: int
    is_up: bool
    injected: bool = False
    foreground: int = 0


@dataclass(frozen=True)
class MouseEvent:
    button: int  # 1 left, 2 right, 3 middle
    is_up: bool
    injected: bool = False
    foreground: int = 0


class MouseHook:
    """Low-level mouse-button hook; movement is ignored."""

    def __init__(self, callback: Callable[[MouseEvent], bool | None]):
        self._callback = callback
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook = HHOOK()
        self._ready = threading.Event()
        self._error: str | None = None
        self._running = False
        self._proc = HOOKPROC(self._hook_proc)

    def _hook_proc(self, n_code, w_param, l_param):
        if n_code == 0:
            try:
                button = {
                    WM_LBUTTONDOWN: (1, False), WM_LBUTTONUP: (1, True),
                    WM_RBUTTONDOWN: (2, False), WM_RBUTTONUP: (2, True),
                    WM_MBUTTONDOWN: (3, False), WM_MBUTTONUP: (3, True),
                }.get(w_param)
                if button is None and w_param in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                    info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    xbutton = (int(info.mouseData) >> 16) & 0xFFFF
                    button = (4 if xbutton == 1 else 5, w_param == WM_XBUTTONUP)
                if button is not None:
                    info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    injected = bool(info.flags & LLMHF_INJECTED)
                    if not injected:
                        foreground = int(user32.GetForegroundWindow() or 0)
                        suppressed = self._callback(MouseEvent(button[0], button[1], injected, foreground))
                        if suppressed:
                            return 1
            except Exception:
                log.exception("Mouse hook callback failed")
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._thread = threading.Thread(target=self._run, name="EVE-Sequencer-Mouse", daemon=True)
        self._thread.start()
        if not self._ready.wait(3):
            self._error = "mouse hook did not start"
            return False
        return self._error is None

    def _run(self):
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self._error = f"SetWindowsHookEx failed: {get_last_error_message()}"
            self._ready.set()
            return
        self._running = True
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while self._running:
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0 or result == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = HHOOK()
            self._running = False

    def stop(self):
        self._running = False
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=2)
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = HHOOK()


class KeyboardHook:
    """Low-level keyboard hook.  It can optionally swallow selected events."""

    def __init__(self, callback: Callable[[KeyEvent], bool | None]):
        self._callback = callback
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook = HHOOK()
        self._ready = threading.Event()
        self._error: str | None = None
        self._running = False
        self._proc = HOOKPROC(self._hook_proc)

    def _hook_proc(self, n_code, w_param, l_param):
        if n_code == 0:
            try:
                kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                is_up = w_param in (WM_KEYUP, WM_SYSKEYUP)
                injected = bool(kb.flags & LLKHF_INJECTED)
                if not injected:
                    foreground = int(user32.GetForegroundWindow() or 0)
                    suppressed = self._callback(KeyEvent(
                        int(kb.vkCode), int(kb.scanCode), mods_down(), is_up, injected, foreground))
                    if suppressed:
                        return 1
            except Exception:
                log.exception("Keyboard hook callback failed")
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._thread = threading.Thread(target=self._run, name="EVE-Sequencer-Keyboard", daemon=True)
        self._thread.start()
        if not self._ready.wait(3):
            self._error = "keyboard hook did not start"
            return False
        return self._error is None

    def _run(self):
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self._error = f"SetWindowsHookEx failed: {get_last_error_message()}"
            self._ready.set()
            return
        self._running = True
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while self._running:
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0 or result == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = HHOOK()
            self._running = False

    def stop(self):
        self._running = False
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=2)
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = HHOOK()


def register_class(instance, class_name: str, wnd_proc: WNDPROC, cursor=None) -> bool:
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = 0
    wc.lpfnWndProc = ctypes.cast(wnd_proc, ctypes.c_void_p)
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = instance
    wc.hIcon = 0
    wc.hCursor = cursor or user32.LoadCursorW(None, ctypes.c_void_p(32512))
    wc.hbrBackground = 0
    wc.lpszMenuName = None
    wc.lpszClassName = class_name
    wc.hIconSm = 0
    atom = user32.RegisterClassExW(ctypes.byref(wc))
    return bool(atom)


def create_window(ex_style: int, class_name: str, title: str, style: int,
                  x: int, y: int, width: int, height: int, instance) -> int:
    return int(user32.CreateWindowExW(
        ex_style, class_name, title, style,
        x, y, width, height,
        None, None, instance, None,
    ) or 0)


def message_loop():
    msg = wintypes.MSG()
    while True:
        result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
        if result == 0 or result == -1:
            break
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def set_window_pos(hwnd: int, x: int, y: int, width: int, height: int, flags: int) -> bool:
    return bool(user32.SetWindowPos(HWND(hwnd), HWND(-1), x, y, width, height, flags))


def invalidate(hwnd: int):
    if hwnd:
        user32.InvalidateRect(HWND(hwnd), None, False)


def destroy_window(hwnd: int):
    if hwnd:
        user32.DestroyWindow(HWND(hwnd))


def show_window(hwnd: int, command: int):
    if hwnd:
        user32.ShowWindow(HWND(hwnd), command)


def fill_rect(hdc, rect: RECT, color: int):
    brush = gdi32.CreateSolidBrush(color)
    if brush:
        user32.FillRect(hdc, ctypes.byref(rect), brush)
        gdi32.DeleteObject(brush)


def frame_rect(hdc, rect: RECT, color: int, width: int = 2):
    for offset in range(max(1, width)):
        brush = gdi32.CreateSolidBrush(color)
        if brush:
            r = RECT(rect.left + offset, rect.top + offset, rect.right - offset, rect.bottom - offset)
            user32.FrameRect(hdc, ctypes.byref(r), brush)
            gdi32.DeleteObject(brush)


def draw_text(hdc, text: str, rect: RECT, color: int, font_size: int = 18,
              flags: int = DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS, font=None):
    gdi32.SetBkMode(hdc, TRANSPARENT)
    gdi32.SetTextColor(hdc, color)
    created = font is None
    if created:
        font = gdi32.CreateFontW(-font_size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI")
    old = gdi32.SelectObject(hdc, font) if font else None
    try:
        user32.DrawTextW(hdc, text, -1, ctypes.byref(rect), flags)
    finally:
        if old:
            gdi32.SelectObject(hdc, old)
        if created and font:
            gdi32.DeleteObject(font)


def create_font(size: int, weight: int = 400) -> int:
    return int(gdi32.CreateFontW(-max(8, size), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI") or 0)


def delete_object(obj) -> None:
    if obj:
        gdi32.DeleteObject(obj)



