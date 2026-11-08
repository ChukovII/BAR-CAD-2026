"""Вспомогательные расчёты, связанные с подготовкой исходных данных (КАЛЬКУЛЯТОР)."""
from __future__ import annotations

from .model import Bar, Project


def bar_stiffness(bar: Bar) -> float:
    """Осевая жёсткость стержня EA/L (длина должна быть положительной)."""
    return bar.modulus * bar.area / bar.length


def total_length(project: Project) -> float:
    return sum(b.length for b in project.bars)


def node_coordinates(project: Project) -> list[float]:
    """Координаты узлов вдоль оси: x[0] — узел 1, x[1] — узел 2 и т.д."""
    if not project.bars:
        return []
    xs = [0.0]
    for bar in project.bars:
        xs.append(xs[-1] + bar.length)
    return xs
