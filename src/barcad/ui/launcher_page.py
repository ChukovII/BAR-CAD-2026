"""Стартовый экран: название, текущий проект, выбор модуля, выход."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME, APP_SUBTITLE

COLOR_READY = "#2d964b"
COLOR_BLOCKED = "#c37d00"


class LauncherPage(QWidget):
    open_requested = Signal()
    module_requested = Signal(str)      # "pre", "proc" или "post"
    exit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        center = Qt.AlignmentFlag.AlignCenter

        title = QLabel(APP_NAME)
        title.setAlignment(center)
        title.setStyleSheet("font-size: 42px; font-weight: 600;")
        subtitle = QLabel(APP_SUBTITLE)
        subtitle.setAlignment(center)
        subtitle.setStyleSheet("font-size: 15px;")

        self.project_label = QLabel()
        self.project_label.setAlignment(center)
        self.project_label.setWordWrap(True)
        open_button = QPushButton("Открыть файл проекта…")
        open_button.clicked.connect(lambda checked=False: self.open_requested.emit())

        column = QVBoxLayout()
        column.setSpacing(8)
        column.addWidget(title)
        column.addWidget(subtitle)
        column.addSpacing(18)
        column.addWidget(self.project_label)
        column.addWidget(open_button)
        column.addSpacing(18)

        self.buttons: dict[str, QPushButton] = {}
        self.status_labels: dict[str, QLabel] = {}
        modules = [
            ("pre", "1.  Препроцессор", "Ввод данных, диагностика, схема конструкции."),
            ("proc", "2.  Процессор", ""),
            ("post", "3.  Постпроцессор", ""),
        ]
        for key, caption, description in modules:
            button = QPushButton(caption)
            button.setMinimumHeight(46)
            button.clicked.connect(lambda checked=False, k=key: self.module_requested.emit(k))
            label = QLabel(description)
            label.setAlignment(center)
            label.setWordWrap(True)
            self.buttons[key] = button
            self.status_labels[key] = label
            column.addWidget(button)
            column.addWidget(label)
            column.addSpacing(6)

        exit_button = QPushButton("Выход")
        exit_button.setMinimumHeight(40)
        exit_button.clicked.connect(lambda checked=False: self.exit_requested.emit())
        column.addSpacing(10)
        column.addWidget(exit_button)

        container = QWidget()
        container.setFixedWidth(520)
        container.setLayout(column)

        outer = QVBoxLayout(self)
        outer.addStretch(1)
        outer.addWidget(container, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

    def set_status(self, project_text: str, proc_ok: bool, proc_message: str,
                   post_ok: bool, post_message: str) -> None:
        self.project_label.setText(project_text)
        for key, ok, message in (("proc", proc_ok, proc_message), ("post", post_ok, post_message)):
            self.buttons[key].setEnabled(ok)
            label = self.status_labels[key]
            label.setText(message)
            label.setStyleSheet(f"color: {COLOR_READY if ok else COLOR_BLOCKED};")
