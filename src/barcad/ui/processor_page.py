"""Страница процессора: расчёт вектора перемещений Δ по файлу проекта."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from ..core.calculator import node_coordinates
from ..processor.results_file import Results, ResultsFileError
from ..processor.solver import ProcessorError
from .paths import remember_dir, start_dir, suggest_path
from .session import Session
from .widgets.displacement_view import DisplacementView
from .widgets.matrix_view import EquationView
from .widgets.thin_splitter import ThinSplitter
from .widgets.result_tables import cell, format_result, read_only_table

BALANCE_TOLERANCE = 1e-9
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
EXTRA_NOTE = ("Дополнительно. Процессор решает систему уравнений равновесия узлов [A]{Δ} = {b}: "
              "[A] — глобальная матрица реакций, {b} — вектор нагрузок. По ТЗ результатом расчёта "
              "является вектор Δ; матрица, нагрузки и реакции опор показаны, чтобы расчёт можно было "
              "проверить вручную (сумма реакций и нагрузок должна быть нулевой).")


def deltas_line(displacements) -> str:
    """«Δ₁ = 0;  Δ₂ = 0.75; ...» — как в ответах учебных задач."""
    return ";   ".join(f"Δ{str(i + 1).translate(SUBSCRIPTS)} = {format_result(v)}"
                       for i, v in enumerate(displacements))


MIN_TABLE_WIDTH = 420          # меньше таблица узлов не сжимается
MIN_EQUATION_WIDTH = 300       # меньше блок системы уравнений не сжимается (уточняется по размеру матрицы)
MAX_EQUATION_MIN = 760         # но для очень большой матрицы предел не превышает этого, дальше — прокрутка

PAGE_STYLE = """
QGroupBox { border: 1px solid palette(mid); border-radius: 6px; margin-top: 16px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
QGroupBox#graphBox { border: 2px solid #46546b; background-color: rgba(70, 84, 107, 28); }
"""


def _group(title: str, widget: QWidget, name: str = "") -> QGroupBox:
    """Блок с рамкой и заголовком."""
    box = QGroupBox(title)
    if name:
        box.setObjectName(name)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(8, 4, 8, 8)
    layout.addWidget(widget)
    return box


class ProcessorPage(QWidget):
    calculated = Signal()       # результаты изменились: оболочка обновляет доступность постпроцессора

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session

        self.info = QLabel()
        self.info.setWordWrap(True)
        self.calc_button = QPushButton("Выполнить расчёт")
        self.calc_button.setMinimumHeight(38)
        self.calc_button.clicked.connect(lambda checked=False: self.calculate())
        self.save_button = QPushButton("Сохранить результаты…")
        self.save_button.setMinimumHeight(38)
        self.save_button.clicked.connect(lambda checked=False: self.save_results())
        self.load_button = QPushButton("Открыть результаты…")
        self.load_button.setMinimumHeight(38)
        self.load_button.clicked.connect(lambda checked=False: self.load_results())

        header = QHBoxLayout()
        header.addWidget(self.info, 1)
        header.addWidget(self.calc_button)
        header.addWidget(self.save_button)
        header.addWidget(self.load_button)

        # блок 1: общая таблица по узлам с выражениями Δ под ней; справа система уравнений
        self.nodes_table = read_only_table(
            ["Узел", "x — координата", "Опора", "Δ — перемещение", "{b} — нагрузка", "R — реакция опоры"],
            ["", "Координата узла вдоль оси", "Есть ли в узле жёсткая опора", "Перемещение узла",
             "Узловая сила плюс половины погонных нагрузок соседних стержней",
             "Сила, с которой опора действует на конструкцию"])
        self.nodes_table.verticalHeader().setVisible(False)
        header_view = self.nodes_table.horizontalHeader()      # заголовки целиком, лишнее — прокрутка
        header_view.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header_view.setStretchLastSection(True)
        self.delta_text = QLabel()
        self.delta_text.setWordWrap(True)
        self.delta_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = self.delta_text.font()
        font.setPointSize(11)
        self.delta_text.setFont(font)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.nodes_table, 1)
        left_layout.addWidget(self.delta_text)

        self.equation = EquationView()
        self.equation_box = _group("Система уравнений [A]·{Δ} = {b}", self.equation)
        self.equation_box.setToolTip(EXTRA_NOTE)
        self.equation_box.setMinimumWidth(MIN_EQUATION_WIDTH)
        results_box = _group("Результаты по узлам", left)
        results_box.setMinimumWidth(MIN_TABLE_WIDTH)
        top = ThinSplitter(Qt.Orientation.Horizontal)     # границу можно двигать влево-вправо
        top.addWidget(results_box)
        top.addWidget(self.equation_box)
        top.setStretchFactor(0, 3)
        top.setStretchFactor(1, 4)
        top.setSizes([520, 700])

        # блок 2: график перемещений в отдельном блоке с тёмной рамкой
        self.displacement_view = DisplacementView()
        graph_box = _group("График перемещений", self.displacement_view, "graphBox")
        graph_box.setToolTip("Границу между верхним блоком и графиком можно перетащить мышью: "
                             "так меняется высота графика (ниже минимума он не сжимается).")

        main = ThinSplitter(Qt.Orientation.Vertical)
        main.addWidget(top)
        main.addWidget(graph_box)
        main.setStretchFactor(0, 3)
        main.setStretchFactor(1, 2)
        self.setStyleSheet(PAGE_STYLE)

        self.balance_label = QLabel()
        self.balance_label.setWordWrap(True)
        self.log_label = QLabel()            # последнее сообщение: время расчёта, сохранение и т. п.
        self.log_label.setWordWrap(True)
        self.log_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.log_label.setStyleSheet("color: #9a9a9a;")
        status = QHBoxLayout()
        status.addWidget(self.balance_label, 3)
        status.addWidget(self.log_label, 2)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(main, 1)
        layout.addLayout(status)

    # --- отображение ---------------------------------------------------------
    def reset(self) -> None:
        """Проект сменился: протокол прежнего расчёта больше не относится к странице."""
        self.log_label.setText("")

    def refresh(self) -> None:
        """Обновляет страницу по текущему состоянию сессии."""
        ok, message = self.session.processor_status()
        name = self.session.path.name if self.session.path is not None else "—"
        self.info.setText(f"Проект: {name}. {message}")
        self.calc_button.setEnabled(ok)
        self.load_button.setEnabled(ok)
        results = self.session.results
        self.save_button.setEnabled(results is not None)
        if results is not None:
            self._show_results(results)
        else:
            self._clear_results()
            if self.session.stale_results:
                self.balance_label.setText("Результаты прежнего расчёта устарели: проект изменён. "
                                           "Выполните расчёт заново.")
            else:
                self.balance_label.setText("Расчёт ещё не выполнен.")

    def _clear_results(self) -> None:
        self.nodes_table.setRowCount(0)
        self.delta_text.setText("")
        self.equation.clear()
        self.equation_box.setMinimumWidth(MIN_EQUATION_WIDTH)
        self.displacement_view.set_data(None, [])

    def _show_results(self, results: Results) -> None:
        project = self.session.project
        n = len(results.displacements)
        xs = node_coordinates(project) if project is not None else [0.0] * n
        supports = set(results.reactions)

        self.nodes_table.setRowCount(n)
        for i in range(n):
            node = i + 1
            reaction = results.reactions.get(node)
            self.nodes_table.setItem(i, 0, cell(str(node)))
            self.nodes_table.setItem(i, 1, cell(format_result(xs[i])))
            self.nodes_table.setItem(i, 2, cell("да" if node in supports else ""))
            self.nodes_table.setItem(i, 3, cell(format_result(results.displacements[i])))
            self.nodes_table.setItem(i, 4, cell(format_result(results.rhs[i])))
            self.nodes_table.setItem(i, 5, cell("" if reaction is None else format_result(reaction)))
        self.delta_text.setText(deltas_line(results.displacements))
        self.displacement_view.set_data(project, results.displacements)
        self.equation.set_data(results.matrix, results.rhs, format_result)
        # предел сжатия: матрица всегда видна целиком (для огромных систем — не больше MAX_EQUATION_MIN)
        self.equation_box.setMinimumWidth(min(self.equation.required_width() + 24, MAX_EQUATION_MIN))

        error = results.equilibrium_error
        verdict = "выполнена" if error <= BALANCE_TOLERANCE else "НЕ выполнена"
        self.balance_label.setText(f"Проверка равновесия (сумма реакций и нагрузок должна быть "
                                   f"нулевой): относительная невязка {error:.2e} — {verdict}.")

    # --- действия ------------------------------------------------------------------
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
        elapsed = (time.perf_counter() - started) * 1000
        self.refresh()
        self._log(f"Расчёт выполнен за {elapsed:.1f} мс. Узлов: {len(results.displacements)}. "
                  f"Результаты можно сохранить в файл кнопкой «Сохранить результаты…».")
        self.calculated.emit()

    def save_results(self) -> None:
        if self.session.results is None:
            QMessageBox.information(self, "Нет результатов", "Сначала выполните расчёт.")
            return
        stem = self.session.path.stem if self.session.path is not None else "results"
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить результаты расчёта", suggest_path(self.session, f"{stem}_results.json"),
            "Файл результатов (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            self.session.save_results(path)
        except (OSError, ProcessorError) as exc:
            QMessageBox.critical(self, "Не удалось сохранить результаты", str(exc))
            return
        remember_dir(self.session, path)
        self._log(f"Результаты сохранены: {path}")

    def load_results(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Открыть результаты расчёта", start_dir(self.session),
                                              "Файл результатов (*.json);;Все файлы (*)")
        if not path:
            return
        try:
            self.session.load_results_file(path)
        except (ResultsFileError, OSError, UnicodeDecodeError) as exc:
            QMessageBox.critical(self, "Не удалось открыть результаты", str(exc))
            return
        remember_dir(self.session, path)
        self.refresh()
        self._log(f"Загружены результаты из файла: {path}")
        self.calculated.emit()

    def _log(self, text: str) -> None:
        self.log_label.setText(text)
