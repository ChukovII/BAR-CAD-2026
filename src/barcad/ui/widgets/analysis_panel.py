"""Вкладка «Анализ»: оформленное заключение по расчёту и под ним таблица стержней."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from ...postprocessor.fields import Analysis
from ..analysis_html import analysis_html
from ..theme import tokens as T
from .result_tables import cell, format_result, read_only_table

COLUMNS = ["Стержень", "|σ|max", "[σ]", "Загрузка |σ|max / [σ]", "Запас", "Прочность"]


def _set_state(widget: QWidget, state: str) -> None:
    widget.setProperty("state", state)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class AnalysisPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.table = read_only_table(COLUMNS, [
            "", "Наибольшее по модулю напряжение в стержне", "Допускаемое напряжение",
            "Какую долю допускаемого напряжения занимает наибольшее. 100 % и больше — прочность не обеспечена",
            "Коэффициент запаса n = [σ] / |σ|max", "Условие прочности |σ|max ≤ [σ]"])
        self.table.verticalHeader().setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 16, 4, 0)
        layout.setSpacing(18)
        layout.addWidget(self.text)
        layout.addWidget(self.table, 1)
        self.set_analysis(None)

    def set_analysis(self, analysis: Analysis | None) -> None:
        self.table.setRowCount(0)
        if analysis is None:
            self.text.setText(f'<p style="font-size:14px; color:{T.TEXT2}">'
                              "Нет данных. Выполните расчёт в процессоре.</p>")
            return
        self.text.setText(analysis_html(analysis))
        self.table.setRowCount(len(analysis.bars))
        for row, a in enumerate(analysis.bars):
            self.table.setItem(row, 0, cell(str(a.bar)))
            self.table.setItem(row, 1, cell(format_result(a.sigma_max)))
            self.table.setItem(row, 2, cell(format_result(a.allowable)))
            self.table.setCellWidget(row, 3, self._load_bar(a.sigma_max, a.allowable, a.ok))
            self.table.setItem(row, 4, cell(format_result(a.margin)))
            self.table.setItem(row, 5, cell("выполнено" if a.ok else "НЕ ВЫПОЛНЕНО",
                                            QColor(T.OK if a.ok else T.ERR)))

    @staticmethod
    def _load_bar(sigma_max: float, allowable: float, ok: bool) -> QWidget:
        """Полоса загрузки: доля допускаемого напряжения; свыше 100 % полоса полная и красная."""
        ratio = sigma_max / allowable if allowable > 0 and math.isfinite(allowable) else 0.0
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(max(0, min(100, round(ratio * 100))))
        bar.setFormat(f"{ratio * 100:.0f} %")
        bar.setTextVisible(True)
        _set_state(bar, "ok" if ok else "bad")
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(10, 4, 10, 4)
        row.addWidget(bar)
        return holder
