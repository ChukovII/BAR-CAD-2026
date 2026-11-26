"""Общие помощники для таблиц результатов (только чтение)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QPalette
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem


def format_result(x: float) -> str:
    """Число для таблиц результатов: 8 значащих цифр, без «-0»; ∞ для бесконечности."""
    if x == float("inf"):
        return "∞"
    return "0" if x == 0 else f"{x:.8g}"


def style_table(table: QTableWidget) -> None:
    """Делает фон ячеек темнее окна, а строки чередующимися, чтобы таблица лучше читалась."""
    palette = table.palette()
    base = palette.color(QPalette.ColorRole.Base)
    if base.lightness() < 128:                       # тёмная тема
        background, alternate = base.darker(165), base.darker(130)
    else:                                            # светлая тема
        background, alternate = base, base.darker(106)
    palette.setColor(QPalette.ColorRole.Base, background)
    palette.setColor(QPalette.ColorRole.AlternateBase, alternate)
    palette.setColor(QPalette.ColorRole.Mid, QColor(90, 90, 90))
    table.setPalette(palette)
    table.setAlternatingRowColors(True)
    table.setShowGrid(True)


_style_table = style_table      # прежнее имя


def read_only_table(columns: list[str], tooltips: list[str] | None = None) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if tooltips:
        for i, tip in enumerate(tooltips):
            item = table.horizontalHeaderItem(i)
            if item is not None and tip:
                item.setToolTip(tip)
    style_table(table)
    return table


def cell(text: str, color: QColor | None = None) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if color is not None:
        item.setForeground(QBrush(color))
    return item
