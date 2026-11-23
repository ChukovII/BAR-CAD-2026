"""Преобразование между содержимым таблиц интерфейса и Project.

Модуль не зависит от Qt, поэтому его можно проверять обычными тестами.
Таблицы дают списки строк (как их ввёл пользователь); здесь они разбираются
в числа, а все проблемы ввода собираются в список замечаний.
"""
from __future__ import annotations

import math

from ..core.diagnostics import ERROR, Issue
from ..core.model import Bar, Project

BAD_CELL = "BAD_CELL"
DUPLICATE_LOAD = "DUPLICATE_LOAD"

LOAD_FORCE = "Сила в узле"
LOAD_DISTRIBUTED = "Погонная нагрузка"
LOAD_TYPES = [LOAD_FORCE, LOAD_DISTRIBUTED]

BAR_COLUMNS = ["L", "A", "E", "[σ]"]
LOAD_COLUMNS = ["Тип нагрузки", "Узел / стержень", "Значение"]
SUPPORT_COLUMNS = ["Узел"]


def format_number(x) -> str:
    """Короткая запись числа: 0.5, 5000, но 2e11, 1.6e8, 1e-4 для очень больших и малых.

    Не числа (например, null или текст из повреждённого файла проекта) не вызывают ошибки:
    пустое значение даёт пустую ячейку, остальное выводится как есть, а ошибку покажет
    диагностика.
    """
    if x is None:
        return ""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return str(x)
    if x == 0:
        return "0"
    if not math.isfinite(x):
        return str(x)
    if 1e-3 <= abs(x) < 1e5:
        return f"{x:.12g}"
    mantissa, exponent = f"{x:.12e}".split("e")
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{int(exponent)}"


def parse_number(text: str) -> float | None:
    """Число из текста (допускается запятая); None — если это не конечное число."""
    t = text.strip().replace(",", ".")
    if not t:
        return None
    try:
        value = float(t)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_node(text: str) -> int | None:
    """Целый номер (узла или стержня); None — если в тексте не целое число."""
    value = parse_number(text)
    if value is None or not value.is_integer():
        return None
    return int(value)


def _describe(cell: str) -> str:
    return "не заполнено" if not cell else f"«{cell}» не является числом"


def build_project(title: str, bar_rows, load_rows, support_rows) -> tuple[Project, list[Issue]]:
    """Собирает Project из строк таблиц и возвращает ещё и ошибки ввода.

    Полностью пустые строки пропускаются. Некорректное числовое поле стержня
    превращается в NaN (чтобы схема не ломалась), а в список замечаний попадает
    сообщение с номером строки таблицы. Строка нагрузок считается пустой, если
    в ней не заполнены номер и значение (тип выбран всегда).
    """
    issues: list[Issue] = []
    project = Project(title=title.strip())

    # --- стержни ---
    for i, row in enumerate(bar_rows, start=1):
        cells = [c.strip() for c in (list(row) + [""] * len(BAR_COLUMNS))[:len(BAR_COLUMNS)]]
        if not any(cells):
            continue
        values: list[float] = []
        for name, cell in zip(BAR_COLUMNS, cells):
            value = parse_number(cell)
            if value is None:
                issues.append(Issue(ERROR, BAD_CELL,
                                    f"Стержни, строка {i}: поле {name} — {_describe(cell)}."))
                value = math.nan
            values.append(value)
        project.bars.append(Bar(*values))

    # --- нагрузки ---
    for i, row in enumerate(load_rows, start=1):
        kind, target_text, value_text = [c.strip() for c in (list(row) + ["", "", ""])[:3]]
        if not target_text and not value_text:
            continue
        if kind not in LOAD_TYPES:
            issues.append(Issue(ERROR, BAD_CELL,
                                f"Нагрузки, строка {i}: неизвестный тип нагрузки «{kind}»."))
            continue
        is_force = kind == LOAD_FORCE
        what = "номер узла" if is_force else "номер стержня"
        number = parse_node(target_text)
        value = parse_number(value_text)
        ok = True
        if number is None:
            issues.append(Issue(ERROR, BAD_CELL,
                                f"Нагрузки, строка {i}: {what} — {_describe(target_text)} "
                                f"(нужно целое число)."))
            ok = False
        if value is None:
            issues.append(Issue(ERROR, BAD_CELL,
                                f"Нагрузки, строка {i}: значение — {_describe(value_text)}."))
            ok = False
        if not ok:
            continue
        target = project.forces if is_force else project.distributed
        if number in target:
            owner = f"для узла {number} сила" if is_force else f"для стержня {number} погонная нагрузка"
            issues.append(Issue(ERROR, DUPLICATE_LOAD,
                                f"Нагрузки, строка {i}: {owner} уже задана выше."))
        else:
            target[number] = value

    # --- опоры ---
    for i, row in enumerate(support_rows, start=1):
        cell = (list(row) + [""])[0].strip()
        if not cell:
            continue
        node = parse_node(cell)
        if node is None:
            issues.append(Issue(ERROR, BAD_CELL,
                                f"Опоры, строка {i}: номер узла — {_describe(cell)} "
                                f"(нужно целое число)."))
        else:
            project.supports.add(node)

    return project, issues


def project_rows(project: Project):
    """Содержимое таблиц (строки) по Project: (стержни, нагрузки, опоры)."""
    bar_rows = [[format_number(v) for v in (b.length, b.area, b.modulus, b.allowable)]
                for b in project.bars]
    load_rows = ([[LOAD_FORCE, str(node), format_number(f)]
                  for node, f in sorted(project.forces.items())]
                 + [[LOAD_DISTRIBUTED, str(bar), format_number(q)]
                    for bar, q in sorted(project.distributed.items())])
    support_rows = [[str(n)] for n in sorted(project.supports)]
    return bar_rows, load_rows, support_rows


def bar_numbers_for_rows(bar_rows, row_indices) -> set[int]:
    """Номера стержней (с единицы) для выбранных строк таблицы стержней.

    Пустые строки в нумерации не участвуют (так же, как в build_project).
    """
    wanted = set(row_indices)
    numbers: set[int] = set()
    count = 0
    for i, row in enumerate(bar_rows):
        if any(str(cell).strip() for cell in row):
            count += 1
            if i in wanted:
                numbers.add(count)
    return numbers
