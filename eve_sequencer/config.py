"""Configuration schema and persistence for EVE Sequencer."""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import win32

log = logging.getLogger(__name__)

DEFAULT_STOP_KEY = {"vk": win32.VK_ESCAPE, "scan": 1, "mods": 0, "label": "Esc"}


def _int(value: Any, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default
    if minimum is not None:
        result = max(minimum, result)
    if maximum is not None:
        result = min(maximum, result)
    return result


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if item]


def _backup_broken_config(path: Path) -> Path | None:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}.broken-{stamp}{path.suffix}")
    suffix = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.broken-{stamp}-{suffix}{path.suffix}")
        suffix += 1
    try:
        path.replace(candidate)
        return candidate
    except OSError:
        try:
            shutil.copy2(path, candidate)
            return candidate
        except OSError:
            return None


@dataclass
class KeyBinding:
    vk: int
    scan: int = 0
    mods: int = 0
    label: str = ""
    any_key: bool = False
    mouse: bool = False
    mouse_button: int = 0  # 0 = any, 1 left, 2 right, 3 middle, 4/5 side
    click_count: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, default: dict[str, Any] | None = None) -> "KeyBinding":
        data = data if isinstance(data, dict) else (default if isinstance(default, dict) else {})
        vk = _int(data.get("vk"), 0, 0, 255)
        scan = _int(data.get("scan"), 0, 0, 255)
        mods = _int(data.get("mods"), 0, 0, 15)
        any_key = bool(data.get("any_key", False))
        mouse = bool(data.get("mouse", False))
        mouse_button = _int(data.get("mouse_button"), 0, 0, 5)
        click_count = _int(data.get("click_count"), 1, 1, 20)
        default_label = "Any mouse click" if mouse else ("Any key" if any_key else win32.binding_label(vk, scan, mods))
        label = str(data.get("label") or default_label)
        return cls(vk, scan, mods, label, any_key, mouse, mouse_button, click_count)

    def to_dict(self) -> dict[str, Any]:
        return {"vk": self.vk, "scan": self.scan, "mods": self.mods,
                "label": self.label, "any_key": self.any_key,
                "mouse": self.mouse, "mouse_button": self.mouse_button,
                "click_count": self.click_count}

    def matches(self, event: win32.KeyEvent) -> bool:
        return self.any_key or (event.vk == self.vk and event.scan == self.scan and event.mods == self.mods)

    def matches_mouse(self, button: int) -> bool:
        return self.mouse and (self.mouse_button == 0 or self.mouse_button == button)


@dataclass
class ClientConfig:
    role: str = "alt"
    label: str = ""
    included: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ClientConfig":
        data = data if isinstance(data, dict) else {}
        role = "main" if str(data.get("role", "alt")).lower() == "main" else "alt"
        return cls(
            role=role,
            label=str(data.get("label", "")),
            included=bool(data.get("included", True)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "label": self.label, "included": self.included}


@dataclass
class WallConfig:
    enabled: bool = False
    monitor: int = 3
    gap: int = 2
    labels: bool = True
    on_screen_badge: bool = True
    simulation_enabled: bool = False
    simulation_count: int = 9
    tile_order: list[str] = field(default_factory=list)
    toggle_hotkey: KeyBinding = field(default_factory=lambda: KeyBinding(0, 0, 0, ""))

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "WallConfig":
        data = data if isinstance(data, dict) else {}
        return cls(
            enabled=bool(data.get("enabled", False)),
            monitor=_int(data.get("monitor"), 3, 1, 16),
            gap=_int(data.get("gap"), 2, 0, 64),
            labels=bool(data.get("labels", True)),
            on_screen_badge=bool(data.get("on_screen_badge", True)),
            simulation_enabled=bool(data.get("simulation_enabled", False)),
            simulation_count=_int(data.get("simulation_count"), 9, 1, 32),
            tile_order=_str_list(data.get("tile_order")),
            toggle_hotkey=KeyBinding.from_dict(
                data.get("toggle_hotkey"),
                {"vk": 0, "scan": 0, "mods": 0, "label": ""},
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "monitor": self.monitor,
            "gap": self.gap,
            "labels": self.labels,
            "on_screen_badge": self.on_screen_badge,
            "simulation_enabled": self.simulation_enabled,
            "simulation_count": self.simulation_count,
            "tile_order": list(self.tile_order),
            "toggle_hotkey": self.toggle_hotkey.to_dict(),
        }


@dataclass
class Cycle:
    id: str
    name: str
    start_hotkey: KeyBinding
    windows: list[str] = field(default_factory=list)
    triggers: list[KeyBinding] = field(default_factory=list)
    cooldown_ms: int = 0
    delay_ms: int = 150
    input_lock_ms: int = 2000
    focus_first_alt: bool = True
    focus_main: bool = True
    abort_focus_first_alt: bool = False
    abort_focus_main: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any], index: int = 0) -> "Cycle":
        data = data if isinstance(data, dict) else {}
        end = data.get("end") if isinstance(data.get("end"), dict) else {}
        abort = data.get("on_abort") if isinstance(data.get("on_abort"), dict) else {}
        cycle_id = str(data.get("id") or f"cycle{index + 1}")
        name = str(data.get("name") or cycle_id)
        start = KeyBinding.from_dict(data.get("start_hotkey"))
        triggers = [KeyBinding.from_dict(item) for item in (data.get("triggers") or []) if isinstance(item, dict)]
        windows = _str_list(data.get("windows"))
        return cls(
            id=cycle_id,
            name=name,
            start_hotkey=start,
            windows=windows,
            triggers=triggers,
            cooldown_ms=_int(data.get("cooldown_ms"), 0, 0, 10000),
            input_lock_ms=_int(data.get("input_lock_ms"), 2000, 0, 30000),
            delay_ms=_int(end.get("delay_ms"), _int(data.get("delay_ms"), 150), 0, 10000),
            focus_first_alt=bool(end.get("focus_first_alt", True)),
            focus_main=bool(end.get("focus_main", True)),
            abort_focus_first_alt=bool(abort.get("focus_first_alt", False)),
            abort_focus_main=bool(abort.get("focus_main", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "start_hotkey": self.start_hotkey.to_dict(),
            "windows": list(self.windows),
            "triggers": [item.to_dict() for item in self.triggers],
            "cooldown_ms": self.cooldown_ms,
            "input_lock_ms": self.input_lock_ms,
            "end": {
                "focus_first_alt": self.focus_first_alt,
                "focus_main": self.focus_main,
                "delay_ms": self.delay_ms,
            },
            "on_abort": {
                "focus_first_alt": self.abort_focus_first_alt,
                "focus_main": self.abort_focus_main,
                "delay_ms": self.delay_ms,
            },
        }


@dataclass
class ManualPreset:
    id: str
    name: str
    windows: list[str] = field(default_factory=list)
    next_hotkey: KeyBinding = field(default_factory=lambda: KeyBinding(0, 0, 0, ""))
    prev_hotkey: KeyBinding = field(default_factory=lambda: KeyBinding(0, 0, 0, ""))

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, index: int = 0) -> "ManualPreset":
        data = data if isinstance(data, dict) else {}
        return cls(
            id=str(data.get("id") or f"manual{index + 1}"),
            name=str(data.get("name") or f"Group {index + 1}"),
            windows=_str_list(data.get("windows")),
            next_hotkey=KeyBinding.from_dict(
                data.get("next_hotkey"), {"vk": 0, "scan": 0, "mods": 0, "label": ""}),
            prev_hotkey=KeyBinding.from_dict(
                data.get("prev_hotkey"), {"vk": 0, "scan": 0, "mods": 0, "label": ""}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "windows": list(self.windows),
            "next_hotkey": self.next_hotkey.to_dict(),
            "prev_hotkey": self.prev_hotkey.to_dict(),
        }


@dataclass
class Config:
    path: Path
    clients: dict[str, ClientConfig] = field(default_factory=dict)
    stop_key: KeyBinding = field(default_factory=lambda: KeyBinding.from_dict(DEFAULT_STOP_KEY))
    idle_timeout_sec: int = 10
    start_minimized: bool = False
    preview_style_switching: bool = False
    language: str = "en"
    wall: WallConfig = field(default_factory=WallConfig)
    cycles: list[Cycle] = field(default_factory=list)
    manual_windows: list[str] = field(default_factory=list)
    next_hotkey: KeyBinding = field(default_factory=lambda: KeyBinding(0, 0, 0, ""))
    prev_hotkey: KeyBinding = field(default_factory=lambda: KeyBinding(0, 0, 0, ""))
    manual_presets: list[ManualPreset] = field(default_factory=list)
    active_manual_preset: str = ""
    manual_switch_delay_ms: int = 250
    manual_input_lock_ms: int = 0
    manual_cancel_input_lock: bool = True
    window_x: int = 100
    window_y: int = 100
    window_width: int = 1080
    window_height: int = 780
    window_order: list[str] = field(default_factory=list)
    order_migration_version: int = 0

    @classmethod
    def default(cls, path: Path) -> "Config":
        return cls(path=Path(path))

    @classmethod
    def load(cls, path: Path) -> "Config":
        path = Path(path)
        if not path.exists():
            config = cls.default(path)
            config.save()
            return config
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError, TypeError) as ex:
            backup = _backup_broken_config(path)
            log.error("Could not read %s: %s; using defaults%s", path, ex,
                      f" (broken copy: {backup})" if backup else "")
            return cls.default(path)
        if not isinstance(raw, dict):
            backup = _backup_broken_config(path)
            log.error("Invalid config root in %s; using defaults%s", path,
                      f" (broken copy: {backup})" if backup else "")
            return cls.default(path)
        clients_raw = raw.get("clients") if isinstance(raw.get("clients"), dict) else {}
        cycles_raw = raw.get("cycles") if isinstance(raw.get("cycles"), list) else []
        presets_raw = raw.get("manual_presets") if isinstance(raw.get("manual_presets"), list) else []
        config = cls(
            path=path,
            clients={str(k): ClientConfig.from_dict(v) for k, v in clients_raw.items() if isinstance(v, dict)},
            stop_key=KeyBinding.from_dict(raw.get("stop_key"), DEFAULT_STOP_KEY),
            idle_timeout_sec=_int(raw.get("idle_timeout_sec"), 10, 0, 300),
            start_minimized=bool(raw.get("start_minimized", False)),
            preview_style_switching=bool(raw.get("preview_style_switching", False)),
            language=str(raw.get("language", "en")),
            wall=WallConfig.from_dict(raw.get("wall")),
            cycles=[Cycle.from_dict(item, i) for i, item in enumerate(cycles_raw) if isinstance(item, dict)],
            manual_windows=_str_list(raw.get("manual_windows")),
            next_hotkey=KeyBinding.from_dict(raw.get("next_hotkey"), {"vk": 0, "scan": 0, "mods": 0, "label": ""}),
            prev_hotkey=KeyBinding.from_dict(raw.get("prev_hotkey"), {"vk": 0, "scan": 0, "mods": 0, "label": ""}),
            manual_presets=[
                ManualPreset.from_dict(item, i)
                for i, item in enumerate(presets_raw)
                if isinstance(item, dict)
            ],
            active_manual_preset=str(raw.get("active_manual_preset") or ""),
            manual_switch_delay_ms=_int(raw.get("manual_switch_delay_ms"), 250, 0, 5000),
            manual_input_lock_ms=_int(raw.get("manual_input_lock_ms"), 0, 0, 30000),
            manual_cancel_input_lock=bool(raw.get("manual_cancel_input_lock", True)),
            window_x=_int(raw.get("window_x"), 100, -10000, 10000),
            window_y=_int(raw.get("window_y"), 100, -10000, 10000),
            window_width=_int(raw.get("window_width"), 1080, 600, 5000),
            window_height=_int(raw.get("window_height"), 780, 400, 5000),
            window_order=_str_list(raw.get("window_order")),
            order_migration_version=_int(raw.get("order_migration_version"), 0, 0, 100),
        )
        migration_version = config.order_migration_version
        config.normalize()
        if config.order_migration_version != migration_version:
            try:
                config.save()
            except OSError:
                log.exception("Could not persist window-order migration")
        return config

    def normalize(self):
        self.idle_timeout_sec = max(0, min(300, int(self.idle_timeout_sec)))
        self.language = "ru" if str(self.language).lower() == "ru" else "en"
        mains = [profile for profile, item in self.clients.items() if item.role == "main"]
        if len(mains) > 1:
            for profile in mains[1:]:
                self.clients[profile].role = "alt"
        for cycle in self.cycles:
            cycle.windows = list(dict.fromkeys(cycle.windows))
            cycle.triggers = [trigger for trigger in cycle.triggers if trigger.vk or trigger.any_key or trigger.mouse]
            for trigger in cycle.triggers:
                trigger.click_count = max(1, min(20, int(trigger.click_count)))
            cycle.cooldown_ms = max(0, min(10000, int(cycle.cooldown_ms)))
            cycle.input_lock_ms = max(0, min(30000, int(cycle.input_lock_ms)))
            cycle.delay_ms = max(0, min(10000, int(cycle.delay_ms)))
        self.manual_windows = list(dict.fromkeys(self.manual_windows))
        self.manual_switch_delay_ms = max(0, min(5000, int(self.manual_switch_delay_ms)))
        self.wall.tile_order = list(dict.fromkeys(self.wall.tile_order))
        self.manual_input_lock_ms = max(0, min(30000, int(self.manual_input_lock_ms)))
        self.manual_cancel_input_lock = bool(self.manual_cancel_input_lock)
        self.window_order = list(dict.fromkeys(self.window_order))
        if self.order_migration_version < 1:
            if self.window_order:
                order = {profile: index for index, profile in enumerate(self.window_order)}
                for cycle in self.cycles:
                    cycle.windows.sort(key=lambda profile: (
                        order.get(profile, len(order)), profile.lower()))
            self.order_migration_version = 1
        if not self.manual_presets:
            self.manual_presets = [ManualPreset(
                id="manual1",
                name="Default",
                windows=list(self.manual_windows),
                next_hotkey=KeyBinding.from_dict(self.next_hotkey.to_dict()),
                prev_hotkey=KeyBinding.from_dict(self.prev_hotkey.to_dict()),
            )]
        seen_presets: set[str] = set()
        for index, preset in enumerate(self.manual_presets):
            preset.windows = list(dict.fromkeys(preset.windows))
            base = preset.id or f"manual{index + 1}"
            candidate = base
            suffix = 2
            while candidate in seen_presets:
                candidate = f"{base}-{suffix}"
                suffix += 1
            preset.id = candidate
            seen_presets.add(candidate)
            if not preset.name.strip():
                preset.name = f"Group {index + 1}"
        if self.active_manual_preset not in seen_presets:
            self.active_manual_preset = self.manual_presets[0].id
        active = self.manual_preset()
        if active is not None:
            # Keep the legacy top-level fields mirrored for older tooling.
            self.manual_windows = list(active.windows)
            self.next_hotkey = KeyBinding.from_dict(active.next_hotkey.to_dict())
            self.prev_hotkey = KeyBinding.from_dict(active.prev_hotkey.to_dict())
        # IDs must be stable and unique.
        seen: set[str] = set()
        for index, cycle in enumerate(self.cycles):
            base = cycle.id or f"cycle{index + 1}"
            candidate = base
            suffix = 2
            while candidate in seen:
                candidate = f"{base}-{suffix}"
                suffix += 1
            cycle.id = candidate
            seen.add(candidate)

    def auto_labels(self) -> None:
        alts = [profile for profile, item in self.clients.items() if item.role == "alt"]
        for index, profile in enumerate(sorted(alts), start=1):
            if not self.clients[profile].label or self.clients[profile].label.startswith("Alt"):
                self.clients[profile].label = f"Alt{index}"
        for profile, item in self.clients.items():
            if not item.label:
                item.label = "Main" if item.role == "main" else f"Alt{profile}"

    def main_profile(self) -> str | None:
        for profile, item in self.clients.items():
            if item.role == "main":
                return profile
        return None

    def cycle_by_id(self, cycle_id: str) -> Cycle | None:
        for cycle in self.cycles:
            if cycle.id == cycle_id:
                return cycle
        return None

    def manual_preset(self) -> ManualPreset | None:
        for preset in self.manual_presets:
            if preset.id == self.active_manual_preset:
                return preset
        return self.manual_presets[0] if self.manual_presets else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "clients": {profile: item.to_dict() for profile, item in self.clients.items()},
            "stop_key": self.stop_key.to_dict(),
            "idle_timeout_sec": self.idle_timeout_sec,
            "start_minimized": self.start_minimized,
            "preview_style_switching": self.preview_style_switching,
            "language": self.language,
            "wall": self.wall.to_dict(),
            "cycles": [cycle.to_dict() for cycle in self.cycles],
            "manual_windows": list(self.manual_windows),
            "next_hotkey": self.next_hotkey.to_dict(),
            "prev_hotkey": self.prev_hotkey.to_dict(),
            "manual_presets": [preset.to_dict() for preset in self.manual_presets],
            "active_manual_preset": self.active_manual_preset,
            "manual_switch_delay_ms": self.manual_switch_delay_ms,
            "manual_input_lock_ms": self.manual_input_lock_ms,
            "manual_cancel_input_lock": self.manual_cancel_input_lock,
            "window_x": self.window_x,
            "window_y": self.window_y,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "window_order": list(self.window_order),
            "order_migration_version": self.order_migration_version,
        }

    def save(self) -> None:
        self.normalize()
        self.path = Path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        fd, temp_name = tempfile.mkstemp(prefix=".eve-sequencer-", suffix=".json", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(temp_name, self.path)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
