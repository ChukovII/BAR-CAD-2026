"""Модель данных проекта

Конструкция – цепочка стержней, соединённых последовательно вдоль общей оси.
Поэтому узлов всегда на один больше, чем стержней, и номера узлов задаются
порядком стержней: стержень p (p = 1..n-1) соединяет узлы p и p+1.
Нумерация узлов и стержней с единицы.

Конструкция и нагрузки хранятся раздельно.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Bar:
    # Один стержень

    length: float      # длина
    area: float        # площадь поперечного сечения
    modulus: float     # модуль упругости
    allowable: float   # допускаемое напряжение


@dataclass
class Project:
    """Исходные данные задачи"""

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
        return len(self.bars) + 1 if self.bars else 0
