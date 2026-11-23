"""Файл проекта: сохранение и загрузка Project в JSON."""
from __future__ import annotations

import json
from pathlib import Path

from .model import Bar, Project

FORMAT_VERSION = 2          # версия 1 хранила q внутри стержня; при чтении переносится
SUPPORTED_VERSIONS = (1, 2)


class ProjectFileError(ValueError):
    """Файл проекта повреждён или имеет неверную структуру."""


def to_dict(project: Project) -> dict:
    return {
        "version": FORMAT_VERSION,
        "title": project.title,
        "bars": [
            {"length": b.length, "area": b.area, "modulus": b.modulus,
             "allowable": b.allowable}
            for b in project.bars
        ],
        "supports": sorted(project.supports),
        "forces": {str(k): v for k, v in sorted(project.forces.items())},
        "distributed": {str(k): v for k, v in sorted(project.distributed.items())},
    }


def _to_int(raw, section: str) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ProjectFileError(
            f"В разделе «{section}» значение «{raw}» не является целым номером.") from None


def _load_mapping(value, section: str) -> dict[int, object]:
    if not isinstance(value, dict):
        raise ProjectFileError(f"Раздел «{section}» должен быть объектом вида {{номер: значение}}.")
    return {_to_int(k, section): v for k, v in value.items()}


def from_dict(data: dict) -> Project:
    """Строит Project. Некорректные *значения* (null, текст, NaN) не мешают открытию:
    их покажет диагностика. Ошибкой считается только нарушенная структура файла."""
    version = data.get("version")
    if version not in SUPPORTED_VERSIONS:
        raise ProjectFileError(f"Неподдерживаемая версия файла проекта: {version!r}.")

    raw_bars = data.get("bars")
    if not isinstance(raw_bars, list):
        raise ProjectFileError("В файле нет списка стержней («bars»).")
    bars = []
    for i, raw in enumerate(raw_bars, start=1):
        if not isinstance(raw, dict):
            raise ProjectFileError(f"Описание стержня {i} должно быть объектом.")
        try:
            bars.append(Bar(length=raw["length"], area=raw["area"], modulus=raw["modulus"],
                            allowable=raw["allowable"]))
        except KeyError as exc:
            raise ProjectFileError(f"У стержня {i} нет поля {exc.args[0]!r}.") from None

    forces = _load_mapping(data.get("forces", {}), "forces")
    raw_supports = data.get("supports", [])
    if not isinstance(raw_supports, list):
        raise ProjectFileError("Раздел «supports» должен быть списком номеров узлов.")
    supports = {_to_int(s, "supports") for s in raw_supports}

    if version == 1:
        distributed = {i: raw["q"] for i, raw in enumerate(raw_bars, start=1)
                       if raw.get("q", 0.0) != 0}
    else:
        distributed = _load_mapping(data.get("distributed", {}), "distributed")

    title = data.get("title", "")
    return Project(bars=bars, supports=supports, forces=forces, distributed=distributed,
                   title=title if isinstance(title, str) else str(title))


def save_project(project: Project, path: str | Path) -> None:
    Path(path).write_text(json.dumps(to_dict(project), ensure_ascii=False, indent=2),
                          encoding="utf-8")


def load_project(path: str | Path) -> Project:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ProjectFileError(f"Файл проекта не является корректным JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectFileError("Файл проекта должен содержать JSON-объект.")
    return from_dict(data)
