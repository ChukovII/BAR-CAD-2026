"""Создаёт JSON-проекты и эталонные ответы из встроенных примеров (barcad/examples.py).

Запуск: python examples/make_examples.py
Файлы нужны, чтобы открывать задачи через «Файл → Открыть файл проекта» и сверять ответы;
в самой программе те же задачи доступны из меню «Файл → Примеры».
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from barcad.core.project_file import save_project   # noqa: E402
from barcad.examples import EXAMPLES                # noqa: E402


def main() -> None:
    out_dir = os.path.join(HERE, "projects")
    os.makedirs(out_dir, exist_ok=True)
    reference = {
        "units": "L = E = A = F = q = 1 (безразмерные); N даны в начале и в конце каждого стержня",
        "problems": {},
    }
    for example in EXAMPLES:
        save_project(example.project, os.path.join(out_dir, f"{example.key}.json"))
        entry = {"title": example.title, "displacements": example.displacements,
                 "axial_forces": example.axial_forces}
        if example.note:
            entry["source"] = example.note
        reference["problems"][example.key] = entry
    with open(os.path.join(HERE, "reference_results.json"), "w", encoding="utf-8") as f:
        json.dump(reference, f, ensure_ascii=False, indent=2)
    print(f"Записано проектов: {len(EXAMPLES)}")


if __name__ == "__main__":
    main()
