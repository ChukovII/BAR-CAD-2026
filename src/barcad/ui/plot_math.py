"""Математика для графиков и эпюр (без Qt)."""
from __future__ import annotations

import math


def _sign(v: float) -> int:
    return (v > 0) - (v < 0)


def split_by_sign(points: list[tuple[float, float]]) -> list[tuple[int, list[tuple[float, float]]]]:
    """Делит ломаную на участки одного знака (для раскраски эпюры).

    В точках пересечения нуля добавляются точки (x, 0), поэтому каждый участок опирается
    на базовую линию. Возвращает список (знак, точки); знак 0 — участок целиком нулевой.
    """
    runs: list[tuple[int, list[tuple[float, float]]]] = []
    current: list[tuple[float, float]] = []
    current_sign = 0
    previous: tuple[float, float] | None = None
    for point in points:
        x, v = point
        s = _sign(v)
        if previous is not None:
            px, pv = previous
            ps = _sign(pv)
            if ps != 0 and s != 0 and ps != s:                    # пересечение нуля между точками
                xc = px + pv / (pv - v) * (x - px)
                current.append((xc, 0.0))
                runs.append((current_sign, current))
                current = [(xc, 0.0)]
                current_sign = s
            elif ps == 0 and s != 0 and current_sign != 0 and s != current_sign:
                runs.append((current_sign, current))              # прошли ровно через ноль
                current = [previous]
                current_sign = s
        if current_sign == 0 and s != 0:
            current_sign = s
        current.append(point)
        previous = point
    runs.append((current_sign, current))
    return runs


def nice_ticks(lo: float, hi: float, target: int = 6) -> list[float]:
    """«Красивые» отметки оси в диапазоне [lo, hi] (шаг 1, 2, 2.5, 5 · 10^k)."""
    if hi < lo:
        lo, hi = hi, lo
    if hi == lo or not (math.isfinite(lo) and math.isfinite(hi)):
        return [lo]
    raw = (hi - lo) / max(target - 1, 1)
    magnitude = 10 ** math.floor(math.log10(raw))
    step = 10 * magnitude
    for factor in (1, 2, 2.5, 5, 10):
        if factor * magnitude >= raw:
            step = factor * magnitude
            break
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    return [round(k * step, 12) + 0.0 for k in range(first, last + 1)]
