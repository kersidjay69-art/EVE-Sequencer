"""Native DWM preview wall.

The wall is a borderless, non-activating topmost window.  EVE clients keep
rendering; DWM composes live thumbnails into the wall cells.  Nothing is sent
to the game and no game window is moved or resized.

The cells have no header band and no per-cell border: labels are drawn as a
transparent overlay over the live thumbnail, so the whole cell is usable.
"""

from __future__ import annotations

import ctypes
import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

from . import win32
from .i18n import translate

log = logging.getLogger(__name__)

WALL_CLASS = "EveSequencerWall"
OVERLAY_CLASS = "EveSequencerWallLabels"
SRC_W = 3440
SRC_H = 1440
LABEL_H = 0
DEFAULT_GAP = 2
WALL_DRAG_HOLD_SECONDS = 2.0
BG = win32.rgb(10, 12, 16)
CELL_BG = win32.rgb(20, 23, 29)
ACTIVE = win32.rgb(70, 170, 255)
TEXT = win32.rgb(230, 235, 242)
DIM = win32.rgb(150, 158, 170)
SHADOW = win32.rgb(0, 0, 0)
KEY_COLOR = win32.rgb(255, 0, 255)


@dataclass(frozen=True)
class WallClient:
    profile: str
    label: str
    hwnd: int
    title: str = ""
    iconic: bool = False
    name: str = ""


@dataclass(frozen=True)
class WallState:
    clients: tuple[WallClient, ...] = ()
    on_screen: str | None = None
    cycle_running: bool = False
    labels: bool = True
    badge: bool = True
    gap: int = DEFAULT_GAP
    language: str = "en"


@dataclass(frozen=True)
class Cell:
    profile: str
    label: str
    hwnd: int
    iconic: bool
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass
class _Thumb:
    thumb: ctypes.c_void_p
    hwnd: int
    rect: tuple[int, int, int, int]
    visible: bool = True


def compute_grid(count: int, width: int, height: int, gap: int = DEFAULT_GAP,
                 label_height: int = LABEL_H) -> tuple[int, int, list[tuple[int, int, int, int]]]:
    """Choose the grid that gives the largest readable thumbnail cells."""
    if count <= 0 or width <= 0 or height <= 0:
        return 0, 0, []
    best: tuple[float, int, int, float, float] | None = None
    for cols in range(1, count + 1):
        rows = math.ceil(count / cols)
        cell_w = (width - gap * (cols + 1)) / cols
        cell_h = (height - gap * (rows + 1)) / rows
        if cell_w <= 80 or cell_h <= label_height + 40:
            continue
        thumb_h = cell_h - label_height
        scale = min(cell_w / SRC_W, thumb_h / SRC_H)
        empty = cols * rows - count
        score = scale - empty * 0.02
        if best is None or score > best[0]:
            best = (score, cols, rows, cell_w, cell_h)
    if best is None:
        return 0, 0, []
    _, cols, rows, cell_w, cell_h = best
    cells: list[tuple[int, int, int, int]] = []
    for index in range(count):
        row, col = divmod(index, cols)
        left = round(gap + col * (cell_w + gap))
        top = round(gap + row * (cell_h + gap))
        cells.append((left, top, left + round(cell_w), top + round(cell_h)))
    return cols, rows, cells


class WallThread:
    def __init__(self, monitor: int, gap: int, labels: bool, badge: bool,
                 on_click: Callable[[str], None] | None = None,
                 on_reorder: Callable[[str, str], None] | None = None):
        self.monitor = monitor
        self._state = WallState(gap=gap, labels=labels, badge=badge)
        self._lock = threading.Lock()
        self._on_click = on_click
        self._on_reorder = on_reorder
        self._drag_source: str | None = None
        self._drag_start: tuple[int, int] | None = None
        self._drag_started_at = 0.0
        self._dragging = False
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._hwnd = 0
        self._overlay_hwnd = 0
        self._cells: list[Cell] = []
        self._thumbnails: dict[str, _Thumb] = {}
        self._error: str | None = None
        self._visible = True
        self._font_label = 0
        self._font_badge = 0
        self._font_placeholder = 0
        self._wndproc = win32.WNDPROC(self._wnd_proc)
        self._overlay_wndproc = win32.WNDPROC(self._overlay_proc)

    @property
    def hwnd(self) -> int:
        return self._hwnd

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._thread = threading.Thread(target=self._run, name="EVE-Sequencer-Wall", daemon=True)
        self._thread.start()
        if not self._ready.wait(4):
            self._error = "wall window did not start"
            return False
        return self._error is None

    def set_state(self, state: WallState):
        with self._lock:
            if state == self._state:
                return
            self._state = state
        if self._hwnd:
            win32.invalidate(self._hwnd)
        if self._overlay_hwnd:
            win32.invalidate(self._overlay_hwnd)

    def configure(self, monitor: int, gap: int, labels: bool, badge: bool):
        with self._lock:
            new_state = WallState(
                clients=self._state.clients,
                on_screen=self._state.on_screen,
                cycle_running=self._state.cycle_running,
                labels=labels,
                badge=badge,
                gap=gap,
                language=self._state.language,
            )
            changed = new_state != self._state or monitor != self.monitor
            self.monitor = monitor
            self._state = new_state
        if self._hwnd and changed:
            mon = win32.get_monitor(monitor)
            x, y, right, bottom = mon.work
            flags = win32.SWP_NOZORDER | win32.SWP_NOACTIVATE
            win32.set_window_pos(self._hwnd, x, y, right - x, bottom - y, flags)
            if self._overlay_hwnd:
                win32.set_window_pos(self._overlay_hwnd, x, y, right - x, bottom - y, flags)
            win32.invalidate(self._hwnd)
            if self._overlay_hwnd:
                win32.invalidate(self._overlay_hwnd)

    def set_visible(self, visible: bool):
        if self._visible == visible and self._hwnd:
            return
        self._visible = visible
        if self._hwnd:
            win32.show_window(self._hwnd, win32.SW_SHOWNOACTIVATE if visible else win32.SW_HIDE)
            if self._overlay_hwnd:
                win32.show_window(self._overlay_hwnd, win32.SW_SHOWNOACTIVATE if visible else win32.SW_HIDE)
            if visible:
                win32.invalidate(self._hwnd)
                if self._overlay_hwnd:
                    win32.invalidate(self._overlay_hwnd)

    def stop(self):
        if self._thread_id:
            win32.user32.PostThreadMessageW(self._thread_id, win32.WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        self._thread_id = int(win32.kernel32.GetCurrentThreadId())
        instance = win32.kernel32.GetModuleHandleW(None)
        if not win32.register_class(instance, WALL_CLASS, self._wndproc):
            err = ctypes.get_last_error()
            if err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                self._error = f"RegisterClassEx failed: {err}"
                self._ready.set()
                return
        monitor = win32.get_monitor(self.monitor)
        x, y, right, bottom = monitor.work
        hwnd = win32.create_window(
            win32.WS_EX_TOPMOST | win32.WS_EX_TOOLWINDOW | win32.WS_EX_NOACTIVATE,
            WALL_CLASS, "EVE Sequencer Wall", win32.WS_POPUP,
            x, y, max(200, right - x), max(100, bottom - y), instance,
        )
        if not hwnd:
            self._error = f"CreateWindowEx failed: {ctypes.get_last_error()}"
            self._ready.set()
            return
        self._hwnd = hwnd
        self._font_label = win32.create_font(18, 600)
        self._font_badge = win32.create_font(15, 700)
        self._font_placeholder = win32.create_font(16, 400)
        # Labels are drawn in a separate click-through layered window above the
        # DWM thumbnails.  GDI text in the wall itself would be covered by DWM.
        if win32.register_class(instance, OVERLAY_CLASS, self._overlay_wndproc):
            overlay = win32.create_window(
                win32.WS_EX_TOPMOST | win32.WS_EX_TOOLWINDOW | win32.WS_EX_NOACTIVATE |
                win32.WS_EX_LAYERED | win32.WS_EX_TRANSPARENT,
                OVERLAY_CLASS, "EVE Sequencer Wall Labels", win32.WS_POPUP,
                x, y, max(200, right - x), max(100, bottom - y), instance,
            )
            if overlay:
                self._overlay_hwnd = overlay
                win32.user32.SetLayeredWindowAttributes(overlay, KEY_COLOR, 0, win32.LWA_COLORKEY)
                win32.set_window_pos(overlay, x, y, max(200, right - x), max(100, bottom - y),
                                     win32.SWP_NOACTIVATE | win32.SWP_SHOWWINDOW)
                win32.show_window(overlay, win32.SW_SHOWNOACTIVATE if self._visible else win32.SW_HIDE)
        win32.show_window(hwnd, win32.SW_SHOWNOACTIVATE if self._visible else win32.SW_HIDE)
        win32.invalidate(hwnd)
        if self._overlay_hwnd:
            win32.invalidate(self._overlay_hwnd)
        self._ready.set()
        try:
            win32.message_loop()
        finally:
            for item in self._thumbnails.values():
                win32.dwmapi.DwmUnregisterThumbnail(item.thumb)
            self._thumbnails.clear()
            for font in (self._font_label, self._font_badge, self._font_placeholder):
                win32.delete_object(font)
            self._font_label = self._font_badge = self._font_placeholder = 0
            if self._overlay_hwnd:
                win32.destroy_window(self._overlay_hwnd)
                self._overlay_hwnd = 0
            win32.destroy_window(hwnd)
            self._hwnd = 0
            try:
                win32.user32.UnregisterClassW(OVERLAY_CLASS, instance)
            except Exception:
                pass
            try:
                win32.user32.UnregisterClassW(WALL_CLASS, instance)
            except Exception:
                pass

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == win32.WM_PAINT:
                self._paint(hwnd)
                return 0
            if msg == win32.WM_ERASEBKGND:
                return 1
            if msg == win32.WM_LBUTTONDOWN:
                x = ctypes.c_short(lparam & 0xFFFF).value
                y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                self._begin_drag(x, y)
                return 0
            if msg == win32.WM_MOUSEMOVE:
                x = ctypes.c_short(lparam & 0xFFFF).value
                y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                self._drag_move(x, y)
                return 0
            if msg == win32.WM_LBUTTONUP:
                x = ctypes.c_short(lparam & 0xFFFF).value
                y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                self._end_drag(x, y)
                return 0
            if msg == win32.WM_CLOSE:
                win32.destroy_window(hwnd)
                return 0
            if msg == win32.WM_DESTROY:
                win32.user32.PostQuitMessage(0)
                return 0
            if msg == win32.WM_NCHITTEST:
                return 1  # HTCLIENT
        except Exception:
            log.exception("Wall window procedure failed")
        return win32.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _cell_at(self, x: int, y: int) -> Cell | None:
        for cell in self._cells:
            if cell.left <= x <= cell.right and cell.top <= y <= cell.bottom:
                return cell
        return None

    def _begin_drag(self, x: int, y: int):
        with self._lock:
            if self._state.cycle_running:
                return
        cell = self._cell_at(x, y)
        if cell is None:
            return
        self._drag_source = cell.profile
        self._drag_start = (x, y)
        self._drag_started_at = time.monotonic()
        self._dragging = False
        win32.user32.SetCapture(self._hwnd)

    def _drag_move(self, x: int, y: int):
        if self._drag_source is None or self._drag_start is None:
            return
        if not self._dragging:
            if time.monotonic() - self._drag_started_at < WALL_DRAG_HOLD_SECONDS:
                return
            dx = x - self._drag_start[0]
            dy = y - self._drag_start[1]
            if dx * dx + dy * dy >= 64:
                self._dragging = True

    def _end_drag(self, x: int, y: int):
        source = self._drag_source
        dragging = self._dragging
        self._drag_source = None
        self._drag_start = None
        self._drag_started_at = 0.0
        self._dragging = False
        if source is None:
            return
        win32.user32.ReleaseCapture()
        if not dragging:
            self._click(x, y)
            return
        target = self._cell_at(x, y)
        if target is not None and target.profile != source and self._on_reorder:
            self._on_reorder(source, target.profile)

    def _click(self, x: int, y: int):
        with self._lock:
            state = self._state
        if state.cycle_running:
            return
        for cell in self._cells:
            if cell.left <= x <= cell.right and cell.top <= y <= cell.bottom:
                if self._on_click:
                    self._on_click(cell.profile)
                return

    def _paint(self, hwnd):
        ps = win32.PAINTSTRUCT()
        hdc = win32.user32.BeginPaint(hwnd, ctypes.byref(ps))
        try:
            width, height = self._client_size(hwnd)
            win32.fill_rect(hdc, win32.RECT(0, 0, width, height), BG)
            with self._lock:
                state = self._state
            if not state.clients:
                self._prune_thumbnails(set())
                self._cells = []
                win32.draw_text(hdc, translate(state.language, "No EVE clients running"),
                                win32.RECT(0, 0, width, height),
                                DIM, font=self._font_placeholder,
                                flags=win32.DT_CENTER | win32.DT_VCENTER | win32.DT_SINGLELINE)
                return
            _cols, _rows, rects = compute_grid(len(state.clients), width, height, state.gap, LABEL_H)
            if not rects:
                return
            self._cells = []
            for client, (left, top, right, bottom) in zip(state.clients, rects):
                cell_rect = (left, top, right, bottom)
                valid = bool(client.hwnd) and win32.is_window(client.hwnd) and not client.iconic
                if valid:
                    self._ensure_thumbnail(client, cell_rect)
                else:
                    self._hide_thumbnail(client.profile)
                    win32.fill_rect(hdc, win32.RECT(*cell_rect), CELL_BG)
                    text = translate(state.language, "minimized" if client.iconic else "no window")
                    win32.draw_text(hdc, text, win32.RECT(*cell_rect), DIM,
                                    font=self._font_placeholder,
                                    flags=win32.DT_CENTER | win32.DT_VCENTER | win32.DT_SINGLELINE)
                self._cells.append(Cell(client.profile, client.label, client.hwnd, client.iconic,
                                        left, top, right, bottom))
            self._prune_thumbnails({client.profile for client in state.clients})
        finally:
            win32.user32.EndPaint(hwnd, ctypes.byref(ps))

    def _overlay_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == win32.WM_PAINT:
                self._paint_overlay(hwnd)
                return 0
            if msg == win32.WM_ERASEBKGND:
                return 1
            if msg == win32.WM_NCHITTEST:
                return win32.HTTRANSPARENT
            if msg == win32.WM_CLOSE:
                win32.destroy_window(hwnd)
                return 0
        except Exception:
            log.exception("Wall label overlay failed")
        return win32.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _paint_overlay(self, hwnd):
        ps = win32.PAINTSTRUCT()
        hdc = win32.user32.BeginPaint(hwnd, ctypes.byref(ps))
        try:
            width, height = self._client_size(hwnd)
            win32.fill_rect(hdc, win32.RECT(0, 0, width, height), KEY_COLOR)
            with self._lock:
                state = self._state
            if not state.clients:
                return
            _cols, _rows, rects = compute_grid(len(state.clients), width, height, state.gap, LABEL_H)
            for client, (left, top, right, bottom) in zip(state.clients, rects):
                active = state.on_screen == client.profile
                if state.labels:
                    label = client.name or client.label or client.profile
                    self._overlay_text(hdc, label,
                                       win32.RECT(left + 9, top + 4, right - 9, top + 26),
                                       ACTIVE if active else TEXT, self._font_label,
                                       win32.DT_LEFT | win32.DT_VCENTER | win32.DT_SINGLELINE | win32.DT_END_ELLIPSIS)
                if active and state.badge:
                    self._overlay_text(hdc, "ON SCREEN",
                                       win32.RECT(left + 9, top + 4, right - 9, top + 26),
                                       ACTIVE, self._font_badge,
                                       win32.DT_RIGHT | win32.DT_VCENTER | win32.DT_SINGLELINE)
        finally:
            win32.user32.EndPaint(hwnd, ctypes.byref(ps))

    def _client_size(self, hwnd) -> tuple[int, int]:
        left, top, right, bottom = win32.get_client_rect(hwnd)
        return max(1, right - left), max(1, bottom - top)

    def _overlay_text(self, hdc, text: str, rect: win32.RECT, color: int, font: int, flags: int):
        shadow = win32.RECT(rect.left + 1, rect.top + 1, rect.right + 1, rect.bottom + 1)
        win32.draw_text(hdc, text, shadow, SHADOW, font=font, flags=flags)
        win32.draw_text(hdc, text, rect, color, font=font, flags=flags)

    def _ensure_thumbnail(self, client: WallClient, rect: tuple[int, int, int, int]):
        existing = self._thumbnails.get(client.profile)
        if existing and existing.hwnd == client.hwnd:
            if existing.rect != rect or not existing.visible:
                self._update_thumbnail(existing.thumb, rect, True)
                existing.rect = rect
                existing.visible = True
            return
        if existing:
            win32.dwmapi.DwmUnregisterThumbnail(existing.thumb)
        thumb = ctypes.c_void_p()
        result = win32.dwmapi.DwmRegisterThumbnail(
            win32.HWND(self._hwnd), win32.HWND(client.hwnd), ctypes.byref(thumb))
        if result != 0:
            log.debug("DwmRegisterThumbnail failed for %s: 0x%08x", client.profile, result)
            return
        self._update_thumbnail(thumb, rect, True)
        self._thumbnails[client.profile] = _Thumb(thumb, client.hwnd, rect, True)

    def _update_thumbnail(self, thumb: ctypes.c_void_p, rect: tuple[int, int, int, int], visible: bool):
        props = win32.DWM_THUMBNAIL_PROPERTIES()
        props.dwFlags = (win32.DWM_TNP_RECTDESTINATION | win32.DWM_TNP_VISIBLE |
                         win32.DWM_TNP_OPACITY | win32.DWM_TNP_SOURCECLIENTAREAONLY)
        props.rcDestination = win32.RECT(*rect)
        props.opacity = 255
        props.fVisible = 1 if visible else 0
        props.fSourceClientAreaOnly = 1
        win32.dwmapi.DwmUpdateThumbnailProperties(thumb, ctypes.byref(props))

    def _hide_thumbnail(self, profile: str):
        existing = self._thumbnails.get(profile)
        if existing and existing.visible:
            self._update_thumbnail(existing.thumb, existing.rect, False)
            existing.visible = False

    def _prune_thumbnails(self, profiles: set[str]):
        for profile in list(self._thumbnails):
            if profile not in profiles:
                item = self._thumbnails.pop(profile)
                win32.dwmapi.DwmUnregisterThumbnail(item.thumb)
