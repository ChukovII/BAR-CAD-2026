"""Эпюры N, σ и u вдоль всей конструкции; над ними — полная расчётная схема.

Эпюры заштрихованы вертикальными линиями (синие — положительные значения, красные —
отрицательные). Положение узлов совпадает с расчётной схемой над эпюрами и с рисунком
в отчёте.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...core.calculator import node_coordinates
from ...core.model import Project
from ...core.plot_math import hatch_segments, split_by_sign
from ...core.scheme_layout import compute_layout, map_x
from ...postprocessor.fields import epure_series
from ..forms import format_number
from ..theme import tokens as T
from .scheme_view import MARGIN_X, SchemeView

PANELS = (("N", "N"), ("sigma", "σ"), ("u", "u"))
POSITIVE_COLOR = QColor(T.POS)
NEGATIVE_COLOR = QColor(T.NEG)
NEUTRAL_COLOR = QColor(T.NEUTRAL)
HATCH_SPACING = 5.0
SCHEME_HEIGHT = 224


class EpureView(QWidget):
    """Только эпюры (без схемы). Поля по бокам такие же, как у SchemeView."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 330)
        self._project: Project | None = None
        self._displacements: list[float] = []

    def set_data(self, project: Project | None, displacements) -> None:
        self._project = project
        self._displacements = list(displacements)
        self.update()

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

        project = self._project
        layout = compute_layout(project) if project is not None else None
        if (project is None or layout is None or not project.bars
                or len(self._displacements) != project.n_nodes):
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "Нет данных для эпюр")
            return

        xs = node_coordinates(project)
        plot_w = self.width() - 2 * MARGIN_X
        top, bottom = 4, 8
        if plot_w < 100:
            return

        def node_x(k: int) -> float:
            return MARGIN_X + layout.node_pos[k] * plot_w

        def bar_x(bar_no: int, x_global: float) -> float:
            return MARGIN_X + map_x(project, layout, bar_no, x_global, xs) * plot_w

        panel_h = (self.height() - top - bottom) / len(PANELS)
        if panel_h < 50:
            return

        grid = QColor(fg)
        grid.setAlpha(70)
        p.setPen(QPen(grid, 1, Qt.PenStyle.DashLine))
        for k in range(len(layout.node_pos)):
            p.drawLine(QPointF(node_x(k), 0), QPointF(node_x(k), self.height() - bottom))

        for index, (component, symbol) in enumerate(PANELS):
            self._paint_panel(p, fg, bg, component, symbol, node_x, bar_x, top + index * panel_h, panel_h)

    def _paint_panel(self, p: QPainter, fg: QColor, bg: QColor, component: str, symbol: str,
                     node_x, bar_x, panel_top: float, panel_h: float) -> None:
        series = epure_series(self._project, self._displacements, component)
        v_max = max((abs(v) for points in series for _, v in points), default=0.0) or 1.0
        base_y = panel_top + panel_h / 2
        half = panel_h / 2 - 16
        if half < 10:
            return

        def py(v: float) -> float:
            return base_y - v / v_max * half

        p.setPen(QPen(fg))
        p.drawText(QRectF(6, base_y - 22, MARGIN_X - 12, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, symbol)
        p.drawText(QRectF(6, base_y + 2, MARGIN_X - 12, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"max {format_number(v_max)}")
        p.setPen(QPen(fg, 1.2))
        p.drawLine(QPointF(node_x(0) - 12, base_y), QPointF(node_x(len(series)) + 12, base_y))

        for bar_no, points in enumerate(series, start=1):
            for sign, run in split_by_sign(points):
                color = POSITIVE_COLOR if sign > 0 else NEGATIVE_COLOR if sign < 0 else NEUTRAL_COLOR
                run_px = [(bar_x(bar_no, x), py(v)) for x, v in run]
                p.setPen(QPen(color, 1.0))
                for x, y_base, y_curve in hatch_segments(run_px, base_y, HATCH_SPACING, MARGIN_X):
                    p.drawLine(QPointF(x, y_base), QPointF(x, y_curve))
                outline = [QPointF(run_px[0][0], base_y)] + [QPointF(x, y) for x, y in run_px]
                outline.append(QPointF(run_px[-1][0], base_y))
                p.setPen(QPen(color, 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolygon(QPolygonF(outline))
            for x, v in (points[0], points[-1]):
                if v != 0:
                    at_start = x == points[0][0]
                    self._draw_value(p, fg, bg, bar_x(bar_no, x), py(v) - 9 if v > 0 else py(v) + 9,
                                     format_number(v), "left" if at_start else "right")

    def _draw_value(self, p: QPainter, fg: QColor, bg: QColor, x: float, y: float, text: str,
                    anchor: str) -> None:
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 6
        th = metrics.height()
        left = x + 2 if anchor == "left" else x - tw - 2
        left = max(2.0, min(left, self.width() - tw - 2.0))
        box = QRectF(left, y - th / 2, tw, th)
        p.fillRect(box, bg)
        p.setPen(QPen(fg))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class EpurePanel(QWidget):
    """Вкладка «Эпюры»: сверху вся расчётная схема (стержни, опоры, нагрузки), под ней эпюры."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scheme = SchemeView(show_title=False, min_height=SCHEME_HEIGHT, guides_to_bottom=True)
        self.scheme.setFixedHeight(SCHEME_HEIGHT)
        self.epure = EpureView()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.scheme)
        layout.addWidget(self.epure, 1)

    def set_data(self, project: Project | None, displacements) -> None:
        self.scheme.set_project(project if project is not None else Project())
        self.epure.set_data(project, displacements)
