"""Открытие файлов проекта с ошибками: значения не мешают, структура даёт понятное сообщение."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.diagnostics import diagnose, has_errors
from barcad.core.project_file import ProjectFileError, from_dict, load_project
from barcad.ui import forms

GOOD_BAR = {"length": 1, "area": 1, "modulus": 1, "allowable": 1}


def project_from(data):
    return from_dict({"version": 2, **data})


class BadValuesStillOpenTests(unittest.TestCase):
    def test_null_text_and_nan_values_open_and_are_reported(self):
        p = project_from({
            "bars": [{"length": None, "area": "abc", "modulus": 1, "allowable": 1}],
            "supports": [1], "forces": {"2": "oops"}, "distributed": {"1": None}})
        rows = forms.project_rows(p)                       # раньше здесь падало
        _, issues = forms.build_project("", *rows)
        text = " | ".join(i.message for i in issues)
        self.assertIn("поле L — не заполнено", text)
        self.assertIn("поле A — «abc» не является числом", text)
        self.assertTrue(has_errors(issues))

    def test_nan_literal_in_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "nan.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"version": 2, "bars": [{"length": NaN, "area": 1, "modulus": 1, '
                        '"allowable": 1}], "supports": [1]}')
            p = load_project(path)
        self.assertTrue(has_errors(diagnose(p)))
        _, issues = forms.build_project("", *forms.project_rows(p))
        self.assertTrue(has_errors(issues))

    def test_data_errors_found_by_diagnostics(self):
        p = project_from({"bars": [GOOD_BAR], "supports": [], "forces": {"7": 1.0}})
        codes = {i.code for i in diagnose(p)}
        self.assertIn("NO_SUPPORTS", codes)
        self.assertIn("FORCE_NODE_RANGE", codes)

    def test_bom_in_file_is_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bom.json")
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write('{"version": 2, "bars": []}')
            self.assertEqual(load_project(path).n_bars, 0)


class BrokenStructureTests(unittest.TestCase):
    def assert_message(self, data, fragment):
        with self.assertRaises(ProjectFileError) as ctx:
            project_from(data)
        self.assertIn(fragment, str(ctx.exception))

    def test_messages_are_understandable(self):
        self.assert_message({}, "нет списка стержней")
        self.assert_message({"bars": "x"}, "нет списка стержней")
        self.assert_message({"bars": [5]}, "Описание стержня 1")
        self.assert_message({"bars": [{"length": 1}]}, "У стержня 1 нет поля 'area'")
        self.assert_message({"bars": [GOOD_BAR], "forces": {"x": 1}}, "«forces»")
        self.assert_message({"bars": [GOOD_BAR], "forces": [1, 2]}, "должен быть объектом")
        self.assert_message({"bars": [GOOD_BAR], "supports": 1}, "должен быть списком")
        self.assert_message({"bars": [GOOD_BAR], "supports": ["a"]}, "«supports»")
        self.assert_message({"bars": [GOOD_BAR], "distributed": {"1.5": 1}}, "«distributed»")


if __name__ == "__main__":
    unittest.main()
