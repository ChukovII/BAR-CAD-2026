"""Наглядный вид перемещений узлов: исходное и деформированное положение конструкции."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QWidget

from ...core.model import Project
from ...core.scheme_layout import compute_layout
from ..forms import format_number
from .scheme_view import BAR_COLOR, FORCE_COLOR, SchemeView, draw_support

SIDE = 90
BAR_H = 26.0
MAX_SHIFT_PX = 90.0       # наибольшее смещение узла на рисунке
SHIFT_FRACTION = 0.4      # и не больше этой доли самого короткого стержня


class DisplacementView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 270)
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
        d = self._displacements
        if project is None or layout is None or len(d) != project.n_nodes:
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "Расчёт ещё не выполнен")
            return
        plot_w = self.width() - 2 * SIDE
        if plot_w < 100:
            return

        n = len(d)
        node_x = [SIDE + pos * plot_w for pos in layout.node_pos]
        min_bar = min(node_x[i + 1] - node_x[i] for i in range(n - 1))
        max_abs = max(abs(v) for v in d)
        scale = 0.0 if max_abs == 0 else min(SHIFT_FRACTION * min_bar, MAX_SHIFT_PX) / max_abs
        shifted = [x + v * scale for x, v in zip(node_x, d)]

        y_orig, y_def = 58.0, 148.0
        gray = QColor(fg)
        gray.setAlpha(150)

        # подписи строк
        metrics = p.fontMetrics()
        for y_row, caption in ((y_orig, "Исходное положение"),
                               (y_def, "Деформированное положение (перемещения увеличены)")):
            box = QRectF(node_x[0] + 18, y_row - BAR_H / 2 - 28, metrics.horizontalAdvance(caption) + 10, 18)
            p.fillRect(box, bg)                    # подложка скрывает линии связи под текстом
            p.setPen(QPen(gray))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, caption)

        # исходное положение: контуры стержней и опоры
        p.setPen(QPen(gray, 1.4, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(n - 1):
            p.drawRect(QRectF(node_x[i], y_orig - BAR_H / 2, node_x[i + 1] - node_x[i], BAR_H))

        # соединительные линии от исходных узлов к смещённым
        p.setPen(QPen(gray, 1, Qt.PenStyle.DotLine))
        for k in range(n):
            p.drawLine(QPointF(node_x[k], y_orig + BAR_H / 2), QPointF(shifted[k], y_def - BAR_H / 2))

        # деформированное положение
        p.setPen(QPen(fg, 1.5))
        p.setBrush(QBrush(BAR_COLOR))
        for i in range(n - 1):
            left, right = min(shifted[i], shifted[i + 1]), max(shifted[i], shifted[i + 1])
            p.drawRect(QRectF(left, y_def - BAR_H / 2, right - left, BAR_H))

        # опоры в обоих положениях
        for node in sorted(project.supports):
            if isinstance(node, int) and 1 <= node <= n:
                side = 1 if (node == n and n > 1) else -1
                draw_support(p, fg, node_x[node - 1], y_orig, side, BAR_H)
                draw_support(p, fg, shifted[node - 1], y_def, side, BAR_H)

        # номера узлов под исходным положением
        p.setBrush(QBrush(bg))
        p.setPen(QPen(fg, 1.2))
        for k in range(n):
            box = QRectF(node_x[k] - 10, y_orig + BAR_H / 2 + 14, 20, 20)
            p.drawRect(box)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(k + 1))

        # стрелки и подписи перемещений под деформированным положением
        y_arrow = y_def + BAR_H / 2 + 26
        for k in range(n):
            if abs(shifted[k] - node_x[k]) >= 4:
                SchemeView._draw_arrow(p, node_x[k], y_arrow, shifted[k], y_arrow, FORCE_COLOR, 2.0, 7)
            text = f"Δ{k + 1} = {format_number(d[k])}"
            metrics = p.fontMetrics()
            tw = metrics.horizontalAdvance(text) + 6
            y_text = y_arrow + 18 + (k % 2) * 16
            box = QRectF(min(max(shifted[k] - tw / 2, 2.0), self.width() - tw - 2.0), y_text - 8, tw, 16)
            p.fillRect(box, bg)
            p.setPen(QPen(FORCE_COLOR if d[k] != 0 else gray))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

        p.setPen(QPen(gray))
        total = sum(b.length for b in project.bars)
        if max_abs == 0:
            note = "Все перемещения равны нулю."
        else:
            factor = scale * total / plot_w
            note = f"Масштаб перемещений увеличен примерно в {factor:.3g} раз(а) относительно длин стержней."
        p.drawText(QRectF(8, self.height() - 24, self.width() - 16, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, note)
