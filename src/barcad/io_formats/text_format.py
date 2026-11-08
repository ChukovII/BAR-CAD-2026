"""Временный текстовый формат исходных данных.

Пример:

    TITLE Ступенчатый стержень
    [BARS]         # L  A  E  [sigma]
    1.0  1e-4  2e11  1.6e8
    2.0  2e-4  2e11  1.6e8
    [SUPPORTS]     # номера узлов
    1
    [FORCES]       # узел  F
    3  1000
    [DISTRIBUTED]  # стержень  q
    2  500

Комментарий начинается с '#'. Десятичный разделитель — точка или запятая.
Для совместимости со старыми файлами в строке стержня допускается пятое число q:
ненулевое значение превращается в погонную нагрузку на этот стержень.
"""
from __future__ import annotations

from pathlib import Path

from ..core.model import Bar, Project
from .base import ProjectFormat

SECTIONS = {"BARS", "SUPPORTS", "FORCES", "DISTRIBUTED"}


class FormatError(ValueError):
    """Ошибка разбора файла; хранит номер строки."""

    def __init__(self, message: str, line: int | None = None):
        self.line = line
        prefix = f"Строка {line}: " if line is not None else ""
        super().__init__(prefix + message)


def _to_float(token: str, line: int) -> float:
    try:
        return float(token.replace(",", "."))
    except ValueError:
        raise FormatError(f"«{token}» не является числом.", line) from None


def _to_int(token: str, line: int) -> int:
    try:
        return int(token)
    except ValueError:
        raise FormatError(f"«{token}» не является целым номером.", line) from None


def parse(text: str) -> Project:
    project = Project()
    section: str | None = None

    for lineno, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()

        if stripped.upper() == "TITLE" or stripped.upper().startswith("TITLE "):
            project.title = stripped[5:].strip()
            continue

        line = stripped.split("#", 1)[0].strip()
        if not line:
            continue

        if line.startswith("["):
            if not line.endswith("]"):
                raise FormatError("Незакрытая скобка в названии раздела.", lineno)
            name = line[1:-1].strip().upper()
            if name not in SECTIONS:
                raise FormatError(f"Неизвестный раздел [{name}]. Допустимы: "
                                  f"{', '.join(sorted(SECTIONS))}.", lineno)
            section = name
            continue

        tokens = line.split()
        if section is None:
            raise FormatError("Данные вне раздела: сначала укажите [BARS], [SUPPORTS], "
                              "[FORCES] или [DISTRIBUTED].", lineno)

        if section == "BARS":
            if len(tokens) not in (4, 5):
                raise FormatError("В строке стержня нужно 4 числа: L A E [sigma].", lineno)
            values = [_to_float(t, lineno) for t in tokens]
            project.bars.append(Bar(*values[:4]))
            if len(values) == 5 and values[4] != 0:      # старый формат: q в строке стержня
                project.distributed[len(project.bars)] = values[4]
        elif section == "FORCES":
            if len(tokens) != 2:
                raise FormatError("В строке силы нужно 2 значения: номер узла и F.", lineno)
            node = _to_int(tokens[0], lineno)
            if node in project.forces:
                raise FormatError(f"Для узла {node} сила уже задана.", lineno)
            project.forces[node] = _to_float(tokens[1], lineno)
        elif section == "DISTRIBUTED":
            if len(tokens) != 2:
                raise FormatError("В строке погонной нагрузки нужно 2 значения: "
                                  "номер стержня и q.", lineno)
            bar = _to_int(tokens[0], lineno)
            if bar in project.distributed:
                raise FormatError(f"Для стержня {bar} погонная нагрузка уже задана.", lineno)
            project.distributed[bar] = _to_float(tokens[1], lineno)
        else:  # SUPPORTS
            for t in tokens:
                project.supports.add(_to_int(t, lineno))

    return project


def dumps(project: Project) -> str:
    lines: list[str] = []
    if project.title:
        lines.append(f"TITLE {project.title}")
    lines.append("[BARS]  # L  A  E  [sigma]")
    for b in project.bars:
        lines.append(" ".join(repr(float(v)) for v in (b.length, b.area, b.modulus, b.allowable)))
    lines.append("[SUPPORTS]  # узлы")
    if project.supports:
        lines.append(" ".join(str(n) for n in sorted(project.supports)))
    lines.append("[FORCES]  # узел  F")
    for node, f in sorted(project.forces.items()):
        lines.append(f"{node} {float(f)!r}")
    lines.append("[DISTRIBUTED]  # стержень  q")
    for bar, q in sorted(project.distributed.items()):
        lines.append(f"{bar} {float(q)!r}")
    return "\n".join(lines) + "\n"


class TextFormat(ProjectFormat):
    def read(self, path: str | Path) -> Project:
        # utf-8-sig спокойно читает файлы с BOM (например, из Блокнота)
        return parse(Path(path).read_text(encoding="utf-8-sig"))

    def write(self, project: Project, path: str | Path) -> None:
        Path(path).write_text(dumps(project), encoding="utf-8")
