"""Главное окно препроцессора."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QAction, QBrush, QColor, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QSplitter, QTabWidget, QVBoxLayout,
                               QWidget)

from ..core import editing
from ..core.diagnostics import Issue, diagnose, has_errors
from ..core.model import Project
from ..core.project_file import ProjectFileError, load_project, save_project
from ..core.sample import sample_project
from ..io_formats.text_format import FormatError, TextFormat
from . import forms
from .widgets.data_table import DataTable
from .widgets.loads_table import LoadsTable
from .widgets.scheme_view import SchemeView

APP_TITLE = "САПР стержневых систем — препроцессор"

COLOR_ERROR = QColor(205, 60, 60)
COLOR_WARNING = QColor(195, 125, 0)
COLOR_OK = QColor(45, 150, 75)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1260, 760)

        self._project = Project()
        self._issues: list[Issue] = []

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._refresh)

        self._build_ui()
        self._build_menu()
        self._load_into_ui(sample_project())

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

        self.hint_label = QLabel("Силы задаются в узлах, погонные нагрузки — на стержнях. Стержень p "
                                 "соединяет узлы p и p+1. Единицы измерения выбирайте "
                                 "единообразно (например, СИ).")
        self.hint_label.setWordWrap(True)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.title_edit)
        left_layout.addWidget(tabs)
        left_layout.addWidget(self.hint_label)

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
        self.setCentralWidget(main)

    def _add_action(self, menu, text, slot, shortcut=None) -> QAction:
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda checked=False: slot())
        menu.addAction(action)
        return action

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&Файл")
        self._add_action(file_menu, "Новый", self.new_project, "Ctrl+N")
        self._add_action(file_menu, "Загрузить пример", self.load_sample)
        file_menu.addSeparator()
        self._add_action(file_menu, "Открыть исходные данные…", self.open_source, "Ctrl+O")
        self._add_action(file_menu, "Сохранить исходные данные как…", self.save_source, "Ctrl+S")
        file_menu.addSeparator()
        self._add_action(file_menu, "Открыть файл проекта…", self.open_project)
        self._add_action(file_menu, "Сформировать файл проекта…", self.make_project_file,
                         "Ctrl+Shift+S")
        file_menu.addSeparator()
        self._add_action(file_menu, "Выход", self.close, "Ctrl+Q")

        data_menu = self.menuBar().addMenu("&Данные")
        self._add_action(data_menu, "Проверить данные", self._refresh, "F5")

    # --- обновление схемы и диагностики -------------------------------------
    def _schedule_refresh(self) -> None:
        self._timer.start()

    def _collect(self):
        return forms.build_project(self.title_edit.text(), self.bars_table.rows(),
                                   self.loads_table.rows(), self.supports_table.rows())

    def _refresh(self) -> None:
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
            item = QListWidgetItem("✔ Ошибок не найдено. Данные готовы к формированию файла проекта.")
            item.setForeground(QBrush(COLOR_OK))
            self.log.addItem(item)
        for issue in issues:
            mark, color = ("✖", COLOR_ERROR) if issue.is_error else ("⚠", COLOR_WARNING)
            item = QListWidgetItem(f"{mark} {issue.message}")
            item.setForeground(QBrush(color))
            self.log.addItem(item)
        self.statusBar().showMessage(f"Ошибок: {errors}, предупреждений: {warnings}")

    # --- загрузка данных в интерфейс ----------------------------------------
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
        self._refresh()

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
            self.statusBar().showMessage("Выберите стержень в таблице.", 5000)
            return None
        return project, numbers

    def delete_selected_bars(self) -> None:
        selection = self._selected_bars()
        if selection is None:
            return
        project, numbers = selection
        new_project, notes = editing.delete_bars(project, numbers)
        self._load_into_ui(new_project)
        message = f"Удалено стержней: {len(numbers)}. Номера узлов и нагрузок обновлены."
        if notes:
            message += " " + " ".join(notes)
        self.statusBar().showMessage(message, 15000)

    def move_selected_bar(self, step: int) -> None:
        selection = self._selected_bars()
        if selection is None:
            return
        project, numbers = selection
        if len(numbers) != 1:
            self.statusBar().showMessage("Для перемещения выберите один стержень.", 5000)
            return
        number = next(iter(numbers))
        target = number + step
        if not 1 <= target <= project.n_bars:
            return
        self._load_into_ui(editing.move_bar(project, number, target))
        self.bars_table.select_row(target - 1)
        self.statusBar().showMessage(
            f"Стержень {number} перемещён на место {target}: его погонная нагрузка и силы в его "
            f"левом узле перемещены вместе с ним, опоры остались на своих узлах.", 15000)

    # --- действия меню --------------------------------------------------------
    def new_project(self) -> None:
        self._load_into_ui(Project())

    def load_sample(self) -> None:
        self._load_into_ui(sample_project())

    def open_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Открыть исходные данные", "",
                                              "Исходные данные (*.txt);;Все файлы (*)")
        if not path:
            return
        try:
            project = TextFormat().read(path)
        except (FormatError, OSError, UnicodeDecodeError) as exc:
            QMessageBox.critical(self, "Не удалось открыть файл", str(exc))
            return
        self._load_into_ui(project)
        self.statusBar().showMessage(f"Открыт файл: {path}", 5000)

    def save_source(self) -> None:
        self._refresh()
        if any(i.code == forms.BAD_CELL or i.code == forms.DUPLICATE_LOAD for i in self._issues):
            QMessageBox.warning(self, "Файл не сохранён",
                                "В таблицах есть незаполненные или нечитаемые ячейки. "
                                "Исправьте их (см. диагностику) и повторите.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить исходные данные", "task.txt",
                                              "Исходные данные (*.txt)")
        if not path:
            return
        if not path.lower().endswith(".txt"):
            path += ".txt"
        try:
            TextFormat().write(self._project, path)
        except OSError as exc:
            QMessageBox.critical(self, "Не удалось сохранить файл", str(exc))
            return
        self.statusBar().showMessage(f"Исходные данные сохранены: {path}", 5000)

    def open_project(self) -> None:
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
        self.statusBar().showMessage(f"Открыт файл проекта: {path}", 5000)

    def make_project_file(self) -> None:
        self._refresh()
        if has_errors(self._issues):
            QMessageBox.warning(self, "Файл проекта не сформирован",
                                "В исходных данных есть ошибки. Исправьте их "
                                "(см. диагностику под схемой) и повторите.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Сформировать файл проекта", "project.json",
                                              "Файл проекта (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            save_project(self._project, path)
        except OSError as exc:
            QMessageBox.critical(self, "Не удалось сохранить файл проекта", str(exc))
            return
        self.statusBar().showMessage(f"Файл проекта сформирован: {path}", 5000)
