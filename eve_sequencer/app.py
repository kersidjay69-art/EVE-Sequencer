"""Application wiring: discovery, sequencer, wall, hooks, tray and settings."""

from __future__ import annotations

import logging
import queue
import random
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from . import win32
from . import i18n
from .config import Config, KeyBinding, ManualPreset
from .discovery import Client, Discovery
from .hotkeys import HotkeyBinding, HotkeyThread
from .sequencer import Sequencer, SequencerEvent, SequencerStatus
from .wall import WallClient, WallState, WallThread

log = logging.getLogger(__name__)

WALL_HOTKEY_ID = 1000
MANUAL_NEXT_ID = 1001
MANUAL_PREV_ID = 1002


def resolve_window_refs(refs: list[str], clients: dict[str, Any],
                        keep_unresolved: bool = False) -> list[str]:
    """Resolve saved profile references against currently running clients.

    Exact stable keys (including ``profile#characterID``) win. Legacy
    base-profile refs without a suffix may be matched fuzzily. A stable key is
    never remapped to another character just because its own client is offline.
    """
    used: set[str] = set()
    resolved_by_ref: dict[str, str] = {}
    for ref in refs:
        if ref in clients and ref not in used:
            resolved_by_ref[ref] = ref
            used.add(ref)
    for ref in refs:
        if ref in resolved_by_ref or "#" in ref:
            continue
        candidates = [
            profile for profile in clients
            if profile not in used and (profile == ref or profile.startswith(ref + "#"))
        ]
        if not candidates:
            continue
        chosen = candidates[0]
        used.add(chosen)
        resolved_by_ref[ref] = chosen
    result: list[str] = []
    for ref in refs:
        if ref in resolved_by_ref:
            result.append(resolved_by_ref[ref])
        elif keep_unresolved:
            result.append(ref)
    return result


class AppSignals(QObject):
    clients_changed = Signal()
    status_changed = Signal(object)
    log_message = Signal(str)


class EveSequencerApp(QObject):
    def __init__(self, qapp: QApplication, config_path: Path, no_wall: bool = False):
        super().__init__()
        self.qapp = qapp
        self.config = Config.load(config_path)
        self.discovery = Discovery(self.config)
        self.signals = AppSignals()
        self.clients: dict[str, Client] = {}
        self.on_screen: str | None = None
        self.active_profile: str | None = None
        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._log: deque[str] = deque(maxlen=500)
        self._hotkey_cycles: dict[int, str] = {}
        self._manual_pending: list[int] = []
        self._manual_after = 0.0
        self._shutting_down = False
        self._client_signature: tuple | None = None
        self._discovery_running = False
        self._wall_visible = bool(self.config.wall.enabled) and not no_wall

        self.sequencer = Sequencer(self.config, self.focus_profile, self._on_sequencer_event)
        self.wall: WallThread | None = None
        if not no_wall:
            self.wall = WallThread(
                monitor=self.config.wall.monitor,
                gap=self.config.wall.gap,
                labels=self.config.wall.labels,
                badge=self.config.wall.on_screen_badge,
                on_click=lambda profile: self._events.put(("wall_click", profile)),
                on_reorder=lambda source, target: self._events.put(("wall_reorder", (source, target))),
            )
            self.wall.set_visible(self._wall_visible)
            if not self.wall.start():
                self.log(self._tr("Wall failed to start; check the log."))
                self.wall = None

        self.keyboard = win32.KeyboardHook(self._on_key_event)
        if not self.keyboard.start():
            self.log(self._tr("Keyboard hook failed to start; sequencer triggers will not work."))
        self.mouse = win32.MouseHook(self._on_mouse_event)
        if not self.mouse.start():
            self.log(self._tr("Mouse hook failed to start; mouse triggers will not work."))

        self.hotkeys: HotkeyThread | None = None
        self._rebuild_hotkeys()

        self.refresh_clients()

        self.event_timer = QTimer(self)
        self.event_timer.setInterval(10)
        self.event_timer.timeout.connect(self._process_events)
        self.event_timer.start()

        self.discovery_timer = QTimer(self)
        self.discovery_timer.setInterval(2000)
        self.discovery_timer.timeout.connect(self.refresh_clients)
        self.discovery_timer.start()

        self.sequencer_timer = QTimer(self)
        self.sequencer_timer.setInterval(20)
        self.sequencer_timer.timeout.connect(self._tick)
        self.sequencer_timer.start()

        self.ui = None  # created by the entry point to keep imports testable
        self.tray = self._create_tray()
        self._update_wall()

    # ------------------------------------------------------------------ UI/log

    def _tr(self, text: str) -> str:
        return i18n.translate(self.config.language, text)

    def _trf(self, text: str, **kwargs) -> str:
        return i18n.translate_format(self.config.language, text, **kwargs)

    def attach_ui(self, ui):
        self.ui = ui
        self.signals.clients_changed.connect(ui.refresh_clients)
        self.signals.status_changed.connect(ui.update_status)
        self.signals.log_message.connect(ui.append_log)
        self.signals.clients_changed.emit()
        self.update_status(self.sequencer.status())

    def set_language(self, code: str):
        code = "ru" if str(code).lower() == "ru" else "en"
        if code == self.config.language:
            return
        self.config.language = code
        self.config.save()
        if not self.ui:
            return
        geometry = self.ui.geometry()
        old = self.ui
        old.hide()
        try:
            self.signals.clients_changed.disconnect()
            self.signals.status_changed.disconnect()
            self.signals.log_message.disconnect()
        except (RuntimeError, TypeError):
            pass
        old.deleteLater()
        self.ui = None
        from .ui import MainWindow
        window = MainWindow(self)
        self.attach_ui(window)
        window.setGeometry(geometry)
        window.show()
        self._update_wall()

    def log(self, message: str):
        self._log.append(message)
        logging.getLogger("eve_sequencer").info("%s", message)
        self.signals.log_message.emit(message)

    # ------------------------------------------------------------ discovery

    def refresh_clients(self):
        """Kick off discovery off the UI thread.

        psutil + EnumWindows can take hundreds of milliseconds with several EVE
        clients.  Running that on the Qt thread made window dragging stutter.
        """
        if self._shutting_down or self._discovery_running:
            return
        self._discovery_running = True
        threading.Thread(
            target=self._discover_worker,
            name="EVE-Sequencer-Discovery",
            daemon=True,
        ).start()

    def _discover_worker(self):
        try:
            clients = self.discovery.snapshot()
        except Exception:
            log.exception("Discovery failed")
            clients = {}
        self._events.put(("clients", clients))

    def _apply_clients(self, clients: dict[str, Client]):
        if self.discovery.sync_config(clients):
            try:
                self.config.save()
            except OSError:
                log.exception("Could not save auto-discovered profiles")
        signature = tuple(sorted(
            (profile, client.pid, client.hwnd, client.title, client.role,
             client.label, client.monitor, client.iconic)
            for profile, client in clients.items()
        ))
        if signature == self._client_signature:
            return
        self._client_signature = signature
        changed = set(clients) != set(self.clients)
        self.clients = clients
        self.sequencer.set_clients(clients)
        self._migrate_window_refs()
        if self.on_screen not in clients:
            self.on_screen = None
        if self.active_profile not in clients:
            self.active_profile = None
        if changed:
            self.log(self._trf("Discovered {count} EVE client(s)", count=len(clients)))
        self.signals.clients_changed.emit()
        self._update_wall()
        self.update_status(self.sequencer.status())

    def alts(self) -> list[Client]:
        return [client for client in self.clients.values() if client.role != "main"]

    def sort_by_window_order(self, profiles: list[str]) -> list[str]:
        order = {profile: index for index, profile in enumerate(self.config.window_order)}
        return sorted(profiles, key=lambda profile: (
            order.get(profile, len(order) + 1), profile.lower()))

    def sync_cycles_to_window_order(self):
        if not self.config.window_order:
            return
        order = {profile: index for index, profile in enumerate(self.config.window_order)}
        key = lambda profile: (order.get(profile, len(order)), profile.lower())
        for cycle in self.config.cycles:
            cycle.windows.sort(key=key)
        for preset in self.config.manual_presets:
            preset.windows.sort(key=key)
        self.config.save()

    def set_client_role(self, profile: str, role: str):
        if profile not in self.config.clients:
            return
        if role == "main":
            for other in self.config.clients.values():
                other.role = "alt"
            self.config.clients[profile].role = "main"
        else:
            self.config.clients[profile].role = "alt"
        self.config.save()
        self.refresh_clients()
        self._update_wall()

    def set_client_label(self, profile: str, label: str):
        if profile in self.config.clients:
            self.config.clients[profile].label = label.strip()
            self.config.save()
            self.refresh_clients()
            self._update_wall()

    def client_included(self, profile: str) -> bool:
        saved = self.config.clients.get(profile)
        return bool(saved.included) if saved is not None else True

    def included_profiles(self) -> set[str]:
        return {profile for profile in self.clients if self.client_included(profile)}

    def set_client_included(self, profile: str, included: bool):
        saved = self.config.clients.get(profile)
        if saved is None:
            return
        saved.included = bool(included)
        self.config.save()
        self.refresh_clients()
        self.signals.clients_changed.emit()
        self._update_wall()

    # ------------------------------------------------------------ sequencing

    def start_cycle(self, cycle_id: str):
        cycle = self.config.cycle_by_id(cycle_id)
        if cycle is None:
            self.log(self._trf("Unknown cycle: {cycle_id}", cycle_id=cycle_id))
            return
        if self.sequencer.running:
            self.log(self._tr("A cycle is already running."))
            return
        self._manual_pending.clear()
        self.sequencer.set_clients(self.clients)
        if self.sequencer.start(cycle, self.included_profiles()):
            self._update_wall()
            self.update_status(self.sequencer.status())

    def stop_cycle(self):
        if self.sequencer.running:
            self.sequencer.abort("User stop")
            self._update_wall()

    def focus_profile(self, profile: str) -> bool:
        client = self.clients.get(profile)
        if client is None:
            return False
        if self.config.preview_style_switching:
            ok = win32.focus_window_preview_style(client.hwnd)
        else:
            ok = win32.focus_window(client.hwnd)
        if ok:
            self.active_profile = profile
            self.on_screen = profile
            self._update_wall()
            self.update_status(self.sequencer.status())
        return ok

    def _on_sequencer_event(self, event: SequencerEvent):
        self._events.put(("seq", event))

    def _tick(self):
        before = self.sequencer.state
        self.sequencer.tick()
        if self.sequencer.state != before:
            self._update_wall()
            self.update_status(self.sequencer.status())

    def _on_key_event(self, event: win32.KeyEvent) -> bool:
        foreground = event.foreground or win32.get_foreground_window()
        profile = next((p for p, c in self.clients.items() if c.hwnd == foreground), None)
        if self.sequencer.should_suppress(event, profile):
            return True
        self._events.put(("key", event))
        return False

    def _on_mouse_event(self, event: win32.MouseEvent) -> bool:
        if not event.injected and not self.sequencer.running:
            direction = 0
            preset = self.config.manual_preset()
            next_key = preset.next_hotkey if preset else self.config.next_hotkey
            prev_key = preset.prev_hotkey if preset else self.config.prev_hotkey
            if next_key.mouse and next_key.matches_mouse(event.button):
                direction = 1
            elif prev_key.mouse and prev_key.matches_mouse(event.button):
                direction = -1
            if direction:
                if event.is_up:
                    self._events.put(("manual_switch", direction))
                    # Let the release through: suppressing a mouse-up can
                    # leave a button logically held in the game.
                    return False
                return True
        foreground = event.foreground or win32.get_foreground_window()
        profile = next((p for p, c in self.clients.items() if c.hwnd == foreground), None)
        if self.sequencer.should_suppress_mouse(event, profile):
            return True
        self._events.put(("mouse", event))
        return False

    def _process_events(self):
        while True:
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "clients":
                self._discovery_running = False
                self._apply_clients(payload)
            elif kind == "key":
                event = payload
                foreground = event.foreground or win32.get_foreground_window()
                profile = next((p for p, c in self.clients.items() if c.hwnd == foreground), None)
                self.sequencer.on_key(event, profile)
            elif kind == "mouse":
                event = payload
                foreground = event.foreground or win32.get_foreground_window()
                profile = next((p for p, c in self.clients.items() if c.hwnd == foreground), None)
                self.sequencer.on_mouse(event, profile)
            elif kind == "manual_switch":
                self.manual_switch(int(payload))
            elif kind == "hotkey":
                self._handle_hotkey(int(payload))
            elif kind == "wall_click":
                if self.sequencer.running:
                    self.log(self._tr("Wall click ignored while a cycle is running."))
                else:
                    profile = str(payload).split("~sim", 1)[0]
                    self._manual_focus(profile)
            elif kind == "wall_reorder":
                source, target = payload
                self._reorder_wall_tiles(str(source), str(target))
            elif kind == "seq":
                event: SequencerEvent = payload
                self.log(event.message)
                self.update_status(self.sequencer.status())
                self._update_wall()

    def _handle_hotkey(self, hotkey_id: int):
        if hotkey_id == WALL_HOTKEY_ID:
            self.toggle_wall()
            return
        if hotkey_id == MANUAL_NEXT_ID:
            self.manual_switch(1)
            return
        if hotkey_id == MANUAL_PREV_ID:
            self.manual_switch(-1)
            return
        cycle_id = self._hotkey_cycles.get(hotkey_id)
        if cycle_id:
            if self.sequencer.input_lock_active:
                self.log(self._tr("Input lock active; wait before starting a cycle."))
                return
            self.start_cycle(cycle_id)

    def _resolve_window_refs(self, refs: list[str], keep_unresolved: bool = False) -> list[str]:
        return resolve_window_refs(refs, self.clients, keep_unresolved)

    def _migrate_window_refs(self):
        changed = False
        for cycle in self.config.cycles:
            resolved = self._resolve_window_refs(cycle.windows, keep_unresolved=True)
            if resolved != cycle.windows:
                cycle.windows = resolved
                changed = True
        for preset in self.config.manual_presets:
            resolved = self._resolve_window_refs(preset.windows, keep_unresolved=True)
            if resolved != preset.windows:
                preset.windows = resolved
                changed = True
        resolved_manual = self._resolve_window_refs(self.config.manual_windows, keep_unresolved=True)
        if resolved_manual != self.config.manual_windows:
            self.config.manual_windows = resolved_manual
            changed = True
        resolved_order = self._resolve_window_refs(self.config.window_order, keep_unresolved=True)
        if resolved_order != self.config.window_order:
            self.config.window_order = resolved_order
            changed = True
        if changed:
            try:
                self.config.save()
            except OSError:
                log.exception("Could not persist resolved window profiles")

    def manual_switch(self, direction: int):
        if self.sequencer.running:
            self._manual_pending.clear()
            self.log(self._tr("Manual switching is disabled while a cycle is running."))
            return
        now = time.monotonic()
        if self._manual_pending or now < self._manual_after:
            if len(self._manual_pending) < 32:
                self._manual_pending.append(direction)
            self._schedule_manual_flush()
            return
        self._perform_manual_switch(direction)
        self._manual_after = time.monotonic() + self.config.manual_switch_delay_ms / 1000.0
        if self._manual_pending:
            self._schedule_manual_flush()

    def _perform_manual_switch(self, direction: int):
        if self.sequencer.running:
            return
        preset = self.config.manual_preset()
        refs = preset.windows if preset else self.config.manual_windows
        profiles = self.sort_by_window_order(self._resolve_window_refs(refs))
        profiles = [profile for profile in profiles if self.client_included(profile)]
        if len(profiles) < 2:
            self.log(self._tr("Manual switching: select at least two windows."))
            return
        foreground = win32.get_foreground_window()
        current = next((profile for profile, client in self.clients.items() if client.hwnd == foreground), None)
        if self.config.preview_style_switching and self.active_profile in profiles:
            current = self.active_profile
        if current in profiles:
            index = (profiles.index(current) + direction) % len(profiles)
        else:
            index = 0 if direction > 0 else len(profiles) - 1
        self._manual_focus(profiles[index])

    def _manual_focus(self, profile: str) -> bool:
        if self.config.manual_cancel_input_lock:
            self.sequencer.clear_input_lock()
        ok = self.focus_profile(profile)
        if ok and self.config.manual_input_lock_ms > 0:
            self.sequencer.arm_manual_input_lock(self.config.manual_input_lock_ms)
        return ok

    def _schedule_manual_flush(self):
        if not self._manual_pending:
            return
        remaining = max(0.0, self._manual_after - time.monotonic())
        QTimer.singleShot(int(remaining * 1000) + 1, self._flush_manual)

    def _flush_manual(self):
        if self.sequencer.running:
            self._manual_pending.clear()
            return
        if not self._manual_pending:
            return
        if time.monotonic() < self._manual_after:
            self._schedule_manual_flush()
            return
        direction = self._manual_pending.pop(0)
        self._perform_manual_switch(direction)
        self._manual_after = time.monotonic() + self.config.manual_switch_delay_ms / 1000.0
        if self._manual_pending:
            self._schedule_manual_flush()

    def apply_manual_settings(self, windows: list[str], next_key: KeyBinding, prev_key: KeyBinding,
                              preset_id: str | None = None, delay_ms: int | None = None,
                              input_lock_ms: int | None = None, cancel_lock: bool | None = None):
        preset = self.config.manual_preset() if preset_id is None else next(
            (item for item in self.config.manual_presets if item.id == preset_id), None)
        if preset is None:
            return
        if delay_ms is not None:
            self.config.manual_switch_delay_ms = max(0, min(5000, int(delay_ms)))
        if input_lock_ms is not None:
            self.config.manual_input_lock_ms = max(0, min(30000, int(input_lock_ms)))
        if cancel_lock is not None:
            self.config.manual_cancel_input_lock = bool(cancel_lock)
        preset.windows = list(dict.fromkeys(windows))
        preset.next_hotkey = next_key
        preset.prev_hotkey = prev_key
        self.config.active_manual_preset = preset.id
        self.config.save()
        self._rebuild_hotkeys()
        self.log(self._tr("Manual switching settings saved."))

    def add_manual_preset(self, name: str) -> ManualPreset | None:
        existing = {preset.id for preset in self.config.manual_presets}
        index = 1
        while f"manual{index}" in existing:
            index += 1
        name = name.strip() or f"Group {index}"
        preset = ManualPreset(id=f"manual{index}", name=name, windows=[])
        self.config.manual_presets.append(preset)
        self.config.active_manual_preset = preset.id
        self.config.save()
        self._rebuild_hotkeys()
        return preset

    def rename_manual_preset(self, preset_id: str, name: str) -> bool:
        for preset in self.config.manual_presets:
            if preset.id == preset_id:
                preset.name = name.strip() or preset.name
                self.config.save()
                return True
        return False

    def remove_manual_preset(self, preset_id: str) -> bool:
        if len(self.config.manual_presets) <= 1:
            return False
        remaining = [preset for preset in self.config.manual_presets if preset.id != preset_id]
        if len(remaining) == len(self.config.manual_presets):
            return False
        self.config.manual_presets = remaining
        if self.config.active_manual_preset == preset_id:
            self.config.active_manual_preset = remaining[0].id
        self.config.save()
        self._rebuild_hotkeys()
        return True

    def select_manual_preset(self, preset_id: str) -> bool:
        if not any(preset.id == preset_id for preset in self.config.manual_presets):
            return False
        self.config.active_manual_preset = preset_id
        self.config.save()
        self._rebuild_hotkeys()
        return True

    # ------------------------------------------------------------------ wall

    def wall_clients(self) -> list[Client]:
        order: dict[str, int] = {}
        for profile in self.config.wall.tile_order:
            order.setdefault(profile, len(order))
        for profile in self.config.window_order:
            order.setdefault(profile, len(order))
        clients = [
            client for client in self.clients.values()
            if client.hwnd and client.role != "main"
        ]
        return sorted(clients, key=lambda client: (
            order.get(client.profile, len(order)), client.profile.lower()))

    def set_wall_tile_order(self, profiles: list[str]):
        self.config.wall.tile_order = list(dict.fromkeys(
            str(profile) for profile in profiles if profile))
        self.config.save()
        self._update_wall()

    def _reorder_wall_tiles(self, source: str, target: str):
        if self.sequencer.running:
            return
        source = source.split("~sim", 1)[0]
        target = target.split("~sim", 1)[0]
        if source == target:
            return
        profiles = [client.profile for client in self.wall_clients()]
        if source not in profiles or target not in profiles:
            return
        source_index = profiles.index(source)
        target_index = profiles.index(target)
        profiles[source_index], profiles[target_index] = profiles[target_index], profiles[source_index]
        existing = [profile for profile in self.config.wall.tile_order if profile not in profiles]
        self.set_wall_tile_order(profiles + existing)
        self.signals.clients_changed.emit()

    def wall_state(self) -> WallState:
        alts = self.wall_clients()
        wall_clients = [
            WallClient(
                profile=client.profile,
                label=client.label,
                name=client.nickname or client.label,
                hwnd=client.hwnd,
                title=client.title,
                iconic=client.iconic,
            )
            for client in alts
        ]
        if self.config.wall.simulation_enabled and wall_clients:
            total = max(1, self.config.wall.simulation_count)
            selected = list(wall_clients[:total])
            if len(selected) < total:
                rng = random.Random("|".join(sorted(item.profile for item in wall_clients)) + f"|{total}")
                while len(selected) < total:
                    base = rng.choice(wall_clients)
                    selected.append(WallClient(
                        profile=f"{base.profile}~sim{len(selected) + 1}",
                        label=f"{base.label}*",
                        name=f"{base.name or base.label}*",
                        hwnd=base.hwnd,
                        title=base.title,
                        iconic=base.iconic,
                    ))
            wall_clients = selected
        clients = tuple(wall_clients)
        on_screen = self.on_screen if any(c.profile == self.on_screen for c in clients) else None
        return WallState(
            clients=clients,
            on_screen=on_screen,
            cycle_running=self.sequencer.running,
            labels=self.config.wall.labels,
            badge=self.config.wall.on_screen_badge,
            gap=self.config.wall.gap,
            language=self.config.language,
        )

    def _update_wall(self):
        if self.wall:
            self.wall.set_state(self.wall_state())
            self.wall.set_visible(self._wall_visible and self.config.wall.enabled)

    def toggle_wall(self):
        self._wall_visible = not self._wall_visible
        self.config.wall.enabled = self._wall_visible
        self._update_wall()

    def apply_wall_settings(self, enabled: bool, monitor: int, gap: int, labels: bool,
                            badge: bool, toggle: KeyBinding, simulation_enabled: bool = False,
                            simulation_count: int = 9):
        self.config.wall.enabled = enabled
        self.config.wall.monitor = monitor
        self.config.wall.gap = gap
        self.config.wall.labels = labels
        self.config.wall.on_screen_badge = badge
        self.config.wall.toggle_hotkey = toggle
        self.config.wall.simulation_enabled = simulation_enabled
        self.config.wall.simulation_count = max(1, min(32, int(simulation_count)))
        self.config.save()
        self._wall_visible = enabled
        if self.wall:
            self.wall.configure(monitor, gap, labels, badge)
        self._rebuild_hotkeys()
        self._update_wall()
        self.update_status(self.sequencer.status())

    # --------------------------------------------------------------- hotkeys

    def _rebuild_hotkeys(self):
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None
        self._hotkey_cycles.clear()
        bindings: list[HotkeyBinding] = []
        for index, cycle in enumerate(self.config.cycles, start=1):
            key = cycle.start_hotkey
            if key.vk:
                hotkey_id = index
                self._hotkey_cycles[hotkey_id] = cycle.id
                bindings.append(HotkeyBinding(hotkey_id, key.vk, key.scan, key.mods, key.label))
        toggle = self.config.wall.toggle_hotkey
        if toggle.vk:
            bindings.append(HotkeyBinding(WALL_HOTKEY_ID, toggle.vk, toggle.scan, toggle.mods, toggle.label))
        if self.config.next_hotkey.vk:
            bindings.append(HotkeyBinding(
                MANUAL_NEXT_ID, self.config.next_hotkey.vk, self.config.next_hotkey.scan,
                self.config.next_hotkey.mods, self.config.next_hotkey.label,
            ))
        if self.config.prev_hotkey.vk:
            bindings.append(HotkeyBinding(
                MANUAL_PREV_ID, self.config.prev_hotkey.vk, self.config.prev_hotkey.scan,
                self.config.prev_hotkey.mods, self.config.prev_hotkey.label,
            ))
        # Keyboard bindings above come from the active preset via the legacy mirror.
        if not bindings:
            return
        self.hotkeys = HotkeyThread(bindings, lambda hotkey_id: self._events.put(("hotkey", hotkey_id)))
        if not self.hotkeys.start():
            for error in self.hotkeys.errors:
                self.log(self._trf("Hotkey: {error}", error=error))

    # ---------------------------------------------------------------- config

    def apply_general(self, stop_key: KeyBinding, idle_timeout: int, start_minimized: bool,
                      preview_style_switching: bool = False):
        self.config.stop_key = stop_key
        self.config.idle_timeout_sec = max(0, min(300, int(idle_timeout)))
        self.config.start_minimized = bool(start_minimized)
        self.config.preview_style_switching = bool(preview_style_switching)
        self.config.save()

    def save_cycle(self, cycle):
        existing = self.config.cycle_by_id(cycle.id)
        if existing is None:
            self.config.cycles.append(cycle)
        else:
            index = self.config.cycles.index(existing)
            self.config.cycles[index] = cycle
        self.config.normalize()
        self.config.save()
        self._rebuild_hotkeys()
        self.refresh_clients()

    def remove_cycle(self, cycle_id: str):
        self.config.cycles = [cycle for cycle in self.config.cycles if cycle.id != cycle_id]
        self.config.normalize()
        self.config.save()
        self._rebuild_hotkeys()
        self.refresh_clients()

    def update_status(self, status: SequencerStatus):
        self.signals.status_changed.emit(status)

    # ------------------------------------------------------------------ tray

    def _create_tray(self) -> QSystemTrayIcon | None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        icon = self.qapp.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        tray = QSystemTrayIcon(icon, self.qapp)
        tray.setToolTip("EVE Sequencer")
        menu = QMenu()
        menu.aboutToShow.connect(self._populate_tray_menu)
        self._tray_menu = menu
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.show_ui() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        tray.show()
        self._populate_tray_menu()
        return tray

    def _populate_tray_menu(self):
        menu = getattr(self, "_tray_menu", None)
        if menu is None:
            return
        menu.clear()
        show_action = QAction(self._tr("Settings"), menu)
        show_action.triggered.connect(self.show_ui)
        menu.addAction(show_action)
        menu.addSeparator()
        for cycle in self.config.cycles:
            action = QAction(f"{self._tr('Start')}: {cycle.name}", menu)
            action.triggered.connect(lambda _checked=False, cid=cycle.id: self.start_cycle(cid))
            menu.addAction(action)
        stop_action = QAction(self._tr("Stop cycle (Esc)"), menu)
        stop_action.triggered.connect(self.stop_cycle)
        menu.addAction(stop_action)
        wall_action = QAction(self._tr("Toggle wall"), menu)
        wall_action.triggered.connect(self.toggle_wall)
        menu.addAction(wall_action)
        menu.addSeparator()
        quit_action = QAction(self._tr("Exit"), menu)
        quit_action.triggered.connect(self.shutdown)
        menu.addAction(quit_action)

    def show_ui(self):
        if self.ui:
            self.ui.show()
            self.ui.raise_()
            self.ui.activateWindow()

    def shutdown(self):
        if self._shutting_down:
            return
        self._shutting_down = True
        try:
            self.config.save()
        except OSError:
            log.exception("Could not save config on exit")
        for timer in (getattr(self, "event_timer", None), getattr(self, "discovery_timer", None),
                      getattr(self, "sequencer_timer", None)):
            if timer:
                timer.stop()
        if getattr(self, "keyboard", None):
            self.keyboard.stop()
        if getattr(self, "mouse", None):
            self.mouse.stop()
        if getattr(self, "hotkeys", None):
            self.hotkeys.stop()
        if getattr(self, "wall", None):
            self.wall.stop()
        self.qapp.quit()
