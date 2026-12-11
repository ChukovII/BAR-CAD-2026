"""Запуск приложения."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .shell import ShellWindow
from .theme.apply import apply_theme


def run() -> None:
    app = QApplication(sys.argv)
    apply_theme(app)
    window = ShellWindow()
    window.show()
    sys.exit(app.exec())
