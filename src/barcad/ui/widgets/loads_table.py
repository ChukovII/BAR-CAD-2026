"""Таблица нагрузок: тип (выпадающий список), номер узла или стержня, значение."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import forms
from .result_tables import style_table


class LoadsTable(QWidget):
    """Сигнал changed — при любом изменении данных (в том числе смене типа нагрузки)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        columns = forms.LOAD_COLUMNS
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        tips = ["Сила в узле или погонная нагрузка на стержень",
                "Для силы — номер узла, для погонной нагрузки — номер стержня",
                "F или q; положительное значение направлено вправо (вдоль оси)"]
        for i, tip in enumerate(tips):
            header_item = self.table.horizontalHeaderItem(i)
            if header_item is not None:
                header_item.setToolTip(tip)
        style_table(self.table)
        self.table.itemChanged.connect(lambda _item: self.changed.emit())

        add_force = QPushButton("Добавить силу")
        add_dist = QPushButton("Добавить погонную нагрузку")
        remove_btn = QPushButton("Удалить")
        add_force.clicked.connect(lambda checked=False: self.add_row(forms.LOAD_FORCE))
        add_dist.clicked.connect(lambda checked=False: self.add_row(forms.LOAD_DISTRIBUTED))
        remove_btn.clicked.connect(lambda checked=False: self.remove_selected())

        buttons = QHBoxLayout()
        buttons.addWidget(add_force)
        buttons.addWidget(add_dist)
        buttons.addWidget(remove_btn)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

    # --- данные -----------------------------------------------------------
    def rows(self) -> list[list[str]]:
        result = []
        for r in range(self.table.rowCount()):
            combo = self.table.cellWidget(r, 0)
            kind = combo.currentText() if combo is not None else ""
            cells = [kind]
            for c in (1, 2):
                item = self.table.item(r, c)
                cells.append(item.text() if item is not None else "")
            result.append(cells)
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

    def add_row(self, kind: str = forms.LOAD_FORCE) -> None:
        self.table.blockSignals(True)
        try:
            row = self._append([kind, "", ""])
        finally:
            self.table.blockSignals(False)
        self.table.setCurrentCell(row, 1)
        self.changed.emit()

    def remove_selected(self) -> None:
        selected = {index.row() for index in self.table.selectedIndexes()}
        if not selected and self.table.currentRow() >= 0:
            selected = {self.table.currentRow()}
        if not selected:
            return
        self.table.blockSignals(True)
        try:
            for r in sorted(selected, reverse=True):
                self.table.removeRow(r)
        finally:
            self.table.blockSignals(False)
        self.changed.emit()

    def _append(self, values) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        cells = (list(values) + ["", "", ""])[:3]
        combo = QComboBox()
        combo.addItems(forms.LOAD_TYPES)
        if cells[0] in forms.LOAD_TYPES:
            combo.setCurrentText(cells[0])
        combo.currentIndexChanged.connect(lambda _index: self.changed.emit())
        self.table.setCellWidget(row, 0, combo)
        for c in (1, 2):
            self.table.setItem(row, c, QTableWidgetItem(str(cells[c])))
        return row
