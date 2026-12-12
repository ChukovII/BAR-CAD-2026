"""Общие помощники для таблиц результатов (только чтение)."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from ..column_math import equal_widths


def format_result(x: float) -> str:
    """Число для таблиц результатов: 8 значащих цифр, без «-0»; ∞ для бесконечности."""
    if x == float("inf"):
        return "∞"
    return "0" if x == 0 else f"{x:.8g}"


SCROLL_STEP = 24          # пикселей на один шаг колеса / стрелки полосы прокрутки
SHIFT_WHEEL_NOTCH = 72    # пикселей по горизонтали на один щелчок колеса при зажатом Shift


class _ShiftWheel(QObject):
    """Shift + колесо мыши прокручивает вид по горизонтали."""

    def __init__(self, view):
        super().__init__(view)
        self._view = view
        view.viewport().installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Wheel and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            delta = event.angleDelta().y() or event.angleDelta().x()
            bar = self._view.horizontalScrollBar()
            if delta and bar.maximum() > bar.minimum():
                bar.setValue(bar.value() - round(delta / 120 * SHIFT_WHEEL_NOTCH))
            return True                                  # вертикально при Shift не прокручиваем
        return False


def smooth_scrolling(view: QAbstractItemView) -> None:
    """Прокрутка по пикселям вместо «по ячейкам»: ползунок движется плавно, без рывков;
    Shift + колесо – по горизонтали."""
    view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.verticalScrollBar().setSingleStep(SCROLL_STEP)
    view.horizontalScrollBar().setSingleStep(SCROLL_STEP)
    _ShiftWheel(view)


def strip_cell_spaces(item: QTableWidgetItem) -> None:
    """Пробелы в начале и в конце введённого значения не нужны: убираем их сразу, чтобы числа
    в столбце не «плыли» из-за случайного пробела."""
    text = item.text()
    clean = text.strip().strip("\u00a0")
    if clean != text:
        item.setText(clean)


def style_table(table: QTableWidget) -> None:
    """Чередующиеся строки, плавная прокрутка, обрезка пробелов в ячейках; сами цвета задаёт
    тема (ui/theme)."""
    table.setAlternatingRowColors(True)
    smooth_scrolling(table)
    table.itemChanged.connect(strip_cell_spaces)
    table.setShowGrid(True)


_style_table = style_table      # прежнее имя


class _EqualColumns(QObject):
    """Столбцы поровну по ширине таблицы, но не уже содержимого (заголовка и самой длинной ячейки).
    Перерасчёт идёт при изменении размера и при заполнении таблицы; границы столбцов мышью
    не двигаются, поэтому при перетаскивании разделителей вокруг таблицы всё растягивается равномерно."""

    def __init__(self, table: QTableWidget):
        super().__init__(table)
        self._table = table
        self._pending = False
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        table.viewport().installEventFilter(self)
        model = table.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.dataChanged,
                       model.layoutChanged, model.headerDataChanged):
            signal.connect(self.schedule)

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.schedule()
        return False

    def schedule(self, *args) -> None:
        if not self._pending:                     # много setItem подряд – один пересчёт
            self._pending = True
            QTimer.singleShot(0, self.fit)

    def fit(self) -> None:
        self._pending = False
        table = self._table
        count = table.columnCount()
        available = table.viewport().width()
        if count == 0 or available <= 0:
            return
        header = table.horizontalHeader()
        minimums = [max(header.sectionSizeHint(i), table.sizeHintForColumn(i) + 8) for i in range(count)]
        for column, width in enumerate(equal_widths(available, minimums)):
            if table.columnWidth(column) != width:
                table.setColumnWidth(column, width)


def equal_columns(table: QTableWidget) -> None:
    _EqualColumns(table)


def read_only_table(columns: list[str], tooltips: list[str] | None = None) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    equal_columns(table)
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
