"""Проверка JSON-проектов с тестовыми задачами."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.diagnostics import diagnose
from barcad.core.project_file import load_project
from barcad.examples import EXAMPLES, get_example, write_example
from barcad.ui import forms

EXAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "examples")


def reference():
    with open(os.path.join(EXAMPLES_DIR, "reference_results.json"), encoding="utf-8") as f:
        return json.load(f)["problems"]


class ExampleProjectsTests(unittest.TestCase):
    def test_all_examples_present(self):
        names = set(reference())
        files = {f[:-5] for f in os.listdir(os.path.join(EXAMPLES_DIR, "projects")) if f.endswith(".json")}
        self.assertEqual(names, files)
        self.assertEqual(len(names), 12)

    def test_every_example_opens_and_is_valid(self):
        for name, ref in reference().items():
            with self.subTest(problem=name):
                project = load_project(os.path.join(EXAMPLES_DIR, "projects", f"{name}.json"))
                self.assertEqual(diagnose(project), [])
                self.assertEqual(project.n_nodes, len(ref["displacements"]))
                self.assertEqual(project.n_bars, len(ref["axial_forces"]))
                self.assertTrue(project.title)

    def test_every_example_survives_table_roundtrip(self):
        for name in reference():
            with self.subTest(problem=name):
                project = load_project(os.path.join(EXAMPLES_DIR, "projects", f"{name}.json"))
                rebuilt, issues = forms.build_project(project.title, *forms.project_rows(project))
                self.assertEqual(issues, [])
                self.assertEqual(rebuilt, project)


class BuiltInExamplesTests(unittest.TestCase):
    def test_package_and_files_are_in_sync(self):
        reference_data = reference()
        self.assertEqual({e.key for e in EXAMPLES}, set(reference_data))
        for example in EXAMPLES:
            with self.subTest(example=example.key):
                from_file = load_project(os.path.join(EXAMPLES_DIR, "projects", f"{example.key}.json"))
                self.assertEqual(from_file, example.project)
                self.assertEqual(reference_data[example.key]["displacements"], example.displacements)
                self.assertEqual(reference_data[example.key]["axial_forces"], example.axial_forces)

    def test_keys_and_titles_are_unique_and_nonempty(self):
        self.assertEqual(len(EXAMPLES), 12)
        self.assertEqual(len({e.key for e in EXAMPLES}), 12)
        self.assertEqual(len({e.title for e in EXAMPLES}), 12)
        self.assertTrue(all(e.title for e in EXAMPLES))

    def test_titles_are_short_and_simple(self):
        titles = [e.title for e in EXAMPLES]
        self.assertEqual(titles[:5], [f"Простая задача {i}" for i in range(1, 6)])
        self.assertEqual(titles[5:11], [f"Задача {i}" for i in range(1, 7)])
        self.assertEqual(titles[11], "Контрольная работа (KR2)")

    def test_examples_folder_is_temporary(self):
        import tempfile
        from barcad.examples import examples_dir
        self.assertTrue(str(examples_dir()).startswith(tempfile.gettempdir()))

    def test_write_example_creates_a_valid_project_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            for example in EXAMPLES:
                path = write_example(example.key, folder)
                self.assertEqual(path.name, f"{example.key}.json")
                self.assertEqual(load_project(path), example.project)
                self.assertEqual(diagnose(load_project(path)), [])

    def test_write_example_restores_original_data(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = write_example("task_1", folder)
            path.write_text("испорчено", encoding="utf-8")
            write_example("task_1", folder)
            self.assertEqual(load_project(path), get_example("task_1").project)

    def test_unknown_key(self):
        with self.assertRaises(KeyError):
            get_example("нет такого")


if __name__ == "__main__":
    unittest.main()
