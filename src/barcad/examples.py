"""Встроенные тестовые задачи (меню «Файл → Примеры»).

Все задачи записаны в безразмерном виде: L = E = A = F = q = 1, а множители из условий
(3L, 2A, 26F, 9q ...) подставлены в числа. Поэтому ответы из PDF читаются как числа:
Δ = 12 означает 12·FL/EA, N = -18 означает -18F и так далее.
Эталон: перемещения узлов Δ и продольная сила N в начале и в конце каждого стержня.
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .core.model import Bar, Project
from .core.project_file import save_project

SIGMA = 1.0     # допускаемое напряжение: по указанию преподавателя во всех задачах [σ] = 1


@dataclass(frozen=True)
class Example:
    key: str
    project: Project
    displacements: list[float]
    axial_forces: list[list[float]]
    note: str = ""            # источник эталона, если это не PDF преподавателя

    @property
    def title(self) -> str:
        return self.project.title


def _bars(*pairs) -> list[Bar]:
    """pairs: (длина, площадь); E = 1, [σ] = SIGMA."""
    return [Bar(length=float(L), area=float(A), modulus=1.0, allowable=SIGMA) for L, A in pairs]


EXAMPLES: tuple[Example, ...] = (
    Example("simple_1", Project(title="Простая задача 1",
                                bars=_bars((1, 1)), supports={1}, forces={2: 1.0}),
            [0, 1], [[1, 1]]),
    Example("simple_2", Project(title="Простая задача 2",
                                bars=_bars((1, 1)), supports={2}, forces={1: 1.0}),
            [1, 0], [[-1, -1]]),
    Example("simple_3", Project(title="Простая задача 3",
                                bars=_bars((1, 1)), supports={1}, distributed={1: 1.0}),
            [0, 0.5], [[1, 0]]),
    Example("simple_4", Project(title="Простая задача 4",
                                bars=_bars((1, 1)), supports={1, 2}, distributed={1: 1.0}),
            [0, 0], [[0.5, -0.5]]),
    Example("simple_5", Project(title="Простая задача 5",
                                bars=_bars((1, 1), (1, 1)), supports={1, 3},
                                distributed={1: 1.0, 2: -1.0}),
            [0, 0, 0], [[0.5, -0.5], [-0.5, 0.5]]),
    Example("task_1", Project(title="Задача 1",
                              bars=_bars((3, 2), (2, 3)), supports={1, 3}, forces={2: 26.0}),
            [0, 12, 0], [[8, 8], [-18, -18]]),
    Example("task_2", Project(title="Задача 2",
                              bars=_bars((1, 3), (2, 2), (1, 1)), supports={1, 4},
                              forces={2: 3.0, 3: 1.0}),
            [0, 1, 1, 0], [[3, 3], [0, 0], [-1, -1]]),
    Example("task_3", Project(title="Задача 3",
                              bars=_bars((2, 1), (1, 2)), supports={1, 3},
                              forces={2: -4.0}, distributed={1: 1.0}),
            [0, -1.2, 0], [[0.4, -1.6], [2.4, 2.4]]),
    Example("task_4", Project(title="Задача 4",
                              bars=_bars((2, 2), (1, 1)), supports={1},
                              forces={2: -2.0}, distributed={2: 1.0}),
            [0, -1, -0.5], [[-1, -1], [1, 0]]),
    Example("task_5", Project(title="Задача 5",
                              bars=_bars((1, 1), (2, 2), (2, 2), (1, 1)), supports={1, 5},
                              forces={3: 1.0}, distributed={1: 1.0, 4: -1.0}),
            [0, 0.75, 1, 0.25, 0], [[1.25, 0.25], [0.25, 0.25], [-0.75, -0.75], [-0.75, 0.25]]),
    Example("task_6", Project(title="Задача 6",
                              bars=_bars((2, 2), (4, 1)), supports={1, 3},
                              distributed={1: 9.0, 2: -2.0}),
            [0, 4, 0], [[13, -5], [-5, 3]]),
    # Задача из контрольной работы (файл KR2.json). В материалах преподавателя ответа нет,
    # поэтому эталон получен точной арифметикой (дроби) отдельным расчётом.
    Example("kr_2", Project(title="Контрольная работа (KR2)",
                            bars=[Bar(3.0, 1.0, 1.0, 1.0), Bar(2.0, 3.0, 1.0, 1.0), Bar(3.0, 2.0, 1.0, 1.0)],
                            supports={1, 4}, forces={2: -3.0, 3: -3.0}, distributed={2: 2.0, 3: -3.0}),
            [0, float(Fraction(-375, 62)), float(Fraction(-417, 62)), 0],
            [[float(Fraction(-125, 62))] * 2,
             [float(Fraction(61, 62)), float(Fraction(-187, 62))],
             [float(Fraction(-1, 62)), float(Fraction(557, 62))]],
            "точная арифметика (дроби), не из PDF преподавателя"),
)


def get_example(key: str) -> Example:
    for example in EXAMPLES:
        if example.key == key:
            return example
    raise KeyError(f"Нет примера «{key}».")


def examples_dir() -> Path:
    """Временная папка, куда пример записывается перед открытием (как обычный файл проекта).
    Сохранить задачу в нужное место можно командой «Сохранить файл проекта как…»."""
    return Path(tempfile.gettempdir()) / "BarCAD" / "examples"


def write_example(key: str, directory: str | Path | None = None) -> Path:
    """Записывает пример как файл проекта (JSON) и возвращает путь к нему.

    Файл каждый раз создаётся заново: пример всегда открывается в исходном виде."""
    example = get_example(key)
    folder = Path(directory) if directory is not None else examples_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{example.key}.json"
    save_project(example.project, path)
    return path
