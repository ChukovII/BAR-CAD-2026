"""Встроенный пример исходных данных (для демонстрации и первого запуска)."""
from __future__ import annotations

from .model import Bar, Project


def sample_project() -> Project:
    return Project(
        bars=[
            Bar(1.0, 1e-4, 2e11, 1.6e8),
            Bar(2.0, 2e-4, 2e11, 1.6e8),
            Bar(1.5, 1.5e-4, 2e11, 1.6e8),
        ],
        supports={1},
        forces={2: -5000.0, 4: 10000.0},
        distributed={2: 500.0},
        title="Пример: три стержня",
    )
