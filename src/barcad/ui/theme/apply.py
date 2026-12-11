"""Применение темы к QApplication: палитра, шрифт и таблица стилей."""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from . import tokens as T
from .qss import build_qss, chevron_svg

FONT_FAMILIES = ["Segoe UI", "Inter", "Helvetica Neue", "Arial"]
FONT_SIZE = 10


def build_palette() -> QPalette:
    """Палитра нужна не только QSS: самописные виджеты (схема, графики, эпюры) рисуют по ней."""
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in (
        (roles.Window, T.BG), (roles.WindowText, T.TEXT),
        (roles.Base, T.BASE), (roles.AlternateBase, T.ALT),
        (roles.Text, T.TEXT), (roles.PlaceholderText, T.TEXT3),
        (roles.Button, T.RAISED), (roles.ButtonText, T.TEXT), (roles.BrightText, T.ACCENT),
        (roles.ToolTipBase, T.RAISED), (roles.ToolTipText, T.TEXT),
        (roles.Highlight, T.PRESSED), (roles.HighlightedText, T.ACCENT),
        (roles.Link, T.TEXT), (roles.Mid, T.BORDER), (roles.Midlight, T.BORDER_STRONG),
        (roles.Dark, T.BG), (roles.Light, T.PRESSED), (roles.Shadow, "#000000"),
    ):
        palette.setColor(role, QColor(color))
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(T.TEXT3))
    return palette


def _arrow_file() -> str:
    folder = Path(tempfile.gettempdir()) / "barcad_theme"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "chevron-down.svg"
    path.write_text(chevron_svg(), encoding="utf-8")
    return path.as_posix()


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(FONT_SIZE)
    app.setFont(font)
    app.setPalette(build_palette())
    app.setStyleSheet(build_qss(_arrow_file()))
