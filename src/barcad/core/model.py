"""Модель данных проекта.

Конструкция — цепочка стержней, соединённых последовательно вдоль общей оси.
Поэтому узлов всегда на один больше, чем стержней, и номера узлов задаются
порядком стержней: стержень p (p = 1..n-1) соединяет узлы p и p+1.
Нумерация узлов и стержней — с единицы, как в формулах метода перемещений.

Конструкция (стержни, опоры) и нагрузки (узловые силы, погонные нагрузки)
хранятся раздельно, как и в исходных данных САПР.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Bar:
    """Один стержень (характеристики конструкции)."""

    length: float      # L_i — длина
    area: float        # A_i — площадь поперечного сечения
    modulus: float     # E_i — модуль упругости
    allowable: float   # [σ_i] — допускаемое напряжение


@dataclass
class Project:
    """Исходные данные задачи (внешнее представление препроцессора)."""

    bars: list[Bar] = field(default_factory=list)
    supports: set[int] = field(default_factory=set)             # узлы с жёсткой опорой
    forces: dict[int, float] = field(default_factory=dict)      # номер узла -> F_j
    distributed: dict[int, float] = field(default_factory=dict)  # номер стержня -> q_i
    title: str = ""

    @property
    def n_bars(self) -> int:
        return len(self.bars)

    @property
    def n_nodes(self) -> int:
        """Число глобальных узлов (0, если стержней нет)."""
        return len(self.bars) + 1 if self.bars else 0
