"""Состояние сессии: текущий проект (файл), результаты расчёта и доступность модулей.

Модуль не зависит от Qt, поэтому его логика проверяется обычными тестами.
Правила доступа:
  * Процессор: нужен файл проекта без ошибок диагностики;
  * Постпроцессор: нужен проект и актуальные результаты (хэш данных совпадает).
Результаты хранятся в памяти; в файл они записываются только по команде пользователя.
"""
from __future__ import annotations

import copy
from pathlib import Path

from ..core.diagnostics import Issue, diagnose
from ..core.model import Project
from ..processor.results_file import (Results, ResultsFileError, load_results, make_results,
                                      project_hash, save_results)
from ..processor.solver import ProcessorError, solve


class Session:
    def __init__(self) -> None:
        self.last_dir: str | None = None     # куда пользователь сохранял или откуда открывал в последний раз
        self.clear()

    # --- состояние ---------------------------------------------------------
    def clear(self) -> None:
        """Нет проекта в файле (новый или не сохранённый)."""
        self.project: Project | None = None
        self.path: Path | None = None
        self.issues: list[Issue] = []
        self.results: Results | None = None
        self.stale_results = False     # результаты были, но проект после этого изменили

    def set_project(self, project: Project, path: str | Path) -> None:
        """Открыт другой проект: прежние результаты к нему не относятся."""
        self._assign(project, path)
        self.results = None
        self.stale_results = False

    def save_project(self, project: Project, path: str | Path) -> None:
        """Проект сохранён из препроцессора. Результаты остаются, только если данные,
        влияющие на расчёт, не изменились (иначе они устарели)."""
        had_results = self.results is not None
        self._assign(project, path)
        if self.results is not None and self.results.project_hash != project_hash(self.project):
            self.results = None
            self.stale_results = had_results
        elif self.results is not None:
            self.stale_results = False

    def _assign(self, project: Project, path: str | Path) -> None:
        self.project = copy.deepcopy(project)
        self.path = Path(path)
        self.issues = diagnose(self.project)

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
        text = "Проект готов к расчёту."
        if self.issues:                    # ошибок нет, значит это только предупреждения
            text += f" Предупреждений: {len(self.issues)}."
        return True, text

    def postprocessor_status(self) -> tuple[bool, str]:
        if self.project is None:
            return False, "Сначала откройте или сохраните файл проекта."
        if self.results is not None:
            return True, "Результаты расчёта готовы."
        if self.stale_results:
            return False, "Результаты устарели: проект изменён после расчёта. Выполните расчёт заново."
        return False, "Нет результатов расчёта. Выполните расчёт в процессоре или откройте файл результатов."

    # --- расчёт и файлы результатов ---------------------------------------------
    def calculate(self) -> Results:
        """Считает текущий проект; результаты остаются в памяти сессии."""
        if self.project is None or self.path is None:
            raise ProcessorError("Нет файла проекта: сначала откройте или сохраните проект.")
        self.results = make_results(self.project, solve(self.project))
        self.stale_results = False
        return self.results

    def save_results(self, path: str | Path) -> None:
        if self.results is None:
            raise ProcessorError("Нет результатов для сохранения: сначала выполните расчёт.")
        save_results(self.results, path)

    def load_results_file(self, path: str | Path) -> Results:
        """Загружает результаты из файла, если они посчитаны для текущего проекта."""
        if self.project is None:
            raise ResultsFileError("Сначала откройте или сохраните файл проекта.")
        results = load_results(path)
        if results.project_hash != project_hash(self.project):
            raise ResultsFileError("Эти результаты посчитаны для другого проекта или для других "
                                   "данных. Выполните расчёт заново.")
        self.results = results
        self.stale_results = False
        return results
