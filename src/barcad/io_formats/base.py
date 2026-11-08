"""Интерфейс формата файлов исходных данных.

Только модули этого пакета знают, как данные выглядят в файле. Когда станет
известен требуемый формат, достаточно добавить новый класс-наследник.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..core.model import Project


class ProjectFormat(ABC):
    @abstractmethod
    def read(self, path: str | Path) -> Project:
        """Читает файл исходных данных и возвращает Project."""

    @abstractmethod
    def write(self, project: Project, path: str | Path) -> None:
        """Записывает исходные данные в файл."""
