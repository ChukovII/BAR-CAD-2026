"""График компоненты вдоль стержня: оси, сетка, вертикальная штриховка, масштаб колёсиком.

Колесо мыши – масштаб (с ограничителем MAX_ZOOM), перетаскивание – сдвиг, двойной щелчок –
возврат к полному виду. Шкалу ординат можно задать снаружи, чтобы графики разных стержней
были сопоставимы.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QToolTip, QWidget

from ...core.plot_math import (hatch_segments, nice_bounds, nice_ticks, pan_range, split_by_sign,
                               zoom_range)
from ..forms import format_number
from ..theme import tokens as T

POS_COLOR = QColor(T.POS)
NEG_COLOR = QColor(T.NEG)
NEUTRAL_COLOR = QColor(T.NEUTRAL)
MARK_COLOR = QColor(T.MARK)     # пометки сечений (просмотр с шагом, сечение)
MAX_ZOOM = 20.0               # во сколько раз можно приблизить график (предел масштаба)
WHEEL_STEP = 1.25             # изменение масштаба за один «щелчок» колеса
HATCH_SPACING = 5.0
LEFT, RIGHT, TOP, BOTTOM = 90, 26, 58, 58
HOVER_RADIUS = 9.0            # на каком расстоянии от точки показывается подсказка, px


class PlotView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 300)
        self._points: list[tuple[float, float]] = []
        self._marks: list[tuple[float, float]] = []    # помеченные точки кривой
        self._tips: list[str] = []                     # подсказка для каждой помеченной точки
        self._hover: int | None = None                 # точка под курсором
        self.setMouseTracking(True)
        self._guides: list[float] = []                 # вертикальные пунктиры (границы стержней)
        self._title = ""
        self._x_label = ""
        self._y_label = ""
        self._full = (0.0, 1.0, -1.0, 1.0)            # полный диапазон: x_lo, x_hi, y_lo, y_hi
        self._view = list(self._full)                  # видимое окно
        self._drag: tuple[QPointF, list[float]] | None = None

    # --- данные ---------------------------------------------------------------
    def set_series(self, points, title: str = "", x_label: str = "", y_label: str = "",
                   y_range: tuple[float, float] | None = None) -> None:
        """y_range – общий диапазон ординат (например, по всем стержням); границы оси
        округляются до «красивых» отметок, и ось не бывает короче данных."""
        self._points = list(points)
        self._title, self._x_label, self._y_label = title, x_label, y_label
        if self._points:
            xs = [x for x, _ in self._points]
            ys = [y for _, y in self._points]
            x_lo, x_hi = min(xs), max(xs)
            if x_hi == x_lo:
                x_lo, x_hi = x_lo - 0.5, x_hi + 0.5
            lo, hi = y_range if y_range is not None else (min(ys), max(ys))
            y_lo, y_hi = nice_bounds(min(lo, min(ys)), max(hi, max(ys)))
            self._full = (x_lo, x_hi, y_lo, y_hi)
        self.reset_view()

    def set_overlay(self, marks=(), guides=(), tips=()) -> None:
        """Пометки на графике: marks – точки (x, y), guides – x вертикальных пунктирных линий,
        tips – текст подсказки для каждой точки (показывается при наведении курсора)."""
        self._marks = list(marks)
        self._guides = list(guides)
        self._tips = list(tips)
        self._hover = None
        self.update()

    def reset_view(self) -> None:
        self._view = list(self._full)
        self._drag = None
        self.update()

    @property
    def zoom(self) -> float:
        x_lo, x_hi, _, _ = self._view
        fx_lo, fx_hi, _, _ = self._full
        return (fx_hi - fx_lo) / (x_hi - x_lo) if x_hi > x_lo else 1.0

    # --- мышь -----------------------------------------------------------------
    def _plot_rect(self) -> QRectF:
        return QRectF(LEFT, TOP, self.width() - LEFT - RIGHT, self.height() - TOP - BOTTOM)

    def wheelEvent(self, event):
        rect = self._plot_rect()
        delta = event.angleDelta().y()
        pos = event.position()
        if not self._points or delta == 0 or rect.width() < 10 or rect.height() < 10 \
                or not rect.contains(pos):
            event.ignore()
            return
        factor = WHEEL_STEP ** (delta / 120.0)
        x_lo, x_hi, y_lo, y_hi = self._view
        anchor_x = x_lo + (pos.x() - rect.left()) / rect.width() * (x_hi - x_lo)
        anchor_y = y_lo + (rect.bottom() - pos.y()) / rect.height() * (y_hi - y_lo)
        fx_lo, fx_hi, fy_lo, fy_hi = self._full
        self._view[0:2] = zoom_range(x_lo, x_hi, anchor_x, factor, fx_lo, fx_hi, MAX_ZOOM)
        self._view[2:4] = zoom_range(y_lo, y_hi, anchor_y, factor, fy_lo, fy_hi, MAX_ZOOM)
        self.update()
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._plot_rect().contains(event.position()):
            self._drag = (event.position(), list(self._view))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            event.ignore()

    def _mark_at(self, pos: QPointF) -> int | None:
        """Номер помеченной точки под курсором (ближайшей в радиусе HOVER_RADIUS) или None."""
        rect = self._plot_rect()
        x_lo, x_hi, y_lo, y_hi = self._view
        if not self._marks or x_hi <= x_lo or y_hi <= y_lo or rect.width() < 10 or rect.height() < 10:
            return None
        best, best_distance = None, HOVER_RADIUS
        for index, (x, y) in enumerate(self._marks):
            px = rect.left() + (x - x_lo) / (x_hi - x_lo) * rect.width()
            py = rect.bottom() - (y - y_lo) / (y_hi - y_lo) * rect.height()
            distance = ((px - pos.x()) ** 2 + (py - pos.y()) ** 2) ** 0.5
            if distance <= best_distance:
                best, best_distance = index, distance
        return best

    def mouseMoveEvent(self, event):
        if self._drag is None:
            index = self._mark_at(event.position())
            if index != self._hover:
                self._hover = index
                self.update()
            if index is not None and index < len(self._tips):
                QToolTip.showText(event.globalPosition().toPoint(), self._tips[index], self)
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                QToolTip.hideText()
                self.unsetCursor()
            return
        rect = self._plot_rect()
        start, view = self._drag
        x_lo, x_hi, y_lo, y_hi = view
        shift_x = -(event.position().x() - start.x()) / rect.width() * (x_hi - x_lo)
        shift_y = (event.position().y() - start.y()) / rect.height() * (y_hi - y_lo)
        fx_lo, fx_hi, fy_lo, fy_hi = self._full
        self._view[0:2] = pan_range(x_lo, x_hi, shift_x, fx_lo, fx_hi)
        self._view[2:4] = pan_range(y_lo, y_hi, shift_y, fy_lo, fy_hi)
        self.update()

    def mouseReleaseEvent(self, event):
        self._drag = None
        self.unsetCursor()

    def leaveEvent(self, event):
        self._hover = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.reset_view()

    # --- рисование ----------------------------------------------------------------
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
        rect = self._plot_rect()
        if rect.width() < 60 or rect.height() < 60:
            return

        x_lo, x_hi, y_lo, y_hi = self._view

        def px(x: float) -> float:
            return rect.left() + (x - x_lo) / (x_hi - x_lo) * rect.width()

        def py(y: float) -> float:
            return rect.bottom() - (y - y_lo) / (y_hi - y_lo) * rect.height()

        x_ticks = nice_ticks(x_lo, x_hi)
        y_ticks = nice_ticks(y_lo, y_hi)
        grid = QColor(fg)
        grid.setAlpha(45)

        p.save()
        p.setClipRect(rect)
        p.setPen(QPen(grid, 1))
        for t in x_ticks:
            p.drawLine(QPointF(px(t), rect.top()), QPointF(px(t), rect.bottom()))
        for t in y_ticks:
            p.drawLine(QPointF(rect.left(), py(t)), QPointF(rect.right(), py(t)))
        if y_lo < 0 < y_hi:
            p.setPen(QPen(fg, 1.6))
            p.drawLine(QPointF(rect.left(), py(0.0)), QPointF(rect.right(), py(0.0)))
        zero_y = py(0.0)
        for sign, run in split_by_sign(self._points):
            color = POS_COLOR if sign > 0 else NEG_COLOR if sign < 0 else NEUTRAL_COLOR
            run_px = [(px(x), py(y)) for x, y in run]
            p.setPen(QPen(color, 1.0))
            for x, y_base, y_curve in hatch_segments(run_px, zero_y, HATCH_SPACING, rect.left()):
                p.drawLine(QPointF(x, y_base), QPointF(x, y_curve))
            p.setPen(QPen(color, 2.4))
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in run_px]))
        p.restore()

        p.save()
        p.setClipRect(rect)
        guide = QColor(fg)
        guide.setAlpha(110)
        pen = QPen(guide, 1)
        pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        for x in self._guides:
            p.drawLine(QPointF(px(x), rect.top()), QPointF(px(x), rect.bottom()))
        p.restore()

        p.save()
        p.setClipRect(rect.adjusted(-8, -8, 8, 8))           # маркеры у края рамки не обрезаются
        p.setPen(QPen(fg, 1.2))
        p.setBrush(MARK_COLOR)
        for index, (x, y) in enumerate(self._marks):
            radius = 6.5 if index == self._hover else 4.5          # точка под курсором крупнее
            p.drawEllipse(QPointF(px(x), py(y)), radius, radius)
        p.restore()

        p.setPen(QPen(fg, 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(rect)
        for t in x_ticks:
            p.drawLine(QPointF(px(t), rect.bottom()), QPointF(px(t), rect.bottom() + 4))
            p.drawText(QRectF(px(t) - 40, rect.bottom() + 6, 80, 18), Qt.AlignmentFlag.AlignCenter,
                       format_number(t))
        for t in y_ticks:
            p.drawLine(QPointF(rect.left() - 4, py(t)), QPointF(rect.left(), py(t)))
            p.drawText(QRectF(2, py(t) - 9, rect.left() - 10, 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, format_number(t))

        font = p.font()
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(rect.left(), 6, rect.width(), 22),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._title)
        font.setBold(False)
        p.setFont(font)
        p.drawText(QRectF(rect.left() - 60, TOP - 24, 120, 18), Qt.AlignmentFlag.AlignCenter, self._y_label)
        p.drawText(QRectF(rect.left(), self.height() - 24, rect.width(), 20), Qt.AlignmentFlag.AlignCenter,
                   self._x_label)
        hint = QColor(fg)
        hint.setAlpha(140)
        p.setPen(QPen(hint))
        p.drawText(QRectF(rect.left(), 28, rect.width(), 18),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   f"масштаб ×{self.zoom:.1f} · колесо – масштаб, перетаскивание – сдвиг, "
                   f"двойной щелчок – сброс")
