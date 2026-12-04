"""Registered start/toggle hotkeys.

Registered hotkeys are consumed by Windows; the cycle triggers themselves are
never registered and are observed by the low-level keyboard hook instead.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from dataclasses import dataclass
from typing import Callable

from . import win32

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class HotkeyBinding:
    id: int
    vk: int
    scan: int
    mods: int
    label: str


class HotkeyThread:
    def __init__(self, bindings: list[HotkeyBinding], callback: Callable[[int], None]):
        self.bindings = [binding for binding in bindings if binding.vk]
        self.callback = callback
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self.errors: list[str] = []
        self._running = False

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._ready.clear()
        self.errors.clear()
        self._thread = threading.Thread(target=self._run, name="EVE-Sequencer-Hotkeys", daemon=True)
        self._thread.start()
        if not self._ready.wait(3):
            self.errors.append("hotkey thread did not start")
            return False
        return not self.errors

    def _run(self):
        self._thread_id = int(win32.kernel32.GetCurrentThreadId())
        registered: list[int] = []
        for binding in self.bindings:
            if win32.user32.RegisterHotKey(None, binding.id, binding.mods | win32.MOD_NOREPEAT, binding.vk):
                registered.append(binding.id)
            else:
                self.errors.append(f"{binding.label}: hotkey is already in use")
        self._ready.set()
        if not registered:
            return
        self._running = True
        msg = win32.wintypes.MSG()
        try:
            while self._running:
                result = win32.user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0 or result == -1:
                    break
                if msg.message == win32.WM_HOTKEY:
                    try:
                        self.callback(int(msg.wParam))
                    except Exception:
                        log.exception("Hotkey callback failed")
        finally:
            for hotkey_id in registered:
                win32.user32.UnregisterHotKey(None, hotkey_id)
            self._running = False

    def stop(self):
        self._running = False
        if self._thread_id:
            win32.user32.PostThreadMessageW(self._thread_id, win32.WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=2)
