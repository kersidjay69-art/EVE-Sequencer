"""PySide6 settings window for EVE Sequencer."""

from __future__ import annotations

import logging
import os
import shutil
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal, QTimer, QSize, QRect
from PySide6.QtGui import QBrush, QColor, QCloseEvent, QIcon, QKeyEvent, QPainter, QPixmap, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import win32
from . import i18n
from . import settings_store
from . import AUTHOR, AUTHOR_HANDLE, GITHUB_URL, __version__, APP_NAME
from .config import Cycle, KeyBinding
from .settings_store import SettingsFile

log = logging.getLogger(__name__)


class HotkeyButton(QPushButton):
    changed = Signal(dict)

    def __init__(self, text: str = "Set key", parent=None, press_text: str = "Press key...",
                 mouse_capture: bool = False):
        super().__init__(text, parent)
        self._capturing = False
        self._mouse_capture = mouse_capture
        self._placeholder = text
        self._press_text = press_text
        self._binding: dict[str, Any] = {"vk": 0, "scan": 0, "mods": 0, "label": ""}
        self.setToolTip("Click, then press a key or mouse button. Esc cancels.")
        self.clicked.connect(self._begin_capture)

    @property
    def binding(self) -> dict[str, Any]:
        return dict(self._binding)

    def set_binding(self, binding: KeyBinding | dict[str, Any] | None):
        if binding is None:
            self._binding = {"vk": 0, "scan": 0, "mods": 0, "label": ""}
            self.setText(self._placeholder)
        elif isinstance(binding, KeyBinding):
            self._binding = binding.to_dict()
            self.setText(self._binding.get("label") or self._placeholder)
        else:
            self._binding = dict(binding)
            self.setText(self._binding.get("label") or self._placeholder)

    def _begin_capture(self):
        self._capturing = True
        self.setText(self._press_text)
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    def _cancel(self):
        self._capturing = False
        self.setText(self._binding.get("label") or self._placeholder)

    def focusOutEvent(self, event):
        if self._capturing:
            self._cancel()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        mouse_buttons = {
            Qt.MouseButton.LeftButton: (1, "Mouse left"),
            Qt.MouseButton.RightButton: (2, "Mouse right"),
            Qt.MouseButton.MiddleButton: (3, "Mouse middle"),
            Qt.MouseButton.BackButton: (4, "Mouse 4"),
            Qt.MouseButton.ForwardButton: (5, "Mouse 5"),
        }
        if self._capturing and self._mouse_capture and event.button() in mouse_buttons:
            number, label = mouse_buttons[event.button()]
            self._binding = {
                "vk": 0, "scan": 0, "mods": 0, "label": label,
                "mouse": True, "mouse_button": number,
            }
            self._capturing = False
            self.setText(label)
            self.changed.emit(dict(self._binding))
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if not self._capturing:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            event.accept()
            return
        vk = int(event.nativeVirtualKey() or 0)
        scan = int(event.nativeScanCode() or 0)
        if not vk:
            vk = int(event.key() or 0)
        if vk <= 0:
            return
        mods = 0
        modifiers = event.modifiers()
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            mods |= win32.MOD_CONTROL
        if modifiers & Qt.KeyboardModifier.AltModifier:
            mods |= win32.MOD_ALT
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            mods |= win32.MOD_SHIFT
        if modifiers & Qt.KeyboardModifier.MetaModifier:
            mods |= win32.MOD_WIN
        label = win32.binding_label(vk, scan, mods)
        self._binding = {"vk": vk, "scan": scan, "mods": mods, "label": label}
        self._capturing = False
        self.setText(label)
        self.changed.emit(dict(self._binding))
        event.accept()


class ReorderTableWidget(QTableWidget):
    """Table whose rows can be reordered by dragging without touching Qt's
    internal move machinery (which can remove the source row)."""

    rowsDropped = Signal(int, int)

    def __init__(self, rows: int, columns: int, parent=None):
        super().__init__(rows, columns, parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._drag_source = -1
        self._drag_start = None
        self._dragging = False

    def mousePressEvent(self, event):
        self._drag_source = -1
        self._dragging = False
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                self._drag_source = index.row()
                self._drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_source < 0 or self._drag_start is None:
            super().mouseMoveEvent(event)
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            super().mouseMoveEvent(event)
            return
        if not self._dragging:
            delta = event.position().toPoint() - self._drag_start
            if delta.manhattanLength() < QApplication.startDragDistance():
                super().mouseMoveEvent(event)
                return
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        index = self.indexAt(event.position().toPoint())
        if index.isValid():
            self.selectRow(index.row())
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._dragging:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                target = index.row()
                if target != self._drag_source:
                    self.rowsDropped.emit(self._drag_source, target)
            self._drag_source = -1
            self._drag_start = None
            self._dragging = False
            self.unsetCursor()
            event.accept()
            return
        self._drag_source = -1
        self._drag_start = None
        super().mouseReleaseEvent(event)


class WallPreviewList(QListWidget):
    """Text-only wall grid preview with drag reordering."""

    orderChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setUniformItemSizes(True)
        self.setIconSize(QSize(160, 90))
        self.setGridSize(QSize(172, 102))
        self.setSpacing(4)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setStyleSheet(
            "QListWidget { background: #0c0f14; border: 1px solid #2a303a; }"
            "QListWidget::item { background: #151a22; border: 1px solid #2a303a; border-radius: 3px; }"
        )

    def dropEvent(self, event):
        super().dropEvent(event)
        self.orderChanged.emit()


class MainWindow(QMainWindow):
    settings_names_ready = Signal(dict)
    settings_portraits_ready = Signal(dict)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.lang = getattr(app.config, "language", "en")
        self._updating = False
        self._loading_cycle = False
        self._settings_server: Path | None = None
        self._settings_profile: Path | None = None
        self._settings_char_files: list[SettingsFile] = []
        self._settings_user_files: list[SettingsFile] = []
        self._settings_names: dict[str, str] = {}
        self._settings_portraits: dict[str, QIcon] = {}
        self._settings_placeholder = QPixmap(44, 44)
        self._settings_placeholder.fill(QColor("#242932"))
        self._settings_account_map: dict[str, str] = settings_store.load_account_map()
        self._settings_running_chars: set[str] = set()
        self._settings_running_accounts: set[str] = set()
        self.settings_running = False
        self.setWindowTitle(APP_NAME)
        self.resize(1080, 780)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        self.tabs = QTabWidget(self)
        layout.addWidget(self.tabs, 1)
        self.log_view = QPlainTextEdit(self)
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        self.log_view.setMaximumHeight(140)
        layout.addWidget(self.log_view)
        self.status_label = QLabel("Starting...", self)
        layout.addWidget(self.status_label)
        self.setCentralWidget(central)

        self._build_windows_tab()
        self._build_cycles_tab()
        self._build_manual_tab()
        self._build_wall_tab()
        self._build_settings_tab()
        self._build_general_tab()
        self._build_about_tab()
        self.settings_names_ready.connect(self._settings_names_loaded)
        self.settings_portraits_ready.connect(self._settings_portraits_loaded)
        self.append_log(self._tr("EVE Sequencer ready. Focus stays manual; triggers are observed, never sent."))
        self.refresh_clients()
        self.refresh_cycles()
        i18n.apply_translations(self, self.lang)
        self._geometry_ready = False
        self._geometry_timer = QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.timeout.connect(self._save_window_geometry)
        self._restore_window_geometry()
        self._geometry_ready = True

    def _restore_window_geometry(self):
        config = self.app.config
        rect = QRect(config.window_x, config.window_y, config.window_width, config.window_height)
        screens = QApplication.screens()
        if screens and not any(screen.availableGeometry().contains(rect.center()) for screen in screens):
            available = screens[0].availableGeometry()
            rect = QRect(available.x() + 80, available.y() + 80,
                         min(1080, available.width() - 160), min(780, available.height() - 160))
        self.setGeometry(rect)

    def _save_window_geometry(self):
        if not getattr(self, "_geometry_ready", False):
            return
        rect = self.geometry()
        self.app.config.window_x = rect.x()
        self.app.config.window_y = rect.y()
        self.app.config.window_width = rect.width()
        self.app.config.window_height = rect.height()
        try:
            self.app.config.save()
        except OSError:
            log.exception("Could not save window geometry")

    def moveEvent(self, event):
        super().moveEvent(event)
        if getattr(self, "_geometry_ready", False):
            self._geometry_timer.start(700)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_geometry_ready", False):
            self._geometry_timer.start(700)

    def _tr(self, text: str) -> str:
        return i18n.translate(self.lang, text)

    def _trf(self, text: str, **kwargs) -> str:
        return i18n.translate_format(self.lang, text, **kwargs)

    # ------------------------------------------------------------- windows tab

    def _build_windows_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.window_table = ReorderTableWidget(0, 6, tab)
        self.window_table.rowsDropped.connect(self._move_window_to)
        self.window_table.setHorizontalHeaderLabels(["Profile", "Nick", "Monitor", "Role", "Label", "Included"])
        self.window_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.window_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.window_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.window_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.window_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.window_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.window_table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.window_table.setAlternatingRowColors(True)
        self.window_table.itemChanged.connect(self._window_item_changed)
        layout.addWidget(self.window_table, 1)

        buttons = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.app.refresh_clients)
        auto = QPushButton("Auto labels")
        auto.clicked.connect(self._auto_labels)
        make_main = QPushButton("Set selected as main")
        make_main.clicked.connect(self._set_selected_main)
        up = QPushButton(self._tr("Move up"))
        up.clicked.connect(lambda: self._move_window_row(-1))
        down = QPushButton(self._tr("Move down"))
        down.clicked.connect(lambda: self._move_window_row(1))
        buttons.addWidget(refresh)
        buttons.addWidget(auto)
        buttons.addWidget(make_main)
        buttons.addWidget(up)
        buttons.addWidget(down)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        drag_hint = QLabel(self._tr("Drag rows to change switching order"), tab)
        layout.addWidget(drag_hint)
        self.tabs.addTab(tab, "Windows")

    def refresh_clients(self):
        if self._updating:
            return
        self._updating = True
        try:
            order = {profile: index for index, profile in enumerate(self.app.config.window_order)}
            clients = sorted(
                self.app.clients.values(),
                key=lambda client: (order.get(client.profile, len(order) + 1), client.profile.lower()),
            )
            self.window_table.setRowCount(len(clients))
            for row, client in enumerate(clients):
                profile_item = QTableWidgetItem(client.profile)
                profile_item.setFlags(profile_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.window_table.setItem(row, 0, profile_item)
                nick_item = QTableWidgetItem(client.nickname or client.title)
                nick_item.setFlags(nick_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.window_table.setItem(row, 1, nick_item)
                monitor_item = QTableWidgetItem(str(client.monitor or "?"))
                monitor_item.setFlags(monitor_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.window_table.setItem(row, 2, monitor_item)
                role = QComboBox()
                role.addItem(self._tr("Main"), "main")
                role.addItem(self._tr("Alt"), "alt")
                role.setCurrentIndex(0 if client.role == "main" else 1)
                role.currentIndexChanged.connect(lambda _index, p=client.profile, combo=role: self._role_changed(p, combo))
                self.window_table.setCellWidget(row, 3, role)
                label_item = QTableWidgetItem(client.label)
                self.window_table.setItem(row, 4, label_item)
                included_item = QTableWidgetItem()
                included_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable |
                    Qt.ItemFlag.ItemIsUserCheckable
                )
                included_item.setCheckState(
                    Qt.CheckState.Checked if self.app.client_included(client.profile)
                    else Qt.CheckState.Unchecked
                )
                self.window_table.setItem(row, 5, included_item)
            self._refresh_window_labels()
            self._settings_update_from_clients()
            self.refresh_manual_list()
            self.refresh_wall_preview()
            self.log_view.ensureCursorVisible()
        finally:
            self._updating = False

    def _role_changed(self, profile: str, combo: QComboBox):
        if self._updating:
            return
        self.app.set_client_role(profile, str(combo.currentData()))

    def _window_item_changed(self, item: QTableWidgetItem):
        if self._updating:
            return
        profile_item = self.window_table.item(item.row(), 0)
        if profile_item is None:
            return
        if item.column() == 4:
            self.app.set_client_label(profile_item.text(), item.text())
        elif item.column() == 5:
            self.app.set_client_included(
                profile_item.text(), item.checkState() == Qt.CheckState.Checked)

    def _auto_labels(self):
        self.app.config.auto_labels()
        self.app.config.save()
        self.app.refresh_clients()
        self.refresh_cycles()

    def _set_selected_main(self):
        row = self.window_table.currentRow()
        if row < 0:
            return
        item = self.window_table.item(row, 0)
        if item:
            self.app.set_client_role(item.text(), "main")

    def _move_window_row(self, delta: int):
        row = self.window_table.currentRow()
        if row < 0:
            return
        self._move_window_to(row, row + delta)

    def _move_window_to(self, source: int, target: int):
        visible = []
        for index in range(self.window_table.rowCount()):
            item = self.window_table.item(index, 0)
            if item:
                visible.append(item.text())
        if not (0 <= source < len(visible) and 0 <= target < len(visible)):
            return
        if source == target:
            return
        profile = visible.pop(source)
        visible.insert(target, profile)
        visible_set = set(visible)
        # Preserve offline/non-visible profiles in their slots while applying
        # the new relative order of the visible rows.
        new_order = []
        visible_iter = iter(visible)
        for stored in self.app.config.window_order:
            if stored in visible_set:
                candidate = next(visible_iter, None)
                if candidate is not None:
                    new_order.append(candidate)
            else:
                new_order.append(stored)
        new_order.extend(profile for profile in visible if profile not in new_order)
        self.app.config.window_order = list(dict.fromkeys(new_order))
        self.app.sync_cycles_to_window_order()
        self.refresh_clients()
        if 0 <= target < self.window_table.rowCount():
            self.window_table.setCurrentCell(target, 0)

    # -------------------------------------------------------------- cycles tab

    def _build_cycles_tab(self):
        tab = QWidget()
        layout = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.cycle_list = QListWidget(tab)
        self.cycle_list.currentRowChanged.connect(self._cycle_selected)
        left.addWidget(self.cycle_list, 1)
        add = QPushButton("Add cycle")
        add.clicked.connect(self._add_cycle)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove_cycle)
        start = QPushButton("Start selected")
        start.clicked.connect(self._start_selected_cycle)
        left.addWidget(add)
        left.addWidget(remove)
        left.addWidget(start)
        left_widget = QWidget(tab)
        left_widget.setLayout(left)
        layout.addWidget(left_widget, 1)

        right = QWidget(tab)
        form = QFormLayout(right)
        self.cycle_name = QLineEdit(right)
        form.addRow("Name", self.cycle_name)
        self.cycle_start = HotkeyButton("Set start hotkey", right)
        form.addRow("Start hotkey", self.cycle_start)
        self.cycle_windows = QListWidget(right)
        self.cycle_windows.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        form.addRow("Windows (checked = in cycle)", self.cycle_windows)
        window_buttons = QHBoxLayout()
        up = QPushButton("Up")
        up.clicked.connect(lambda: self._move_cycle_item(-1))
        down = QPushButton("Down")
        down.clicked.connect(lambda: self._move_cycle_item(1))
        window_buttons.addWidget(up)
        window_buttons.addWidget(down)
        window_buttons.addStretch(1)
        form.addRow("", self._wrap(window_buttons))
        self.cycle_triggers = QListWidget(right)
        form.addRow("Triggers", self.cycle_triggers)
        trigger_row = QHBoxLayout()
        self.add_trigger = HotkeyButton("Add trigger", right)
        self.add_trigger.changed.connect(self._trigger_captured)
        self.add_any_trigger = QPushButton("Any keyboard key", right)
        self.add_any_trigger.clicked.connect(self._add_any_trigger)
        self.add_mouse_trigger = QPushButton("Any mouse click", right)
        self.add_mouse_trigger.clicked.connect(self._add_mouse_trigger)
        remove_trigger = QPushButton("Remove trigger")
        remove_trigger.clicked.connect(self._remove_trigger)
        trigger_row.addWidget(self.add_trigger)
        trigger_row.addWidget(self.add_any_trigger)
        trigger_row.addWidget(self.add_mouse_trigger)
        trigger_row.addWidget(remove_trigger)
        form.addRow("", self._wrap(trigger_row))
        self.cycle_cooldown = QSpinBox(right)
        self.cycle_cooldown.setRange(0, 10000)
        self.cycle_cooldown.setSuffix(" ms")
        form.addRow("Cooldown", self.cycle_cooldown)
        self.cycle_input_lock = QSpinBox(right)
        self.cycle_input_lock.setRange(0, 30000)
        self.cycle_input_lock.setSuffix(" ms")
        form.addRow("Input lock after cycle", self.cycle_input_lock)
        self.cycle_delay = QSpinBox(right)
        self.cycle_delay.setRange(0, 10000)
        self.cycle_delay.setSuffix(" ms")
        form.addRow("Focus delay", self.cycle_delay)
        self.cycle_end_first = QCheckBox("Focus first alt at the end", right)
        self.cycle_end_main = QCheckBox("Focus main at the end", right)
        form.addRow("", self.cycle_end_first)
        form.addRow("", self.cycle_end_main)
        self.cycle_abort_first = QCheckBox("Focus first alt on abort", right)
        self.cycle_abort_main = QCheckBox("Focus main on abort", right)
        form.addRow("", self.cycle_abort_first)
        form.addRow("", self.cycle_abort_main)
        save = QPushButton("Save cycle", right)
        save.clicked.connect(self._save_cycle)
        form.addRow("", save)
        layout.addWidget(right, 2)
        self.tabs.addTab(tab, "Cycles")

    @staticmethod
    def _wrap(layout) -> QWidget:
        widget = QWidget()
        widget.setLayout(layout)
        return widget

    def refresh_cycles(self):
        selected = self.current_cycle_id()
        self.cycle_list.blockSignals(True)
        self.cycle_list.clear()
        for cycle in self.app.config.cycles:
            item = QListWidgetItem(cycle.name)
            item.setData(Qt.ItemDataRole.UserRole, cycle.id)
            self.cycle_list.addItem(item)
        self.cycle_list.blockSignals(False)
        if selected:
            for row in range(self.cycle_list.count()):
                if self.cycle_list.item(row).data(Qt.ItemDataRole.UserRole) == selected:
                    self.cycle_list.setCurrentRow(row)
                    break
            else:
                if self.cycle_list.count():
                    self.cycle_list.setCurrentRow(0)
        elif self.cycle_list.count():
            self.cycle_list.setCurrentRow(0)
        else:
            self._load_cycle(None)

    def current_cycle_id(self) -> str | None:
        item = self.cycle_list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _cycle_selected(self, row: int):
        if row < 0:
            return
        item = self.cycle_list.item(row)
        cycle = self.app.config.cycle_by_id(str(item.data(Qt.ItemDataRole.UserRole)))
        self._load_cycle(cycle)

    def _load_cycle(self, cycle: Cycle | None):
        self._loading_cycle = True
        try:
            enabled = cycle is not None
            for widget in (self.cycle_name, self.cycle_start, self.cycle_windows, self.cycle_triggers,
                           self.cycle_cooldown, self.cycle_delay, self.cycle_end_first, self.cycle_end_main,
                           self.cycle_abort_first, self.cycle_abort_main, self.add_trigger,
                           self.cycle_input_lock,
                           self.add_any_trigger, self.add_mouse_trigger):
                widget.setEnabled(enabled)
            self.cycle_windows.clear()
            if cycle is None:
                self.cycle_name.clear()
                self.cycle_start.set_binding(None)
                self.cycle_triggers.clear()
                return
            self.cycle_name.setText(cycle.name)
            self.cycle_start.set_binding(cycle.start_hotkey)
            self.cycle_cooldown.setValue(cycle.cooldown_ms)
            self.cycle_input_lock.setValue(cycle.input_lock_ms)
            self.cycle_delay.setValue(cycle.delay_ms)
            self.cycle_end_first.setChecked(cycle.focus_first_alt)
            self.cycle_end_main.setChecked(cycle.focus_main)
            self.cycle_abort_first.setChecked(cycle.abort_focus_first_alt)
            self.cycle_abort_main.setChecked(cycle.abort_focus_main)
            ordered = self.app._resolve_window_refs(cycle.windows, keep_unresolved=True)
            for profile in ordered:
                self._add_window_item(profile, True)
            for profile in sorted(self.app.clients):
                if profile not in ordered:
                    self._add_window_item(profile, False)
            self.cycle_triggers.clear()
            for trigger in cycle.triggers:
                item = QListWidgetItem(trigger.label)
                item.setData(Qt.ItemDataRole.UserRole, trigger.to_dict())
                self.cycle_triggers.addItem(item)
        finally:
            self._loading_cycle = False

    def _add_window_item(self, profile: str, checked: bool):
        item = QListWidgetItem(self._profile_display(profile))
        item.setData(Qt.ItemDataRole.UserRole, profile)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        included = self.app.client_included(profile)
        item.setForeground(QBrush(QColor(
            "#f0f0f0" if profile in self.app.clients and included else "#777777")))
        if not included:
            item.setToolTip(self._tr("Excluded from switching and cycles"))
        self.cycle_windows.addItem(item)

    def _profile_display(self, profile: str) -> str:
        client = self.app.clients.get(profile)
        if client is not None:
            nickname = (client.nickname or "").strip()
            if not nickname or nickname.casefold() in {"eve", profile.casefold()}:
                return profile
            return f"{profile} ({nickname})"
        saved = self.app.config.clients.get(profile)
        label = saved.label if saved else ""
        return f"{label} — {profile}" if label else profile

    def _refresh_window_labels(self):
        if self._loading_cycle:
            return
        for row in range(self.cycle_windows.count()):
            item = self.cycle_windows.item(row)
            profile = str(item.data(Qt.ItemDataRole.UserRole))
            item.setText(self._profile_display(profile))
            included = self.app.client_included(profile)
            item.setForeground(QBrush(QColor(
                "#f0f0f0" if profile in self.app.clients and included else "#777777")))
            if not included:
                item.setToolTip(self._tr("Excluded from switching and cycles"))

    def _move_cycle_item(self, delta: int):
        row = self.cycle_windows.currentRow()
        if row < 0:
            return
        target = row + delta
        if not 0 <= target < self.cycle_windows.count():
            return
        item = self.cycle_windows.takeItem(row)
        self.cycle_windows.insertItem(target, item)
        self.cycle_windows.setCurrentRow(target)

    def _trigger_captured(self, binding: dict):
        item = QListWidgetItem(binding.get("label") or win32.binding_label(binding["vk"], binding["scan"], binding["mods"]))
        item.setData(Qt.ItemDataRole.UserRole, binding)
        self.cycle_triggers.addItem(item)
        self.add_trigger.set_binding(None)

    def _add_any_trigger(self):
        binding = {"vk": 0, "scan": 0, "mods": 0, "label": "Any keyboard key", "any_key": True}
        item = QListWidgetItem("Any keyboard key")
        item.setData(Qt.ItemDataRole.UserRole, binding)
        self.cycle_triggers.addItem(item)

    def _add_mouse_trigger(self):
        count, ok = QInputDialog.getInt(
            self, "Any mouse click", "How many clicks to trigger?", 1, 1, 20)
        if not ok:
            return
        label = "Any mouse click" if count == 1 else f"Any mouse click x{count}"
        binding = {"vk": 0, "scan": 0, "mods": 0, "label": label,
                   "mouse": True, "mouse_button": 0, "click_count": count}
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, binding)
        self.cycle_triggers.addItem(item)

    def _remove_trigger(self):
        row = self.cycle_triggers.currentRow()
        if row >= 0:
            self.cycle_triggers.takeItem(row)

    def _save_cycle(self):
        cycle_id = self.current_cycle_id()
        if not cycle_id:
            return
        windows = []
        for row in range(self.cycle_windows.count()):
            item = self.cycle_windows.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                windows.append(str(item.data(Qt.ItemDataRole.UserRole)))
        triggers = []
        for row in range(self.cycle_triggers.count()):
            item = self.cycle_triggers.item(row)
            triggers.append(KeyBinding.from_dict(item.data(Qt.ItemDataRole.UserRole)))
        cycle = Cycle(
            id=cycle_id,
            name=self.cycle_name.text().strip() or cycle_id,
            start_hotkey=KeyBinding.from_dict(self.cycle_start.binding),
            windows=windows,
            triggers=triggers,
            cooldown_ms=self.cycle_cooldown.value(),
            input_lock_ms=self.cycle_input_lock.value(),
            delay_ms=self.cycle_delay.value(),
            focus_first_alt=self.cycle_end_first.isChecked(),
            focus_main=self.cycle_end_main.isChecked(),
            abort_focus_first_alt=self.cycle_abort_first.isChecked(),
            abort_focus_main=self.cycle_abort_main.isChecked(),
        )
        self.app.save_cycle(cycle)
        self.refresh_cycles()

    def _add_cycle(self):
        base = "cycle"
        existing = {cycle.id for cycle in self.app.config.cycles}
        index = 1
        while f"{base}{index}" in existing:
            index += 1
        cycle = Cycle(
            id=f"{base}{index}",
            name=f"{self._tr('Cycle')} {index}",
            start_hotkey=KeyBinding(0, 0, 0, ""),
            windows=self.app.sort_by_window_order([
                profile for profile in self.app.config.clients
                if self.app.config.clients[profile].role != "main"
            ]),
            triggers=[],
        )
        self.app.save_cycle(cycle)
        self.refresh_cycles()
        for row in range(self.cycle_list.count()):
            if self.cycle_list.item(row).data(Qt.ItemDataRole.UserRole) == cycle.id:
                self.cycle_list.setCurrentRow(row)
                break

    def _remove_cycle(self):
        cycle_id = self.current_cycle_id()
        if not cycle_id:
            return
        if QMessageBox.question(self, self._tr("Remove cycle"), self._tr("Remove the selected cycle?")) != QMessageBox.StandardButton.Yes:
            return
        self.app.remove_cycle(cycle_id)
        self.refresh_cycles()

    def _start_selected_cycle(self):
        cycle_id = self.current_cycle_id()
        if cycle_id:
            self.app.start_cycle(cycle_id)

    # ------------------------------------------------------------- manual switch

    def _build_manual_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        group = QGroupBox(self._tr("Switch group"), tab)
        group_layout = QVBoxLayout(group)
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel(self._tr("Preset"), group))
        self.manual_preset_combo = QComboBox(group)
        self.manual_preset_combo.setMinimumWidth(160)
        self.manual_preset_combo.currentIndexChanged.connect(self._manual_preset_selected)
        self.manual_preset_add = QPushButton(self._tr("Add preset"), group)
        self.manual_preset_add.clicked.connect(self._manual_add_preset)
        self.manual_preset_rename = QPushButton(self._tr("Rename"), group)
        self.manual_preset_rename.clicked.connect(self._manual_rename_preset)
        self.manual_preset_remove = QPushButton(self._tr("Remove preset"), group)
        self.manual_preset_remove.clicked.connect(self._manual_remove_preset)
        preset_row.addWidget(self.manual_preset_combo, 1)
        preset_row.addWidget(self.manual_preset_add)
        preset_row.addWidget(self.manual_preset_rename)
        preset_row.addWidget(self.manual_preset_remove)
        group_layout.addLayout(preset_row)
        group_layout.addWidget(QLabel(self._tr("Windows to switch between"), group))
        self.manual_list = QListWidget(group)
        self.manual_list.itemChanged.connect(self._manual_item_changed)
        self._manual_checked: set[str] = set(self.app.config.manual_windows)
        self._manual_rebuilding = False
        group_layout.addWidget(self.manual_list, 1)
        select_row = QHBoxLayout()
        select_all = QPushButton(self._tr("Select all"), group)
        select_all.clicked.connect(lambda: self._manual_select("all"))
        select_alts = QPushButton(self._tr("Only alts"), group)
        select_alts.clicked.connect(lambda: self._manual_select("alts"))
        clear = QPushButton(self._tr("Clear"), group)
        clear.clicked.connect(lambda: self._manual_select("none"))
        select_row.addWidget(select_all)
        select_row.addWidget(select_alts)
        select_row.addWidget(clear)
        select_row.addStretch(1)
        group_layout.addLayout(select_row)
        layout.addWidget(group, 1)

        form = QFormLayout()
        self.manual_next = HotkeyButton(self._tr("Set next hotkey"), tab, mouse_capture=True)
        self.manual_prev = HotkeyButton(self._tr("Set prev hotkey"), tab, mouse_capture=True)
        form.addRow(self._tr("Next window"), self.manual_next)
        form.addRow(self._tr("Previous window"), self.manual_prev)
        self.manual_delay = QSpinBox(tab)
        self.manual_delay.setRange(0, 5000)
        self.manual_delay.setSuffix(" ms")
        form.addRow(self._tr("Manual switch delay"), self.manual_delay)
        self.manual_input_lock = QSpinBox(tab)
        self.manual_input_lock.setRange(0, 30000)
        self.manual_input_lock.setSuffix(" ms")
        form.addRow(self._tr("Input lock after manual switch"), self.manual_input_lock)
        self.manual_cancel_lock = QCheckBox(
            self._tr("Cancel cycle input lock on manual switch"), tab)
        form.addRow("", self.manual_cancel_lock)
        save = QPushButton(self._tr("Save switching"), tab)
        save.clicked.connect(self._save_manual_settings)
        form.addRow("", save)
        layout.addLayout(form)
        self.tabs.addTab(tab, "Switch")
        self._load_manual_settings()

    def _load_manual_settings(self):
        presets = self.app.config.manual_presets
        active = self.app.config.active_manual_preset
        self._manual_preset_id = active
        self.manual_preset_combo.blockSignals(True)
        try:
            self.manual_preset_combo.clear()
            for preset in presets:
                self.manual_preset_combo.addItem(preset.name, preset.id)
            index = self.manual_preset_combo.findData(active)
            if index >= 0:
                self.manual_preset_combo.setCurrentIndex(index)
        finally:
            self.manual_preset_combo.blockSignals(False)
        preset = self.app.config.manual_preset()
        if preset is None:
            return
        self.manual_next.set_binding(preset.next_hotkey)
        self.manual_prev.set_binding(preset.prev_hotkey)
        self.manual_delay.setValue(self.app.config.manual_switch_delay_ms)
        self.manual_input_lock.setValue(self.app.config.manual_input_lock_ms)
        self.manual_cancel_lock.setChecked(self.app.config.manual_cancel_input_lock)
        self._manual_checked = set(preset.windows)
        self.refresh_manual_list()

    def _manual_preset_selected(self, _index: int):
        preset_id = str(self.manual_preset_combo.currentData() or "")
        if not preset_id or preset_id == getattr(self, "_manual_preset_id", ""):
            return
        # Save unsaved edits of the current preset before switching.
        self._save_manual_settings()
        self.app.select_manual_preset(preset_id)
        self._load_manual_settings()

    def _manual_add_preset(self):
        name, ok = QInputDialog.getText(self, self._tr("Add preset"), self._tr("Preset name"))
        if not ok:
            return
        self._save_manual_settings()
        self.app.add_manual_preset(name or "Group")
        self._load_manual_settings()

    def _manual_rename_preset(self):
        preset = self.app.config.manual_preset()
        if preset is None:
            return
        name, ok = QInputDialog.getText(
            self, self._tr("Rename preset"), self._tr("Preset name"), text=preset.name)
        if not ok or not name.strip():
            return
        self._save_manual_settings()
        self.app.rename_manual_preset(preset.id, name)
        self._load_manual_settings()

    def _manual_remove_preset(self):
        preset = self.app.config.manual_preset()
        if preset is None:
            return
        if len(self.app.config.manual_presets) <= 1:
            QMessageBox.information(
                self, self._tr("Remove preset"), self._tr("At least one preset must remain."))
            return
        if QMessageBox.question(
                self, self._tr("Remove preset"),
                self._trf("Remove preset '{name}'?", name=preset.name)) != QMessageBox.StandardButton.Yes:
            return
        self.app.remove_manual_preset(preset.id)
        self._load_manual_settings()

    def refresh_manual_list(self):
        if not hasattr(self, "manual_list"):
            return
        checked = set(getattr(self, "_manual_checked", set()))
        checked = set(self.app._resolve_window_refs(list(checked), keep_unresolved=True))
        self._manual_rebuilding = True
        try:
            self.manual_list.clear()
            running = set(self.app.clients)
            for profile in sorted(checked | running, key=self._manual_profile_sort_key):
                item = QListWidgetItem(self._manual_profile_text(profile), self.manual_list)
                item.setData(Qt.ItemDataRole.UserRole, profile)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if profile in checked else Qt.CheckState.Unchecked)
                included = self.app.client_included(profile)
                item.setForeground(QBrush(QColor(
                    "#f0f0f0" if profile in running and included else "#777777")))
                if not included:
                    item.setToolTip(self._tr("Excluded from switching and cycles"))
        finally:
            self._manual_rebuilding = False

    def _manual_profile_sort_key(self, profile: str):
        order = {item: index for index, item in enumerate(self.app.config.window_order)}
        return (order.get(profile, len(order) + 1), profile.lower())

    def _manual_profile_text(self, profile: str) -> str:
        client = self.app.clients.get(profile)
        if client is not None:
            return f"{client.label} — {client.nickname or client.profile} ({self._tr('Main') if client.role == 'main' else self._tr('Alt')})"
        saved = self.app.config.clients.get(profile)
        label = saved.label if saved else ""
        role = self._tr("Main") if saved and saved.role == "main" else self._tr("Alt")
        return f"{label} — {profile} ({role})" if label else f"{profile} ({role})"

    def _manual_item_changed(self, item: QListWidgetItem):
        if self._manual_rebuilding:
            return
        profile = str(item.data(Qt.ItemDataRole.UserRole))
        if item.checkState() == Qt.CheckState.Checked:
            self._manual_checked.add(profile)
        else:
            self._manual_checked.discard(profile)

    def _manual_select(self, mode: str):
        self._manual_rebuilding = True
        try:
            for index in range(self.manual_list.count()):
                item = self.manual_list.item(index)
                profile = str(item.data(Qt.ItemDataRole.UserRole))
                client = self.app.clients.get(profile)
                saved = self.app.config.clients.get(profile)
                role = client.role if client else (saved.role if saved else "alt")
                if mode == "all":
                    item.setCheckState(Qt.CheckState.Checked)
                elif mode == "alts":
                    item.setCheckState(Qt.CheckState.Checked if role != "main" else Qt.CheckState.Unchecked)
                else:
                    item.setCheckState(Qt.CheckState.Unchecked)
        finally:
            self._manual_rebuilding = False
        self._manual_checked = {
            str(self.manual_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.manual_list.count())
            if self.manual_list.item(index).checkState() == Qt.CheckState.Checked
        }

    def _save_manual_settings(self):
        profiles = [
            str(self.manual_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.manual_list.count())
            if self.manual_list.item(index).checkState() == Qt.CheckState.Checked
        ]
        self._manual_checked = set(self.app._resolve_window_refs(profiles, keep_unresolved=True))
        self.app.apply_manual_settings(
            profiles,
            KeyBinding.from_dict(self.manual_next.binding),
            KeyBinding.from_dict(self.manual_prev.binding),
            preset_id=getattr(self, "_manual_preset_id", None),
            delay_ms=self.manual_delay.value(),
            input_lock_ms=self.manual_input_lock.value(),
            cancel_lock=self.manual_cancel_lock.isChecked(),
        )

    # ---------------------------------------------------------------- wall tab

    def _build_wall_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QFormLayout()
        self.wall_enabled = QCheckBox("Enable preview wall", tab)
        form.addRow("", self.wall_enabled)
        self.wall_monitor = QSpinBox(tab)
        self.wall_monitor.setRange(1, 8)
        form.addRow("Monitor", self.wall_monitor)
        self.wall_gap = QSpinBox(tab)
        self.wall_gap.setRange(0, 64)
        form.addRow("Gap", self.wall_gap)
        self.wall_labels = QCheckBox("Show labels", tab)
        self.wall_badge = QCheckBox("Show ON SCREEN badge", tab)
        self.wall_simulation = QCheckBox("Simulation", tab)
        self.wall_simulation_count = QSpinBox(tab)
        self.wall_simulation_count.setRange(1, 32)
        self.wall_simulation_count.setSuffix(" windows")
        form.addRow("", self.wall_labels)
        form.addRow("", self.wall_badge)
        form.addRow(self._tr("Simulation"), self.wall_simulation)
        form.addRow(self._tr("Simulation windows"), self.wall_simulation_count)
        self.wall_toggle = HotkeyButton("Set wall toggle hotkey", tab)
        form.addRow("Toggle hotkey", self.wall_toggle)
        apply = QPushButton("Apply wall settings", tab)
        apply.clicked.connect(self._apply_wall)
        form.addRow("", apply)
        layout.addLayout(form)
        layout.addWidget(QLabel(self._tr("Wall preview — drag tiles to change their order"), tab))
        self.wall_preview = WallPreviewList(tab)
        self.wall_preview.orderChanged.connect(self._wall_preview_order_changed)
        layout.addWidget(self.wall_preview, 1)
        self.tabs.addTab(tab, "Wall")
        self._load_wall()

    def _load_wall(self):
        wall = self.app.config.wall
        self.wall_enabled.setChecked(wall.enabled)
        self.wall_monitor.setValue(wall.monitor)
        self.wall_gap.setValue(wall.gap)
        self.wall_labels.setChecked(wall.labels)
        self.wall_badge.setChecked(wall.on_screen_badge)
        self.wall_simulation.setChecked(wall.simulation_enabled)
        self.wall_simulation_count.setValue(wall.simulation_count)
        self.wall_toggle.set_binding(wall.toggle_hotkey)
        self.refresh_wall_preview()

    def _wall_tile_pixmap(self, name: str) -> QPixmap:
        width, height = 160, 90
        pixmap = QPixmap(width, height)
        pixmap.fill(QColor("#151a22"))
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#2a303a"), 1))
            painter.drawRect(0, 0, width - 1, height - 1)
            painter.setPen(QColor("#e6ebf2"))
            font = painter.font()
            font.setPointSize(10)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(
                QRect(8, 8, width - 16, height - 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                name,
            )
        finally:
            painter.end()
        return pixmap

    def refresh_wall_preview(self):
        if not hasattr(self, "wall_preview"):
            return
        clients = self.app.wall_state().clients
        entries = [
            (client.profile, (client.name or client.label or client.profile).strip())
            for client in clients
        ]
        if entries == getattr(self, "_wall_preview_entries", None):
            return
        self._wall_preview_entries = entries
        self.wall_preview.clear()
        if not entries:
            empty = QListWidgetItem(self._tr("No EVE clients running"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.wall_preview.addItem(empty)
            return
        for profile, name in entries:
            item = QListWidgetItem()
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable |
                Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
            )
            item.setData(Qt.ItemDataRole.UserRole, profile)
            item.setIcon(QIcon(self._wall_tile_pixmap(name)))
            item.setToolTip(f"{name} — {profile}")
            self.wall_preview.addItem(item)

    def _wall_preview_order_changed(self):
        order = []
        for row in range(self.wall_preview.count()):
            item = self.wall_preview.item(row)
            profile = item.data(Qt.ItemDataRole.UserRole)
            if profile:
                base = str(profile).split("~sim", 1)[0]
                if base not in order:
                    order.append(base)
        if not order:
            return
        existing = list(self.app.config.wall.tile_order)
        merged = order + [profile for profile in existing if profile not in order]
        self.app.set_wall_tile_order(merged)
        self._wall_preview_entries = None
        self.refresh_wall_preview()

    def _apply_wall(self):
        self.app.apply_wall_settings(
            self.wall_enabled.isChecked(),
            self.wall_monitor.value(),
            self.wall_gap.value(),
            self.wall_labels.isChecked(),
            self.wall_badge.isChecked(),
            KeyBinding.from_dict(self.wall_toggle.binding),
            self.wall_simulation.isChecked(),
            self.wall_simulation_count.value(),
        )
        self.refresh_wall_preview()

    # ------------------------------------------------------------- settings tab

    def _build_settings_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        root_row = QHBoxLayout()
        root_row.addWidget(QLabel(self._tr("Settings folder"), tab))
        self.settings_root_edit = QLineEdit(tab)
        self.settings_root_edit.setReadOnly(True)
        root_row.addWidget(self.settings_root_edit, 1)
        browse = QPushButton(self._tr("Browse"), tab)
        browse.clicked.connect(self._browse_settings_root)
        root_row.addWidget(browse)
        open_button = QPushButton(self._tr("Open folder"), tab)
        open_button.clicked.connect(self._open_settings_folder)
        root_row.addWidget(open_button)
        layout.addLayout(root_row)

        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel(self._tr("Profile"), tab))
        self.settings_profile_combo = QComboBox(tab)
        self.settings_profile_combo.setEditable(False)
        self.settings_profile_combo.currentIndexChanged.connect(self._settings_profile_changed)
        profile_row.addWidget(self.settings_profile_combo, 1)
        refresh = QPushButton(self._tr("Refresh"), tab)
        refresh.clicked.connect(self._settings_profile_changed)
        profile_row.addWidget(refresh)
        backup = QPushButton(self._tr("Backup profile"), tab)
        backup.clicked.connect(self._backup_settings_profile)
        profile_row.addWidget(backup)
        layout.addLayout(profile_row)

        self.settings_warning = QLabel("", tab)
        self.settings_warning.setWordWrap(True)
        self.settings_warning.setStyleSheet("color: #f0b45a;")
        self.settings_warning.hide()
        layout.addWidget(self.settings_warning)

        tables = QHBoxLayout()
        char_group = QGroupBox(self._tr("Characters"), tab)
        char_layout = QVBoxLayout(char_group)
        self.settings_char_table = QTableWidget(0, 5, char_group)
        self.settings_char_table.setHorizontalHeaderLabels([
            "", "ID", self._tr("Character"), self._tr("Created"), self._tr("State"),
        ])
        self.settings_char_table.setColumnWidth(0, 52)
        self.settings_char_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.settings_char_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.settings_char_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.settings_char_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.settings_char_table.setIconSize(QSize(44, 44))
        self.settings_char_table.verticalHeader().setDefaultSectionSize(50)
        char_layout.addWidget(self.settings_char_table, 1)
        char_buttons = QHBoxLayout()
        copy_char = QPushButton(self._tr("Copy character..."), char_group)
        copy_char.clicked.connect(lambda: self._copy_settings_file("char"))
        export_char = QPushButton(self._tr("Export file..."), char_group)
        export_char.clicked.connect(lambda: self._export_settings_file("char"))
        import_char = QPushButton(self._tr("Import into selected..."), char_group)
        import_char.clicked.connect(lambda: self._import_settings_file("char"))
        delete_char = QPushButton(self._tr("Delete character..."), char_group)
        delete_char.clicked.connect(self._delete_settings_character)
        char_buttons.addWidget(copy_char)
        char_buttons.addWidget(export_char)
        char_buttons.addWidget(import_char)
        char_buttons.addWidget(delete_char)
        char_layout.addLayout(char_buttons)
        tables.addWidget(char_group, 1)

        user_group = QGroupBox(self._tr("Accounts"), tab)
        user_layout = QVBoxLayout(user_group)
        self.settings_accounts_profile = QLabel("", user_group)
        user_layout.addWidget(self.settings_accounts_profile)
        self.settings_user_table = QTableWidget(0, 5, user_group)
        self.settings_user_table.setHorizontalHeaderLabels([
            "ID", self._tr("Character"), self._tr("Profile folder"),
            self._tr("Created"), self._tr("State"),
        ])
        self.settings_user_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.settings_user_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.settings_user_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.settings_user_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        user_layout.addWidget(self.settings_user_table, 1)
        user_buttons = QHBoxLayout()
        copy_user = QPushButton(self._tr("Copy account..."), user_group)
        copy_user.clicked.connect(lambda: self._copy_settings_file("user"))
        export_user = QPushButton(self._tr("Export file..."), user_group)
        export_user.clicked.connect(lambda: self._export_settings_file("user"))
        import_user = QPushButton(self._tr("Import into selected..."), user_group)
        import_user.clicked.connect(lambda: self._import_settings_file("user"))
        user_buttons.addWidget(copy_user)
        user_buttons.addWidget(export_user)
        user_buttons.addWidget(import_user)
        user_layout.addLayout(user_buttons)
        tables.addWidget(user_group, 1)
        layout.addLayout(tables, 1)

        self.settings_status = QLabel("", tab)
        self.settings_status.setWordWrap(True)
        layout.addWidget(self.settings_status)
        self.tabs.addTab(tab, "Profiles")
        self._settings_initialize()

    def _settings_initialize(self):
        server = settings_store.pick_default_server()
        if server:
            self._set_settings_server(server)
        else:
            self.settings_status.setText("EVE settings folder not found")

    def _browse_settings_root(self):
        selected = QFileDialog.getExistingDirectory(self, self._tr("Select EVE settings folder"))
        if not selected:
            return
        path = Path(selected)
        if not settings_store.list_profiles(path):
            servers = settings_store.discover_server_dirs(path)
            if servers:
                path = servers[0]
        if settings_store.list_profiles(path):
            self._set_settings_server(path)

    def _set_settings_server(self, server: Path):
        server = Path(server)
        profiles = settings_store.list_profiles(server)
        if not profiles:
            return
        self._settings_server = server
        self.settings_root_edit.setText(str(server))
        self.settings_profile_combo.blockSignals(True)
        self.settings_profile_combo.clear()
        for profile in profiles:
            self.settings_profile_combo.addItem(profile.name.replace("settings_", ""), str(profile))
        preferred = next((i for i, profile in enumerate(profiles) if profile.name == "settings_Default"), 0)
        self.settings_profile_combo.setCurrentIndex(preferred)
        self.settings_profile_combo.blockSignals(False)
        self._settings_profile_changed()

    def _settings_profile_changed(self, *_args):
        data = self.settings_profile_combo.currentData()
        if not data:
            return
        profile = Path(str(data))
        self._settings_profile = profile
        if hasattr(self, "settings_accounts_profile"):
            self.settings_accounts_profile.setText(f"{self._tr('Profile')}: {profile.name}")
        files = settings_store.list_files(profile)
        self._settings_char_files = [item for item in files if item.kind == "char"]
        self._settings_user_files = [item for item in files if item.kind == "user"]
        running = settings_store.running_clients()
        self.settings_running = bool(running)
        self._settings_running_chars = {item.char_id for item in running if item.char_id}
        self._settings_running_accounts = {item.account_id for item in running if item.account_id}
        mapping_changed = False
        for item in running:
            if item.account_id and item.char_id and self._settings_account_map.get(item.account_id) != item.char_id:
                self._settings_account_map[item.account_id] = item.char_id
                mapping_changed = True
        if mapping_changed:
            settings_store.save_account_map(self._settings_account_map)
        self._update_settings_warning()
        self._fill_settings_tables()
        ids = sorted(set(
            [item.id for item in self._settings_char_files]
            + list(self._settings_account_map.values())
        ))
        if ids:
            threading.Thread(
                target=self._resolve_settings_names,
                args=(ids,),
                name="EVE-Sequencer-CharNames",
                daemon=True,
            ).start()
            threading.Thread(
                target=self._resolve_settings_portraits,
                args=(ids,),
                name="EVE-Sequencer-Portraits",
                daemon=True,
            ).start()

    def _update_settings_warning(self):
        running = bool(getattr(self, "settings_running", False))
        self.settings_warning.setText(
            self._tr("EVE clients are running. The client may overwrite these files when it exits.")
            if running else ""
        )
        self.settings_warning.setVisible(running)

    def _resolve_settings_portraits(self, ids: list[str]):
        found: dict[str, bytes] = {}
        for char_id in ids:
            data = settings_store.fetch_character_portrait(char_id)
            if data:
                found[char_id] = data
        if found:
            self.settings_portraits_ready.emit(found)

    def _settings_portraits_loaded(self, portraits: dict):
        for char_id, data in portraits.items():
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self._settings_portraits[str(char_id)] = QIcon(pixmap)
        self._fill_settings_tables()

    def _settings_state_item(self, item: SettingsFile) -> QTableWidgetItem:
        native = False
        if self._settings_profile:
            try:
                folder_created = self._settings_profile.stat().st_ctime
                native = item.created_at <= folder_created + 120
            except OSError:
                native = False
        state = QTableWidgetItem(self._tr("Native" if native else "New"))
        state.setFlags(state.flags() & ~Qt.ItemFlag.ItemIsEditable)
        state.setForeground(QColor("#7fbf7f" if native else "#f0b45a"))
        return state

    def _settings_update_from_clients(self):
        if not hasattr(self, "settings_profile_combo"):
            return
        clients = list(self.app.clients.values())
        self.settings_running = bool(clients)
        self._settings_running_chars = {client.char_id for client in clients if client.char_id}
        self._settings_running_accounts = {client.account_id for client in clients if client.account_id}
        changed = False
        for client in clients:
            if client.char_id and client.nickname and client.nickname.upper() != "EVE":
                self._settings_names[client.char_id] = client.nickname
            if client.account_id and client.char_id:
                if self._settings_account_map.get(client.account_id) != client.char_id:
                    self._settings_account_map[client.account_id] = client.char_id
                    changed = True
        if changed:
            settings_store.save_account_map(self._settings_account_map)
        self._update_settings_warning()
        self._fill_settings_tables()

    def _resolve_settings_names(self, ids: list[str]):
        names = settings_store.resolve_character_names(ids)
        if names:
            self.settings_names_ready.emit(names)

    def _settings_names_loaded(self, names: dict):
        self._settings_names.update({str(key): str(value) for key, value in names.items()})
        self._fill_settings_tables()

    def _fill_settings_tables(self):
        previous_updating = self._updating
        self._updating = True
        try:
            self.settings_char_table.setRowCount(len(self._settings_char_files))
            for row, item in enumerate(self._settings_char_files):
                name = self._settings_names.get(item.id, item.id)
                if item.id in self._settings_running_chars:
                    name += f" [{self._tr('Running')}]"
                icon_item = QTableWidgetItem()
                icon_item.setIcon(self._settings_portraits.get(item.id, QIcon(self._settings_placeholder)))
                icon_item.setFlags(icon_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.settings_char_table.setItem(row, 0, icon_item)
                id_item = QTableWidgetItem(item.id)
                id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                name_item = QTableWidgetItem(name)
                name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                created_item = QTableWidgetItem(item.created_text)
                created_item.setFlags(created_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                state_item = self._settings_state_item(item)
                self.settings_char_table.setItem(row, 1, id_item)
                self.settings_char_table.setItem(row, 2, name_item)
                self.settings_char_table.setItem(row, 3, created_item)
                self.settings_char_table.setItem(row, 4, state_item)
                self.settings_char_table.setRowHeight(row, 50)

            self.settings_user_table.setRowCount(len(self._settings_user_files))
            for row, item in enumerate(self._settings_user_files):
                folder_name = self._settings_profile.name if self._settings_profile else ""
                mapped = self._settings_account_map.get(item.id)
                character = self._settings_names.get(mapped, f"char {mapped}") if mapped else ""
                if item.id in self._settings_running_accounts:
                    character = (character + f" [{self._tr('Running')}]").strip()
                id_item = QTableWidgetItem(item.id)
                id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                character_item = QTableWidgetItem(character)
                character_item.setFlags(character_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                folder_item = QTableWidgetItem(folder_name)
                folder_item.setFlags(folder_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                created_item = QTableWidgetItem(item.created_text)
                created_item.setFlags(created_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.settings_user_table.setItem(row, 0, id_item)
                self.settings_user_table.setItem(row, 1, character_item)
                self.settings_user_table.setItem(row, 2, folder_item)
                self.settings_user_table.setItem(row, 3, created_item)
                self.settings_user_table.setItem(row, 4, self._settings_state_item(item))
        finally:
            self._updating = previous_updating
        if self._settings_profile:
            self.settings_status.setText(str(self._settings_profile))

    def _selected_settings_file(self, kind: str) -> SettingsFile | None:
        files = self._settings_char_files if kind == "char" else self._settings_user_files
        table = self.settings_char_table if kind == "char" else self.settings_user_table
        row = table.currentRow()
        if 0 <= row < len(files):
            return files[row]
        return None

    def _backup_settings_profile(self):
        if not self._settings_profile:
            return
        try:
            destination = settings_store.backup_profile(self._settings_profile, label=self._settings_profile.name)
        except Exception as ex:
            QMessageBox.warning(self, self._tr("Backup failed"), str(ex))
            return
        self.append_log(self._trf("Profile backup: {path}", path=str(destination)))
        QMessageBox.information(self, self._tr("Backup profile"), self._trf("Profile backup: {path}", path=str(destination)))

    def _copy_settings_file(self, kind: str):
        source = self._selected_settings_file(kind)
        if source is None:
            QMessageBox.information(
                self,
                self._tr("Copy settings"),
                self._tr("Select a character file first." if kind == "char" else "Select an account file first."),
            )
            return
        game_running = settings_store.eve_is_running()
        pool = self._settings_char_files if kind == "char" else self._settings_user_files
        targets = [item for item in pool if item.path != source.path]
        if not targets:
            QMessageBox.information(self, self._tr("Copy settings"), self._tr("No valid targets selected."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self._tr("Copy settings"))
        dialog.resize(620, 480)
        layout = QVBoxLayout(dialog)
        source_name = self._settings_names.get(source.id, source.id) if kind == "char" else source.id
        layout.addWidget(QLabel(f"{self._tr('Source')}: {source_name} ({source.id})", dialog))
        layout.addWidget(QLabel(self._tr("Targets"), dialog))
        target_list = QListWidget(dialog)
        for target in targets:
            label = self._settings_names.get(target.id, target.id) if kind == "char" else target.id
            text = f"{target.id} — {label}"
            widget_item = QListWidgetItem(text, target_list)
            widget_item.setData(Qt.ItemDataRole.UserRole, str(target.path))
            widget_item.setFlags(widget_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            widget_item.setCheckState(Qt.CheckState.Checked)
        layout.addWidget(target_list, 1)
        if game_running:
            warning = QLabel(self._tr("EVE clients are running. The client may overwrite these files when it exits."), dialog)
            warning.setWordWrap(True)
            warning.setStyleSheet("color: #f0b45a;")
            layout.addWidget(warning)
        layout.addWidget(QLabel(self._tr("A backup of every target will be created automatically."), dialog))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self._tr("Copy"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self._tr("Cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = [
            Path(target_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(target_list.count())
            if target_list.item(index).checkState() == Qt.CheckState.Checked
        ]
        if not selected:
            QMessageBox.information(self, self._tr("Copy settings"), self._tr("No valid targets selected."))
            return
        try:
            result = settings_store.copy_settings(
                source,
                selected,
                self._settings_profile,
                require_game_closed=False,
                label=kind,
            )
        except settings_store.EveRunningError:
            QMessageBox.warning(self, self._tr("Close EVE clients"), self._tr("Close all EVE Online clients before copying settings."))
            return
        except (settings_store.SettingsError, OSError) as ex:
            QMessageBox.warning(self, self._tr("Copy failed"), str(ex))
            return
        self.append_log(self._trf("Settings copied to {count} file(s).", count=len(result.targets)))
        self.append_log(self._trf("Backup created: {path}", path=str(result.backup_dir)))
        QMessageBox.information(
            self,
            self._tr("Copy settings"),
            self._trf("Settings copied to {count} file(s).", count=len(result.targets))
            + "\n"
            + self._trf("Backup created: {path}", path=str(result.backup_dir)),
        )
        self._settings_profile_changed()

    def _delete_settings_character(self):
        item = self._selected_settings_file("char")
        if item is None:
            QMessageBox.information(self, self._tr("Delete character"), self._tr("Select a character file first."))
            return
        name = self._settings_names.get(item.id, item.id)
        detail = self._trf(
            "Delete {name} ({id})? The character settings file will be backed up first.",
            name=name, id=item.id,
        )
        if settings_store.eve_is_running():
            detail += "\n\n" + self._tr(
                "EVE clients are running. The client may overwrite these files when it exits."
            )
        if QMessageBox.question(
            self, self._tr("Delete character"), detail,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            backup = settings_store.delete_character(item, self._settings_profile, label="delete-char")
        except (settings_store.SettingsError, OSError) as ex:
            QMessageBox.warning(self, self._tr("Delete failed"), str(ex))
            return
        self.append_log(self._trf("Character deleted. Backup: {path}", path=str(backup)))
        QMessageBox.information(
            self, self._tr("Delete character"),
            self._trf("Character deleted. Backup: {path}", path=str(backup)),
        )
        self._settings_profile_changed()

    def _export_settings_file(self, kind: str):
        source = self._selected_settings_file(kind)
        if source is None:
            return
        suggested = str(Path.home() / source.name)
        selected, _ = QFileDialog.getSaveFileName(
            self, self._tr("Export settings file"), suggested, "EVE settings (*.dat)"
        )
        if not selected:
            return
        try:
            shutil.copy2(source.path, selected)
        except OSError as ex:
            QMessageBox.warning(self, self._tr("Copy failed"), str(ex))
            return
        self.append_log(self._trf("Exported: {path}", path=selected))

    def _import_settings_file(self, kind: str):
        target = self._selected_settings_file(kind)
        if target is None:
            QMessageBox.information(
                self,
                self._tr("Import settings file"),
                self._tr("Select a character file first." if kind == "char" else "Select an account file first."),
            )
            return
        selected, _ = QFileDialog.getOpenFileName(
            self, self._tr("Import settings file"), str(Path.home()), "EVE settings (*.dat)"
        )
        if not selected:
            return
        path = Path(selected)
        match = settings_store.CHAR_RE.match(path.name) if kind == "char" else settings_store.USER_RE.match(path.name)
        if not match:
            QMessageBox.warning(self, self._tr("Import settings file"), self._tr("File type mismatch."))
            return
        if path.is_symlink():
            QMessageBox.warning(self, self._tr("Import settings file"), self._tr("File type mismatch."))
            return
        if settings_store.eve_is_running():
            self.append_log(self._tr("EVE clients are running. The client may overwrite these files when it exits."))
        try:
            source_stat = path.stat()
        except OSError as ex:
            QMessageBox.warning(self, self._tr("Import settings file"), str(ex))
            return
        source = SettingsFile(
            kind,
            match.group(1),
            path,
            source_stat.st_mtime,
            source_stat.st_ctime,
        )
        try:
            result = settings_store.copy_settings(
                source,
                [target.path],
                self._settings_profile,
                require_game_closed=False,
                label=f"import-{kind}",
            )
        except (settings_store.SettingsError, OSError) as ex:
            QMessageBox.warning(self, self._tr("Copy failed"), str(ex))
            return
        self.append_log(self._trf("Imported into: {path}", path=str(target.path)))
        QMessageBox.information(
            self,
            self._tr("Import settings file"),
            self._trf("Imported into: {path}", path=str(target.path))
            + "\n"
            + self._trf("Backup created: {path}", path=str(result.backup_dir)),
        )
        self._settings_profile_changed()

    def _open_settings_folder(self):
        target = self._settings_profile or self._settings_server
        if target:
            try:
                os.startfile(str(target))  # type: ignore[attr-defined]
            except OSError:
                pass

    # ------------------------------------------------------------- general tab

    def _build_general_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QFormLayout()
        self.language = QComboBox(tab)
        self.language.addItem("English", "en")
        self.language.addItem("Русский", "ru")
        self.language.setCurrentIndex(1 if self.lang == "ru" else 0)
        self.language.currentIndexChanged.connect(self._language_changed)
        form.addRow(self._tr("Language"), self.language)
        self.stop_key = HotkeyButton("Set stop key", tab)
        form.addRow("Stop key", self.stop_key)
        self.timeout = QSpinBox(tab)
        self.timeout.setRange(0, 300)
        self.timeout.setSuffix(" sec")
        form.addRow("Idle timeout (0 = off)", self.timeout)
        self.start_minimized = QCheckBox("Start minimized to tray", tab)
        form.addRow("", self.start_minimized)
        self.preview_style = QCheckBox(
            self._tr("EVE-O-Preview style switching (beta)"), tab)
        self.preview_style.setToolTip(self._tr(
            "Uses minimal SetForegroundWindow/SetFocus activation without focus confirmation, similar to EVE-O-Preview."))
        form.addRow("", self.preview_style)
        save = QPushButton("Save general settings", tab)
        save.clicked.connect(self._save_general)
        form.addRow("", save)
        exit_button = QPushButton("Exit application", tab)
        exit_button.clicked.connect(self.app.shutdown)
        form.addRow("", exit_button)
        layout.addLayout(form)
        path = QLabel(f"{self._tr('Config')}: {self.app.config.path}", tab)
        path.setWordWrap(True)
        layout.addWidget(path)
        layout.addStretch(1)
        self.tabs.addTab(tab, "General")
        self.stop_key.set_binding(self.app.config.stop_key)
        self.timeout.setValue(self.app.config.idle_timeout_sec)
        self.start_minimized.setChecked(self.app.config.start_minimized)
        self.preview_style.setChecked(self.app.config.preview_style_switching)

    def _language_changed(self, _index: int):
        code = str(self.language.currentData() or "en")
        QTimer.singleShot(0, lambda: self.app.set_language(code))

    def _save_general(self):
        self.app.apply_general(
            KeyBinding.from_dict(self.stop_key.binding),
            self.timeout.value(),
            self.start_minimized.isChecked(),
            self.preview_style.isChecked(),
        )
        self.append_log("General settings saved.")

    def _build_about_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        title = QLabel(f"<b>EVE Sequencer {__version__}</b>", tab)
        title.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(title)
        author = QLabel(
            f"Author: <b>{AUTHOR}</b> ({AUTHOR_HANDLE})<br>"
            f"GitHub: <a href=\"{GITHUB_URL}\">{GITHUB_URL}</a>",
            tab,
        )
        author.setTextFormat(Qt.TextFormat.RichText)
        author.setOpenExternalLinks(True)
        author.setWordWrap(True)
        layout.addWidget(author)
        description = QLabel(
            "Focus-only multiboxing window switcher with live DWM previews.\n\n"
            "Safety scope:\n"
            "- does not send keyboard or mouse input to EVE;\n"
            "- does not inject code, read game memory, or modify client files/UI;\n"
            "- triggers only observe input and change foreground focus.\n\n"
            "Use at your own risk and follow CCP's third-party policy. "
            "This project is not affiliated with or endorsed by CCP Games.",
            tab,
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addStretch(1)
        self.tabs.addTab(tab, "About")

    # ---------------------------------------------------------------- statuses

    def append_log(self, message: str):
        self.log_view.appendPlainText(i18n.localize_log(self.lang, message))

    def update_status(self, status):
        state = self._tr(status.state)
        cycle = f" | {status.cycle_name}" if status.cycle_name else ""
        current = f" | {status.current_profile}" if status.current_profile else ""
        self.status_label.setText(
            f"{state}{cycle}{current} | {self._tr('step')} {status.step}/{status.total}"
        )

    def closeEvent(self, event: QCloseEvent):
        self._save_window_geometry()
        event.ignore()
        self.hide()
        if self.app.tray:
            self.app.tray.showMessage("EVE Sequencer", self._tr("Still running in the tray."), self.app.tray.icon(), 2000)
