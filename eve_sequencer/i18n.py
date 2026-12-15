"""Small English/Russian UI dictionary.

The application is English by default.  The language can be switched in the
General tab; the settings window is rebuilt so every label picks up the new
language immediately.
"""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QLabel, QPushButton, QSpinBox, QTableWidget, QTabWidget, QWidget

RU = {
    "Windows": "Окна",
    "Cycles": "Циклы",
    "Wall": "Стена",
    "General": "Общие",
    "Profile": "Профиль",
    "Nick": "Ник",
    "Monitor": "Монитор",
    "Role": "Роль",
    "Label": "Метка",
    "Main": "Основной",
    "Alt": "Альт",
    "Refresh": "Обновить",
    "Auto labels": "Авто-метки",
    "Set selected as main": "Сделать основным",
    "Add cycle": "Добавить цикл",
    "Remove": "Удалить",
    "Start selected": "Запустить выбранный",
    "Name": "Название",
    "Start hotkey": "Стартовый хоткей",
    "Windows (checked = in cycle)": "Окна (галочка = в цикле)",
    "Up": "Вверх",
    "Down": "Вниз",
    "Triggers": "Триггеры",
    "Add trigger": "Добавить триггер",
    "Remove trigger": "Удалить триггер",
    "Cooldown": "Задержка между окнами",
    "Focus delay": "Задержка фокуса",
    "Focus first alt at the end": "В конце фокус на первого альта",
    "Focus main at the end": "В конце фокус на основное окно",
    "Focus first alt on abort": "При аборте фокус на первого альта",
    "Focus main on abort": "При аборте фокус на основное окно",
    "Save cycle": "Сохранить цикл",
    "Enable preview wall": "Включить стену превью",
    "Gap": "Отступ",
    "Show labels": "Показывать подписи",
    "Show ON SCREEN badge": "Показывать бейдж ON SCREEN",
    "Toggle hotkey": "Хоткей показа/скрытия",
    "Apply wall settings": "Применить настройки стены",
    "Stop key": "Стоп-клавиша",
    "Idle timeout (0 = off)": "Таймаут бездействия (0 = выкл.)",
    "Start minimized to tray": "Запускать свёрнутым в трей",
    "Save general settings": "Сохранить общие настройки",
    "Exit application": "Выйти из приложения",
    "Language": "Язык",
    "Config": "Конфиг",
    "Set start hotkey": "Задать стартовый хоткей",
    "Set wall toggle hotkey": "Задать хоткей стены",
    "Set stop key": "Задать стоп-клавишу",
    "Set key": "Задать клавишу",
    "Press key...": "Нажмите клавишу...",
    "Remove cycle": "Удалить цикл",
    "Remove the selected cycle?": "Удалить выбранный цикл?",
    "Still running in the tray.": "Приложение осталось в трее.",
    "Settings": "Настройки",
    "Start": "Запуск",
    "Stop cycle (Esc)": "Остановить цикл (Esc)",
    "Toggle wall": "Показать/скрыть стену",
    "Exit": "Выход",
    "Cycle": "Цикл",
    "IDLE": "ОЖИДАНИЕ",
    "WAITING": "ОЖИДАНИЕ ТРИГГЕРА",
    "COOLDOWN": "ЗАДЕРЖКА",
    "FINISHING": "ЗАВЕРШЕНИЕ",
    "step": "шаг",
    "EVE Sequencer ready. Focus stays manual; triggers are observed, never sent.": (
        "EVE Sequencer готов. Фокус остаётся ручным; триггеры только наблюдаются, "
        "в игру не отправляются."
    ),
    "Discovered {count} EVE client(s)": "Найдено клиентов EVE: {count}",
    "Wall failed to start; check the log.": "Стена не запустилась; смотри лог.",
    "Keyboard hook failed to start; sequencer triggers will not work.": (
        "Клавиатурный хук не запустился; триггеры секвенсора работать не будут."
    ),
    "A cycle is already running.": "Цикл уже запущен.",
    "Unknown cycle: {cycle_id}": "Неизвестный цикл: {cycle_id}",
    "Wall click ignored while a cycle is running.": (
        "Клик по стене проигнорирован, пока идёт цикл."
    ),
    "Hotkey: {error}": "Хоткей: {error}",
    "No EVE alts running": "Нет запущенных альтов EVE",
    "minimized": "свёрнуто",
    "no window": "нет окна",
    "Profiles": "Профили",
    "Simulation": "Имитация",
    "Simulation windows": "Окон в имитации",
    "Switch": "Переключение",
    "Switch group": "Группа переключения",
    "Windows to switch between": "Окна для переключения",
    "Select all": "Выбрать все",
    "Only alts": "Только альты",
    "Clear": "Снять все",
    "Set next hotkey": "Задать хоткей «следующее»",
    "Set prev hotkey": "Задать хоткей «предыдущее»",
    "Next window": "Следующее окно",
    "Previous window": "Предыдущее окно",
    "Save switching": "Сохранить переключение",
    "Preset": "Пресет",
    "Add preset": "Добавить пресет",
    "Rename": "Переименовать",
    "Remove preset": "Удалить пресет",
    "Preset name": "Название пресета",
    "Rename preset": "Переименовать пресет",
    "At least one preset must remain.": "Должен остаться хотя бы один пресет.",
    "Remove preset '{name}'?": "Удалить пресет «{name}»?",
    "Move up": "Вверх",
    "Move down": "Вниз",
    "Drag rows to change switching order": "Перетаскивай строки мышкой, чтобы менять порядок переключения",
    "Fast focus (beta)": "Быстрый фокус (бета)",
    "Shorter focus confirmation; can make switching faster but may be less reliable.": (
        "Короткое подтверждение фокуса; переключение может быть быстрее, но менее надёжным."
    ),
    "Manual switch delay": "Задержка ручного переключения",
    "Manual switching settings saved.": "Настройки переключения сохранены.",
    "Manual switching is disabled while a cycle is running.": (
        "Ручное переключение отключено, пока идёт цикл."
    ),
    "Manual switching: select at least two windows.": (
        "Для ручного переключения выбери минимум два окна."
    ),
    "Input lock active; wait before starting a cycle.": (
        "Блокировка ввода активна; подожди перед запуском цикла."
    ),
    "Settings folder": "Папка настроек",
    "Browse": "Выбрать",
    "Backup profile": "Резервная копия профиля",
    "Characters": "Персонажи",
    "Accounts": "Аккаунты",
    "Character": "Персонаж",
    "Account": "Аккаунт",
    "Modified": "Изменён",
    "Size": "Размер",
    "Created": "Создан",
    "State": "Статус",
    "Native": "Родной",
    "New": "Новый",
    "Note": "Заметка",
    "Character / note": "Персонаж / заметка",
    "Profile folder": "Папка профиля",
    "Running": "Запущен",
    "Copy character...": "Копировать персонажа...",
    "Copy account...": "Копировать аккаунт...",
    "Delete character...": "Удалить персонажа...",
    "Delete character": "Удалить персонажа",
    "Delete {name} ({id})? The character settings file will be backed up first.": (
        "Удалить {name} ({id})? Файл настроек персонажа сначала будет сохранён в резервную копию."
    ),
    "Character deleted. Backup: {path}": "Персонаж удалён. Резервная копия: {path}",
    "Delete failed": "Ошибка удаления",
    "Export file...": "Экспорт файла...",
    "Import into selected...": "Импорт в выбранный...",
    "Copy settings": "Копировать настройки",
    "Source": "Источник",
    "Targets": "Цели",
    "A backup of every target will be created automatically.": (
        "Перед записью автоматически создаётся резервная копия каждой цели."
    ),
    "Close all EVE Online clients before copying settings.": (
        "Перед копированием настроек закройте все клиенты EVE Online."
    ),
    "EVE clients are running. The client may overwrite these files when it exits.": (
        "Клиенты EVE запущены. При выходе клиент может перезаписать эти файлы."
    ),
    "Close EVE clients": "Закройте клиенты EVE",
    "Copy": "Копировать",
    "Cancel": "Отмена",
    "Backup created: {path}": "Резервная копия: {path}",
    "Settings copied to {count} file(s).": "Настройки скопированы в файлов: {count}.",
    "Main character protection is active.": "Защита главного персонажа включена.",
    "Main character is unknown; targets are not blocked automatically.": (
        "Главный персонаж не определён; цели не блокируются автоматически."
    ),
    "Select a character file first.": "Сначала выберите файл персонажа.",
    "Select an account file first.": "Сначала выберите файл аккаунта.",
    "Set note": "Задать заметку",
    "Open folder": "Открыть папку",
    "Export": "Экспорт",
    "Import": "Импорт",
    "Profile backup: {path}": "Резервная копия профиля: {path}",
    "This will overwrite the selected files. Continue?": (
        "Выбранные файлы будут перезаписаны. Продолжить?"
    ),
    "No valid targets selected.": "Не выбраны корректные цели.",
    "Backup failed": "Ошибка резервной копии",
    "Copy failed": "Ошибка копирования",
    "Settings": "Настройки",
    "EVE settings": "Настройки EVE",
    "Select EVE settings folder": "Выберите папку настроек EVE",
    "Select a file to export": "Выберите файл для экспорта",
    "Select a settings file to import": "Выберите файл настроек для импорта",
    "Export settings file": "Экспорт файла настроек",
    "Import settings file": "Импорт файла настроек",
    "File type mismatch.": "Несовпадение типа файла.",
    "Exported: {path}": "Экспортировано: {path}",
    "Imported into: {path}": "Импортировано в: {path}",
}

LOG_PREFIXES = {
    "Cycle started: ": "Цикл запущен: ",
    "Focused ": "Фокус: ",
    "Step complete": "Шаг завершён",
    "Cycle complete; restoring focus": "Цикл завершён; возвращаю фокус",
    "Restored focus: ": "Фокус возвращён: ",
    "Cycle finished": "Цикл завершён",
    "Cycle aborted: ": "Цикл прерван: ",
    "Trigger ": "Триггер ",
    "Skipped to next client": "Пропуск на следующего клиента",
    "Moved to previous client": "Возврат на предыдущего клиента",
    "Could not focus ": "Не удалось сфокусировать ",
    "Idle timeout": "Таймаут бездействия",
    "Client not running: ": "Клиент не запущен: ",
    "Cycle has no windows": "В цикле нет окон",
    "Cycle has no triggers": "В цикле нет триггеров",
}


def translate(lang: str, text: str) -> str:
    if lang != "ru":
        return text
    return RU.get(text, text)


def translate_format(lang: str, text: str, **kwargs) -> str:
    template = translate(lang, text)
    try:
        return template.format(**kwargs)
    except (KeyError, ValueError):
        return template


def localize_log(lang: str, text: str) -> str:
    if lang != "ru":
        return text
    for english, russian in LOG_PREFIXES.items():
        if text.startswith(english):
            return russian + text[len(english):]
    return translate(lang, text)


def apply_translations(root: QWidget, lang: str) -> None:
    if lang != "ru":
        return
    for obj in root.findChildren(QWidget):
        if isinstance(obj, QTabWidget):
            for index in range(obj.count()):
                obj.setTabText(index, translate(lang, obj.tabText(index)))
        elif isinstance(obj, QTableWidget):
            header = obj.horizontalHeader()
            for index in range(obj.columnCount()):
                item = obj.horizontalHeaderItem(index)
                if item is not None:
                    item.setText(translate(lang, item.text()))
        elif isinstance(obj, QComboBox):
            for index in range(obj.count()):
                obj.setItemText(index, translate(lang, obj.itemText(index)))
        elif isinstance(obj, QSpinBox):
            suffix = obj.suffix()
            if suffix == " ms":
                obj.setSuffix(" мс")
            elif suffix == " sec":
                obj.setSuffix(" сек")
        elif isinstance(obj, QGroupBox):
            obj.setTitle(translate(lang, obj.title()))
        elif isinstance(obj, (QLabel, QPushButton, QCheckBox)):
            translated = translate(lang, obj.text())
            obj.setText(translated)
            if hasattr(obj, "_placeholder"):
                obj._placeholder = translated
            if hasattr(obj, "_press_text") and obj._press_text == "Press key...":
                obj._press_text = translate(lang, "Press key...")
