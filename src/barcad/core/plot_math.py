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


def nice_step(lo: float, hi: float, target: int = 6) -> float:
    """«Красивый» шаг отметок (1, 2, 2.5, 5 · 10^k) для диапазона [lo, hi]."""
    raw = (hi - lo) / max(target - 1, 1)
    magnitude = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 2.5, 5, 10):
        if factor * magnitude >= raw:
            return factor * magnitude
    return 10 * magnitude


def nice_ticks(lo: float, hi: float, target: int = 6) -> list[float]:
    """«Красивые» отметки оси в диапазоне [lo, hi]."""
    if hi < lo:
        lo, hi = hi, lo
    if hi == lo or not (math.isfinite(lo) and math.isfinite(hi)):
        return [lo]
    step = nice_step(lo, hi, target)
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    return [round(k * step, 12) + 0.0 for k in range(first, last + 1)]


def nice_bounds(lo: float, hi: float, target: int = 6) -> tuple[float, float]:
    """Границы оси, кратные «красивому» шагу, с обязательным включением нуля.
    Верх оси выше максимума не более чем на один шаг, и ось заканчивается на отметке."""
    lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi - lo < 1e-300:
        return -1.0, 1.0
    step = nice_step(lo, hi, target)
    return (math.floor(lo / step + 1e-9) * step + 0.0, math.ceil(hi / step - 1e-9) * step + 0.0)


def clamp_window(lo: float, hi: float, full_lo: float, full_hi: float) -> tuple[float, float]:
    """Сдвигает окно [lo, hi] так, чтобы оно не выходило за [full_lo, full_hi]."""
    width = hi - lo
    if width >= full_hi - full_lo:
        return full_lo, full_hi
    if lo < full_lo:
        lo, hi = full_lo, full_lo + width
    if hi > full_hi:
        lo, hi = full_hi - width, full_hi
    return lo, hi


def zoom_range(lo: float, hi: float, anchor: float, factor: float, full_lo: float, full_hi: float,
               max_zoom: float) -> tuple[float, float]:
    """Новое окно оси при масштабировании колёсиком: точка anchor остаётся на месте.

    factor > 1 приближает, factor < 1 отдаляет. Окно не шире полного диапазона и не уже
    1/max_zoom от него (ограничитель масштаба).
    """
    full = full_hi - full_lo
    if full <= 0 or factor <= 0 or hi <= lo:
        return lo, hi
    width = min(max((hi - lo) / factor, full / max_zoom), full)
    t = (anchor - lo) / (hi - lo)
    new_lo = anchor - t * width
    return clamp_window(new_lo, new_lo + width, full_lo, full_hi)


def pan_range(lo: float, hi: float, shift: float, full_lo: float, full_hi: float) -> tuple[float, float]:
    """Сдвиг окна оси (перетаскивание) в пределах полного диапазона."""
    return clamp_window(lo + shift, hi + shift, full_lo, full_hi)


def _interpolate(run_px: list[tuple[float, float]], x: float) -> float:
    """Значение ломаной (x по возрастанию) в точке x."""
    for (x0, y0), (x1, y1) in zip(run_px, run_px[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return run_px[-1][1] if x > run_px[-1][0] else run_px[0][1]


def hatch_segments(run_px: list[tuple[float, float]], base_y: float, spacing: float,
                   origin: float = 0.0) -> list[tuple[float, float, float]]:
    """Вертикальная штриховка участка эпюры.

    run_px — точки кривой в пикселях (x по возрастанию), base_y — линия нуля. Штрихи стоят
    в точках origin + k·spacing (общая сетка для всех участков), возвращаются тройки
    (x, y_базовой_линии, y_кривой). Штрихи нулевой длины пропускаются.
    """
    if len(run_px) < 2 or spacing <= 0:
        return []
    x_min, x_max = run_px[0][0], run_px[-1][0]
    if x_max - x_min < 1e-9:
        return []
    segments = []
    k = math.ceil((x_min - origin) / spacing - 1e-9)
    while True:
        x = origin + k * spacing
        if x > x_max + 1e-9:
            break
        y = _interpolate(run_px, x)
        if abs(y - base_y) > 0.5:
            segments.append((x, base_y, y))
        k += 1
    return segments
