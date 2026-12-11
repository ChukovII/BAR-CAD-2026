"""Холст с расчётной схемой: стержни, узлы, опоры, силы, погонные нагрузки и размеры.

Погонная нагрузка q — ряд стрелок по оси стержня (посередине) на всю его длину, подпись над
стержнем. Узловая сила — более толстая стрелка вдоль оси, она рисуется поверх стрелок q;
подпись силы стоит под стрелкой, а подпись q над стержнем, поэтому подписи не накладываются. Ниже схемы: номера узлов на
выносных линиях и размерные линии длин стержней с подписями L₁, L₂, …
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...core.model import Project
from ...core.scheme_layout import SchemeLayout, compute_layout
from ..forms import format_number
from ..theme import tokens as T

MARGIN_X = 110        # поля по бокам: там помещаются стрелки сил и подписи
BAR_HEIGHT = 44.0     # высота самого толстого стержня, px
FORCE_LEN = 52.0
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
DIM_FONT_SCALE = 1.4   # подписи длин крупнее обычного текста
DIM_HEAD = 10.0       # размер стрелок размерных линий
NODE_ROW = 22.0       # центр квадрата с номером узла ниже нижней грани
DIM_STEP = 38.0       # размерная линия ниже ряда номеров узлов
TOP_NEED = 64.0       # места сверху (подпись q, заголовок)
BOTTOM_NEED = 138.0   # места снизу (узлы, размеры, примечание)
FORCE_COLOR = QColor(T.FORCE)
Q_COLOR = QColor(T.POS)                 # линия и подпись погонной нагрузки
Q_ARROW_COLOR = QColor(T.Q_ARROW)
BAR_COLOR = QColor(T.BAR_FILL)
BAR_OUTLINE = QColor(T.TEXT2)


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_index(x, upper: int) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= upper


def draw_support(p: QPainter, fg: QColor, x: float, y0: float, side: int,
                 bar_height: float = BAR_HEIGHT) -> None:
    """Жёсткая опора: стенка со штриховкой одного наклона. side = +1 — штриховка справа от стенки."""
    half = bar_height / 2 + 12
    p.setPen(QPen(fg, 3))
    p.drawLine(QPointF(x, y0 - half), QPointF(x, y0 + half))
    p.setPen(QPen(fg, 1.2))
    x_left = min(x, x + side * 10)       # штрихи с обеих сторон наклонены одинаково: «/»
    x_right = max(x, x + side * 10)
    t = -half
    while t < half:
        p.drawLine(QPointF(x_left, y0 + t + 8), QPointF(x_right, y0 + t))
        t += 8


class SchemeView(QWidget):
    def __init__(self, parent=None, show_title: bool = True, min_height: int = 240,
                 guides_to_bottom: bool = False):
        super().__init__(parent)
        self.setMinimumSize(420, min_height)
        self._show_title = show_title
        self._guides_to_bottom = guides_to_bottom      # выносные линии узлов продолжаются вниз (над эпюрами)
        self._project = Project()
        self._layout: SchemeLayout | None = None

    def set_project(self, project: Project) -> None:
        self._project = project
        self._layout = compute_layout(project)
        self.update()

    # --- рисование --------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint(painter)
        finally:
            painter.end()

    def _paint(self, p: QPainter) -> None:
        palette = self.palette()
        fg = palette.color(QPalette.ColorRole.WindowText)
        bg = palette.color(QPalette.ColorRole.Base)
        p.fillRect(QRectF(self.rect()), bg)
        p.setPen(QPen(fg))

        layout = self._layout
        if layout is None:
            hint = ("Добавьте стержни на вкладке «Стержни»" if not self._project.bars
                    else "Схему нельзя построить: проверьте длины стержней")
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, hint)
            return

        width = self.width() - 2 * MARGIN_X
        if width < 120:
            return
        y0 = max(TOP_NEED, min(self.height() * 0.42, self.height() - BOTTOM_NEED))
        project = self._project
        n_nodes = len(layout.node_pos)
        n_bars = len(project.bars)
        xs = [MARGIN_X + pos * width for pos in layout.node_pos]
        heights = [BAR_HEIGHT * t for t in layout.thickness]
        row_nodes = y0 + BAR_HEIGHT / 2 + NODE_ROW
        row_dim = row_nodes + DIM_STEP

        if project.title and self._show_title:
            p.drawText(QRectF(12, 6, self.width() - 24, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, project.title)

        # выносные линии узлов (под стержнями и номерами)
        guide = QColor(fg)
        guide.setAlpha(90)
        p.setPen(QPen(guide, 1))
        for k, x in enumerate(xs):
            adjacent = [heights[i] for i in (k - 1, k) if 0 <= i < n_bars]
            p.drawLine(QPointF(x, y0 + max(adjacent, default=0.0) / 2 + 2), QPointF(x, row_dim + 9))
        if self._guides_to_bottom:
            dashed = QColor(fg)
            dashed.setAlpha(70)
            p.setPen(QPen(dashed, 1, Qt.PenStyle.DashLine))
            for x in xs:
                p.drawLine(QPointF(x, row_dim + 9), QPointF(x, self.height()))

        # стержни
        p.setPen(QPen(BAR_OUTLINE, 1.5))
        p.setBrush(QBrush(BAR_COLOR))
        for i, h in enumerate(heights):
            p.drawRect(QRectF(xs[i], y0 - h / 2, xs[i + 1] - xs[i], h))

        # погонные нагрузки
        for bar_no, q in sorted(project.distributed.items()):
            if _is_index(bar_no, n_bars) and _finite(q) and q != 0:
                i = bar_no - 1
                self._draw_q(p, xs[i], xs[i + 1], y0, heights[i], q)

        # опоры
        for node in sorted(project.supports):
            if _is_index(node, n_nodes):
                side = 1 if (node == n_nodes and n_nodes > 1) else -1
                self._draw_support(p, fg, xs[node - 1], y0, side)

        # узлы на оси: точки (в опорах узел виден по стенке)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fg))
        for k, x in enumerate(xs, start=1):
            if k not in project.supports:
                p.drawEllipse(QPointF(x, y0), 3.2, 3.2)

        # узловые силы: стрелка на оси, подпись рядом с остриём
        taken: list[QRectF] = []
        for node, force in sorted(project.forces.items()):
            if _is_index(node, n_nodes) and _finite(force) and force != 0:
                self._draw_force(p, xs[node - 1], y0, force, node, taken)

        # номера узлов (в квадратах)
        p.setBrush(QBrush(bg))
        p.setPen(QPen(fg, 1.2))
        for k, x in enumerate(xs, start=1):
            p.drawRect(QRectF(x - 11, row_nodes - 11, 22, 22))
            p.drawText(QRectF(x - 11, row_nodes - 11, 22, 22), Qt.AlignmentFlag.AlignCenter, str(k))

        # размерные линии длин: стрелки к выносным линиям, подпись L₁ = … (номер стержня — индекс)
        dim = QColor(fg)
        dim.setAlpha(210)
        base_font = QFont(p.font())
        dim_font = QFont(base_font)
        dim_font.setPointSizeF(base_font.pointSizeF() * DIM_FONT_SCALE)
        dim_font.setWeight(QFont.Weight.DemiBold)
        for i, bar in enumerate(project.bars):
            xa, xb = xs[i], xs[i + 1]
            xm = (xa + xb) / 2
            span = xb - xa
            if span >= 2 * DIM_HEAD + 4:
                self._draw_arrow(p, xm, row_dim, xa + 1, row_dim, dim, 1.5, DIM_HEAD)
                self._draw_arrow(p, xm, row_dim, xb - 1, row_dim, dim, 1.5, DIM_HEAD)
            if _finite(bar.length):
                text = f"L{str(i + 1).translate(SUBSCRIPTS)} = {format_number(bar.length)}"
                p.setFont(dim_font)
                width_needed = p.fontMetrics().horizontalAdvance(text) + 16
                label_y = row_dim - 15 if span >= width_needed else row_dim + 19   # узкий стержень: под линией
                p.setPen(QPen(fg))
                p.drawText(QRectF(xm - 70, label_y - 11, 140, 22), Qt.AlignmentFlag.AlignCenter, text)
                p.setFont(base_font)

        if layout.distorted:
            note = QColor(fg)
            note.setAlpha(150)
            p.setPen(QPen(note))
            p.drawText(QRectF(12, self.height() - 24, self.width() - 24, 18),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       "Схема не в масштабе: слишком короткие стержни увеличены для наглядности.")

    # --- элементы схемы ---------------------------------------------------
    @staticmethod
    def _draw_arrow(p: QPainter, x1: float, y1: float, x2: float, y2: float,
                    color: QColor, width: float = 2.0, head: float = 8.0) -> None:
        p.setPen(QPen(color, width))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        angle = math.atan2(y2 - y1, x2 - x1)
        left = QPointF(x2 - head * math.cos(angle - 0.45), y2 - head * math.sin(angle - 0.45))
        right = QPointF(x2 - head * math.cos(angle + 0.45), y2 - head * math.sin(angle + 0.45))
        p.setBrush(QBrush(color))
        p.drawPolygon(QPolygonF([QPointF(x2, y2), left, right]))

    def _label_rect(self, p: QPainter, x: float, y: float, text: str, anchor: str) -> QRectF:
        """Прямоугольник подписи. anchor: left / right / center относительно x. Он сдвигается
        внутрь окна, поэтому текст не обрезается у края."""
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 6
        th = metrics.height() + 2
        left = x if anchor == "left" else x - tw if anchor == "right" else x - tw / 2
        left = max(4.0, min(left, self.width() - tw - 4.0))
        return QRectF(left, y - th / 2, tw, th)

    @staticmethod
    def _draw_text(p: QPainter, color: QColor, box: QRectF, text: str) -> None:
        p.setPen(QPen(color))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_label(self, p: QPainter, color: QColor, x: float, y: float, text: str, anchor: str) -> QRectF:
        box = self._label_rect(p, x, y, text, anchor)
        self._draw_text(p, color, box, text)
        return box

    def _draw_support(self, p: QPainter, fg: QColor, x: float, y0: float, side: int) -> None:
        draw_support(p, fg, x, y0, side)

    def _draw_force(self, p: QPainter, x: float, y0: float, force: float, node: int,
                    taken: list[QRectF]) -> None:
        """Узловая сила: толстая стрелка вдоль оси поверх стрелок q, подпись под стрелкой (без плашки).
        Подписи двух сил в одном месте разводятся по высоте."""
        d = 1 if force > 0 else -1
        tip = x + d * FORCE_LEN
        self._draw_arrow(p, x, y0, tip, y0, FORCE_COLOR, width=3.6, head=14)
        text = f"F{node} = {format_number(abs(force))}"     # направление показывает стрелка
        label_x = x + d * (FORCE_LEN / 2 + 4)
        box = self._label_rect(p, label_x, y0 + 15, text, "center")
        for shift in (0.0, 17.0, 34.0):
            box = self._label_rect(p, label_x, y0 + 15 + shift, text, "center")
            if not any(box.intersects(other) for other in taken):
                break
        taken.append(box)
        self._draw_text(p, FORCE_COLOR, box, text)

    def _draw_q(self, p: QPainter, xa: float, xb: float, y0: float, height: float, q: float) -> None:
        """Погонная нагрузка: ряд стрелок по оси стержня (посередине), подпись над стержнем."""
        d = 1 if q > 0 else -1
        xa += 6
        xb -= 6
        if xb - xa < 14:
            return
        count = max(2, int((xb - xa) / 26))
        step = (xb - xa) / count
        for j in range(count):
            cx = xa + (j + 0.5) * step
            self._draw_arrow(p, cx - d * 9, y0, cx + d * 9, y0, Q_ARROW_COLOR, width=1.6, head=6)
        self._draw_label(p, Q_COLOR, (xa + xb) / 2, y0 - height / 2 - 12, f"q = {format_number(abs(q))}", "center")
