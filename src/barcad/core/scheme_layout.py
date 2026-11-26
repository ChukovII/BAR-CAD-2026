"""Раскладка расчётной схемы (без Qt): положения узлов и толщины стержней."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .calculator import node_coordinates
from .model import Project

MIN_FRACTION = 0.06   # минимальная доля длины схемы, отводимая одному стержню
MIN_THICKNESS = 0.4   # относительная толщина самого тонкого стержня


@dataclass
class SchemeLayout:
    node_pos: list[float]   # положение каждого узла: от 0 (левый) до 1 (правый)
    thickness: list[float]  # относительная толщина каждого стержня: MIN_THICKNESS..1
    distorted: bool         # True, если короткие стержни пришлось увеличить


def _positive(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def compute_layout(project: Project) -> SchemeLayout | None:
    """None — если схему нарисовать нельзя (нет стержней или длины некорректны)."""
    bars = project.bars
    if not bars or not all(_positive(b.length) for b in bars):
        return None

    total = sum(b.length for b in bars)
    raw = [b.length / total for b in bars]
    adjusted = [max(r, MIN_FRACTION) for r in raw]
    s = sum(adjusted)
    fractions = [a / s for a in adjusted]
    distorted = any(abs(f - r) > 1e-9 for f, r in zip(fractions, raw))

    node_pos = [0.0]
    for f in fractions:
        node_pos.append(node_pos[-1] + f)
    node_pos[-1] = 1.0

    areas = [b.area for b in bars if _positive(b.area)]
    a_max = max(areas) if areas else None
    thickness = []
    for b in bars:
        if a_max is not None and _positive(b.area):
            thickness.append(MIN_THICKNESS + (1 - MIN_THICKNESS) * math.sqrt(b.area / a_max))
        else:
            thickness.append(0.7)

    return SchemeLayout(node_pos=node_pos, thickness=thickness, distorted=distorted)


def map_x(project: Project, layout: SchemeLayout, bar_no: int, x_global: float,
          xs: list[float] | None = None) -> float:
    """Глобальная координата точки стержня bar_no -> положение на схеме (доля от 0 до 1).

    Учитывает раскладку (укороченные стержни растянуты), поэтому эпюры совпадают со схемой.
    """
    if xs is None:
        xs = node_coordinates(project)
    length = project.bars[bar_no - 1].length
    t = min(max((x_global - xs[bar_no - 1]) / length, 0.0), 1.0)
    left, right = layout.node_pos[bar_no - 1], layout.node_pos[bar_no]
    return left + t * (right - left)
