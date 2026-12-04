"""Dark theme for the EVE Sequencer settings UI.

The DWM wall already uses its own dark native palette; this module makes the
PySide6 settings window match it by default.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

DARK_QSS = """
QWidget {
    background-color: #171a20;
    color: #e6e9ef;
}
QMainWindow, QDialog {
    background-color: #171a20;
}
QTabWidget::pane {
    border: 1px solid #2c323d;
    background-color: #171a20;
}
QTabBar::tab {
    background: #1d2128;
    color: #b9c1cf;
    padding: 8px 16px;
    border: 1px solid #2c323d;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: #242932;
    color: #ffffff;
    border-bottom: 2px solid #3f8cff;
}
QTabBar::tab:hover {
    background: #242932;
}
QTableWidget {
    background-color: #101216;
    alternate-background-color: #171a20;
    gridline-color: #2c323d;
    selection-background-color: #2f4d7a;
    selection-color: #ffffff;
    border: 1px solid #2c323d;
}
QHeaderView::section {
    background-color: #1d2128;
    color: #c8ced8;
    border: 1px solid #2c323d;
    padding: 5px;
}
QPushButton {
    background-color: #242932;
    color: #e6e9ef;
    border: 1px solid #3a4250;
    border-radius: 4px;
    padding: 6px 12px;
}
QPushButton:hover {
    background-color: #2d3440;
    border-color: #4b5666;
}
QPushButton:pressed {
    background-color: #1b2028;
}
QPushButton:disabled {
    color: #6b7380;
    background-color: #1b1f26;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QListWidget {
    background-color: #101216;
    color: #e6e9ef;
    border: 1px solid #303744;
    border-radius: 3px;
    padding: 4px;
    selection-background-color: #2f4d7a;
    selection-color: #ffffff;
}
QComboBox QAbstractItemView {
    background: #101216;
    color: #e6e9ef;
    selection-background-color: #2f4d7a;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
}
QStatusBar {
    background: #1d2128;
    color: #b9c1cf;
}
QToolTip {
    background-color: #242932;
    color: #e6e9ef;
    border: 1px solid #3a4250;
    padding: 4px;
}
QMenu {
    background-color: #1d2128;
    color: #e6e9ef;
    border: 1px solid #303744;
}
QMenu::item:selected {
    background-color: #2f4d7a;
}
QScrollBar:vertical {
    background: #171a20;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #3a4250;
    min-height: 24px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #4b5666;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#171a20",
        QPalette.ColorRole.WindowText: "#e6e9ef",
        QPalette.ColorRole.Base: "#101216",
        QPalette.ColorRole.AlternateBase: "#1d2128",
        QPalette.ColorRole.ToolTipBase: "#242932",
        QPalette.ColorRole.ToolTipText: "#e6e9ef",
        QPalette.ColorRole.Text: "#e6e9ef",
        QPalette.ColorRole.Button: "#242932",
        QPalette.ColorRole.ButtonText: "#e6e9ef",
        QPalette.ColorRole.BrightText: "#ff6b6b",
        QPalette.ColorRole.Link: "#6fb1ff",
        QPalette.ColorRole.Highlight: "#3f8cff",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: "#7f8898",
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#6b7380"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, QColor("#1b1f26"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor("#15181e"))
    app.setPalette(palette)
    app.setStyleSheet(DARK_QSS)
