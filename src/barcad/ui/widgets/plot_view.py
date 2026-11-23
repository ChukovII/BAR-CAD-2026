"""График функции одной переменной (оси, сетка, подписи)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..forms import format_number
from ..plot_math import nice_ticks

CURVE_COLOR = QColor(60, 130, 215)


class PlotView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 260)
        self._points: list[tuple[float, float]] = []
        self._title = ""
        self._x_label = ""
        self._y_label = ""

    def set_series(self, points, title: str = "", x_label: str = "", y_label: str = "") -> None:
        self._points = list(points)
        self._title, self._x_label, self._y_label = title, x_label, y_label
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
        if not self._points:
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "Нет данных для графика")
            return

        left, right, top, bottom = 84, 24, 40, 54
        w = self.width() - left - right
        h = self.height() - top - bottom
        if w < 60 or h < 60:
            return

        xs = [x for x, _ in self._points]
        ys = [y for _, y in self._points]
        x_lo, x_hi = min(xs), max(xs)
        if x_hi == x_lo:
            x_lo, x_hi = x_lo - 0.5, x_hi + 0.5
        y_lo, y_hi = min(0.0, min(ys)), max(0.0, max(ys))
        if y_hi == y_lo:
            y_lo, y_hi = -1.0, 1.0
        pad = 0.08 * (y_hi - y_lo)
        y_lo, y_hi = y_lo - pad, y_hi + pad

        def px(x: float) -> float:
            return left + (x - x_lo) / (x_hi - x_lo) * w

        def py(y: float) -> float:
            return top + h - (y - y_lo) / (y_hi - y_lo) * h

        grid = QColor(fg)
        grid.setAlpha(45)
        for t in nice_ticks(x_lo, x_hi):
            p.setPen(QPen(grid, 1))
            p.drawLine(QPointF(px(t), top), QPointF(px(t), top + h))
            p.setPen(QPen(fg))
            p.drawText(QRectF(px(t) - 40, top + h + 4, 80, 18), Qt.AlignmentFlag.AlignCenter,
                       format_number(t))
        for t in nice_ticks(y_lo, y_hi):
            p.setPen(QPen(grid, 1))
            p.drawLine(QPointF(left, py(t)), QPointF(left + w, py(t)))
            p.setPen(QPen(fg))
            p.drawText(QRectF(4, py(t) - 9, left - 10, 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, format_number(t))

        p.setPen(QPen(fg, 1.2))
        p.drawRect(QRectF(left, top, w, h))
        if y_lo < 0 < y_hi:
            p.setPen(QPen(fg, 1.6))
            p.drawLine(QPointF(left, py(0)), QPointF(left + w, py(0)))

        p.setPen(QPen(CURVE_COLOR, 2.4))
        p.drawPolyline(QPolygonF([QPointF(px(x), py(y)) for x, y in self._points]))

        p.setPen(QPen(fg))
        p.drawText(QRectF(left, 8, w, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self._title)
        p.drawText(QRectF(left, self.height() - 24, w, 20), Qt.AlignmentFlag.AlignCenter, self._x_label)
        p.drawText(QRectF(4, 8, left - 8, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   self._y_label)
