"""Страница процессора: расчёт вектора перемещений Δ по файлу проекта."""
from __future__ import annotations

import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget, QTabWidget,
                               QVBoxLayout, QWidget)

from ..processor.results_file import Results
from ..processor.solver import ProcessorError
from .session import Session
from .widgets.result_tables import cell, format_result, read_only_table

BALANCE_TOLERANCE = 1e-9


class ProcessorPage(QWidget):
    calculated = Signal()       # расчёт выполнен: оболочка обновляет доступность постпроцессора

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session

        self.info = QLabel()
        self.info.setWordWrap(True)
        self.calc_button = QPushButton("Выполнить расчёт")
        self.calc_button.setMinimumHeight(40)
        self.calc_button.clicked.connect(lambda checked=False: self.calculate())

        header = QHBoxLayout()
        header.addWidget(self.info, 1)
        header.addWidget(self.calc_button)

        self.nodes_table = read_only_table(["Узел", "Опора", "{b} — нагрузка", "Δ — перемещение",
                                             "R — реакция опоры"])
        self.matrix_table = QTableWidget(0, 0)
        self.matrix_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        tabs = QTabWidget()
        tabs.addTab(self.nodes_table, "Узлы: {b}, Δ, R")
        tabs.addTab(self.matrix_table, "Матрица [A]")

        self.balance_label = QLabel()
        self.balance_label.setWordWrap(True)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(110)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(tabs, 1)
        layout.addWidget(self.balance_label)
        layout.addWidget(self.log)

    # --- отображение ---------------------------------------------------------
    def refresh(self) -> None:
        """Обновляет страницу по текущему состоянию сессии."""
        ok, message = self.session.processor_status()
        if self.session.path is not None:
            name = self.session.path.name
        else:
            name = "—"
        self.info.setText(f"Проект: {name}. {message}\n"
                          f"Система уравнений равновесия узлов: [A]{{Δ}} = {{b}}.")
        self.calc_button.setEnabled(ok)
        results = self.session.results
        if results is not None:
            self._show_results(results)
        else:
            self._clear_results()
            if self.session.stale_results:
                self.balance_label.setText("Найден файл результатов от прежней версии проекта: "
                                           "он устарел. Выполните расчёт заново.")
            else:
                self.balance_label.setText("Расчёт ещё не выполнен.")

    def _clear_results(self) -> None:
        self.nodes_table.setRowCount(0)
        self.matrix_table.setRowCount(0)
        self.matrix_table.setColumnCount(0)

    def _show_results(self, results: Results) -> None:
        n = len(results.displacements)
        supports = set(results.reactions)
        self.nodes_table.setRowCount(n)
        for i in range(n):
            node = i + 1
            reaction = results.reactions.get(node)
            self.nodes_table.setItem(i, 0, cell(str(node)))
            self.nodes_table.setItem(i, 1, cell("да" if node in supports else ""))
            self.nodes_table.setItem(i, 2, cell(format_result(results.rhs[i])))
            self.nodes_table.setItem(i, 3, cell(format_result(results.displacements[i])))
            self.nodes_table.setItem(i, 4, cell("" if reaction is None else format_result(reaction)))

        self.matrix_table.setRowCount(n)
        self.matrix_table.setColumnCount(n)
        labels = [str(i + 1) for i in range(n)]
        self.matrix_table.setHorizontalHeaderLabels(labels)
        self.matrix_table.setVerticalHeaderLabels(labels)
        for i in range(n):
            for j in range(n):
                self.matrix_table.setItem(i, j, cell(format_result(results.matrix[i][j])))

        error = results.equilibrium_error
        verdict = "выполнена" if error <= BALANCE_TOLERANCE else "НЕ выполнена"
        self.balance_label.setText(f"Проверка равновесия (сумма реакций и нагрузок должна быть "
                                   f"нулевой): относительная невязка {error:.2e} — {verdict}.")

    # --- расчёт ----------------------------------------------------------------
    def calculate(self) -> None:
        started = time.perf_counter()
        try:
            results = self.session.calculate()
        except ProcessorError as exc:
            text = str(exc)
            if exc.issues:
                text += "\n\n" + "\n".join(f"• {issue.message}" for issue in exc.issues)
            QMessageBox.warning(self, "Расчёт не выполнен", text)
            return
        except OSError as exc:
            self._log("Расчёт выполнен, но файл результатов сохранить не удалось: " f"{exc}")
            QMessageBox.critical(self, "Не удалось сохранить результаты",
                                 f"Расчёт выполнен, но записать файл результатов не получилось:\n{exc}")
            self.refresh()
            self.calculated.emit()
            return
        elapsed = (time.perf_counter() - started) * 1000
        self.refresh()
        self._log(f"Расчёт выполнен за {elapsed:.1f} мс. Узлов: {len(results.displacements)}. "
                  f"Файл результатов: {self.session.results_path}")
        self.calculated.emit()

    def _log(self, text: str) -> None:
        self.log.appendPlainText(text)
