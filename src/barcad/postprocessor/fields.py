"""Постпроцессор: компоненты НДС по вектору перемещений Δ.

Для стержня p длиной L с жёсткостью EA, узловыми перемещениями U1 (узел p) и U2 (узел p+1)
и погонной нагрузкой q (локальная координата x от 0 до L, направление вдоль оси):
    N(x) = EA·(U2 − U1)/L + q·(L/2 − x)
    σ(x) = N(x)/A
    u(x) = U1 + (U2 − U1)·x/L + q·(L·x − x²)/(2·EA)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.calculator import node_coordinates
from ..core.model import Project

COMPONENTS = ("N", "sigma", "u")
COMPONENT_NAMES = {"N": "Продольная сила N", "sigma": "Нормальное напряжение σ",
                   "u": "Перемещение u"}
STRENGTH_TOLERANCE = 1e-12


@dataclass(frozen=True)
class SectionValues:
    bar: int
    x_local: float
    x_global: float
    n: float          # продольная сила N_x
    sigma: float      # нормальное напряжение σ_x
    u: float          # перемещение u_x

    def component(self, name: str) -> float:
        return {"N": self.n, "sigma": self.sigma, "u": self.u}[name]


def _check(project: Project, displacements) -> None:
    if len(displacements) != project.n_nodes:
        raise ValueError(f"Число перемещений ({len(displacements)}) не равно числу узлов "
                         f"({project.n_nodes}).")


def values_at(project: Project, displacements, bar_no: int, x: float) -> SectionValues:
    """Компоненты НДС в сечении стержня bar_no на расстоянии x от его начала."""
    _check(project, displacements)
    if not 1 <= bar_no <= project.n_bars:
        raise ValueError(f"Нет стержня {bar_no} (стержней: {project.n_bars}).")
    bar = project.bars[bar_no - 1]
    length = bar.length
    if not -1e-9 * length <= x <= length * (1 + 1e-9):
        raise ValueError(f"Координата x = {x:g} вне стержня (0 ≤ x ≤ {length:g}).")
    x = min(max(x, 0.0), length)
    ea = bar.modulus * bar.area
    u1, u2 = displacements[bar_no - 1], displacements[bar_no]
    q = project.distributed.get(bar_no, 0.0)
    n = ea * (u2 - u1) / length + q * (length / 2 - x)
    u = u1 + (u2 - u1) * x / length + q * (length * x - x * x) / (2 * ea)
    start = node_coordinates(project)[bar_no - 1]
    return SectionValues(bar_no, x, start + x, n, n / bar.area, u)


def sample_bar(project: Project, displacements, bar_no: int, points: int = 51) -> list[SectionValues]:
    """Значения в равноотстоящих сечениях стержня (для графиков)."""
    if points < 2:
        raise ValueError("Нужно хотя бы две точки.")
    length = project.bars[bar_no - 1].length
    return [values_at(project, displacements, bar_no, length * i / (points - 1))
            for i in range(points)]


MIN_STEP = 0.05             # самый мелкий шаг просмотра: 0.01 и меньше не нужны и засоряют таблицу
MAX_STEP_POINTS = 200       # не больше точек на один стержень при просмотре с заданным шагом


def min_step_for(length: float) -> float:
    """Наименьший допустимый шаг для стержня данной длины."""
    return max(MIN_STEP, length / (MAX_STEP_POINTS - 2))


def sample_bar_step(project: Project, displacements, bar_no: int, step: float) -> list[SectionValues]:
    """Значения в сечениях стержня с постоянным шагом step от его начала.

    Точки: x = 0, step, 2·step, … ; конец стержня (x = L) включается всегда, даже если шаг на
    длину не делится нацело (тогда последний интервал короче). Шаг не меньше MIN_STEP и не
    такой, чтобы на стержне вышло больше MAX_STEP_POINTS точек.
    """
    if not step > 0 or math.isinf(step):
        raise ValueError("Шаг должен быть положительным числом.")
    _check(project, displacements)
    if not 1 <= bar_no <= project.n_bars:
        raise ValueError(f"Нет стержня {bar_no} (стержней: {project.n_bars}).")
    length = project.bars[bar_no - 1].length
    smallest = min_step_for(length)
    if step < smallest * (1 - 1e-9):
        if smallest > MIN_STEP:
            raise ValueError(f"Шаг слишком мелкий: для стержня {bar_no} (L = {length:g}) он не меньше "
                             f"{smallest:.3g}, иначе точек больше {MAX_STEP_POINTS}.")
        raise ValueError(f"Шаг слишком мелкий: наименьший допустимый шаг {MIN_STEP:g}.")
    count = int(length / step * (1 + 1e-12) + 1e-9)       # сколько целых шагов укладывается
    xs = [min(i * step, length) for i in range(count + 1)]
    if length - xs[-1] > 1e-9 * length:                   # остаток до конца стержня
        xs.append(length)
    else:
        xs[-1] = length                                   # убрать накопленную погрешность
    return [values_at(project, displacements, bar_no, x) for x in xs]


def sections_at_global(project: Project, displacements, x_global: float) -> list[SectionValues]:
    """Сечение по глобальной координате. В узле между стержнями вернёт два значения
    (конец левого и начало правого стержня): там возможен скачок N из-за узловой силы."""
    _check(project, displacements)
    xs = node_coordinates(project)
    total = xs[-1]
    tol = 1e-9 * max(1.0, total)
    if not -tol <= x_global <= total + tol:
        raise ValueError(f"Координата X = {x_global:g} вне конструкции (0 ≤ X ≤ {total:g}).")
    found = []
    for p in range(1, project.n_bars + 1):
        left, right = xs[p - 1], xs[p]
        if left - tol <= x_global <= right + tol:
            found.append(values_at(project, displacements, p, min(max(x_global - left, 0.0),
                                                                  right - left)))
    return found


def epure_series(project: Project, displacements, component: str,
                 points: int = 41) -> list[list[tuple[float, float]]]:
    """Для каждого стержня список точек (x_глобальная, значение) для эпюры компоненты.
    N и σ линейны по x, а u линейна только без погонной нагрузки: там хватает двух точек."""
    if component not in COMPONENTS:
        raise ValueError(f"Неизвестная компонента: {component!r}.")
    series = []
    for p, bar in enumerate(project.bars, start=1):
        linear = component != "u" or project.distributed.get(p, 0.0) == 0
        sample = sample_bar(project, displacements, p, 2 if linear else points)
        series.append([(s.x_global, s.component(component)) for s in sample])
    return series


def component_range(project: Project, displacements, component: str,
                    points: int = 101) -> tuple[float, float]:
    """Наименьшее и наибольшее значение компоненты по всем стержням (общая шкала графиков)."""
    if component not in COMPONENTS:
        raise ValueError(f"Неизвестная компонента: {component!r}.")
    values = [s.component(component) for p in range(1, project.n_bars + 1)
              for s in sample_bar(project, displacements, p, points)]
    return min(values), max(values)


# --- анализ результатов ---------------------------------------------------------------
@dataclass(frozen=True)
class BarAnalysis:
    bar: int
    n_start: float
    n_end: float
    sigma_start: float
    sigma_end: float
    sigma_max: float          # наибольшее |σ| в стержне (достигается на конце)
    x_at_max: float           # где именно (локальная координата: 0 или L)
    allowable: float
    margin: float             # коэффициент запаса [σ]/|σ|max (inf, если σ = 0)
    ok: bool                  # |σ|max ≤ [σ]


@dataclass(frozen=True)
class Analysis:
    bars: list[BarAnalysis]
    all_ok: bool
    failing: list[int]        # номера стержней, не проходящих по прочности
    governing_bar: int        # стержень с наибольшим |σ|
    max_sigma: float
    max_sigma_x: float        # его глобальная координата
    min_margin: float
    max_u: float              # наибольшее |u|
    max_u_bar: int
    max_u_x: float            # его глобальная координата
    equilibrium_error: float


def analyze(project: Project, displacements, equilibrium_error: float = 0.0) -> Analysis:
    _check(project, displacements)
    xs = node_coordinates(project)
    bars: list[BarAnalysis] = []
    max_u, max_u_bar, max_u_x = 0.0, 1, 0.0
    for p, bar in enumerate(project.bars, start=1):
        a = values_at(project, displacements, p, 0.0)
        b = values_at(project, displacements, p, bar.length)
        sigma_max = max(abs(a.sigma), abs(b.sigma))
        x_at_max = 0.0 if abs(a.sigma) >= abs(b.sigma) else bar.length
        margin = math.inf if sigma_max == 0 else bar.allowable / sigma_max
        bars.append(BarAnalysis(p, a.n, b.n, a.sigma, b.sigma, sigma_max, x_at_max,
                                bar.allowable, margin,
                                sigma_max <= bar.allowable * (1 + STRENGTH_TOLERANCE)))
        # экстремум u внутри стержня находится там, где N(x) = 0
        candidates = [0.0, bar.length]
        q = project.distributed.get(p, 0.0)
        if q != 0:
            x_star = bar.length / 2 + bar.modulus * bar.area * (
                displacements[p] - displacements[p - 1]) / (q * bar.length)
            if 0 < x_star < bar.length:
                candidates.append(x_star)
        for x in candidates:
            value = abs(values_at(project, displacements, p, x).u)
            if value > max_u:
                max_u, max_u_bar, max_u_x = value, p, xs[p - 1] + x

    governing = max(bars, key=lambda item: item.sigma_max)
    failing = [item.bar for item in bars if not item.ok]
    return Analysis(
        bars=bars,
        all_ok=not failing,
        failing=failing,
        governing_bar=governing.bar,
        max_sigma=governing.sigma_max,
        max_sigma_x=xs[governing.bar - 1] + governing.x_at_max,
        min_margin=min(item.margin for item in bars),
        max_u=max_u,
        max_u_bar=max_u_bar,
        max_u_x=max_u_x,
        equilibrium_error=equilibrium_error,
    )
