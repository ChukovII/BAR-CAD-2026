"""Редактирование цепочки стержней с согласованной перенумерацией узлов и нагрузок.

Функции не меняют переданный Project, а возвращают новый.

Правила
-------
Удаление стержня p: сам стержень и его погонная нагрузка удаляются, узлы p и p+1
сливаются в один (узел p), все последующие узлы и стержни сдвигаются на единицу.
Силы слившихся узлов складываются, опора есть в объединённом узле, если она была
хотя бы в одном из двух.

Перемещение стержня: вместе со стержнем едут его погонная нагрузка и силы в его левом
узле (последний узел цепочки остаётся последним и сохраняет свою силу).
Опоры привязаны к месту (номерам узлов) и не перемещаются.
"""
from __future__ import annotations

from dataclasses import replace

from .model import Bar, Project


def _copy_bars(bars: list[Bar]) -> list[Bar]:
    return [replace(b) for b in bars]


def _nonzero(x) -> bool:
    return x != 0


def delete_bar(project: Project, number: int) -> tuple[Project, list[str]]:
    """Удаляет стержень с номером number (с единицы). Возвращает проект и замечания."""
    m = project.n_bars
    if not 1 <= number <= m:
        raise ValueError(f"Нет стержня {number} (в конструкции стержней: {m}).")

    notes: list[str] = []
    if m == 1:
        return (Project(title=project.title),
                ["Удалён единственный стержень: нагрузки и опоры тоже очищены."])

    def node_map(k: int) -> int:
        return k if k <= number else k - 1

    bars = _copy_bars(project.bars)
    del bars[number - 1]

    forces: dict[int, float] = {}
    for node, value in project.forces.items():
        target = node_map(node)
        forces[target] = forces.get(target, 0.0) + value
    left, right = project.forces.get(number), project.forces.get(number + 1)
    if left is not None and right is not None and _nonzero(left) and _nonzero(right):
        notes.append(f"Узлы {number} и {number + 1} объединены, силы в них сложены "
                     f"(получилось {forces[number]:g}).")

    supports = {node_map(node) for node in project.supports}

    distributed: dict[int, float] = {}
    for bar_no, q in project.distributed.items():
        if bar_no == number:
            if _nonzero(q):
                notes.append(f"Погонная нагрузка стержня {number} удалена вместе со стержнем.")
        elif bar_no > number:
            distributed[bar_no - 1] = q
        else:
            distributed[bar_no] = q

    return (Project(bars=bars, supports=supports, forces=forces,
                    distributed=distributed, title=project.title), notes)


def delete_bars(project: Project, numbers) -> tuple[Project, list[str]]:
    """Удаляет несколько стержней (номера — по исходной нумерации)."""
    notes: list[str] = []
    for number in sorted(set(numbers), reverse=True):   # с конца: младшие номера не сдвигаются
        project, new_notes = delete_bar(project, number)
        notes.extend(new_notes)
    return project, notes


def move_bar(project: Project, number: int, new_number: int) -> Project:
    """Переставляет стержень number на место new_number (оба — с единицы)."""
    m = project.n_bars
    for value in (number, new_number):
        if not 1 <= value <= m:
            raise ValueError(f"Нет места {value} (в конструкции стержней: {m}).")

    order = list(range(1, m + 1))
    order.remove(number)
    order.insert(new_number - 1, number)
    bar_map = {old: position + 1 for position, old in enumerate(order)}
    node_map = dict(bar_map)
    node_map[m + 1] = m + 1                 # последний узел остаётся на месте

    return Project(
        bars=[replace(project.bars[old - 1]) for old in order],
        supports=set(project.supports),
        forces={node_map.get(k, k): f for k, f in project.forces.items()},
        distributed={bar_map.get(b, b): q for b, q in project.distributed.items()},
        title=project.title,
    )
