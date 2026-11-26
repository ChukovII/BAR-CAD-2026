"""Холст с расчётной схемой: стержни, узлы, опоры, силы и погонные нагрузки."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...core.model import Project
from ..forms import format_number
from ...core.scheme_layout import SchemeLayout, compute_layout

MARGIN_X = 110        # поля по бокам: там помещаются стрелки сил и подписи
BAR_HEIGHT = 44.0     # высота самого толстого стержня, px
FORCE_LEN = 46.0
FORCE_COLOR = QColor(205, 50, 50)
Q_COLOR = QColor(40, 110, 205)          # подписи погонной нагрузки
Q_ARROW_COLOR = QColor(20, 60, 150)     # стрелки темнее, чтобы читались на заливке стержня
BAR_COLOR = QColor(125, 165, 215)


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
    def __init__(self, parent=None, show_title: bool = True, min_height: int = 240):
        super().__init__(parent)
        self.setMinimumSize(420, min_height)
        self._show_title = show_title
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
        y0 = self.height() * 0.42
        project = self._project
        n_nodes = len(layout.node_pos)
        n_bars = len(project.bars)
        xs = [MARGIN_X + pos * width for pos in layout.node_pos]
        heights = [BAR_HEIGHT * t for t in layout.thickness]

        if project.title and self._show_title:
            p.drawText(QRectF(12, 6, self.width() - 24, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, project.title)

        # стержни
        p.setPen(QPen(fg, 1.5))
        p.setBrush(QBrush(BAR_COLOR))
        for i, h in enumerate(heights):
            p.drawRect(QRectF(xs[i], y0 - h / 2, xs[i + 1] - xs[i], h))

        # погонные нагрузки
        for bar_no, q in sorted(project.distributed.items()):
            if _is_index(bar_no, n_bars) and _finite(q) and q != 0:
                i = bar_no - 1
                self._draw_q(p, bg, xs[i], xs[i + 1], y0, heights[i], q)

        # опоры
        for node in sorted(project.supports):
            if _is_index(node, n_nodes):
                side = 1 if (node == n_nodes and n_nodes > 1) else -1
                self._draw_support(p, fg, xs[node - 1], y0, side)

        # узловые силы
        for node, force in sorted(project.forces.items()):
            if _is_index(node, n_nodes) and _finite(force) and force != 0:
                self._draw_force(p, bg, xs[node - 1], y0, force, node)

        # номера узлов (в квадратах) и стержней (в кружках)
        p.setBrush(QBrush(bg))
        p.setPen(QPen(fg, 1.2))
        row_nodes = y0 + BAR_HEIGHT / 2 + 24
        row_bars = row_nodes + 32
        for k, x in enumerate(xs, start=1):
            p.drawRect(QRectF(x - 11, row_nodes - 11, 22, 22))
            p.drawText(QRectF(x - 11, row_nodes - 11, 22, 22), Qt.AlignmentFlag.AlignCenter, str(k))
        for i, bar in enumerate(project.bars):
            xm = (xs[i] + xs[i + 1]) / 2
            p.drawEllipse(QPointF(xm, row_bars), 11, 11)
            p.drawText(QRectF(xm - 11, row_bars - 11, 22, 22), Qt.AlignmentFlag.AlignCenter, str(i + 1))
            if xs[i + 1] - xs[i] >= 64 and _finite(bar.length):
                p.drawText(QRectF(xm - 40, row_bars + 14, 80, 16), Qt.AlignmentFlag.AlignCenter,
                           f"L = {format_number(bar.length)}")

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

    def _draw_label(self, p: QPainter, color: QColor, bg: QColor, x: float, y: float,
                    text: str, anchor: str) -> None:
        """Подпись на фоне цвета холста. anchor: left / right / center относительно x.
        Рамка сдвигается внутрь окна, поэтому текст не обрезается у края."""
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 8
        th = metrics.height() + 2
        if anchor == "left":
            left = x
        elif anchor == "right":
            left = x - tw
        else:
            left = x - tw / 2
        left = max(4.0, min(left, self.width() - tw - 4.0))
        box = QRectF(left, y - th / 2, tw, th)
        p.fillRect(box, bg)
        p.setPen(QPen(color))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_support(self, p: QPainter, fg: QColor, x: float, y0: float, side: int) -> None:
        draw_support(p, fg, x, y0, side)

    def _draw_force(self, p: QPainter, bg: QColor, x: float, y0: float,
                    force: float, node: int) -> None:
        d = 1 if force > 0 else -1
        tip = x + d * FORCE_LEN
        self._draw_arrow(p, x, y0, tip, y0, FORCE_COLOR, width=2.5, head=10)
        text = f"F{node} = {format_number(abs(force))}"   # направление показывает стрелка
        if d > 0:
            self._draw_label(p, FORCE_COLOR, bg, tip + 4, y0, text, "left")
        else:
            self._draw_label(p, FORCE_COLOR, bg, tip - 4, y0, text, "right")

    def _draw_q(self, p: QPainter, bg: QColor, xa: float, xb: float, y0: float,
                height: float, q: float) -> None:
        """Погонная нагрузка: ряд стрелок на оси стержня, подпись над стержнем."""
        d = 1 if q > 0 else -1
        xa += 6
        xb -= 6
        if xb - xa < 14:
            return
        count = max(2, int((xb - xa) / 26))
        step = (xb - xa) / count
        for j in range(count):
            cx = xa + (j + 0.5) * step
            self._draw_arrow(p, cx - d * 9, y0, cx + d * 9, y0, Q_ARROW_COLOR, width=1.5, head=6)
        self._draw_label(p, Q_COLOR, bg, (xa + xb) / 2, y0 - height / 2 - 12,
                         f"q = {format_number(abs(q))}", "center")
