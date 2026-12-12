"""Главное окно: стартовый экран и три модуля САПР на страницах одного окна."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_SUBTITLE
from ..examples import EXAMPLES
from .launcher_page import LauncherPage
from .postprocessor_page import PostprocessorPage
from .preprocessor_page import PreprocessorPage
from .processor_page import ProcessorPage
from .session import Session

PAGE_INDEX = {"home": 0, "pre": 1, "proc": 2, "post": 3}
MODULE_CAPTIONS = {"pre": "1. Препроцессор", "proc": "2. Процессор", "post": "3. Постпроцессор"}


class ShellWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} – {APP_SUBTITLE}")
        self.resize(1280, 800)

        self.session = Session()
        self._current: str | None = None

        self.launcher = LauncherPage()
        self.pre = PreprocessorPage(self.session)
        self.proc = ProcessorPage(self.session)
        self.post = PostprocessorPage(self.session)

        self.stack = QStackedWidget()
        for page in (self.launcher, self.pre, self.proc, self.post):   # порядок = PAGE_INDEX
            self.stack.addWidget(page)

        self._build_nav()
        self.page_actions = {"proc": self.proc.page_actions, "post": self.post.page_actions}
        for buttons in self.page_actions.values():
            for button in buttons:
                self.actions_row.addWidget(button)
                button.setVisible(False)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.nav)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self._build_menu()

        self.launcher.open_requested.connect(self.open_project)
        self.launcher.example_requested.connect(self.open_example)
        self.launcher.module_requested.connect(self.show_module)
        self.launcher.exit_requested.connect(self.close)
        self.pre.session_changed.connect(self._on_project_changed)
        self.pre.message.connect(self._show_message)
        self.proc.calculated.connect(self.refresh_statuses)
        self.post.message.connect(self._show_message)

        self.show_module("home")
        self.refresh_statuses()

    # --- построение --------------------------------------------------------
    def _build_nav(self) -> None:
        """Верхняя панель: возврат в главное меню, переключатель модулей и имя проекта."""
        self.nav = QWidget()
        self.nav.setObjectName("navBar")
        self.nav.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(self.nav)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(4)
        self.home_button = QPushButton("← Главное меню")
        self.home_button.setObjectName("navButton")
        self.home_button.clicked.connect(lambda checked=False: self.show_module("home"))
        row.addWidget(self.home_button)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, caption in MODULE_CAPTIONS.items():
            button = QPushButton(caption)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, k=key: self.show_module(k))
            self.nav_buttons[key] = button
            row.addWidget(button)
        row.addStretch(1)
        self.actions_row = QHBoxLayout()                  # кнопки текущей страницы (расчёт, отчёт)
        self.actions_row.setSpacing(8)
        row.addLayout(self.actions_row)
        row.addSpacing(16)
        self.project_label = QLabel()
        self.project_label.setObjectName("projectName")
        row.addWidget(self.project_label)

    def _add_action(self, menu, text, slot, shortcut=None) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda checked=False: slot())
        menu.addAction(action)
        return action

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&Файл")
        self._add_action(file_menu, "Новый проект", self.new_project, "Ctrl+N")
        examples_menu = file_menu.addMenu("Примеры")
        previous_group = None
        for example in EXAMPLES:
            group = example.key.split("_")[0]
            if previous_group is not None and group != previous_group:
                examples_menu.addSeparator()
            previous_group = group
            self._add_action(examples_menu, example.title,
                             lambda key=example.key: self.open_example(key))
        file_menu.addSeparator()
        self._add_action(file_menu, "Открыть файл проекта…", self.open_project, "Ctrl+O")
        self.save_quick_action = self._add_action(file_menu, "Сохранить", self.save_project_quick,
                                                  "Ctrl+S")
        self.save_action = self._add_action(file_menu, "Сохранить файл проекта как…", self.save_project,
                                            "Ctrl+Shift+S")
        file_menu.addSeparator()
        self._add_action(file_menu, "Главное меню", lambda: self.show_module("home"), "Alt+Home")
        self._add_action(file_menu, "Выход", self.close, "Ctrl+Q")
        # Alt+Left – на предыдущий шаг (постпроцессор → процессор → препроцессор → главное меню).
        # Esc приложение само не обрабатывает: он закрывает диалоги, меню и редакторы ячеек.
        back = QShortcut(QKeySequence("Alt+Left"), self)
        back.activated.connect(self.go_back)

        data_menu = self.menuBar().addMenu("&Данные")
        self.check_action = self._add_action(data_menu, "Проверить данные", self.pre.refresh, "F5")

    # --- навигация ------------------------------------------------------------
    BACK_STEPS = {"post": "proc", "proc": "pre", "pre": "home"}

    def go_back(self) -> None:
        """Alt+Left: постпроцессор → процессор → препроцессор → главное меню. Пока в таблице
        открыт редактор ячейки, страница не меняется."""
        editor = QApplication.focusWidget()
        if (isinstance(editor, QLineEdit) and editor.parentWidget() is not None
                and isinstance(editor.parentWidget().parentWidget(), QAbstractItemView)):
            return
        previous = self.BACK_STEPS.get(self._current)
        if previous:
            self.show_module(previous)

    def show_module(self, name: str) -> None:
        """Переход на страницу. В процессор и постпроцессор пускают только при выполнении
        условий (см. Session); при уходе из препроцессора предлагается сохранить проект."""
        if name == self._current:
            self._update_nav()
            return
        if self._current == "pre" and not self.pre.maybe_save():
            self._update_nav()
            return
        if name in ("proc", "post"):
            ok, reason = (self.session.processor_status() if name == "proc"
                          else self.session.postprocessor_status())
            if not ok:
                QMessageBox.information(self, "Раздел недоступен", reason)
                self._update_nav()
                return
            (self.proc if name == "proc" else self.post).refresh()
        self._current = name
        self.stack.setCurrentIndex(PAGE_INDEX[name])
        self._update_nav()

    def _update_nav(self) -> None:
        self.nav.setVisible(self._current != "home")
        for page, buttons in self.page_actions.items():
            for button in buttons:
                button.setVisible(page == self._current)
        for key, button in self.nav_buttons.items():
            button.setChecked(key == self._current)
        on_pre = self._current == "pre"
        self.save_action.setEnabled(on_pre)
        self.save_quick_action.setEnabled(on_pre)
        self.check_action.setEnabled(on_pre)

    def _on_project_changed(self) -> None:
        """Проект открыт, сохранён или создан заново: протокол процессора прежнего расчёта сбрасывается."""
        self.proc.reset()
        self.refresh_statuses()

    def refresh_statuses(self) -> None:
        proc_ok, proc_message = self.session.processor_status()
        post_ok, post_message = self.session.postprocessor_status()
        self.launcher.set_status(self.session.project_description(), proc_ok, proc_message,
                                 post_ok, post_message)
        for key, ok, message in (("proc", proc_ok, proc_message), ("post", post_ok, post_message)):
            button = self.nav_buttons[key]
            button.setEnabled(ok)
            button.setToolTip(message)
        self.project_label.setText("Проект: " + (self.session.path.name if self.session.path else "не сохранён"))
        # если открытая страница стала недоступной (например, открыли другой проект), уходим
        if self._current == "proc":
            if proc_ok:
                self.proc.refresh()
            else:
                self.show_module("home")
        elif self._current == "post":
            if post_ok:
                self.post.refresh()
            else:
                self.show_module("proc" if proc_ok else "home")

    # --- действия меню -----------------------------------------------------------
    def _on_pre_page(self) -> bool:
        self.show_module("pre")
        return self._current == "pre"

    def new_project(self) -> None:
        if self._on_pre_page():
            self.pre.new_project()

    def open_example(self, key: str) -> None:
        if self._on_pre_page():
            self.pre.open_example(key)

    def open_project(self) -> None:
        self.pre.open_project()

    def save_project(self) -> None:
        """Ctrl+Shift+S: сохранить проект в выбранный файл."""
        if self._current == "pre":
            self.pre.save_project_file()

    def save_project_quick(self) -> None:
        """Ctrl+S: записать текущие изменения в открытый файл проекта (без вопросов о пути);
        если у проекта ещё нет своего файла, ведёт себя как «Сохранить как…»."""
        if self._current == "pre":
            self.pre.save_project_file(ask_path=False)

    def _show_message(self, text: str, timeout: int) -> None:
        self.statusBar().showMessage(text, timeout)

    def closeEvent(self, event) -> None:
        if self.pre.maybe_save():
            event.accept()
        else:
            event.ignore()
