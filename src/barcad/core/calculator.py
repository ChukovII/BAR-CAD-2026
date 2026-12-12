"""Вспомогательные расчёты, подготовкой исходных данных"""
from __future__ import annotations

from .model import Bar, Project


def bar_stiffness(bar: Bar) -> float:
    return bar.modulus * bar.area / bar.length


def total_length(project: Project) -> float:
    return sum(b.length for b in project.bars)


def node_coordinates(project: Project) -> list[float]:
    if not project.bars:
        return []
    xs = [0.0]
    for bar in project.bars:
        xs.append(xs[-1] + bar.length)
    return xs
