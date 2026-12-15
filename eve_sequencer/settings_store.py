"""Safe access to local EVE Online settings files.

EVE stores settings as ``settings_<profile>/core_char_<characterID>.dat`` and
``core_user_<accountID>.dat``.  A settings file can be copied byte-for-byte to
another file of the same kind, but the destination keeps its own ID/name.

This module never guesses: it lists what is present, creates a backup before any
write, and copies atomically.  Running EVE clients are reported to the caller as
a warning condition; callers can opt into strict closed-game enforcement.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import psutil

CHAR_RE = re.compile(r"^core_char_(\d+)\.dat$")
USER_RE = re.compile(r"^core_user_(\d+)\.dat$")
LAUNCHER_RE = re.compile(r"/LauncherData=([^\s]+)", re.IGNORECASE)
PROFILE_RE = re.compile(r"/settingsprofile=([^\s]+)", re.IGNORECASE)


class SettingsError(RuntimeError):
    pass


class EveRunningError(SettingsError):
    pass


@dataclass(frozen=True)
class SettingsFile:
    kind: str  # "char" or "user"
    id: str
    path: Path
    modified_at: float
    created_at: float

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def created_text(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(self.created_at))


@dataclass(frozen=True)
class RunningClient:
    pid: int
    profile: str
    account_id: str | None
    char_id: str | None


@dataclass(frozen=True)
class CopyResult:
    backup_dir: Path
    source: Path
    targets: tuple[Path, ...]
    source_sha256: str


def settings_base() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "CCP" / "EVE"


def backup_root() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "EVE Sequencer" / "backups"
    return Path(__file__).resolve().parent.parent / "backups"


def discover_server_dirs(base: Path | None = None) -> list[Path]:
    base = Path(base) if base else settings_base()
    if not base.exists():
        return []
    found: list[Path] = []
    for child in base.iterdir():
        if not child.is_dir():
            continue
        try:
            has_profile = any(item.is_dir() and item.name.startswith("settings_") for item in child.iterdir())
        except OSError:
            continue
        if has_profile:
            found.append(child)
    return sorted(found, key=lambda path: path.name.lower())


def pick_default_server(base: Path | None = None) -> Path | None:
    servers = discover_server_dirs(base)
    for server in servers:
        if "tranquil" in server.name.lower():
            return server
    return servers[0] if servers else None


def list_profiles(server_dir: Path) -> list[Path]:
    server_dir = Path(server_dir)
    if not server_dir.is_dir():
        return []
    return sorted(
        (item for item in server_dir.iterdir() if item.is_dir() and item.name.startswith("settings_")),
        key=lambda path: path.name.lower(),
    )


def list_files(profile_dir: Path) -> list[SettingsFile]:
    profile_dir = Path(profile_dir)
    result: list[SettingsFile] = []
    if not profile_dir.is_dir():
        return result
    for path in profile_dir.iterdir():
        if not path.is_file() or path.is_symlink():
            continue
        char = CHAR_RE.match(path.name)
        user = USER_RE.match(path.name)
        if not char and not user:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        result.append(SettingsFile(
            kind="char" if char else "user",
            id=(char or user).group(1),
            path=path,
            modified_at=stat.st_mtime,
            created_at=stat.st_ctime,
        ))
    return sorted(result, key=lambda item: (item.kind, item.created_at, item.id))


def validate_profile(profile_dir: Path, server_dir: Path) -> Path:
    profile = Path(profile_dir).resolve()
    server = Path(server_dir).resolve()
    if profile.parent != server or not profile.name.startswith("settings_"):
        raise SettingsError("Profile is outside the selected EVE server folder.")
    return profile


def _name_cache_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "EVE Sequencer" / "char_names.json"
    return Path(__file__).resolve().parent.parent / "char_names.json"


def portrait_cache_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "EVE Sequencer" / "portraits"
    return Path(__file__).resolve().parent.parent / "portraits"


def account_map_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "EVE Sequencer" / "account_map.json"
    return Path(__file__).resolve().parent.parent / "account_map.json"


def load_account_map() -> dict[str, str]:
    try:
        data = json.loads(account_map_path().read_text(encoding="utf-8"))
        return {str(account): str(char) for account, char in data.items()}
    except (OSError, ValueError, TypeError):
        return {}


def save_account_map(mapping: dict[str, str]) -> None:
    path = account_map_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(mapping, ensure_ascii=False, indent=2)
    fd, temp_name = tempfile.mkstemp(prefix=".account-map-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise



def fetch_character_portrait(char_id: str, timeout: float = 8.0) -> bytes | None:
    """Return portrait bytes, using a local cache first."""
    char_id = str(char_id)
    if not (char_id.isascii() and char_id.isdecimal()):
        return None
    cache = portrait_cache_dir() / f"{char_id}.jpg"
    try:
        if cache.is_file():
            return cache.read_bytes()
    except OSError:
        pass
    url = f"https://images.evetech.net/characters/{char_id}/portrait?size=64"
    request = urllib.request.Request(url, headers={"User-Agent": "EVE-Sequencer/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
        if not data:
            return None
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
        return data
    except Exception:
        return None



def _load_name_cache() -> dict[str, str]:
    try:
        data = json.loads(_name_cache_path().read_text(encoding="utf-8"))
        return {str(key): str(value) for key, value in data.items()}
    except (OSError, ValueError, TypeError):
        return {}


def _save_name_cache(names: dict[str, str]) -> None:
    path = _name_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_character_names(ids: Iterable[str], timeout: float = 8.0) -> dict[str, str]:
    """Resolve character IDs through the public ESI names endpoint, with cache."""
    wanted = [str(item) for item in ids if str(item).isascii() and str(item).isdecimal()]
    if not wanted:
        return {}
    cache = _load_name_cache()
    result = {item: cache[item] for item in wanted if item in cache}
    missing = [item for item in wanted if item not in result]
    if not missing:
        return result
    payload = json.dumps([int(item) for item in missing]).encode("utf-8")
    request = urllib.request.Request(
        "https://esi.evetech.net/universe/names/",
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "EVE-Sequencer/0.1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        for item in data:
            if item.get("category") == "character":
                result[str(item["id"])] = str(item["name"])
                cache[str(item["id"])] = str(item["name"])
        _save_name_cache(cache)
    except Exception:
        return result
    return result


def parse_launcher_data(command_line: Iterable[str] | None) -> tuple[str | None, str | None]:
    """Decode EVE's /LauncherData= base64: accountID:characterID."""
    if not command_line:
        return None, None
    for argument in command_line:
        match = LAUNCHER_RE.search(str(argument))
        if not match:
            continue
        try:
            decoded = base64.b64decode(match.group(1)).decode("utf-8", "replace")
        except Exception:
            continue
        # eve-online:tranquility::<accountID>:<charID>
        parts = decoded.split(":")
        if len(parts) >= 2 and parts[-1].isdigit() and parts[-2].isdigit():
            return parts[-2], parts[-1]
    return None, None


def running_clients() -> list[RunningClient]:
    result: list[RunningClient] = []
    for process in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if (process.info.get("name") or "").lower() != "exefile.exe":
                continue
            command_line = process.info.get("cmdline") or []
            profile = ""
            for argument in command_line:
                match = PROFILE_RE.search(str(argument))
                if match:
                    profile = match.group(1)
                    break
            account_id, char_id = parse_launcher_data(command_line)
            result.append(RunningClient(int(process.info["pid"]), profile, account_id, char_id))
        except (psutil.Error, OSError, KeyError, ValueError):
            continue
    return result


def eve_is_running() -> bool:
    """Fast name-only check used before touching settings files."""
    for process in psutil.process_iter(["name"]):
        try:
            name = (process.info.get("name") or "").lower()
            if name in {"exefile.exe", "eve-online.exe"}:
                return True
        except psutil.Error:
            continue
    return False


def _safe_label(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(label)).strip("._")
    return cleaned[:80] or "settings"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_targets(source: SettingsFile, targets: Iterable[Path], profile_dir: Path) -> list[Path]:
    profile = validate_profile(profile_dir, profile_dir.parent)
    source_path = source.path.resolve()
    result: list[Path] = []
    for target in targets:
        path = Path(target).resolve()
        if path.parent != profile or path == source_path:
            continue
        if source.name.startswith("core_char_"):
            if not CHAR_RE.match(path.name):
                continue
        elif source.name.startswith("core_user_"):
            if not USER_RE.match(path.name):
                continue
        else:
            raise SettingsError("Unsupported settings file type.")
        if not path.is_file():
            raise SettingsError(f"Target does not exist: {path}")
        result.append(path)
    if not result:
        raise SettingsError("No valid targets selected.")
    return result


def copy_settings(source: SettingsFile, targets: Iterable[Path], profile_dir: Path,
                  require_game_closed: bool = False,
                  label: str = "settings") -> CopyResult:
    """Back up targets, then copy the source bytes atomically into each target."""
    if require_game_closed and eve_is_running():
        raise EveRunningError("Close all EVE Online clients before copying settings.")
    if not source.path.is_file():
        raise SettingsError(f"Source does not exist: {source.path}")
    target_paths = _safe_targets(source, targets, profile_dir)
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    backup = backup_root() / f"{stamp}-{_safe_label(label)}"
    backup.mkdir(parents=True, exist_ok=False)
    manifest = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source": str(source.path),
        "source_sha256": _sha256(source.path),
        "targets": [],
    }
    for target in target_paths:
        before_hash = _sha256(target)
        backup_file = backup / target.name
        shutil.copy2(target, backup_file)
        manifest["targets"].append({
            "path": str(target),
            "before_sha256": before_hash,
            "backup": str(backup_file),
        })
    (backup / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    source_bytes = source.path.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    for target in target_paths:
        fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(source_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, target)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        if _sha256(target) != source_hash:
            raise SettingsError(f"Verification failed after writing {target.name}")
    return CopyResult(backup, source.path, tuple(target_paths), source_hash)


def backup_profile(profile_dir: Path, label: str = "profile") -> Path:
    profile = Path(profile_dir)
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    if not profile.is_dir():
        raise SettingsError("Profile does not exist.")
    destination = backup_root() / f"{stamp}-{_safe_label(label)}"
    destination.mkdir(parents=True, exist_ok=False)
    for path in profile.iterdir():
        if path.is_file() and path.suffix == ".dat":
            shutil.copy2(path, destination / path.name)
    (destination / "manifest.json").write_text(
        json.dumps({"created_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "profile": str(profile)},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return destination


def delete_character(file: SettingsFile, profile_dir: Path, label: str = "delete-char") -> Path:
    """Move a character settings file to a backup, then remove it from the profile."""
    if file.kind != "char" or not CHAR_RE.match(file.name):
        raise SettingsError("Only core_char_<id>.dat files can be deleted here.")
    profile = validate_profile(profile_dir, profile_dir.parent)
    path = file.path.resolve()
    if path.parent != profile:
        raise SettingsError("Character file is outside the selected profile.")
    if not path.is_file():
        raise SettingsError(f"Character file does not exist: {path}")
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    destination = backup_root() / f"{stamp}-{_safe_label(label)}"
    destination.mkdir(parents=True, exist_ok=False)
    backup_file = destination / path.name
    shutil.copy2(path, backup_file)
    (destination / "manifest.json").write_text(
        json.dumps({
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "profile": str(profile),
            "deleted": str(path),
            "backup": str(backup_file),
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    path.unlink()
    return backup_file
