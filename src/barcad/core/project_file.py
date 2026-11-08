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


def from_dict(data: dict) -> Project:
    try:
        version = data.get("version")
        if version not in SUPPORTED_VERSIONS:
            raise ProjectFileError(f"Неподдерживаемая версия файла проекта: {version!r}.")
        bars = [Bar(length=b["length"], area=b["area"], modulus=b["modulus"],
                    allowable=b["allowable"])
                for b in data["bars"]]
        forces = {int(k): v for k, v in data.get("forces", {}).items()}
        supports = {int(s) for s in data.get("supports", [])}
        if version == 1:
            distributed = {i: b["q"] for i, b in enumerate(data["bars"], start=1)
                           if b.get("q", 0.0) != 0}
        else:
            distributed = {int(k): v for k, v in data.get("distributed", {}).items()}
        return Project(bars=bars, supports=supports, forces=forces,
                       distributed=distributed, title=data.get("title", ""))
    except ProjectFileError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ProjectFileError(f"Некорректная структура файла проекта: {exc}") from exc


def save_project(project: Project, path: str | Path) -> None:
    Path(path).write_text(json.dumps(to_dict(project), ensure_ascii=False, indent=2),
                          encoding="utf-8")


def load_project(path: str | Path) -> Project:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectFileError(f"Файл проекта не является корректным JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectFileError("Файл проекта должен содержать JSON-объект.")
    return from_dict(data)
