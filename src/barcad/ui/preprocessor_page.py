"""Страница препроцессора: ввод данных, диагностика, схема, редактирование стержней."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QTabWidget, QVBoxLayout,
                               QWidget)

from ..core import editing
from ..core.diagnostics import Issue, diagnose, has_errors
from ..core.model import Project
from ..core.project_file import ProjectFileError, load_project, save_project, to_dict
from ..examples import examples_dir, get_example, write_example
from . import forms
from .dialogs import ask_choice
from .paths import remember_dir, start_dir, suggest_path
from .session import Session
from .widgets.result_tables import smooth_scrolling
from .theme import tokens as T
from .widgets.data_table import DataTable
from .widgets.loads_table import LoadsTable
from .widgets.scheme_view import SchemeView

COLOR_ERROR = QColor(T.ERR)
COLOR_WARNING = QColor(T.WARN)
COLOR_OK = QColor(T.OK)


class PreprocessorPage(QMainWindow):
    """Страница препроцессора. Панели (Стержни, Нагрузки, Опоры, Диагностика) можно перетаскивать,
    собирать во вкладки и отделять в отдельные окна; по умолчанию они внутри приложения.

    Сигналы: session_changed – проект открыт, сохранён или сброшен (сессия обновлена);
    message – текст для строки состояния окна."""

    session_changed = Signal()
    message = Signal(str, int)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Widget)          # страница, а не отдельное окно
        self.session = session
        self._docks: list[QDockWidget] = []
        self._floating_hidden: list[QDockWidget] = []
        self._project = Project()
        self._issues: list[Issue] = []
        self._snapshot = to_dict(Project())     # состояние, записанное в файл (или пустое)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.refresh)

        self._build_ui()
        self.refresh()

    # --- построение интерфейса ---------------------------------------------
    def _add_dock(self, title: str, widget: QWidget, area) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(title)
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.addDockWidget(area, dock)
        self._docks.append(dock)
        return dock

    def _build_ui(self) -> None:
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Название задачи")
        self.title_edit.textChanged.connect(lambda _text: self._schedule_refresh())

        self.bars_table = DataTable(
            forms.BAR_COLUMNS,
            tooltips=["Длина стержня", "Площадь поперечного сечения", "Модуль упругости",
                      "Допускаемое напряжение"],
            default_row=["1", "1e-4", "2e11", "1.6e8"],
            copy_last=True,
            remove_handler=self.delete_selected_bars,
            extra_buttons=[("Вверх", lambda: self.move_selected_bar(-1)),
                           ("Вниз", lambda: self.move_selected_bar(1))])
        self.loads_table = LoadsTable()
        self.supports_table = DataTable(
            forms.SUPPORT_COLUMNS,
            tooltips=["Номер узла с жёсткой опорой"],
            show_row_numbers=False)
        for table in (self.bars_table, self.loads_table, self.supports_table):
            table.changed.connect(self._schedule_refresh)

        self.scheme = SchemeView()
        self.log = QListWidget()
        smooth_scrolling(self.log)
        self.log.setWordWrap(True)

        hint = QLabel("Силы задаются в узлах, погонные нагрузки – на стержнях. Стержень p "
                      "соединяет узлы p и p+1. Единицы измерения выбирайте единообразно "
                      "(например, СИ). Панели можно перетаскивать за заголовок и отделять в окно.")
        hint.setWordWrap(True)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.addWidget(self.title_edit)
        central_layout.addWidget(self.scheme, 1)
        central_layout.addWidget(hint)
        self.setCentralWidget(central)

        self.setDockNestingEnabled(True)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)
        left = Qt.DockWidgetArea.LeftDockWidgetArea
        bars_dock = self._add_dock("Стержни", self.bars_table, left)
        loads_dock = self._add_dock("Нагрузки", self.loads_table, left)
        supports_dock = self._add_dock("Опоры", self.supports_table, left)
        self.tabifyDockWidget(bars_dock, loads_dock)
        self.tabifyDockWidget(bars_dock, supports_dock)
        bars_dock.raise_()
        diagnostics_dock = self._add_dock("Диагностика", self.log, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.resizeDocks([bars_dock], [480], Qt.Orientation.Horizontal)
        self.resizeDocks([diagnostics_dock], [150], Qt.Orientation.Vertical)

    def hideEvent(self, event):
        """Отделённые панели – отдельные окна: при уходе со страницы прячем их."""
        self._floating_hidden = [d for d in self._docks if d.isFloating() and d.isVisible()]
        for dock in self._floating_hidden:
            dock.hide()
        super().hideEvent(event)

    def showEvent(self, event):
        for dock in self._floating_hidden:
            dock.show()
        self._floating_hidden = []
        super().showEvent(event)

    # --- обновление схемы и диагностики -------------------------------------
    def _schedule_refresh(self) -> None:
        self._timer.start()

    def _collect(self):
        return forms.build_project(self.title_edit.text(), self.bars_table.rows(),
                                   self.loads_table.rows(), self.supports_table.rows())

    def refresh(self) -> None:
        """Пересобирает проект из таблиц, перерисовывает схему и запускает диагностику."""
        self._timer.stop()
        project, cell_issues = self._collect()
        self._project = project
        self.scheme.set_project(project)
        # Пока в таблицах есть нечитаемые ячейки, показываем только их:
        # формальная диагностика имеет смысл, когда все поля – числа.
        self._issues = cell_issues if cell_issues else diagnose(project)
        self._show_issues(self._issues)

    def _show_issues(self, issues: list[Issue]) -> None:
        self.log.clear()
        errors = sum(1 for i in issues if i.is_error)
        warnings = len(issues) - errors
        if not issues:
            item = QListWidgetItem("✔ Ошибок не найдено. Данные готовы к сохранению в файл проекта.")
            item.setForeground(QBrush(COLOR_OK))
            self.log.addItem(item)
        for issue in issues:
            mark, color = ("✖", COLOR_ERROR) if issue.is_error else ("⚠", COLOR_WARNING)
            item = QListWidgetItem(f"{mark} {issue.message}")
            item.setForeground(QBrush(color))
            self.log.addItem(item)
        self.message.emit(f"Ошибок: {errors}, предупреждений: {warnings}", 0)

    def _load_into_ui(self, project: Project) -> None:
        bar_rows, load_rows, support_rows = forms.project_rows(project)
        for widget in (self.title_edit, self.bars_table, self.loads_table, self.supports_table):
            widget.blockSignals(True)
        try:
            self.title_edit.setText(project.title)
            self.bars_table.set_rows(bar_rows)
            self.loads_table.set_rows(load_rows)
            self.supports_table.set_rows(support_rows)
        finally:
            for widget in (self.title_edit, self.bars_table, self.loads_table,
                           self.supports_table):
                widget.blockSignals(False)
        self.refresh()

    # --- редактирование стержней ---------------------------------------------
    def _selected_bars(self):
        """(проект, номера выбранных стержней) или None, если операцию выполнять нельзя."""
        project, cell_issues = self._collect()
        if cell_issues:
            QMessageBox.warning(self, "Операция не выполнена",
                                "В таблицах есть незаполненные или нечитаемые ячейки. "
                                "Исправьте их (см. диагностику) и повторите.")
            return None
        numbers = forms.bar_numbers_for_rows(self.bars_table.rows(),
                                             self.bars_table.selected_rows())
        if not numbers:
            self.message.emit("Выберите стержень в таблице.", 5000)
            return None
        return project, numbers

    def delete_selected_bars(self) -> None:
        selection = self._selected_bars()
        if selection is None:
            return
        project, numbers = selection
        new_project, notes = editing.delete_bars(project, numbers)
        self._load_into_ui(new_project)
        text = f"Удалено стержней: {len(numbers)}. Номера узлов и нагрузок обновлены."
        if notes:
            text += " " + " ".join(notes)
        self.message.emit(text, 15000)

    def move_selected_bar(self, step: int) -> None:
        selection = self._selected_bars()
        if selection is None:
            return
        project, numbers = selection
        if len(numbers) != 1:
            self.message.emit("Для перемещения выберите один стержень.", 5000)
            return
        number = next(iter(numbers))
        target = number + step
        if not 1 <= target <= project.n_bars:
            return
        self._load_into_ui(editing.move_bar(project, number, target))
        self.bars_table.select_row(target - 1)
        self.message.emit(
            f"Стержень {number} перемещён на место {target}: его погонная нагрузка и силы в его "
            f"левом узле перемещены вместе с ним, опоры остались на своих узлах.", 15000)

    # --- файлы проекта и несохранённые изменения -------------------------------
    def has_unsaved_changes(self) -> bool:
        project, cell_issues = self._collect()
        return bool(cell_issues) or to_dict(project) != self._snapshot

    def maybe_save(self) -> bool:
        """Если есть несохранённые изменения, спрашивает, что делать. False – отмена.
        «Не сохранять» отменяет изменения: данные возвращаются к последнему сохранённому
        состоянию (или к пустому проекту, если проект ещё не сохранялся)."""
        if not self.has_unsaved_changes():
            return True
        choice = ask_choice(
            self, "Несохранённые изменения",
            "В проекте есть несохранённые изменения. Сохранить их в файл проекта?\n\n"
            "Если не сохранять, внесённые изменения будут отменены.",
            ["Сохранить", "Не сохранять (отменить изменения)", "Отмена"])
        if choice == 0:
            return self.save_project_file()
        if choice == 1:
            self._revert_to_saved()
            return True
        return False

    def _revert_to_saved(self) -> None:
        saved = self.session.project
        self._load_into_ui(saved if saved is not None else Project())
        self._snapshot = to_dict(self._project)
        self.message.emit("Несохранённые изменения отменены.", 6000)

    def new_project(self) -> None:
        if not self.maybe_save():
            return
        self._load_into_ui(Project())
        self._snapshot = to_dict(self._project)
        self.session.clear()
        self.session_changed.emit()

    def open_example(self, key: str) -> None:
        """Открывает встроенную тестовую задачу как обычный файл проекта (он записывается в
        папку примеров), поэтому её сразу можно считать в процессоре."""
        if not self.maybe_save():
            return
        example = get_example(key)
        try:
            path = write_example(key)
        except OSError as exc:
            QMessageBox.critical(self, "Не удалось открыть пример",
                                 f"Не получилось записать файл примера:\n{exc}")
            return
        self._open_path(path, f"Открыт пример «{example.title}». Файл: {path}")

    def open_project(self) -> None:
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Открыть файл проекта", start_dir(self.session),
                                              "Файл проекта (*.json);;Все файлы (*)")
        if path:
            remember_dir(self.session, path)
            self._open_path(path, f"Открыт файл проекта: {path}")

    def _open_path(self, path, status_text: str) -> None:
        try:
            project = load_project(path)
        except (ProjectFileError, OSError, UnicodeDecodeError) as exc:
            QMessageBox.critical(self, "Не удалось открыть файл проекта", str(exc))
            return
        self._load_into_ui(project)
        self._snapshot = to_dict(self._project)
        self.session.set_project(project, path)       # расчёт идёт по данным из файла
        self.session_changed.emit()
        self.message.emit(status_text, 8000)

    def save_project_file(self, ask_path: bool = True) -> bool:
        """Сохраняет проект в файл. True – сохранено. ask_path=False (Ctrl+S): если проект уже
        открыт из файла (не из папки готовых примеров), записывает в него без диалога."""
        self.refresh()
        if any(i.code in (forms.BAD_CELL, forms.DUPLICATE_LOAD) for i in self._issues):
            QMessageBox.warning(self, "Файл не сохранён",
                                "В таблицах есть незаполненные, нечитаемые или повторяющиеся "
                                "значения. Исправьте их (см. диагностику) и повторите.")
            return False
        if has_errors(self._issues):
            choice = ask_choice(
                self, "В данных есть ошибки",
                "Формальная диагностика нашла ошибки (см. панель «Диагностика»). "
                "Сохранить файл проекта всё равно? Процессор не сможет рассчитать такой проект.",
                ["Сохранить", "Отмена"], default=1)
            if choice != 0:
                return False
        current = self.session.path
        quick = (not ask_path and current is not None
                 and Path(current).parent.resolve() != examples_dir().resolve())
        if quick:
            path = str(current)
        else:
            name = current.name if current else "project.json"
            path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл проекта",
                                                  suggest_path(self.session, name), "Файл проекта (*.json)")
            if not path:
                return False
            if not path.lower().endswith(".json"):
                path += ".json"
        try:
            save_project(self._project, path)
        except OSError as exc:
            QMessageBox.critical(self, "Не удалось сохранить файл проекта", str(exc))
            return False
        self._snapshot = to_dict(self._project)
        remember_dir(self.session, path)
        self.session.save_project(self._project, path)
        self.session_changed.emit()
        self.message.emit(f"Файл проекта сохранён: {path}", 5000)
        return True
