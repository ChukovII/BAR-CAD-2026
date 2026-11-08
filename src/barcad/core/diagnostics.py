"""Формальная диагностика исходных данных (ППП «Диагностика»)."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .model import Project

ERROR = "error"
WARNING = "warning"

# Коды сообщений (удобно проверять в тестах и подсвечивать в интерфейсе)
NO_BARS = "NO_BARS"
BAD_NUMBER = "BAD_NUMBER"
NOT_POSITIVE = "NOT_POSITIVE"
FORCE_NODE_RANGE = "FORCE_NODE_RANGE"
DIST_BAR_RANGE = "DIST_BAR_RANGE"
SUPPORT_NODE_RANGE = "SUPPORT_NODE_RANGE"
NO_SUPPORTS = "NO_SUPPORTS"
NO_LOADS = "NO_LOADS"
FORCE_AT_SUPPORT = "FORCE_AT_SUPPORT"


@dataclass(frozen=True)
class Issue:
    severity: str   # ERROR или WARNING
    code: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.severity == ERROR

    def __str__(self) -> str:
        label = "ОШИБКА" if self.is_error else "Предупреждение"
        return f"{label}: {self.message}"


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_node(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def has_errors(issues: list[Issue]) -> bool:
    return any(i.is_error for i in issues)


def diagnose(project: Project) -> list[Issue]:
    """Проверяет данные и возвращает список замечаний (пустой — всё в порядке)."""
    issues: list[Issue] = []

    if not project.bars:
        return [Issue(ERROR, NO_BARS, "В конструкции нет ни одного стержня.")]

    n = project.n_nodes

    # --- стержни ---------------------------------------------------------
    positive_fields = [
        ("length", "длина L"),
        ("area", "площадь сечения A"),
        ("modulus", "модуль упругости E"),
        ("allowable", "допускаемое напряжение [σ]"),
    ]
    for i, bar in enumerate(project.bars, start=1):
        for attr, label in positive_fields:
            value = getattr(bar, attr)
            if not _is_number(value):
                issues.append(Issue(ERROR, BAD_NUMBER,
                                    f"Стержень {i}: {label} не является конечным числом."))
            elif value <= 0:
                issues.append(Issue(ERROR, NOT_POSITIVE,
                                    f"Стержень {i}: {label} должна быть положительной (задано {value})."))

    # --- узловые силы ----------------------------------------------------
    for node, f in project.forces.items():
        if not _is_node(node) or not 1 <= node <= n:
            issues.append(Issue(ERROR, FORCE_NODE_RANGE,
                                f"Сила приложена к несуществующему узлу {node!r} (допустимы узлы 1..{n})."))
        if not _is_number(f):
            issues.append(Issue(ERROR, BAD_NUMBER,
                                f"Узел {node!r}: сила F не является конечным числом."))

    # --- погонные нагрузки -----------------------------------------------
    for bar_no, q in project.distributed.items():
        if not _is_node(bar_no) or not 1 <= bar_no <= project.n_bars:
            issues.append(Issue(ERROR, DIST_BAR_RANGE,
                                f"Погонная нагрузка задана для несуществующего стержня {bar_no!r} "
                                f"(допустимы стержни 1..{project.n_bars})."))
        if not _is_number(q):
            issues.append(Issue(ERROR, BAD_NUMBER,
                                f"Стержень {bar_no!r}: погонная нагрузка q не является конечным числом."))

    # --- опоры -----------------------------------------------------------
    valid_supports = set()
    bad_support_found = False
    for node in project.supports:
        if not _is_node(node) or not 1 <= node <= n:
            bad_support_found = True
            issues.append(Issue(ERROR, SUPPORT_NODE_RANGE,
                                f"Опора задана в несуществующем узле {node!r} (допустимы узлы 1..{n})."))
        else:
            valid_supports.add(node)
    if not valid_supports:
        if bad_support_found:
            msg = "Нет ни одной корректной опоры: конструкция не закреплена."
        else:
            msg = ("Нет ни одной опоры: конструкция не закреплена, "
                   "задача не имеет единственного решения.")
        issues.append(Issue(ERROR, NO_SUPPORTS, msg))

    # --- предупреждения --------------------------------------------------
    for node, f in project.forces.items():
        if node in valid_supports and _is_number(f) and f != 0:
            issues.append(Issue(WARNING, FORCE_AT_SUPPORT,
                                f"Сила в узле {node} приложена к опоре и не вызовет перемещений "
                                f"(она целиком уйдёт в реакцию)."))

    has_force = any(_is_number(f) and f != 0 for f in project.forces.values())
    has_q = any(_is_number(q) and q != 0 for q in project.distributed.values())
    if not has_force and not has_q:
        issues.append(Issue(WARNING, NO_LOADS,
                            "Нагрузок нет: все перемещения и напряжения будут нулевыми."))

    return issues
