"""Discover running EVE clients and map them to stable settings profiles."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable

import psutil

from . import win32
from .config import Config
from .settings_store import parse_launcher_data

log = logging.getLogger(__name__)

PROFILE_RE = re.compile(r"(?:/|-{1,2})settingsprofile=([^\s\"']+)", re.IGNORECASE)


def parse_profile(command_line: Iterable[str] | None) -> str | None:
    if not command_line:
        return None
    for argument in command_line:
        match = PROFILE_RE.search(str(argument))
        if match:
            return match.group(1)
    joined = " ".join(str(item) for item in command_line)
    match = PROFILE_RE.search(joined)
    return match.group(1) if match else None


def nickname_from_title(title: str) -> str:
    if " - " in title:
        return title.split(" - ", 1)[1].strip()
    return title.strip()


@dataclass(frozen=True)
class Client:
    profile: str
    pid: int
    hwnd: int
    title: str
    nickname: str
    role: str
    label: str
    monitor: int
    iconic: bool
    account_id: str | None = None
    char_id: str | None = None

    @property
    def is_main(self) -> bool:
        return self.role == "main"


class Discovery:
    def __init__(self, config: Config):
        self.config = config

    def snapshot(self) -> dict[str, Client]:
        found: dict[str, Client] = {}
        raw: list[tuple] = []
        windows = win32.find_client_windows()
        monitors = win32.get_monitors()
        for pid, hwnd in windows.items():
            try:
                process = psutil.Process(pid)
                if process.name().lower() != "exefile.exe":
                    continue
                try:
                    cmdline = process.cmdline()
                except (psutil.Error, OSError):
                    cmdline = None
                raw.append((
                    pid, hwnd, win32.get_window_title(hwnd), cmdline,
                    parse_profile(cmdline), parse_launcher_data(cmdline),
                ))
            except (psutil.Error, OSError):
                continue
        counts: dict[str, int] = {}
        for item in raw:
            profile = item[4] or f"pid:{item[0]}"
            counts[profile] = counts.get(profile, 0) + 1
        for pid, hwnd, title, cmdline, parsed_profile, launcher in raw:
            profile = parsed_profile or f"pid:{pid}"
            account_id, char_id = launcher
            stable_stored = [
                stored for stored in self.config.clients
                if stored.startswith(profile + "#")
            ]
            has_stable_config = bool(stable_stored)
            if counts.get(profile, 0) > 1 or (char_id and has_stable_config):
                suffix = char_id or str(pid)
                key = f"{profile}#{suffix}"
                if key in found:
                    key = f"{profile}#{suffix}-{pid}"
            elif not char_id and len(stable_stored) == 1:
                # Client command lines without LauncherData cannot identify a
                # character. If there is exactly one saved stable entry for
                # this profile, it is unambiguous.
                key = stable_stored[0]
            else:
                key = profile
            item = self.config.clients.get(key)
            if item is None and not has_stable_config and counts.get(profile, 0) == 1:
                item = self.config.clients.get(profile)
            role = item.role if item else "alt"
            label = item.label if item else ""
            if not label:
                label = "Main" if role == "main" else f"Alt{pid}"
            found[key] = Client(
                profile=key,
                pid=pid,
                hwnd=hwnd,
                title=title,
                nickname=nickname_from_title(title),
                role=role,
                label=label,
                monitor=win32.monitor_for_window(hwnd, monitors),
                iconic=win32.is_iconic(hwnd),
                account_id=account_id,
                char_id=char_id,
            )
        return dict(sorted(found.items(), key=lambda item: (item[1].role != "main", item[0].lower())))

    def sync_config(self, clients: dict[str, Client]) -> bool:
        """Add newly discovered profiles to config; keep existing roles/labels."""
        from .config import ClientConfig

        changed = False
        for profile in clients:
            if profile not in self.config.clients:
                self.config.clients[profile] = ClientConfig(role="alt", label="")
                changed = True
        # Offline profiles are kept so their role and label survive a restart.
        self.config.auto_labels()
        return changed
