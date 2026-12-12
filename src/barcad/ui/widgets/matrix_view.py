"""Матрицы и векторы в математическом виде: скобки по бокам, числа выровнены по столбцам.

MatrixView рисует одну матрицу или один вектор, EquationView – всю систему [A]·{Δ} = {b}.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QWidget

MARGIN = 6          # отступ от края виджета
BRACKET_W = 9       # ширина скобки
PAD_X = 10          # зазор между скобкой и числами по горизонтали
PAD_Y = 8           # то же по вертикали
GAP_X = 22          # расстояние между столбцами
GAP_Y = 8           # расстояние между строками
TITLE_GAP = 8       # зазор между подписью слева и скобкой


class MatrixView(QWidget):
    """kind = "matrix" – квадратные скобки [ ], kind = "vector" – круглые ( )."""

    def __init__(self, title: str = "", rows=None, kind: str = "matrix", align: str = "right",
                 dim_zero: bool = False, parent=None):
        super().__init__(parent)
        self._title = title
        self._rows: list[list[str]] = [list(r) for r in (rows or [])]
        self._kind = kind
        self._align = align
        self._dim_zero = dim_zero          # нули рисуются бледнее (удобно для разреженной матрицы)
        font = self.font()
        font.setPointSize(font.pointSize() + 2)
        self.setFont(font)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_data(self, title: str, rows, kind: str | None = None) -> None:
        self._title = title
        self._rows = [list(r) for r in rows]
        if kind is not None:
            self._kind = kind
        self.updateGeometry()
        self.update()

    # --- размеры -----------------------------------------------------------------------
    def _geometry(self, fm):
        rows = self._rows
        n_cols = max((len(r) for r in rows), default=0)
        col_w = [max((fm.horizontalAdvance(r[j]) for r in rows if j < len(r)), default=0)
                 for j in range(n_cols)]
        row_h = fm.height() + GAP_Y
        inner_w = sum(col_w) + GAP_X * max(n_cols - 1, 0)
        inner_h = row_h * len(rows) - GAP_Y if rows else 0
        title_w = fm.horizontalAdvance(self._title) + TITLE_GAP if self._title else 0
        height = inner_h + 2 * PAD_Y
        width = MARGIN + title_w + 2 * (BRACKET_W + PAD_X) + inner_w + MARGIN
        return col_w, row_h, inner_w, title_w, width, height

    def sizeHint(self) -> QSize:
        _, _, _, _, width, height = self._geometry(self.fontMetrics())
        return QSize(int(width), int(height) + 2 * MARGIN)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # --- рисование ---------------------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint(painter)
        finally:
            painter.end()

    def _paint(self, p: QPainter) -> None:
        if not self._rows:
            return
        fm = p.fontMetrics()
        col_w, row_h, inner_w, title_w, _width, height = self._geometry(fm)
        fg = self.palette().color(QPalette.ColorRole.WindowText)
        dim = QColor(fg)
        dim.setAlpha(110)
        top = max(float(MARGIN), (self.height() - height) / 2)

        p.setPen(QPen(fg))
        if self._title:
            p.drawText(QRectF(MARGIN, top, title_w - TITLE_GAP, height),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._title)

        x_left = MARGIN + title_w
        x_right = x_left + BRACKET_W + PAD_X + inner_w + PAD_X
        self._bracket(p, fg, x_left, top, height, left_side=True)
        self._bracket(p, fg, x_right, top, height, left_side=False)

        h_align = Qt.AlignmentFlag.AlignRight if self._align == "right" else Qt.AlignmentFlag.AlignLeft
        y = top + PAD_Y
        for row in self._rows:
            x = x_left + BRACKET_W + PAD_X
            for j, width in enumerate(col_w):
                text = row[j] if j < len(row) else ""
                p.setPen(QPen(dim if (self._dim_zero and text == "0") else fg))
                p.drawText(QRectF(x, y, width, fm.height()), h_align | Qt.AlignmentFlag.AlignVCenter, text)
                x += width + GAP_X
            y += row_h

    def _bracket(self, p: QPainter, color: QColor, x: float, top: float, height: float,
                 left_side: bool) -> None:
        """Скобка шириной BRACKET_W, левый край которой – x."""
        path = QPainterPath()
        bottom = top + height
        mid = top + height / 2
        if self._kind == "vector":                      # круглая скобка
            if left_side:
                path.moveTo(x + BRACKET_W, top)
                path.quadTo(x - BRACKET_W * 0.5, mid, x + BRACKET_W, bottom)
            else:
                path.moveTo(x, top)
                path.quadTo(x + BRACKET_W * 1.5, mid, x, bottom)
        else:                                           # квадратная скобка
            near, far = (x + BRACKET_W, x) if left_side else (x, x + BRACKET_W)
            path.moveTo(near, top)
            path.lineTo(far, top)
            path.lineTo(far, bottom)
            path.lineTo(near, bottom)
        p.setPen(QPen(color, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


def scroll_around(widget: QWidget) -> QScrollArea:
    """Помещает виджет в прокручиваемую область без рамки, прижимая его к левому верхнему углу."""
    body = QWidget()
    layout = QHBoxLayout(body)
    layout.setContentsMargins(8, 4, 8, 4)
    layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addStretch(1)
    area = QScrollArea()
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(body)
    return area


class EquationView(QScrollArea):
    """Система уравнений равновесия узлов: [A] · {Δ} = {b}."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setWidgetResizable(True)
        self._matrix = MatrixView("", [], "matrix", dim_zero=True)
        self._unknown = MatrixView("", [], "vector", align="left")
        self._rhs = MatrixView("", [], "vector")

        body = QWidget()
        layout = QHBoxLayout(body)
        layout.setContentsMargins(8, 4, 8, 4)
        self._signs: list[QLabel] = []
        for widget, sign in ((self._matrix, "·"), (self._unknown, "="), (self._rhs, None)):
            layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
            if sign:
                label = QLabel(sign)
                font = label.font()
                font.setPointSize(font.pointSize() + 6)
                label.setFont(font)
                label.setVisible(False)               # знаки появляются вместе с данными
                self._signs.append(label)
                layout.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)
        self.setWidget(body)

    def set_data(self, matrix, rhs, fmt) -> None:
        subscripts = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
        self._matrix.set_data("", [[fmt(v) for v in row] for row in matrix])
        self._unknown.set_data("", [[f"Δ{str(i + 1).translate(subscripts)}"] for i in range(len(rhs))])
        self._rhs.set_data("", [[fmt(v)] for v in rhs])
        for label in self._signs:
            label.setVisible(True)

    def required_width(self) -> int:
        """Ширина, при которой система помещается целиком (для предела сжатия блока)."""
        views = (self._matrix, self._unknown, self._rhs)
        return sum(v.sizeHint().width() for v in views) + 2 * 40 + 24

    def clear(self) -> None:
        for view in (self._matrix, self._unknown, self._rhs):
            view.set_data("", [])
        for label in self._signs:
            label.setVisible(False)
