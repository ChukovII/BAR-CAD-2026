"""Процессор: расчёт вектора перемещений Δ методом перемещений.

Система уравнений равновесия узлов: [A]{Δ} = {b}.
  [A] — глобальная матрица реакций (трёхдиагональная): вклад стержня p равен
        (E·A/L)·[[1, -1], [-1, 1]] в строки и столбцы узлов p и p+1;
  {b} — вектор нагрузок: узловые силы F_j плюс эквивалентные узловые нагрузки от
        погонной нагрузки q (по q·L/2 на каждый конец стержня).
Узлы с опорами имеют Δ = 0. Неизвестные Δ в остальных узлах находятся из уравнений
равновесия свободных узлов (строки и столбцы опорных узлов исключаются), а реакции опор
вычисляются по исключённым строкам: R = [A]{Δ} − {b}.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..core.diagnostics import Issue, diagnose, has_errors
from ..core.model import Project


class ProcessorError(Exception):
    """Расчёт невозможен; issues — замечания диагностики (если причина в данных)."""

    def __init__(self, message: str, issues: list[Issue] | None = None):
        super().__init__(message)
        self.issues = issues or []


@dataclass
class SolverResult:
    displacements: list[float]       # Δ_i, i = 1..n (по узлам)
    reactions: dict[int, float]      # узел с опорой -> реакция R (сила со стороны опоры)
    matrix: list[list[float]]        # глобальная матрица [A], n x n
    rhs: list[float]                 # вектор нагрузок {b}
    equilibrium_error: float         # относительная невязка равновесия: |ΣR + Σb| / Σ(|R| + |b|)


def assemble(project: Project) -> tuple[np.ndarray, np.ndarray]:
    """Собирает глобальную матрицу [A] и вектор нагрузок {b} (до учёта опор)."""
    n = project.n_nodes
    matrix = np.zeros((n, n))
    rhs = np.zeros(n)
    for p, bar in enumerate(project.bars):
        k = bar.modulus * bar.area / bar.length
        matrix[p, p] += k
        matrix[p, p + 1] -= k
        matrix[p + 1, p] -= k
        matrix[p + 1, p + 1] += k
        half = project.distributed.get(p + 1, 0.0) * bar.length / 2
        rhs[p] += half
        rhs[p + 1] += half
    for node, force in project.forces.items():
        rhs[node - 1] += force
    return matrix, rhs


def solve(project: Project) -> SolverResult:
    """Выполняет расчёт. Данные повторно проверяются диагностикой (файлу не доверяем)."""
    issues = diagnose(project)
    if has_errors(issues):
        errors = [i for i in issues if i.is_error]
        raise ProcessorError(f"В исходных данных есть ошибки (их число: {len(errors)}).", errors)

    matrix, rhs = assemble(project)
    n = len(rhs)
    fixed = sorted(node - 1 for node in project.supports)
    fixed_set = set(fixed)
    free = [i for i in range(n) if i not in fixed_set]

    delta = np.zeros(n)
    if free:
        try:
            delta[free] = np.linalg.solve(matrix[np.ix_(free, free)], rhs[free])
        except np.linalg.LinAlgError as exc:
            raise ProcessorError("Матрица жёсткости вырождена: расчёт невозможен.") from exc
        if not np.all(np.isfinite(delta)):
            raise ProcessorError("В результате расчёта получены нечисловые значения: "
                                 "проверьте исходные данные.")

    residual = matrix @ delta - rhs
    reactions = {i + 1: float(residual[i]) for i in fixed}
    scale = float(np.abs(rhs).sum() + sum(abs(r) for r in reactions.values()))
    imbalance = abs(float(sum(reactions.values()) + rhs.sum()))
    error = imbalance / scale if scale > 0 else 0.0

    return SolverResult(
        displacements=[float(x) for x in delta],
        reactions=reactions,
        matrix=[[float(x) for x in row] for row in matrix],
        rhs=[float(x) for x in rhs],
        equilibrium_error=error,
    )
