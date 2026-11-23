"""Файл результатов расчёта (лежит рядом с файлом проекта: <имя>.results.json).

В файле хранится хэш исходных данных, по которым считали. Если проект позже изменили,
хэши не совпадут, и результаты будут признаны устаревшими.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..core.model import Project
from .solver import SolverResult

RESULTS_VERSION = 1


class ResultsFileError(ValueError):
    """Файл результатов повреждён или имеет неверную структуру."""


@dataclass
class Results:
    project_hash: str
    displacements: list[float]
    reactions: dict[int, float]
    matrix: list[list[float]]
    rhs: list[float]
    equilibrium_error: float
    created: str


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x


def project_hash(project: Project) -> str:
    """Хэш данных, влияющих на расчёт (название проекта не учитывается)."""
    canonical = {
        "bars": [[_num(b.length), _num(b.area), _num(b.modulus), _num(b.allowable)]
                 for b in project.bars],
        "supports": sorted(project.supports),
        "forces": sorted([k, _num(v)] for k, v in project.forces.items()),
        "distributed": sorted([k, _num(v)] for k, v in project.distributed.items()),
    }
    text = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def results_path_for(project_path: str | Path) -> Path:
    """task.json -> task.results.json (в той же папке)."""
    path = Path(project_path)
    return path.with_name(path.stem + ".results.json")


def make_results(project: Project, solver_result: SolverResult) -> Results:
    return Results(
        project_hash=project_hash(project),
        displacements=list(solver_result.displacements),
        reactions=dict(solver_result.reactions),
        matrix=[list(row) for row in solver_result.matrix],
        rhs=list(solver_result.rhs),
        equilibrium_error=solver_result.equilibrium_error,
        created=datetime.now().isoformat(timespec="seconds"),
    )


def save_results(results: Results, path: str | Path) -> None:
    data = {
        "version": RESULTS_VERSION,
        "created": results.created,
        "project_hash": results.project_hash,
        "displacements": results.displacements,
        "reactions": {str(k): v for k, v in sorted(results.reactions.items())},
        "matrix": results.matrix,
        "rhs": results.rhs,
        "equilibrium_error": results.equilibrium_error,
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_results(path: str | Path) -> Results:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ResultsFileError(f"Файл результатов не является корректным JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ResultsFileError("Файл результатов должен содержать JSON-объект.")
    if data.get("version") != RESULTS_VERSION:
        raise ResultsFileError(f"Неподдерживаемая версия файла результатов: {data.get('version')!r}.")
    try:
        reactions = {int(k): float(v) for k, v in data["reactions"].items()}
        return Results(
            project_hash=str(data["project_hash"]),
            displacements=[float(x) for x in data["displacements"]],
            reactions=reactions,
            matrix=[[float(x) for x in row] for row in data["matrix"]],
            rhs=[float(x) for x in data["rhs"]],
            equilibrium_error=float(data["equilibrium_error"]),
            created=str(data.get("created", "")),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ResultsFileError(f"Некорректная структура файла результатов: {exc}") from exc
