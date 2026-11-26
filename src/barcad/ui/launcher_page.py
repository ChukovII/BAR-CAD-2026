"""Стартовый экран: название, три модуля (описание и предупреждение — при наведении), выход."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME, APP_SUBTITLE

COLOR_READY = "#2d964b"
COLOR_WARNING = "#c37d00"
BLOCKED_TEXT = QColor(130, 130, 130)

DESCRIPTIONS = {
    "pre": "Ввод данных о стержнях, нагрузках и опорах, проверка исходных данных, "
           "расчётная схема. Результат — файл проекта.",
    "proc": "Расчёт перемещений узлов Δ по файлу проекта (метод перемещений).",
    "post": "Продольные силы N, напряжения σ и перемещения u: таблицы, графики, эпюры, "
            "сечение, проверка прочности и отчёт.",
}
CAPTIONS = {"pre": "1.  Препроцессор", "proc": "2.  Процессор", "post": "3.  Постпроцессор"}
DEFAULT_HINT = "Наведите курсор на раздел, чтобы увидеть его описание."


class HoverButton(QPushButton):
    hovered = Signal()
    unhovered = Signal()

    def enterEvent(self, event):
        self.hovered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.unhovered.emit()
        super().leaveEvent(event)


class LauncherPage(QWidget):
    open_requested = Signal()
    module_requested = Signal(str)      # "pre", "proc" или "post"
    exit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        center = Qt.AlignmentFlag.AlignCenter
        self._project_text = ""
        self._warnings: dict[str, tuple[bool, str]] = {"pre": (True, ""), "proc": (True, ""),
                                                       "post": (True, "")}

        title = QLabel(APP_NAME)
        title.setAlignment(center)
        font = title.font()
        font.setPointSize(46)
        font.setBold(True)
        title.setFont(font)
        subtitle = QLabel(APP_SUBTITLE)
        subtitle.setAlignment(center)
        font = subtitle.font()
        font.setPointSize(17)
        subtitle.setFont(font)

        column = QVBoxLayout()
        column.setSpacing(12)
        column.addWidget(title)
        column.addWidget(subtitle)
        column.addSpacing(34)

        self.buttons: dict[str, HoverButton] = {}
        self._palettes: dict[str, QPalette] = {}
        for key in ("pre", "proc", "post"):
            button = HoverButton(CAPTIONS[key])
            button.setMinimumHeight(68)
            font = button.font()
            font.setPointSize(14)
            button.setFont(font)
            button.clicked.connect(lambda checked=False, k=key: self.module_requested.emit(k))
            button.hovered.connect(lambda k=key: self._show_description(k))
            button.unhovered.connect(self._show_default)
            self._palettes[key] = QPalette(button.palette())
            self.buttons[key] = button
            column.addWidget(button)

        self.description = QLabel()
        self.description.setAlignment(center)
        self.description.setWordWrap(True)
        self.description.setMinimumHeight(96)
        font = self.description.font()
        font.setPointSize(11)
        self.description.setFont(font)
        column.addSpacing(6)
        column.addWidget(self.description)

        open_button = QPushButton("Открыть файл проекта…")
        open_button.setMinimumHeight(38)
        open_button.clicked.connect(lambda checked=False: self.open_requested.emit())
        exit_button = QPushButton("Выход")
        exit_button.setMinimumHeight(38)
        exit_button.clicked.connect(lambda checked=False: self.exit_requested.emit())
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(open_button)
        bottom.addWidget(exit_button)
        column.addLayout(bottom)

        container = QWidget()
        container.setFixedWidth(640)
        container.setLayout(column)

        outer = QVBoxLayout(self)
        outer.addStretch(1)                    # мало места сверху: название стоит выше
        outer.addWidget(container, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(3)
        self._show_default()

    # --- состояние -----------------------------------------------------------
    def set_status(self, project_text: str, proc_ok: bool, proc_message: str,
                   post_ok: bool, post_message: str) -> None:
        self._project_text = project_text
        self._warnings["proc"] = (proc_ok, proc_message)
        self._warnings["post"] = (post_ok, post_message)
        for key, ok in (("proc", proc_ok), ("post", post_ok)):
            palette = QPalette(self._palettes[key])
            if not ok:                         # кнопка остаётся нажимаемой: причину покажет сообщение
                palette.setColor(QPalette.ColorRole.ButtonText, BLOCKED_TEXT)
            self.buttons[key].setPalette(palette)
        self._show_default()

    def _show_description(self, key: str) -> None:
        text = html.escape(DESCRIPTIONS[key])
        ok, message = self._warnings[key]
        if message:
            color = COLOR_READY if ok else COLOR_WARNING
            text += f'<br><span style="color:{color}">{html.escape(message)}</span>'
        self.description.setText(text)

    def _show_default(self) -> None:
        text = html.escape(self._project_text) if self._project_text else ""
        self.description.setText(f"{text}<br>{DEFAULT_HINT}" if text else DEFAULT_HINT)
