"""Focus sequencer state machine.

The sequencer never sends input.  It only observes key-up events and calls a
focus callback supplied by the application.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from . import win32
from .config import Config, Cycle, KeyBinding

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SequencerEvent:
    kind: str
    message: str
    state: str
    profile: str | None = None


@dataclass
class SequencerStatus:
    state: str
    cycle_name: str | None
    step: int
    total: int
    current_profile: str | None
    pending_triggers: list[str] = field(default_factory=list)


class Sequencer:
    IDLE = "IDLE"
    FOCUSING = "FOCUSING"
    WAITING = "WAITING"
    COOLDOWN = "COOLDOWN"
    FINISHING = "FINISHING"

    def __init__(self, config: Config, focus: Callable[[str], bool],
                 on_event: Callable[[SequencerEvent], None] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.config = config
        self.focus = focus
        self.on_event = on_event
        self.clock = clock
        self.clients: dict[str, Any] = {}
        self.state = self.IDLE
        self.cycle: Cycle | None = None
        self.windows: list[str] = []
        self.index = 0
        self.pending: list[KeyBinding] = []
        self.deadline: float | None = None
        self.cooldown_until: float | None = None
        self.finish_actions: list[str] = []
        self.finish_due: float | None = None
        self.last_error: str | None = None
        self.armed: set[tuple[int, int, int]] = set()
        self._down: set[tuple[int, int, int]] = set()
        self.mouse_armed: set[int] = set()
        self._mouse_down: set[int] = set()
        self.mouse_counts: dict[int, int] = {}
        self.lock_until = 0.0
        self.lock_triggers: list[KeyBinding] = []
        self.auto_advance = False
        self.auto_interval = 0.0
        self.auto_due: float | None = None

    @property
    def running(self) -> bool:
        return self.state != self.IDLE

    @property
    def current_profile(self) -> str | None:
        if 0 <= self.index < len(self.windows):
            return self.windows[self.index]
        return None

    def set_clients(self, clients: dict[str, Any]):
        self.clients = clients

    def start(self, cycle: Cycle) -> bool:
        if self.state != self.IDLE:
            self._emit("ignored", "Cycle is already running", self.state)
            return False
        windows = [
            profile for profile in dict.fromkeys(cycle.windows)
            if profile in self.clients
        ]
        if not windows:
            self._emit("error", "Cycle has no running windows", self.state)
            return False
        if not cycle.triggers and not cycle.auto_advance:
            self._emit("error", "Cycle has no triggers", self.state)
            return False
        self.cycle = cycle
        self.windows = windows
        self.index = 0
        self.pending = [] if cycle.auto_advance else list(cycle.triggers)
        self.deadline = None
        self.cooldown_until = None
        self.auto_advance = bool(cycle.auto_advance)
        self.auto_interval = max(0.1, cycle.auto_advance_ms / 1000.0)
        self.auto_due = self.clock() + self.auto_interval if self.auto_advance else None
        self.armed.clear()
        self.mouse_armed.clear()
        self.mouse_counts.clear()
        self.lock_until = 0.0
        self.lock_triggers = []
        self.state = self.WAITING
        self._emit("start", f"Cycle started: {cycle.name}", self.state)
        if not self._focus_current():
            return False
        return True

    def _focus_current(self) -> bool:
        profile = self.current_profile
        if not profile:
            self.abort("No current client")
            return False
        self.state = self.FOCUSING
        try:
            ok = bool(self.focus(profile))
        except Exception:
            log.exception("Focus callback failed for %s", profile)
            ok = False
        if not ok:
            self.abort(f"Could not focus {profile}")
            return False
        self.pending = [] if self.auto_advance else (list(self.cycle.triggers) if self.cycle else [])
        self.deadline = None if self.auto_advance else self._deadline()
        self.auto_due = self.clock() + self.auto_interval if self.auto_advance else None
        self.armed.clear()
        self.mouse_armed.clear()
        self.mouse_counts.clear()
        self.state = self.WAITING
        self._emit("focus", f"Focused {profile}", self.state, profile)
        return True

    def _deadline(self) -> float | None:
        timeout = self.config.idle_timeout_sec
        return self.clock() + timeout if timeout > 0 else None

    def _begin_cooldown(self):
        cooldown = (self.cycle.cooldown_ms if self.cycle else 0) / 1000.0
        self._emit("step", "Step complete", self.COOLDOWN, self.current_profile)
        if cooldown <= 0:
            self._advance()
            return
        self.state = self.COOLDOWN
        self.cooldown_until = self.clock() + cooldown
        self.deadline = None

    def _advance(self):
        self.index += 1
        if self.index >= len(self.windows):
            self._finish()
        else:
            self._focus_current()

    def tick(self, now: float | None = None):
        now = self.clock() if now is None else now
        if self.state == self.WAITING:
            if self.auto_due is not None and now >= self.auto_due:
                self.auto_due = None
                self._advance()
            elif self.deadline is not None and now >= self.deadline:
                self.abort("Idle timeout")
        elif self.state == self.COOLDOWN:
            if self.cooldown_until is not None and now >= self.cooldown_until:
                self._advance()
        elif self.state == self.FINISHING:
            if self.finish_due is not None and now >= self.finish_due:
                self._finish_next(now)

    def should_suppress(self, event: win32.KeyEvent, foreground_profile: str | None) -> bool:
        """Suppress trigger key-downs while switching/cooldown or during end lock.

        Key-up events are deliberately never suppressed: swallowing a release
        can leave a key logically held in EVE (e.g. a stuck Approach command).
        """
        if event.is_up:
            return False
        now = self.clock()
        if self.lock_until and now < self.lock_until:
            # Block all keyboard input while an EVE window is foreground.
            return foreground_profile is not None
        if self.state == self.IDLE or self.cycle is None:
            return False
        if not any(trigger.matches(event) for trigger in self.cycle.triggers if not trigger.any_key):
            return False
        return self.state != self.WAITING

    @property
    def input_lock_active(self) -> bool:
        return self.lock_until > self.clock()

    def _arm_input_lock(self, cycle: Cycle | None):
        duration = (cycle.input_lock_ms if cycle else 0) / 1000.0
        self.lock_until = self.clock() + duration if duration > 0 else 0.0
        self.lock_triggers = []

    def on_mouse(self, event: win32.MouseEvent, foreground_profile: str | None):
        if event.injected:
            return
        if not event.is_up:
            if event.button in self._mouse_down:
                return
            self._mouse_down.add(event.button)
            if self.state == self.WAITING and foreground_profile == self.current_profile:
                if any(trigger.matches_mouse(event.button) for trigger in self.pending):
                    self.mouse_armed.add(event.button)
            return
        self._mouse_down.discard(event.button)
        if self.state != self.WAITING or foreground_profile != self.current_profile:
            return
        for index, trigger in enumerate(list(self.pending)):
            if trigger.matches_mouse(event.button):
                if event.button not in self.mouse_armed:
                    return
                self.mouse_armed.discard(event.button)
                trigger_key = id(trigger)
                count = self.mouse_counts.get(trigger_key, 0) + 1
                required = max(1, int(trigger.click_count))
                if count < required:
                    self.mouse_counts[trigger_key] = count
                    self._emit("trigger", f"Mouse click {count}/{required}", self.state, self.current_profile)
                    return
                self.mouse_counts.pop(trigger_key, None)
                del self.pending[index]
                self._emit("trigger", "Mouse click", self.state, self.current_profile)
                if not self.pending:
                    self._begin_cooldown()
                return

    def should_suppress_mouse(self, event: win32.MouseEvent, foreground_profile: str | None) -> bool:
        if event.is_up:
            return False
        return bool(self.lock_until and self.clock() < self.lock_until and foreground_profile is not None)

    def on_key(self, event: win32.KeyEvent, foreground_profile: str | None):
        if event.injected:
            return
        key = (event.vk, event.scan, event.mods)
        if not event.is_up:
            # Track the physical key and ignore OS key-repeat.  A trigger is
            # armed only by a key-down that happened while this window was
            # already focused.
            if key in self._down:
                return
            self._down.add(key)
            if self.state == self.WAITING and foreground_profile == self.current_profile:
                if any(trigger.matches(event) for trigger in self.pending):
                    self.armed.add(key)
            return
        self._down.discard(key)
        if self.state == self.IDLE:
            return
        # Stop key is observed, never suppressed.
        if self.config.stop_key.matches(event):
            self.abort("Stop key")
            return
        if self.state != self.WAITING:
            return
        if foreground_profile != self.current_profile:
            return
        for index, trigger in enumerate(list(self.pending)):
            if trigger.matches(event):
                if key not in self.armed:
                    return
                self.armed.discard(key)
                del self.pending[index]
                self._emit("trigger", f"Trigger {trigger.label}", self.state, self.current_profile)
                if not self.pending:
                    self._begin_cooldown()
                return

    def _first_alt_profile(self) -> str | None:
        for profile in self.windows:
            client = self.clients.get(profile)
            if client is not None and getattr(client, "role", "alt") != "main":
                return profile
        return None

    def skip(self) -> bool:
        if self.state not in (self.WAITING, self.COOLDOWN):
            return False
        self.index += 1
        if self.index >= len(self.windows):
            self._finish()
        else:
            self._focus_current()
        self._emit("skip", "Skipped to next client", self.state, self.current_profile)
        return True

    def back(self) -> bool:
        if self.state not in (self.WAITING, self.COOLDOWN) or self.index <= 0:
            return False
        self.index -= 1
        self._focus_current()
        self._emit("back", "Moved to previous client", self.state, self.current_profile)
        return True

    def _finish(self):
        self.state = self.FINISHING
        actions: list[str] = []
        cycle = self.cycle
        if cycle:
            if cycle.focus_first_alt:
                profile = self._first_alt_profile()
                if profile:
                    actions.append(profile)
            main = self.config.main_profile()
            if cycle.focus_main and main and main in self.clients:
                actions.append(main)
        self.finish_actions = actions
        self.finish_due = self.clock()
        self._emit("finishing", "Cycle complete; restoring focus", self.state)
        if not actions:
            self._done()

    def _finish_next(self, now: float):
        if not self.finish_actions:
            self._done()
            return
        profile = self.finish_actions.pop(0)
        try:
            self.focus(profile)
        except Exception:
            log.exception("Finish focus failed for %s", profile)
        delay = (self.cycle.delay_ms if self.cycle else 150) / 1000.0
        self.finish_due = now + max(0.0, delay)
        self._emit("focus", f"Restored focus: {profile}", self.state, profile)

    def _done(self):
        cycle = self.cycle
        self._arm_input_lock(cycle)
        self.state = self.IDLE
        self._emit("done", "Cycle finished", self.state)
        self.cycle = None
        self.windows = []
        self.index = 0
        self.pending = []
        self.deadline = None
        self.auto_advance = False
        self.auto_due = None
        self.mouse_armed.clear()
        self._mouse_down.clear()

    def abort(self, reason: str):
        if self.state == self.IDLE:
            return
        cycle = self.cycle
        self.last_error = reason
        self._emit("abort", f"Cycle aborted: {reason}", self.IDLE)
        actions: list[str] = []
        if cycle:
            if cycle.abort_focus_first_alt:
                profile = self._first_alt_profile()
                if profile:
                    actions.append(profile)
            main = self.config.main_profile()
            if cycle.abort_focus_main and main and main in self.clients:
                actions.append(main)
        for profile in actions:
            try:
                self.focus(profile)
            except Exception:
                log.exception("Abort focus failed for %s", profile)
        self._arm_input_lock(cycle)
        self.state = self.IDLE
        self.cycle = None
        self.windows = []
        self.index = 0
        self.pending = []
        self.deadline = None
        self.cooldown_until = None
        self.finish_actions = []
        self.finish_due = None
        self.auto_advance = False
        self.auto_due = None
        self.armed.clear()
        self.mouse_armed.clear()
        self._mouse_down.clear()

    def status(self) -> SequencerStatus:
        return SequencerStatus(
            state=self.state,
            cycle_name=self.cycle.name if self.cycle else None,
            step=min(self.index + 1, len(self.windows)) if self.windows else 0,
            total=len(self.windows),
            current_profile=self.current_profile,
            pending_triggers=[item.label for item in self.pending],
        )

    def _emit(self, kind: str, message: str, state: str, profile: str | None = None):
        if self.on_event:
            try:
                self.on_event(SequencerEvent(kind, message, state, profile))
            except Exception:
                log.exception("Sequencer event callback failed")
