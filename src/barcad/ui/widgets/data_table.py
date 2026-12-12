"""Редактируемая таблица с кнопками «Добавить» и «Удалить»."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .result_tables import style_table


class DataTable(QWidget):
    """Таблица строк-текстов. Сигнал changed – при любом изменении данных.

    remove_handler – своя функция для кнопки «Удалить» (если нужна особая логика);
    extra_buttons – список пар (подпись, функция) для дополнительных кнопок.
    """

    changed = Signal()

    def __init__(self, columns, tooltips=None, default_row=None, copy_last=False,
                 show_row_numbers=True, remove_handler=None, extra_buttons=None, parent=None):
        super().__init__(parent)
        self._columns = list(columns)
        self._default_row = list(default_row) if default_row else [""] * len(self._columns)
        self._copy_last = copy_last

        self.table = QTableWidget(0, len(self._columns))
        self.table.setHorizontalHeaderLabels(self._columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(show_row_numbers)
        if tooltips:
            for i, tip in enumerate(tooltips):
                header_item = self.table.horizontalHeaderItem(i)
                if header_item is not None:
                    header_item.setToolTip(tip)
        style_table(self.table)
        self.table.itemChanged.connect(lambda _item: self.changed.emit())

        add_btn = QPushButton("Добавить")
        remove_btn = QPushButton("Удалить")
        add_btn.clicked.connect(lambda checked=False: self.add_row())
        if remove_handler is not None:
            remove_btn.clicked.connect(lambda checked=False: remove_handler())
        else:
            remove_btn.clicked.connect(lambda checked=False: self.remove_selected())

        buttons = QHBoxLayout()
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        for label, callback in (extra_buttons or []):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, cb=callback: cb())
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

    # --- данные -----------------------------------------------------------
    def rows(self) -> list[list[str]]:
        result = []
        for r in range(self.table.rowCount()):
            row = []
            for c in range(self.table.columnCount()):
                item = self.table.item(r, c)
                row.append(item.text() if item is not None else "")
            result.append(row)
        return result

    def set_rows(self, rows) -> None:
        self.table.blockSignals(True)
        try:
            self.table.setRowCount(0)
            for values in rows:
                self._append(values)
        finally:
            self.table.blockSignals(False)
        self.changed.emit()

    def add_row(self, values=None) -> None:
        if values is None:
            current = self.rows()
            values = current[-1] if (self._copy_last and current) else self._default_row
        self.table.blockSignals(True)
        try:
            row = self._append(values)
        finally:
            self.table.blockSignals(False)
        self.table.setCurrentCell(row, 0)
        self.changed.emit()

    def selected_rows(self) -> list[int]:
        """Индексы выбранных строк (если выбора нет – текущая строка, если она есть)."""
        selected = {index.row() for index in self.table.selectedIndexes()}
        if not selected and self.table.currentRow() >= 0:
            selected = {self.table.currentRow()}
        return sorted(selected)

    def select_row(self, row: int) -> None:
        if 0 <= row < self.table.rowCount():
            self.table.selectRow(row)

    def remove_selected(self) -> None:
        selected = self.selected_rows()
        if not selected:
            return
        self.table.blockSignals(True)
        try:
            for r in reversed(selected):
                self.table.removeRow(r)
        finally:
            self.table.blockSignals(False)
        self.changed.emit()

    def _append(self, values) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        cells = (list(values) + [""] * len(self._columns))[:len(self._columns)]
        for c, text in enumerate(cells):
            self.table.setItem(row, c, QTableWidgetItem(str(text)))
        return row
