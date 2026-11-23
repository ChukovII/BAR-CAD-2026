"""Проверка JSON-проектов с тестовыми задачами."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.diagnostics import diagnose
from barcad.core.project_file import load_project
from barcad.ui import forms

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def reference():
    with open(os.path.join(EXAMPLES, "reference_results.json"), encoding="utf-8") as f:
        return json.load(f)["problems"]


class ExampleProjectsTests(unittest.TestCase):
    def test_all_examples_present(self):
        names = set(reference())
        files = {f[:-5] for f in os.listdir(os.path.join(EXAMPLES, "projects")) if f.endswith(".json")}
        self.assertEqual(names, files)
        self.assertEqual(len(names), 12)

    def test_every_example_opens_and_is_valid(self):
        for name, ref in reference().items():
            with self.subTest(problem=name):
                project = load_project(os.path.join(EXAMPLES, "projects", f"{name}.json"))
                self.assertEqual(diagnose(project), [])
                self.assertEqual(project.n_nodes, len(ref["displacements"]))
                self.assertEqual(project.n_bars, len(ref["axial_forces"]))
                self.assertTrue(project.title)

    def test_every_example_survives_table_roundtrip(self):
        for name in reference():
            with self.subTest(problem=name):
                project = load_project(os.path.join(EXAMPLES, "projects", f"{name}.json"))
                rebuilt, issues = forms.build_project(project.title, *forms.project_rows(project))
                self.assertEqual(issues, [])
                self.assertEqual(rebuilt, project)


if __name__ == "__main__":
    unittest.main()
