"""Запуск приложения."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .shell import ShellWindow


def run() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = ShellWindow()
    window.show()
    sys.exit(app.exec())
