"""Состояние сессии: текущий проект (файл), результаты расчёта и доступность модулей.

Модуль не зависит от Qt, поэтому его логика проверяется обычными тестами.
Правила доступа:
  * Процессор: нужен файл проекта без ошибок диагностики;
  * Постпроцессор: нужен проект и актуальные результаты (хэш данных совпадает).
"""
from __future__ import annotations

import copy
from pathlib import Path

from ..core.diagnostics import Issue, diagnose
from ..core.model import Project
from ..processor.results_file import (Results, ResultsFileError, load_results, make_results,
                                      project_hash, results_path_for, save_results)
from ..processor.solver import ProcessorError, solve


class Session:
    def __init__(self) -> None:
        self.clear()

    # --- состояние ---------------------------------------------------------
    def clear(self) -> None:
        """Нет проекта в файле (новый или не сохранённый)."""
        self.project: Project | None = None
        self.path: Path | None = None
        self.issues: list[Issue] = []
        self.results: Results | None = None
        self.stale_results = False     # рядом найден файл результатов, но он не от этих данных

    def set_project(self, project: Project, path: str | Path) -> None:
        self.project = copy.deepcopy(project)
        self.path = Path(path)
        self.issues = diagnose(self.project)
        self._load_results()

    def _load_results(self) -> None:
        self.results = None
        self.stale_results = False
        assert self.path is not None and self.project is not None
        results_path = results_path_for(self.path)
        if not results_path.exists():
            return
        try:
            results = load_results(results_path)
        except (ResultsFileError, OSError, UnicodeDecodeError):
            return                      # повреждённый файл результатов считаем отсутствующим
        if results.project_hash == project_hash(self.project):
            self.results = results
        else:
            self.stale_results = True

    @property
    def results_path(self) -> Path | None:
        return results_path_for(self.path) if self.path is not None else None

    # --- описание и статусы ---------------------------------------------------
    def project_description(self) -> str:
        if self.path is None:
            return "Проект не выбран: откройте файл проекта или создайте его в препроцессоре."
        return f"Текущий проект: {self.path.name}"

    def processor_status(self) -> tuple[bool, str]:
        if self.project is None:
            return False, "Сначала откройте или сохраните файл проекта."
        errors = sum(1 for i in self.issues if i.is_error)
        if errors:
            return False, f"В проекте есть ошибки (их число: {errors}). Исправьте их в препроцессоре."
        warnings = len(self.issues)
        text = "Проект готов к расчёту."
        if warnings:
            text += f" Предупреждений: {warnings}."
        return True, text

    def postprocessor_status(self) -> tuple[bool, str]:
        if self.project is None:
            return False, "Сначала откройте или сохраните файл проекта."
        if self.results is not None:
            return True, "Результаты расчёта готовы."
        if self.stale_results:
            return False, "Результаты устарели: проект изменён после расчёта. Выполните расчёт заново."
        return False, "Нет результатов расчёта. Выполните расчёт в процессоре."

    # --- расчёт ----------------------------------------------------------------
    def calculate(self) -> Results:
        """Считает текущий проект и сохраняет результаты рядом с файлом проекта.

        Если расчёт выполнен, но файл записать не удалось, результаты остаются в сессии,
        а ошибка записи (OSError) пробрасывается наружу.
        """
        if self.project is None or self.path is None:
            raise ProcessorError("Нет файла проекта: сначала откройте или сохраните проект.")
        results = make_results(self.project, solve(self.project))
        self.results = results
        self.stale_results = False
        save_results(results, results_path_for(self.path))
        return results
