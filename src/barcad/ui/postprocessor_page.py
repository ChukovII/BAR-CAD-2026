"""Страница постпроцессора: таблицы, графики, эпюры, сечение, анализ, отчёт."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QVBoxLayout,
                               QWidget)

from ..core.calculator import node_coordinates
from ..postprocessor.fields import (COMPONENT_NAMES, COMPONENTS, Analysis, analyze, component_range,
                                    sample_bar, sample_bar_step, sections_at_global,
                                    values_at)
from ..postprocessor.report import analysis_text, build_report_html, resolve_report_target
from . import forms
from .dialogs import ask_choice
from .pdf_export import export_report_pdf
from .session import Session
from .paths import remember_dir, suggest_path
from .widgets.epure_view import EpurePanel
from .widgets.plot_view import PlotView
from .widgets.result_tables import cell, format_result, read_only_table

COLOR_BAD = QColor(205, 60, 60)
COLOR_OK = QColor(45, 150, 75)
SYMBOLS = {"N": "N", "sigma": "σ", "u": "u"}


class PostprocessorPage(QWidget):
    message = Signal(str, int)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
        self._analysis: Analysis | None = None
        self._ranges: dict[str, tuple[float, float]] = {}

        self.info = QLabel()
        self.info.setWordWrap(True)
        report_button = QPushButton("Сохранить отчёт…")
        report_button.setMinimumHeight(36)
        report_button.clicked.connect(lambda checked=False: self.save_report())
        header = QHBoxLayout()
        header.addWidget(self.info, 1)
        header.addWidget(report_button)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tables_tab(), "Таблицы")
        self.tabs.addTab(self._build_graphs_tab(), "Графики")
        self.epure = EpurePanel()
        self.tabs.addTab(self.epure, "Эпюры")
        self.tabs.addTab(self._build_section_tab(), "Сечение")
        self.analysis_view = QPlainTextEdit()
        self.analysis_view.setReadOnly(True)
        self.tabs.addTab(self.analysis_view, "Анализ")

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.tabs, 1)

    # --- построение вкладок --------------------------------------------------------
    def _build_tables_tab(self) -> QWidget:
        self.nodes_table = read_only_table(
            ["Узел", "x", "Δ — перемещение", "R — реакция опоры"],
            ["", "Координата узла вдоль оси", "Перемещение узла (результат процессора)",
             "Сила, с которой опора действует на конструкцию"])
        self.bars_table = read_only_table(
            ["Стержень", "L", "N в начале", "N в конце", "σ в начале", "σ в конце", "|σ|max", "[σ]",
             "Запас", "Прочность"],
            ["", "Длина стержня", "Продольная сила в начале стержня (+ растяжение, − сжатие)",
             "Продольная сила в конце стержня", "Напряжение σ = N/A в начале",
             "Напряжение σ = N/A в конце", "Наибольшее по модулю напряжение в стержне",
             "Допускаемое напряжение",
             "Коэффициент запаса прочности n = [σ]/|σ|max: во сколько раз напряжение может "
             "вырасти до допускаемого. n ≥ 1 — прочность обеспечена, n < 1 — нет",
             "Условие прочности |σ|max ≤ [σ]"])
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.nodes_table)
        splitter.addWidget(self.bars_table)
        splitter.addWidget(self._build_step_block())
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 2)
        return splitter

    def _build_step_block(self) -> QWidget:
        """Таблица N, σ, u с заданным шагом по длине стержня (не только в начале и в конце)."""
        self.step_edit = QLineEdit()
        self.step_edit.setPlaceholderText("например, 0.5")
        self.step_edit.setMaximumWidth(120)
        self.step_edit.returnPressed.connect(self._show_step)
        self.step_bar_combo = QComboBox()
        step_button = QPushButton("Показать")
        step_button.clicked.connect(lambda checked=False: self._show_step())
        self.step_note = QLabel()
        self.step_note.setWordWrap(True)
        self.step_table = read_only_table(
            ["Стержень", "x локальная", "X глобальная", "N", "σ", "u"],
            ["", "Расстояние от начала стержня", "Координата сечения вдоль всей конструкции",
             "Продольная сила (+ растяжение, − сжатие)", "Нормальное напряжение σ = N/A",
             "Перемещение сечения"])

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Просмотр с шагом по длине стержня:"))
        controls.addWidget(self.step_edit)
        controls.addWidget(QLabel("Стержень:"))
        controls.addWidget(self.step_bar_combo)
        controls.addWidget(step_button)
        controls.addWidget(self.step_note, 1)

        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(self.step_table, 1)
        return block

    def _build_graphs_tab(self) -> QWidget:
        self.component_combo = QComboBox()
        self.component_combo.addItems([COMPONENT_NAMES[c] for c in COMPONENTS])
        self.bar_combo = QComboBox()
        self.component_combo.currentIndexChanged.connect(lambda _i: self._update_plot())
        self.bar_combo.currentIndexChanged.connect(lambda _i: self._update_plot())
        self.plot = PlotView()

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Компонента:"))
        controls.addWidget(self.component_combo)
        controls.addWidget(QLabel("Стержень:"))
        controls.addWidget(self.bar_combo)
        controls.addStretch(1)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addLayout(controls)
        layout.addWidget(self.plot, 1)
        return tab

    def _build_section_tab(self) -> QWidget:
        self.global_edit = QLineEdit()
        self.global_edit.setPlaceholderText("например, 2.5")
        self.global_edit.returnPressed.connect(self._show_global)
        global_button = QPushButton("Показать")
        global_button.clicked.connect(lambda checked=False: self._show_global())

        self.section_bar_combo = QComboBox()
        self.local_edit = QLineEdit()
        self.local_edit.setPlaceholderText("например, 0.5")
        self.local_edit.returnPressed.connect(self._show_local)
        local_button = QPushButton("Показать")
        local_button.clicked.connect(lambda checked=False: self._show_local())

        row_global = QHBoxLayout()
        row_global.addWidget(QLabel("Глобальная координата X:"))
        row_global.addWidget(self.global_edit, 1)
        row_global.addWidget(global_button)
        row_local = QHBoxLayout()
        row_local.addWidget(QLabel("Стержень:"))
        row_local.addWidget(self.section_bar_combo)
        row_local.addWidget(QLabel("локальная координата x:"))
        row_local.addWidget(self.local_edit, 1)
        row_local.addWidget(local_button)

        self.section_note = QLabel()
        self.section_note.setWordWrap(True)
        self.section_table = read_only_table(["Стержень", "x локальная", "X глобальная", "N", "σ", "u"])

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addLayout(row_global)
        layout.addLayout(row_local)
        layout.addWidget(self.section_note)
        layout.addWidget(self.section_table, 1)
        return tab

    # --- обновление ---------------------------------------------------------------
    def refresh(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None:
            self.info.setText("Нет данных для отображения: выполните расчёт в процессоре.")
            self.epure.set_data(None, [])
            self.analysis_view.setPlainText("")
            return
        d = results.displacements
        self._analysis = analyze(project, d, results.equilibrium_error)
        name = self.session.path.name if self.session.path else "—"
        self.info.setText(f"Проект: {name}. Результаты расчёта от {results.created or '—'}.")

        xs = node_coordinates(project)
        self.nodes_table.setRowCount(len(d))
        for i in range(len(d)):
            reaction = results.reactions.get(i + 1)
            self.nodes_table.setItem(i, 0, cell(str(i + 1)))
            self.nodes_table.setItem(i, 1, cell(format_result(xs[i])))
            self.nodes_table.setItem(i, 2, cell(format_result(d[i])))
            self.nodes_table.setItem(i, 3, cell("" if reaction is None else format_result(reaction)))

        self.bars_table.setRowCount(len(self._analysis.bars))
        for row, a in enumerate(self._analysis.bars):
            values = [str(a.bar), format_result(project.bars[row].length), format_result(a.n_start),
                      format_result(a.n_end), format_result(a.sigma_start), format_result(a.sigma_end),
                      format_result(a.sigma_max), format_result(a.allowable), format_result(a.margin)]
            for col, text in enumerate(values):
                self.bars_table.setItem(row, col, cell(text))
            self.bars_table.setItem(row, 9, cell("выполнено" if a.ok else "НЕ ВЫПОЛНЕНО",
                                                 COLOR_OK if a.ok else COLOR_BAD))

        bar_names = [f"Стержень {i}" for i in range(1, project.n_bars + 1)]
        for combo in (self.bar_combo, self.section_bar_combo):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(bar_names)
            combo.blockSignals(False)
        chosen = self.step_bar_combo.currentIndex()          # выбор в таблице с шагом сохраняем
        self.step_bar_combo.blockSignals(True)
        self.step_bar_combo.clear()
        self.step_bar_combo.addItems(["Все стержни"] + bar_names)
        self.step_bar_combo.setCurrentIndex(chosen if 0 <= chosen <= len(bar_names) else 0)
        self.step_bar_combo.blockSignals(False)
        self._ranges = {c: component_range(project, d, c) for c in COMPONENTS}   # общие шкалы ординат
        self._update_plot()
        self.epure.set_data(project, d)
        self.analysis_view.setPlainText(analysis_text(self._analysis))
        self.section_table.setRowCount(0)
        self.section_note.setText("")
        self._show_step()               # если шаг уже введён — пересчитать таблицу по новым результатам

    def _update_plot(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None or self.bar_combo.currentIndex() < 0:
            return
        component = COMPONENTS[self.component_combo.currentIndex()]
        bar_no = self.bar_combo.currentIndex() + 1
        sample = sample_bar(project, results.displacements, bar_no, 101)
        self.plot.set_series([(s.x_local, s.component(component)) for s in sample],
                             f"{COMPONENT_NAMES[component]}, стержень {bar_no}",
                             "x — локальная координата стержня", SYMBOLS[component],
                             y_range=self._ranges.get(component))

    # --- сечение ------------------------------------------------------------------
    def _fill_sections(self, found, note: str = "") -> None:
        self.section_note.setText(note)
        self.section_table.setRowCount(len(found))
        for row, s in enumerate(found):
            texts = [str(s.bar), format_result(s.x_local), format_result(s.x_global),
                     format_result(s.n), format_result(s.sigma), format_result(s.u)]
            for col, text in enumerate(texts):
                self.section_table.setItem(row, col, cell(text))

    def _section_error(self, text: str) -> None:
        self.section_table.setRowCount(0)
        self.section_note.setText(text)

    def _show_global(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None:
            return
        x = forms.parse_number(self.global_edit.text())
        if x is None:
            self._section_error("Введите глобальную координату X числом.")
            return
        try:
            found = sections_at_global(project, results.displacements, x)
        except ValueError as exc:
            self._section_error(str(exc))
            return
        note = ("Сечение в узле: показаны значения слева и справа от него (скачок N равен "
                "узловой силе).") if len(found) == 2 else ""
        self._fill_sections(found, note)

    def _show_local(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None or self.section_bar_combo.currentIndex() < 0:
            return
        x = forms.parse_number(self.local_edit.text())
        if x is None:
            self._section_error("Введите локальную координату x числом.")
            return
        bar_no = self.section_bar_combo.currentIndex() + 1
        try:
            found = [values_at(project, results.displacements, bar_no, x)]
        except ValueError as exc:
            self._section_error(str(exc))
            return
        self._fill_sections(found)

    # --- таблица с шагом ------------------------------------------------------------
    def _step_message(self, text: str) -> None:
        self.step_table.setRowCount(0)
        self.step_note.setText(text)

    def _show_step(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None:
            return
        text = self.step_edit.text().strip()
        if not text:
            self._step_message("Введите шаг, чтобы увидеть N, σ и u по длине стержней.")
            return
        step = forms.parse_number(text)
        if step is None or step <= 0:
            self._step_message("Шаг должен быть положительным числом.")
            return
        index = self.step_bar_combo.currentIndex()
        bars = range(1, project.n_bars + 1) if index <= 0 else [index]
        found = []
        try:
            for bar_no in bars:
                found.extend(sample_bar_step(project, results.displacements, bar_no, step))
        except ValueError as exc:
            self._step_message(str(exc))
            return
        self._step_message(f"Сечений: {len(found)}. Конец каждого стержня включён, даже если шаг "
                           f"не делит длину нацело.")
        self.step_table.setRowCount(len(found))
        for row, v in enumerate(found):
            texts = [str(v.bar), format_result(v.x_local), format_result(v.x_global),
                     format_result(v.n), format_result(v.sigma), format_result(v.u)]
            for col, value in enumerate(texts):
                self.step_table.setItem(row, col, cell(value))

    # --- отчёт --------------------------------------------------------------------
    def save_report(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None or self._analysis is None:
            QMessageBox.information(self, "Нет результатов", "Сначала выполните расчёт в процессоре.")
            return
        path_hint = self.session.path
        # имя без расширения: формат выбирается фильтром диалога (или расширением, если его ввели)
        base = f"{path_hint.stem}_report" if path_hint else "report"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Сохранить отчёт", suggest_path(self.session, base),
            "PDF-файл (*.pdf);;HTML-файл (*.html)")
        if not path:
            return
        kind, path = resolve_report_target(path, selected_filter)
        name = path_hint.stem if path_hint else ""
        try:
            if kind == "pdf":
                export_report_pdf(path, project, results, self._analysis, name)
                if not os.path.exists(path) or os.path.getsize(path) == 0:
                    raise OSError("файл не был создан")
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(build_report_html(project, results, self._analysis, name))
        except OSError as exc:
            QMessageBox.critical(self, "Не удалось сохранить отчёт", str(exc))
            return
        remember_dir(self.session, path)
        self.message.emit(f"Отчёт сохранён: {path}", 8000)
        choice = ask_choice(self, "Отчёт сохранён", "Открыть отчёт?", ["Открыть", "Закрыть"])
        if choice == 0:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
