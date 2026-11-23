"""Страница препроцессора: ввод данных, диагностика, схема, редактирование стержней."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from ..core import editing
from ..core.diagnostics import Issue, diagnose, has_errors
from ..core.model import Project
from ..core.project_file import ProjectFileError, load_project, save_project, to_dict
from ..core.sample import sample_project
from . import forms
from .session import Session
from .widgets.data_table import DataTable
from .widgets.loads_table import LoadsTable
from .widgets.scheme_view import SchemeView

COLOR_ERROR = QColor(205, 60, 60)
COLOR_WARNING = QColor(195, 125, 0)
COLOR_OK = QColor(45, 150, 75)


class PreprocessorPage(QWidget):
    """Сигналы: session_changed — проект открыт, сохранён или сброшен (сессия обновлена);
    message — текст для строки состояния окна."""

    session_changed = Signal()
    message = Signal(str, int)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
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

        tabs = QTabWidget()
        tabs.addTab(self.bars_table, "Стержни")
        tabs.addTab(self.loads_table, "Нагрузки")
        tabs.addTab(self.supports_table, "Опоры")

        hint = QLabel("Силы задаются в узлах, погонные нагрузки — на стержнях. Стержень p "
                      "соединяет узлы p и p+1. Единицы измерения выбирайте единообразно "
                      "(например, СИ).")
        hint.setWordWrap(True)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.title_edit)
        left_layout.addWidget(tabs)
        left_layout.addWidget(hint)

        self.scheme = SchemeView()
        self.log = QListWidget()
        self.log.setWordWrap(True)

        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self.scheme)
        right.addWidget(self.log)
        right.setStretchFactor(0, 4)
        right.setStretchFactor(1, 1)

        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(left)
        main.addWidget(right)
        main.setStretchFactor(0, 2)
        main.setStretchFactor(1, 3)
        main.setSizes([440, 760])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(main)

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
        # формальная диагностика имеет смысл, когда все поля — числа.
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
        """Если есть несохранённые изменения, спрашивает, что делать. False — отмена."""
        if not self.has_unsaved_changes():
            return True
        answer = QMessageBox.question(
            self, "Несохранённые изменения",
            "В проекте есть несохранённые изменения. Сохранить их в файл проекта?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            return self.save_project_file()
        return True

    def new_project(self) -> None:
        if not self.maybe_save():
            return
        self._load_into_ui(Project())
        self._snapshot = to_dict(self._project)
        self.session.clear()
        self.session_changed.emit()

    def load_sample(self) -> None:
        if not self.maybe_save():
            return
        self._load_into_ui(sample_project())
        self._snapshot = to_dict(self._project)
        self.session.clear()
        self.session_changed.emit()
        self.message.emit("Загружен пример. Чтобы рассчитать его, сохраните проект в файл.", 8000)

    def open_project(self) -> None:
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Открыть файл проекта", "",
                                              "Файл проекта (*.json);;Все файлы (*)")
        if not path:
            return
        try:
            project = load_project(path)
        except (ProjectFileError, OSError, UnicodeDecodeError) as exc:
            QMessageBox.critical(self, "Не удалось открыть файл проекта", str(exc))
            return
        self._load_into_ui(project)
        self._snapshot = to_dict(self._project)
        self.session.set_project(project, path)       # расчёт идёт по данным из файла
        self.session_changed.emit()
        self.message.emit(f"Открыт файл проекта: {path}", 5000)

    def save_project_file(self) -> bool:
        """Сохраняет проект в файл. True — сохранено."""
        self.refresh()
        if any(i.code in (forms.BAD_CELL, forms.DUPLICATE_LOAD) for i in self._issues):
            QMessageBox.warning(self, "Файл не сохранён",
                                "В таблицах есть незаполненные, нечитаемые или повторяющиеся "
                                "значения. Исправьте их (см. диагностику) и повторите.")
            return False
        if has_errors(self._issues):
            answer = QMessageBox.question(
                self, "В данных есть ошибки",
                "Формальная диагностика нашла ошибки (см. список под схемой). "
                "Сохранить файл проекта всё равно? Процессор не сможет рассчитать такой проект.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False
        suggested = str(self.session.path) if self.session.path else "project.json"
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл проекта", suggested,
                                              "Файл проекта (*.json)")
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
        self.session.set_project(self._project, path)
        self.session_changed.emit()
        self.message.emit(f"Файл проекта сохранён: {path}", 5000)
        return True
