"""Страница постпроцессора: таблицы, графики, эпюры, сечение, анализ, отчёт."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTabWidget,
                               QVBoxLayout, QWidget)

from ..core.calculator import node_coordinates
from ..postprocessor.fields import (COMPONENT_NAMES, COMPONENTS, MIN_STEP, Analysis, analyze,
                                    component_range, sample_bar, sample_bar_step, sections_at_global,
                                    values_at)
from ..postprocessor.report import analysis_text, build_report_html, resolve_report_target
from . import forms
from .dialogs import ask_choice
from .pdf_export import export_report_pdf
from .session import Session
from .theme import tokens as T
from .paths import remember_dir, suggest_path
from .widgets.analysis_panel import AnalysisPanel
from .widgets.epure_view import EpurePanel
from .widgets.plot_view import PlotView
from .widgets.result_tables import cell, format_result, read_only_table
from .widgets.thin_splitter import ThinSplitter

MIN_NODES_WIDTH = 260        # пределы сжатия блоков (чтобы таблицы и графики не превращались в щель)
MIN_BARS_WIDTH = 420
MIN_STEP_TABLE_WIDTH = 330
MIN_STEP_PLOT_SIZE = (340, 220)
COLOR_BAD = QColor(T.ERR)
COLOR_OK = QColor(T.OK)
SYMBOLS = {"N": "N", "sigma": "σ", "u": "u"}


def _point_tip(v) -> str:
    """Подсказка к точке графика: где она и значения всех трёх компонент."""
    return (f"Стержень {v.bar}, x = {format_result(v.x_local)}\n"
            f"X = {format_result(v.x_global)}\n"
            f"N = {format_result(v.n)}\n"
            f"σ = {format_result(v.sigma)}\n"
            f"u = {format_result(v.u)}")


class PostprocessorPage(QWidget):
    message = Signal(str, int)

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
        self._analysis: Analysis | None = None
        self._ranges: dict[str, tuple[float, float]] = {}
        self._section_found: list = []

        self.report_button = QPushButton("Сохранить отчёт…")
        self.report_button.setObjectName("primary")
        self.report_button.setMinimumHeight(34)
        self.report_button.clicked.connect(lambda checked=False: self.save_report())
        self.page_actions = [self.report_button]                   # кнопка показывается в верхней панели

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tables_tab(), "Таблицы")
        self.tabs.addTab(self._build_graphs_tab(), "Графики")
        self.epure = EpurePanel()
        self.tabs.addTab(self.epure, "Эпюры")
        self.tabs.addTab(self._build_section_tab(), "Сечение")
        self.analysis_view = AnalysisPanel()
        self.tabs.addTab(self.analysis_view, "Анализ")

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)

    # --- построение вкладок --------------------------------------------------------
    def _build_tables_tab(self) -> QWidget:
        self.nodes_table = read_only_table(
            ["Узел", "x", "Δ – перемещение", "R – реакция опоры"],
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
             "вырасти до допускаемого. n ≥ 1 – прочность обеспечена, n < 1 – нет",
             "Условие прочности |σ|max ≤ [σ]"])
        self.nodes_table.setMinimumWidth(MIN_NODES_WIDTH)
        self.bars_table.setMinimumWidth(MIN_BARS_WIDTH)

        # узлы и стержни рядом; для очень больших систем кнопка ставит их друг под другом
        self.tables_split = ThinSplitter(Qt.Orientation.Horizontal)
        self.tables_split.addWidget(self.nodes_table)
        self.tables_split.addWidget(self.bars_table)
        self.tables_split.setStretchFactor(0, 2)
        self.tables_split.setStretchFactor(1, 5)
        self.tables_split.setSizes([380, 900])
        splitter = ThinSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.tables_split)
        splitter.addWidget(self._build_step_block())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 3)
        return splitter

    def _build_step_block(self) -> QWidget:
        """Просмотр N, σ, u с заданным шагом: таблица и график с пометками сечений."""
        self.step_edit = QLineEdit()
        self.step_edit.setPlaceholderText(f"например, 0.5 (не меньше {MIN_STEP:g})")
        self.step_edit.setMaximumWidth(190)
        self.step_edit.returnPressed.connect(self._show_step)
        self.step_bar_combo = QComboBox()
        self.step_component_combo = QComboBox()
        self.step_component_combo.addItems(list(COMPONENT_NAMES.values()))
        step_button = QPushButton("Показать")
        step_button.clicked.connect(lambda checked=False: self._show_step())
        self.step_bar_combo.currentIndexChanged.connect(lambda _i: self._show_step())
        self.step_component_combo.currentIndexChanged.connect(lambda _i: self._show_step())
        self.step_note = QLabel()
        self.step_note.setWordWrap(True)
        self.step_table = read_only_table(
            ["Стержень", "x локальная", "X глобальная", "N", "σ", "u"],
            ["", "Расстояние от начала стержня", "Координата сечения вдоль всей конструкции",
             "Продольная сила (+ растяжение, − сжатие)", "Нормальное напряжение σ = N/A",
             "Перемещение сечения"])
        self.step_table.setMinimumWidth(MIN_STEP_TABLE_WIDTH)
        self.step_plot = PlotView()
        self.step_plot.setMinimumSize(*MIN_STEP_PLOT_SIZE)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Шаг по длине стержня:"))
        controls.addWidget(self.step_edit)
        controls.addWidget(QLabel("Стержень:"))
        controls.addWidget(self.step_bar_combo)
        controls.addWidget(QLabel("График:"))
        controls.addWidget(self.step_component_combo)
        controls.addWidget(step_button)
        controls.addWidget(self.step_note, 1)

        split = ThinSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.step_table)
        split.addWidget(self.step_plot)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([480, 720])

        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(split, 1)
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
        self.global_edit.returnPressed.connect(self._show_section)
        self.section_bar_combo = QComboBox()
        self.section_bar_combo.currentIndexChanged.connect(lambda _i: self._update_section_ranges())
        self.local_edit = QLineEdit()
        self.local_edit.returnPressed.connect(self._show_section)
        show_button = QPushButton("Показать")
        show_button.clicked.connect(lambda checked=False: self._show_section())

        self.global_hint = QLabel()
        self.global_hint.setObjectName("hint")
        self.global_hint.setWordWrap(True)
        self.local_hint = QLabel()
        self.local_hint.setObjectName("hint")
        self.local_hint.setWordWrap(True)

        def box(*rows) -> QFrame:
            frame = QFrame()
            frame.setObjectName("sectionBox")
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(12, 10, 12, 10)
            inner.setSpacing(6)
            for row in rows:
                if isinstance(row, QHBoxLayout):
                    inner.addLayout(row)
                else:
                    inner.addWidget(row)
            return frame

        row_global = QHBoxLayout()
        row_global.addWidget(QLabel("X глобальная"))
        row_global.addWidget(self.global_edit, 1)
        row_local = QHBoxLayout()
        row_local.addWidget(QLabel("Стержень:"))
        row_local.addWidget(self.section_bar_combo, 1)
        row_local.addSpacing(8)
        row_local.addWidget(QLabel("x локальная"))
        row_local.addWidget(self.local_edit, 1)
        row_show = QHBoxLayout()
        row_show.addWidget(show_button)
        row_show.addStretch(1)
        self.section_ranges = QLabel()           # где какой стержень (X и x)
        self.section_ranges.setObjectName("hint")
        self.section_ranges.setTextFormat(Qt.TextFormat.RichText)
        self.section_ranges.setWordWrap(True)

        self.section_note = QLabel()
        self.section_note.setWordWrap(True)
        self.section_table = read_only_table(["Стержень", "x локальная", "X глобальная", "N", "σ", "u"])
        self.section_component_combo = QComboBox()
        self.section_component_combo.addItems(list(COMPONENT_NAMES.values()))
        self.section_component_combo.currentIndexChanged.connect(
            lambda _i: self._update_section_plot(self._section_found))
        self.section_plot = PlotView()
        self.section_plot.setMinimumSize(*MIN_STEP_PLOT_SIZE)

        left = QWidget()
        left.setMinimumWidth(MIN_STEP_TABLE_WIDTH)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)
        left_layout.addWidget(box(row_global, self.global_hint))
        left_layout.addWidget(box(row_local, self.local_hint))
        left_layout.addLayout(row_show)
        left_layout.addWidget(self.section_ranges)
        left_layout.addWidget(self.section_note)
        left_layout.addWidget(self.section_table, 1)

        row_plot = QHBoxLayout()
        row_plot.addWidget(QLabel("График по длине конструкции:"))
        row_plot.addWidget(self.section_component_combo)
        row_plot.addStretch(1)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addLayout(row_plot)
        right_layout.addWidget(self.section_plot, 1)

        split = ThinSplitter(Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 5)
        split.setSizes([430, 900])

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(split, 1)
        return tab

    # --- обновление ---------------------------------------------------------------
    def refresh(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None:
            self.epure.set_data(None, [])
            self.analysis_view.set_analysis(None)
            return
        d = results.displacements
        self._analysis = analyze(project, d, results.equilibrium_error)
        name = self.session.path.name if self.session.path else "–"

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
        self._update_section_ranges()
        self._ranges = {c: component_range(project, d, c) for c in COMPONENTS}   # общие шкалы ординат
        self._update_plot()
        self.epure.set_data(project, d)
        self.analysis_view.set_analysis(self._analysis)
        self.section_table.setRowCount(0)
        self.section_note.setText("")
        self._update_section_plot([])
        self._show_step()               # если шаг уже введён – пересчитать таблицу по новым результатам

    def _update_plot(self) -> None:
        project, results = self.session.project, self.session.results
        if project is None or results is None or self.bar_combo.currentIndex() < 0:
            return
        component = COMPONENTS[self.component_combo.currentIndex()]
        bar_no = self.bar_combo.currentIndex() + 1
        sample = sample_bar(project, results.displacements, bar_no, 101)
        self.plot.set_series([(s.x_local, s.component(component)) for s in sample],
                             f"{COMPONENT_NAMES[component]}, стержень {bar_no}",
                             "x – локальная координата стержня", SYMBOLS[component],
                             y_range=self._ranges.get(component))

    # --- сечение ------------------------------------------------------------------
    def _update_section_plot(self, found) -> None:
        """График выбранной компоненты по всей конструкции; найденные сечения помечены точками."""
        project, results = self.session.project, self.session.results
        self._section_found = list(found)
        if project is None or results is None:
            return
        component = COMPONENTS[self.section_component_combo.currentIndex()]
        curve = []
        for bar_no in range(1, project.n_bars + 1):
            curve.extend((v.x_global, v.component(component))
                         for v in sample_bar(project, results.displacements, bar_no, 61))
        self.section_plot.set_series(curve, f"{COMPONENT_NAMES[component]} по длине конструкции",
                                     "X – глобальная координата", SYMBOLS[component],
                                     y_range=self._ranges.get(component))
        self.section_plot.set_overlay([(v.x_global, v.component(component)) for v in found],
                                      node_coordinates(project), [_point_tip(v) for v in found])

    def _fill_sections(self, found, note: str = "") -> None:
        self._update_section_plot(found)
        self.section_note.setText(note)
        self.section_table.setRowCount(len(found))
        for row, s in enumerate(found):
            texts = [str(s.bar), format_result(s.x_local), format_result(s.x_global),
                     format_result(s.n), format_result(s.sigma), format_result(s.u)]
            for col, text in enumerate(texts):
                self.section_table.setItem(row, col, cell(text))

    def _section_error(self, text: str) -> None:
        self._update_section_plot([])
        self.section_table.setRowCount(0)
        self.section_note.setText(text)

    def _show_section(self) -> None:
        """Выводит все заданные сечения: по глобальной X и/или по стержню и локальной x."""
        project, results = self.session.project, self.session.results
        if project is None or results is None:
            return
        global_text = self.global_edit.text().strip()
        local_text = self.local_edit.text().strip()
        if not global_text and not local_text:
            self._section_error("Введите X для всей конструкции или x для выбранного стержня.")
            return
        found, notes = [], []
        try:
            if global_text:
                x = forms.parse_number(global_text)
                if x is None:
                    self._section_error("Введите глобальную координату X числом.")
                    return
                at_global = sections_at_global(project, results.displacements, x)
                found += at_global
                if len(at_global) == 2:
                    notes.append("X в узле: показаны значения слева и справа от него "
                                 "(скачок N равен узловой силе).")
            if local_text:
                x = forms.parse_number(local_text)
                if x is None:
                    self._section_error("Введите локальную координату x числом.")
                    return
                bar_no = self.section_bar_combo.currentIndex() + 1
                if bar_no < 1:
                    return
                found.append(values_at(project, results.displacements, bar_no, x))
        except ValueError as exc:
            self._section_error(str(exc))
            return
        self._fill_sections(found, " ".join(notes))

    def _update_section_ranges(self) -> None:
        """Подсказка: какие X и x можно задать (по длинам стержней текущего проекта)."""
        project = self.session.project
        if project is None or not project.bars:
            self.section_ranges.setText("")
            return
        xs = node_coordinates(project)
        total = format_result(xs[-1])
        bar_index = max(0, self.section_bar_combo.currentIndex())
        length = format_result(project.bars[bar_index].length)
        self.global_edit.setPlaceholderText(f"от 0 до {total}")
        self.local_edit.setPlaceholderText(f"от 0 до {length}")
        self.global_hint.setText(f"X глобальная – по всей конструкции: от 0 до {total}.")
        self.local_hint.setText(f"x локальная – по конкретному стержню (стержень {bar_index + 1}): "
                                f"от 0 до {length}.")
        lines = []
        if len(project.bars) <= 8:
            lines = [f"Стержень {i}: X глобальная от {format_result(xs[i - 1])} до {format_result(xs[i])}, "
                     f"x локальная от 0 до {format_result(bar.length)}"
                     for i, bar in enumerate(project.bars, start=1)]
        self.section_ranges.setText("<br>".join(lines))

    # --- таблица с шагом ------------------------------------------------------------
    def _step_message(self, text: str) -> None:
        self.step_table.setRowCount(0)
        self.step_plot.set_series([])
        self.step_plot.set_overlay()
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
        whole = index <= 0                                  # «Все стержни»: общая координата X
        bars = range(1, project.n_bars + 1) if whole else [index]
        found = []
        try:
            for bar_no in bars:
                found.extend(sample_bar_step(project, results.displacements, bar_no, step))
        except ValueError as exc:
            self._step_message(str(exc))
            return
        self._step_message("")
        self.step_note.setText(f"Сечений: {len(found)}. Конец каждого стержня включён, даже если шаг "
                               f"не делит длину нацело.")
        self.step_table.setRowCount(len(found))
        for row, v in enumerate(found):
            texts = [str(v.bar), format_result(v.x_local), format_result(v.x_global),
                     format_result(v.n), format_result(v.sigma), format_result(v.u)]
            for col, value in enumerate(texts):
                self.step_table.setItem(row, col, cell(value))

        # график: настоящая кривая и оранжевые точки в сечениях с заданным шагом
        component = COMPONENTS[max(self.step_component_combo.currentIndex(), 0)]

        def x_of(v):
            return v.x_global if whole else v.x_local

        curve = []
        for bar_no in bars:
            curve.extend((x_of(v), v.component(component))
                         for v in sample_bar(project, results.displacements, bar_no, 101))
        if whole:
            guides, x_label = node_coordinates(project), "X – глобальная координата"
            title = f"{COMPONENT_NAMES[component]}, шаг {text}"
        else:
            guides, x_label = [0.0, project.bars[index - 1].length], "x – локальная координата стержня"
            title = f"{COMPONENT_NAMES[component]}, стержень {index}, шаг {text}"
        self.step_plot.set_series(curve, title, x_label, SYMBOLS[component],
                                  y_range=self._ranges.get(component))
        self.step_plot.set_overlay([(x_of(v), v.component(component)) for v in found], guides,
                                   [_point_tip(v) for v in found])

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
