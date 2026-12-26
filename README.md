# EVE Sequencer

Focus-only window sequencer and live DWM preview wall for EVE Online multiboxing.

**Author:** Kersid Jay ([@kersidjay69-art](https://github.com/kersidjay69-art))  
**Repository:** https://github.com/kersidjay69-art/EVE-Sequencer  
**Changelog:** [CHANGELOG.md](CHANGELOG.md)  
**Version:** 1.2.2  
**License:** MIT

EVE Sequencer is an independent desktop helper. It is not affiliated with,
endorsed by, or approved by CCP Games.

## What it does

- Finds running `exefile.exe` clients and their `trinityWindow` windows.
- Reads the settings profile from the client command line.
- Lets you mark one main and any number of alts, with custom labels.
- Each window has an **Included** checkbox in the Windows tab. Unchecking it
  removes that window from manual hotkey switching and from cycles while keeping
  its saved references; rechecking restores it.
- Cycles through a chosen list of windows with a manually assigned start hotkey.
- Advances a cycle on:
  - a specific keyboard key;
  - **any keyboard key**;
  - **any mouse click**, optionally requiring 2–20 clicks.
- Manual switching between selected windows with keyboard or mouse buttons,
  including Mouse 4 / Mouse 5, with a configurable manual-switch delay.
- Rapid manual-switch clicks are queued and applied at the configured delay
  instead of being dropped, so windows are not skipped.
- Multiple named switching presets, each with its own window set and hotkeys.
- Offline windows remain visible in cycle/switch lists (grey) and keep their
  selection; running clients are shown normally.
- A global alt order can be set in the **Windows** tab by dragging rows or with
  **Move up / Move down**; it controls manual switching and the order of cycle
  windows. Existing cycles are migrated once and resynchronized on later order changes.
- Focus delay, cooldown, input lock, and end/abort focus behaviour.
- Fast focus is always enabled for quicker window switching. If windows are
  skipped on a slow machine, increase the manual-switch delay or the cycle
  focus delay/cooldown.
- Beta **EVE-O-Preview style switching**: minimal `SetForegroundWindow` /
  `SetFocus` activation without foreground confirmation, selectable in General
  settings.
- Live DWM thumbnail wall on a selected monitor, with optional layout
  simulation for testing.
- Wall grid preview with character names and drag-to-arrange tile order. The
  same order can be changed by holding a wall tile for 2 seconds and dragging it.
- Character name is drawn in the top-left corner of every wall tile.
- Saves window geometry, labels, cycles, manual-switch selection, wall tile
  order, and window inclusion.
- Dark theme, English/Russian UI, tray support.

## What it deliberately does not do

- No keyboard or mouse input is sent to EVE.
- No input broadcasting or multiplexing.
- No DLL injection, process memory reading, packet inspection, or client patching.
- No game-file modification and no game-window move/resize.
- No automatic timer switching.

The program observes input with low-level Windows hooks. Trigger key-downs can
be briefly suppressed during a focus transition or the post-cycle input lock;
key-up events are never suppressed, so a command cannot stay logically held.
The input lock blocks only unmodified keys and leaves Alt/Win/Ctrl system
shortcuts usable. This is local input blocking, not input injection.

## How it works

- Discovery: `EnumWindows` + `psutil.Process(pid)` for each EVE window. Duplicate
  `settingsprofile` values are made stable with a `#<characterID>` suffix.
- Focus: `SwitchToThisWindow` / `SetWindowPos` / `SetFocus` with a short
  foreground confirmation. Beta EVE-O-Preview style mode uses
  `SetForegroundWindow` / `SetFocus` only.
- Preview wall: DWM thumbnails of running EVE alt windows. The main client is
  not shown on the wall. The tile order is configurable and the character name
  is overlaid on the top-left of each tile.
- Input: `WH_KEYBOARD_LL` and `WH_MOUSE_LL` hooks. Injected events are ignored.
- Mouse side buttons are read through `WM_XBUTTONDOWN` / `WM_XBUTTONUP`.

## Requirements

- Windows 10/11 x64
- Python 3.14 (tested on 3.14.5)
- PySide6
- psutil

## Run from source

```powershell
cd "EVE Sequencer"
python -m pip install -r requirements.txt
python -m eve_sequencer
```

Optional:

```powershell
python -m eve_sequencer --config .\config.json --debug
```

`config.json` is created next to the entry point on first run.

## Build

```powershell
cd "EVE Sequencer"
.\build.ps1
```

The PyInstaller output is:

```text
dist\EVE Sequencer\EVE Sequencer.exe
```

Ship the **whole** `dist\EVE Sequencer` folder, not only the exe.

Version metadata is read from `version_info.txt`. The executable is not
cryptographically signed; the metadata identifies the author and the
repository. A real Authenticode signature requires a code-signing certificate.

## Triggers

A cycle has a start hotkey and a list of trigger entries:

- **Add trigger** — capture one keyboard key;
- **Any keyboard key** — any key on the keyboard;
- **Any mouse click** — any mouse button; a dialog asks how many clicks are
  required (1–20).

Mouse 4/5 can also be assigned to the manual Next/Previous actions.

## Manual switching

Open the **Switch** tab:

1. Choose a preset, or use **Add preset**, **Rename**, and **Remove preset**.
2. Tick the windows that should participate. Offline saved windows are shown in
   grey and stay selected.
3. Assign **Next window** and **Previous window** by pressing a key or a mouse
   button over the hotkey field.
4. Set **Manual switch delay** if you click faster than the focus settles; clicks
   are queued and processed with this delay.
5. Set **Input lock after manual switch** if a post-switch keyboard lock is
   wanted. **Cancel cycle input lock on manual switch** clears any remaining
   post-cycle lock when switching manually.
6. Click **Save switching**.

Each preset stores its own window set and hotkeys. The selection is kept
separately and is not rebuilt from transient checkbox state. If fewer than two
selected windows are running, manual switching is a no-op.

Cycle windows behave the same way: saved windows are shown even while their
clients are offline, in grey, and checked windows are persisted exactly.
Starting a cycle skips offline windows and uses the running ones; it does not
delete them from the cycle. "First alt" means the first non-main window in the
cycle order, which follows the global Windows-tab order.

## Wall

The wall renders live DWM thumbnails of running EVE alt windows; the main client
is not shown. It is disabled by default. The Wall tab contains a
name-only grid preview; drag tiles there or hold a tile on the wall for two
seconds and drag it to change tile order. The character name is shown at the
top-left of every tile. A simulation
mode can fill the layout with duplicate thumbnail tiles for testing a monitor
layout; labels of simulated duplicates end with `*`.

DWM thumbnails do not work for exclusive-fullscreen clients; use windowed or
borderless mode.

## Config and privacy

`config.json` and `sequencer.log` are local-only and are excluded from git.
They can contain character names, profile names, and window positions. Do not
publish them.

`config.example.json` is a sanitized example. Replace profile names and hotkeys
with your own. If `config.json` is malformed, a copy is saved as
`config.broken-<timestamp>.json` before defaults are loaded.

## Tests

```powershell
python -m unittest discover -s tests
```

Current suite: 45 tests.

## EULA / third-party policy

This project is a focus switcher and window-preview utility. It does not
automate gameplay actions or send input to the game. It may still fall under
CCP's third-party software policy, which is broad and discretionary:

https://support.eveonline.com/hc/en-us/articles/8564030965660-Third-Party-Policies

Use at your own risk. Do not use it for input broadcasting, botting, or any
form of gameplay automation.

## License

MIT. See [LICENSE](LICENSE).
