"""Генератор JSON-проектов из тестовых задач (запуск: python examples/make_examples.py).

Все задачи записаны в безразмерном виде: L = E = A = F = q = 1, а множители из условий
(3L, 2A, 26F, 9q ...) подставлены в числа. Поэтому ответы из PDF читаются как числа:
Δ = 12 означает 12·FL/EA, N = -18 означает -18F и так далее.
Эталонные ответы лежат рядом, в reference_results.json.
"""
import json
import os
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from barcad.core.model import Bar, Project          # noqa: E402
from barcad.core.project_file import save_project   # noqa: E402

SIGMA = 100.0   # допускаемое напряжение: с запасом, чтобы не мешать задачам


def bars(*pairs):
    """pairs: (длина, площадь); E = 1, [σ] = SIGMA."""
    return [Bar(length=float(L), area=float(A), modulus=1.0, allowable=SIGMA) for L, A in pairs]


# имя: (проект, эталон: смещения узлов, продольные силы [в начале стержня, в конце], примечание)
# Примечание (необязательное) указывает источник эталона, если это не PDF преподавателя.
PROBLEMS = {
    "simple_1": (Project(title="Простая задача 1: заделка слева, сила на правом конце",
                         bars=bars((1, 1)), supports={1}, forces={2: 1.0}),
                 [0, 1], [[1, 1]]),
    "simple_2": (Project(title="Простая задача 2: заделка справа, сила на левом конце",
                         bars=bars((1, 1)), supports={2}, forces={1: 1.0}),
                 [1, 0], [[-1, -1]]),
    "simple_3": (Project(title="Простая задача 3: заделка слева, погонная нагрузка",
                         bars=bars((1, 1)), supports={1}, distributed={1: 1.0}),
                 [0, 0.5], [[1, 0]]),
    "simple_4": (Project(title="Простая задача 4: две заделки, погонная нагрузка",
                         bars=bars((1, 1)), supports={1, 2}, distributed={1: 1.0}),
                 [0, 0], [[0.5, -0.5]]),
    "simple_5": (Project(title="Простая задача 5: две заделки, встречные погонные нагрузки",
                         bars=bars((1, 1), (1, 1)), supports={1, 3},
                         distributed={1: 1.0, 2: -1.0}),
                 [0, 0, 0], [[0.5, -0.5], [-0.5, 0.5]]),
    "task_1": (Project(title="Задача 1: сила 26F в узле 2",
                       bars=bars((3, 2), (2, 3)), supports={1, 3}, forces={2: 26.0}),
               [0, 12, 0], [[8, 8], [-18, -18]]),
    "task_2": (Project(title="Задача 2: силы 3F и F в узлах 2 и 3",
                       bars=bars((1, 3), (2, 2), (1, 1)), supports={1, 4},
                       forces={2: 3.0, 3: 1.0}),
               [0, 1, 1, 0], [[3, 3], [0, 0], [-1, -1]]),
    "task_3": (Project(title="Задача 3: погонная нагрузка q и сила 4qL влево в узле 2",
                       bars=bars((2, 1), (1, 2)), supports={1, 3},
                       forces={2: -4.0}, distributed={1: 1.0}),
               [0, -1.2, 0], [[0.4, -1.6], [2.4, 2.4]]),
    "task_4": (Project(title="Задача 4: заделка слева, сила 2qL влево в узле 2, q на втором стержне",
                       bars=bars((2, 2), (1, 1)), supports={1},
                       forces={2: -2.0}, distributed={2: 1.0}),
               [0, -1, -0.5], [[-1, -1], [1, 0]]),
    "task_5": (Project(title="Задача 5: четыре стержня, сила qL в узле 3, встречные q на крайних",
                       bars=bars((1, 1), (2, 2), (2, 2), (1, 1)), supports={1, 5},
                       forces={3: 1.0}, distributed={1: 1.0, 4: -1.0}),
               [0, 0.75, 1, 0.25, 0], [[1.25, 0.25], [0.25, 0.25], [-0.75, -0.75], [-0.75, 0.25]]),
    "task_6": (Project(title="Задача 6: два стержня, q = 9 вправо и 2 влево",
                       bars=bars((2, 2), (4, 1)), supports={1, 3},
                       distributed={1: 9.0, 2: -2.0}),
               [0, 4, 0], [[13, -5], [-5, 3]]),
    # Задача из контрольной работы (файл KR2.json). В материалах преподавателя ответа нет,
    # поэтому эталон получен точной арифметикой (дроби) отдельным расчётом.
    "kr_2": (Project(title="Контрольная работа: задача KR2",
                     bars=[Bar(3.0, 1.0, 1.0, 1.0), Bar(2.0, 3.0, 1.0, 1.0), Bar(3.0, 2.0, 1.0, 1.0)],
                     supports={1, 4}, forces={2: -3.0, 3: -3.0}, distributed={2: 2.0, 3: -3.0}),
             [0, float(Fraction(-375, 62)), float(Fraction(-417, 62)), 0],
             [[float(Fraction(-125, 62))] * 2,
              [float(Fraction(61, 62)), float(Fraction(-187, 62))],
              [float(Fraction(-1, 62)), float(Fraction(557, 62))]],
             "точная арифметика (дроби), не из PDF преподавателя"),
}


def main() -> None:
    out_dir = os.path.join(HERE, "projects")
    os.makedirs(out_dir, exist_ok=True)
    reference = {
        "units": "L = E = A = F = q = 1 (безразмерные); N даны в начале и в конце каждого стержня",
        "problems": {},
    }
    for name, (project, displacements, forces, *note) in PROBLEMS.items():
        save_project(project, os.path.join(out_dir, f"{name}.json"))
        reference["problems"][name] = {
            "title": project.title,
            "displacements": displacements,
            "axial_forces": forces,
        }
        if note:
            reference["problems"][name]["source"] = note[0]
    with open(os.path.join(HERE, "reference_results.json"), "w", encoding="utf-8") as f:
        json.dump(reference, f, ensure_ascii=False, indent=2)
    print(f"Записано проектов: {len(PROBLEMS)}")


if __name__ == "__main__":
    main()
