# Changelog

## 1.2.2 — 2026-12-26

### Fixed

- Main client is excluded from the wall again, including its preview tile and
  simulation. The wall shows alts only.

## 1.2.1 — 2026-12-26

### Changed

- Reordering tiles directly on the wall now requires holding the tile for
  **2 seconds** before dragging. Quick clicks keep focusing the window normally.

## 1.2.0 — 2026-12-26

### Added

- Per-window **Included** checkbox in the Windows tab (checked by default).
  Unchecking removes the window from manual hotkey switching and cycles while
  preserving its saved references for later re-inclusion.
- Wall grid preview in the Wall tab with character names only, plus drag-to-
  arrange tile order.
- Direct drag-to-reorder on the wall itself.
- Character name overlay in the top-left corner of each wall tile.
- Configurable wall tile order (`wall.tile_order`).
- Beta **EVE-O-Preview style switching** setting: minimal
  `SetForegroundWindow` / `SetFocus` activation without focus confirmation.

### Changed

- The wall now shows all running EVE clients, including the main.
- Wall labels use the character nickname rather than the custom window label.

## 1.1.2 — 2026-12-26

### Changed

- Fast focus is now **always enabled** and the "Fast focus (beta)" toggle was
  removed from General settings. Use the existing manual-switch delay or cycle
  focus delay/cooldown if wider timing margins are needed.

## 1.1.1 — 2026-12-22

### Added

- **Input lock after manual switch** setting in the Switch tab.
- **Cancel cycle input lock on manual switch** option (enabled by default).
  A manual switch now clears the remaining post-cycle lock before focusing,
  so the first module activation is not swallowed. It can be disabled if the
  post-cycle guard is preferred.

## 1.1.0 — 2026-12-15

### Added

- **Fast focus (beta)** setting in General settings: shorter focus-confirmation
  polling for quicker switching (optional, off by default).
- **Manual switch delay** (default 250 ms) with queued rapid clicks, so quick
  Next/Previous input does not skip windows.
- Multiple named **switching presets**, each with its own windows and
  Next/Previous hotkeys.
- Offline window handling in Cycles and Switch: saved windows stay visible in
  grey, keep their selection, and are skipped (not deleted) when a cycle starts.
- Global alt order in the **Windows** tab with drag-and-drop rows and Move
  up/down. Cycle order follows the global order and is resynchronized on
  changes.
- "First alt" now selects the first non-main window in the current order.

### Fixed

- Duplicate-profile windows could be remapped to another offline/online
  character; stable `profile#characterID` keys are now preserved.
- Saved role/label values under stable keys were ignored during discovery.
- Starting a cycle failed if any saved window was offline.
- Dragging rows could remove the source row (for example, an alt disappearing
  from the list).
- Trigger key releases with modifiers could stay stuck when the modifier was
  released first.
- Import into selected settings file raised a TypeError.
- Malformed or non-object config JSON could crash startup or be silently
  overwritten; invalid configs are now backed up as `config.broken-*.json`.
- Input lock blocked all keyboard shortcuts, including Alt+Tab/Win/Ctrl;
  system shortcuts now remain usable.
- Settings copy/delete/import errors now show a UI message instead of failing
  silently in the Qt slot.
- Hook shutdown no longer performs a duplicate unhook.
- Hardened character-ID validation for portrait/name lookups, symlink handling,
  and backup labels.
- Dead/obsolete code removed: timer/auto-advance backend, settings notes,
  unused Win32 helpers, unused translation keys, and stale bytecode.

### Build

- Dependencies pinned: `PySide6==6.11.1`, `psutil==7.2.2`, PyInstaller `6.22.3`.
- Build uses `--noupx`.
- Unsigned executable with author/version metadata and GitHub link.

## 1.0.0 — 2026-12-04

Initial public release: focus switching, DWM preview wall, keyboard/mouse
triggers, manual switching, and the safety scope documented in the README.
