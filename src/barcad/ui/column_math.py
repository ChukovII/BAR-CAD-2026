"""Расчёт ширины столбцов таблицы без Qt (проверяется тестами)."""
from __future__ import annotations


def equal_widths(available: int, minimums: list[int]) -> list[int]:
    """Ширины столбцов: поровну, но не меньше минимума каждого (чтобы заголовки и числа
    читались целиком). Столбцы, которым поровну не хватает, получают свой минимум, остальные
    делят остаток поровну. Если места не хватает даже на минимумы, будет горизонтальная
    прокрутка. Сумма равна available, пока минимумы помещаются."""
    count = len(minimums)
    if count == 0:
        return []
    fixed: dict[int, int] = {}
    remaining = max(0, int(available))
    free = list(range(count))
    while free:
        share = remaining / len(free)
        tight = [i for i in free if minimums[i] > share]
        if not tight:
            break
        for i in tight:
            fixed[i] = minimums[i]
            remaining -= minimums[i]
        free = [i for i in free if i not in fixed]
    widths = [0] * count
    for i, width in fixed.items():
        widths[i] = width
    if free:
        base, extra = divmod(max(0, remaining), len(free))
        for k, i in enumerate(free):
            widths[i] = base + (1 if k < extra else 0)
    return widths
