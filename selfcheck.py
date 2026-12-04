"""Static compliance check: no game input APIs in the source tree."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORBIDDEN = {
    "SendInput": re.compile(r"\bSendInput\s*\("),
    "keybd_event": re.compile(r"\bkeybd_event\s*\("),
    "mouse_event": re.compile(r"\bmouse_event\s*\("),
    "PostMessageW": re.compile(r"\bPostMessageW\s*\("),
    "SendMessageW": re.compile(r"\bSendMessageW\s*\("),
}
ALLOWED_CONTEXT = "selfcheck.py"


def main() -> int:
    failures: list[str] = []
    for path in sorted(ROOT.rglob("*.py")):
        if path.name == ALLOWED_CONTEXT or "tests" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for name, pattern in FORBIDDEN.items():
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                failures.append(f"{path.relative_to(ROOT)}:{line}: forbidden {name}")
    if failures:
        print("Forbidden game-input APIs found:")
        for item in failures:
            print("  " + item)
        return 1
    print("OK: no SendInput/keybd_event/mouse_event/PostMessageW/SendMessageW in source.")
    set_window_pos = []
    for path in sorted(ROOT.rglob("*.py")):
        if path.name == ALLOWED_CONTEXT:
            continue
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if "SetWindowPos" in line:
                set_window_pos.append(f"{path.relative_to(ROOT)}:{index}")
    if set_window_pos:
        print("SetWindowPos occurrences (focus z-order / wall; no game resize or move):")
        for item in set_window_pos:
            print("  " + item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
