"""Эпюры N, σ и u вдоль всей конструкции (абсцисса — глобальная координата)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...core.calculator import node_coordinates
from ...core.model import Project
from ...postprocessor.fields import epure_series
from ..forms import format_number
from ..plot_math import split_by_sign

PANELS = (("N", "N"), ("sigma", "σ"), ("u", "u"))
POSITIVE_FILL = QColor(70, 130, 200, 150)
NEGATIVE_FILL = QColor(205, 70, 70, 150)
NEUTRAL_FILL = QColor(150, 150, 150, 120)
BAR_COLOR = QColor(125, 165, 215)


class EpureView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 420)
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
        if project is None or not project.bars or len(self._displacements) != project.n_nodes:
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "Нет данных для эпюр")
            return
        xs = node_coordinates(project)
        total = xs[-1]
        left, right, top, bottom = 96, 64, 10, 12
        plot_w = self.width() - left - right
        if total <= 0 or plot_w < 100:
            return

        def px(x: float) -> float:
            return left + x / total * plot_w

        strip_top = top + 16
        strip_h = 20
        panels_top = strip_top + strip_h + 10
        panel_h = (self.height() - panels_top - bottom) / len(PANELS)
        if panel_h < 50:
            return

        # схема-полоска: стержни и номера узлов
        p.setPen(QPen(fg, 1.2))
        p.setBrush(QBrush(BAR_COLOR))
        for i in range(len(project.bars)):
            p.drawRect(QRectF(px(xs[i]), strip_top, px(xs[i + 1]) - px(xs[i]), strip_h))
        for k, x in enumerate(xs, start=1):
            p.drawText(QRectF(px(x) - 15, top, 30, 16), Qt.AlignmentFlag.AlignCenter, str(k))
        grid = QColor(fg)
        grid.setAlpha(60)
        p.setPen(QPen(grid, 1, Qt.PenStyle.DashLine))
        for x in xs:
            p.drawLine(QPointF(px(x), strip_top + strip_h), QPointF(px(x), self.height() - bottom))

        for index, (component, symbol) in enumerate(PANELS):
            self._paint_panel(p, fg, bg, component, symbol, px, panels_top + index * panel_h, panel_h)

    def _paint_panel(self, p: QPainter, fg: QColor, bg: QColor, component: str, symbol: str,
                     px, panel_top: float, panel_h: float) -> None:
        series = epure_series(self._project, self._displacements, component)
        v_max = max((abs(v) for points in series for _, v in points), default=0.0) or 1.0
        base_y = panel_top + panel_h / 2
        half = panel_h / 2 - 16
        if half < 10:
            return

        def py(v: float) -> float:
            return base_y - v / v_max * half

        p.setPen(QPen(fg))
        p.drawText(QRectF(6, base_y - 22, 84, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   symbol)
        p.drawText(QRectF(6, base_y + 2, 88, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"max {format_number(v_max)}")
        p.setPen(QPen(fg, 1.2))
        p.drawLine(QPointF(px(0.0), base_y), QPointF(self.width() - 40, base_y))

        for points in series:
            for sign, run in split_by_sign(points):
                fill = POSITIVE_FILL if sign > 0 else NEGATIVE_FILL if sign < 0 else NEUTRAL_FILL
                coords = [QPointF(px(run[0][0]), base_y)]
                coords += [QPointF(px(x), py(v)) for x, v in run]
                coords.append(QPointF(px(run[-1][0]), base_y))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(fill))
                p.drawPolygon(QPolygonF(coords))
            p.setPen(QPen(fg, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(px(x), py(v)) for x, v in points]))
            for x, v in (points[0], points[-1]):
                if v != 0:
                    anchor = "left" if x == points[0][0] else "right"
                    self._draw_value(p, fg, bg, px(x), py(v) - 9 if v > 0 else py(v) + 9,
                                     format_number(v), anchor)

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
