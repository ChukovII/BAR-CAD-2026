"""Разделитель с тонкой линией: двигается мышью, но выглядит как аккуратная черта с точками."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSplitter, QSplitterHandle

from ..theme import tokens as T

LINE_COLOR = QColor(T.BORDER_STRONG)
GRIP_COLOR = QColor(T.TEXT3)
HANDLE_WIDTH = 9


class _Handle(QSplitterHandle):
    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.rect())
            horizontal = self.orientation() == Qt.Orientation.Horizontal   # блоки стоят рядом
            if horizontal:
                x = rect.center().x()
                painter.fillRect(QRectF(x - 0.5, rect.top() + 2, 1.0, rect.height() - 4), LINE_COLOR)
            else:
                y = rect.center().y()
                painter.fillRect(QRectF(rect.left() + 2, y - 0.5, rect.width() - 4, 1.0), LINE_COLOR)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(GRIP_COLOR)
            cx, cy = rect.center().x(), rect.center().y()
            for k in (-6, 0, 6):                     # три точки посередине — «ручка»
                dx, dy = (0, k) if horizontal else (k, 0)
                painter.drawEllipse(QRectF(cx + dx - 1.5, cy + dy - 1.5, 3.0, 3.0))
        finally:
            painter.end()


class ThinSplitter(QSplitter):
    """QSplitter с тонкой линией вместо стандартного разделителя. Блоки не схлопываются:
    предел сжатия задаётся минимальными размерами самих блоков."""

    def __init__(self, orientation: Qt.Orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(HANDLE_WIDTH)
        self.setChildrenCollapsible(False)

    def createHandle(self) -> QSplitterHandle:
        return _Handle(self.orientation(), self)
