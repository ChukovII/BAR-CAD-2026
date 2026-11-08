"""Тесты логики интерфейса, не требующей Qt."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.diagnostics import diagnose, has_errors
from barcad.core.model import Bar, Project
from barcad.core.sample import sample_project
from barcad.ui import forms
from barcad.ui.scheme_layout import MIN_FRACTION, MIN_THICKNESS, compute_layout


class FormatNumberTests(unittest.TestCase):
    def test_readable_forms(self):
        cases = {0: "0", 0.5: "0.5", -5000.0: "-5000", 500.0: "500", 1500.0: "1500",
                 2e11: "2e11", 1.6e8: "1.6e8", 1e-4: "1e-4", 1.5e-4: "1.5e-4",
                 2e-4: "2e-4", 1e5: "1e5", 99999.0: "99999", -3e7: "-3e7",
                 123456.789: "1.23456789e5"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(forms.format_number(value), expected)

    def test_roundtrip_through_parse(self):
        for value in (2e11, 1.6e8, 1.5e-4, 0.125, -7.5e-9, 123456.789):
            self.assertEqual(forms.parse_number(forms.format_number(value)), value)


class FormsTests(unittest.TestCase):
    def test_parse_number(self):
        self.assertEqual(forms.parse_number(" 1,5 "), 1.5)
        self.assertEqual(forms.parse_number("2e11"), 2e11)
        for bad in ("", "  ", "abc", "nan", "inf"):
            self.assertIsNone(forms.parse_number(bad))

    def test_parse_node(self):
        self.assertEqual(forms.parse_node("3"), 3)
        self.assertEqual(forms.parse_node("3.0"), 3)
        self.assertIsNone(forms.parse_node("2.5"))
        self.assertIsNone(forms.parse_node("x"))

    def test_roundtrip_through_rows(self):
        p = sample_project()
        project, issues = forms.build_project(p.title, *forms.project_rows(p))
        self.assertEqual(issues, [])
        self.assertEqual(project, p)

    def test_loads_of_both_types(self):
        project, issues = forms.build_project(
            "", [], [[forms.LOAD_FORCE, "3", "1000"], [forms.LOAD_DISTRIBUTED, "2", "-50,5"]], [])
        self.assertEqual(issues, [])
        self.assertEqual(project.forces, {3: 1000.0})
        self.assertEqual(project.distributed, {2: -50.5})

    def test_blank_rows_skipped(self):
        project, issues = forms.build_project(
            "", [["1", "1e-4", "2e11", "1.6e8"], ["", "", "", ""]],
            [[forms.LOAD_FORCE, "", ""], [forms.LOAD_DISTRIBUTED, " ", ""]], [[""]])
        self.assertEqual(issues, [])
        self.assertEqual(project.n_bars, 1)
        self.assertEqual(project.forces, {})
        self.assertEqual(project.distributed, {})

    def test_cell_errors_have_row_numbers(self):
        project, issues = forms.build_project(
            "", [["1", "1e-4", "2e11", "1.6e8"], ["abc", "1", "1", ""]],
            [[forms.LOAD_FORCE, "x", "10"], [forms.LOAD_FORCE, "2", "y"],
             [forms.LOAD_FORCE, "3", "5"], [forms.LOAD_FORCE, "3", "6"],
             [forms.LOAD_DISTRIBUTED, "1", "2"], [forms.LOAD_DISTRIBUTED, "1", "3"],
             ["???", "1", "1"]],
            [["1.5"]])
        text = " | ".join(i.message for i in issues)
        self.assertIn("Стержни, строка 2: поле L", text)
        self.assertIn("Стержни, строка 2: поле [σ] — не заполнено", text)
        self.assertIn("Нагрузки, строка 1: номер узла", text)
        self.assertIn("Нагрузки, строка 2: значение", text)
        self.assertIn("Нагрузки, строка 4: для узла 3 сила уже задана", text)
        self.assertIn("Нагрузки, строка 6: для стержня 1 погонная нагрузка уже задана", text)
        self.assertIn("Нагрузки, строка 7: неизвестный тип", text)
        self.assertIn("Опоры, строка 1", text)
        self.assertTrue(has_errors(issues))
        self.assertTrue(math.isnan(project.bars[1].length))
        self.assertEqual(project.forces, {3: 5.0})
        self.assertEqual(project.distributed, {1: 2.0})

    def test_sample_is_valid(self):
        self.assertEqual(diagnose(sample_project()), [])


class LayoutTests(unittest.TestCase):
    def test_none_for_unusable_data(self):
        self.assertIsNone(compute_layout(Project()))
        self.assertIsNone(compute_layout(Project(bars=[Bar(0, 1, 1, 1)])))
        self.assertIsNone(compute_layout(Project(bars=[Bar(math.nan, 1, 1, 1)])))

    def test_proportional_when_possible(self):
        lay = compute_layout(Project(bars=[Bar(1, 1, 1, 1), Bar(1, 4, 1, 1)]))
        self.assertEqual(lay.node_pos, [0.0, 0.5, 1.0])
        self.assertFalse(lay.distorted)
        self.assertAlmostEqual(lay.thickness[1], 1.0)
        self.assertAlmostEqual(lay.thickness[0], MIN_THICKNESS + (1 - MIN_THICKNESS) * 0.5)

    def test_short_bar_is_enlarged(self):
        lay = compute_layout(Project(bars=[Bar(1000, 1, 1, 1), Bar(1, 1, 1, 1)]))
        self.assertTrue(lay.distorted)
        widths = [b - a for a, b in zip(lay.node_pos, lay.node_pos[1:])]
        self.assertGreater(widths[1], MIN_FRACTION * 0.9)
        self.assertAlmostEqual(sum(widths), 1.0)

    def test_many_equal_bars_not_flagged(self):
        lay = compute_layout(Project(bars=[Bar(1, 1, 1, 1)] * 30))
        self.assertFalse(lay.distorted)

    def test_bad_area_does_not_break_layout(self):
        lay = compute_layout(Project(bars=[Bar(1, math.nan, 1, 1), Bar(1, 2, 1, 1)]))
        self.assertIsNotNone(lay)
        self.assertEqual(len(lay.thickness), 2)


if __name__ == "__main__":
    unittest.main()
