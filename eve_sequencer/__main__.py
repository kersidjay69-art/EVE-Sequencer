"""Entry point for EVE Sequencer."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from . import APP_NAME
from .app import EveSequencerApp
from .theme import apply_dark_theme
from .ui import MainWindow


def setup_logging(debug: bool, log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stderr),
        ],
    )


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EVE Sequencer - focus sequencer and live DWM wall")
    base = _base_dir()
    parser.add_argument("--config", type=Path, default=base / "config.json")
    parser.add_argument("--no-wall", action="store_true", help="Disable the DWM preview wall")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(args.debug, base / "sequencer.log")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    apply_dark_theme(app)

    controller = EveSequencerApp(app, args.config, no_wall=args.no_wall)
    window = MainWindow(controller)
    controller.attach_ui(window)
    if not controller.config.start_minimized or controller.tray is None:
        window.show()
    try:
        return app.exec()
    finally:
        controller.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
