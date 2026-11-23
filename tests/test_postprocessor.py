"""Тесты постпроцессора: поля N, σ, u, сечения, анализ прочности, отчёт."""
import json
import math
import os
import sys
import unittest
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.model import Bar, Project
from barcad.core.project_file import load_project
from barcad.postprocessor.fields import (analyze, epure_series, sample_bar, sections_at_global,
                                         values_at)
from barcad.postprocessor.report import build_report_html, epure_svg
from barcad.processor.results_file import make_results
from barcad.processor.solver import solve

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def reference():
    with open(os.path.join(EXAMPLES, "reference_results.json"), encoding="utf-8") as f:
        return json.load(f)["problems"]


def solved(name):
    project = load_project(os.path.join(EXAMPLES, "projects", f"{name}.json"))
    return project, solve(project)


class FieldsTests(unittest.TestCase):
    def test_axial_forces_match_reference_at_bar_ends(self):
        for name, ref in reference().items():
            with self.subTest(problem=name):
                project, result = solved(name)
                for p, (n0, n1) in enumerate(ref["axial_forces"], start=1):
                    length = project.bars[p - 1].length
                    self.assertAlmostEqual(values_at(project, result.displacements, p, 0).n, n0, places=9)
                    self.assertAlmostEqual(values_at(project, result.displacements, p, length).n, n1, places=9)

    def test_displacements_are_continuous_at_nodes(self):
        for name in reference():
            with self.subTest(problem=name):
                project, result = solved(name)
                d = result.displacements
                for p, bar in enumerate(project.bars, start=1):
                    self.assertAlmostEqual(values_at(project, d, p, 0).u, d[p - 1], places=9)
                    self.assertAlmostEqual(values_at(project, d, p, bar.length).u, d[p], places=9)

    def test_sigma_is_n_over_area_and_n_obeys_equilibrium(self):
        # dN/dx = -q и du/dx = N/(EA): проверка конечными разностями внутри стержня
        for name in reference():
            with self.subTest(problem=name):
                project, result = solved(name)
                d = result.displacements
                for p, bar in enumerate(project.bars, start=1):
                    q = project.distributed.get(p, 0.0)
                    h = bar.length * 1e-4
                    x = bar.length * 0.37
                    a, b, c = (values_at(project, d, p, x + dx) for dx in (-h, 0, h))
                    self.assertAlmostEqual(b.sigma, b.n / bar.area, places=12)
                    self.assertAlmostEqual((c.n - a.n) / (2 * h), -q, places=6)
                    self.assertAlmostEqual((c.u - a.u) / (2 * h), b.n / (bar.modulus * bar.area), places=6)

    def test_known_closed_forms(self):
        # консоль с q: u(L) = qL²/(2EA), N(0) = qL
        project, result = solved("simple_3")
        end = values_at(project, result.displacements, 1, 1.0)
        self.assertAlmostEqual(end.u, 0.5)
        self.assertAlmostEqual(values_at(project, result.displacements, 1, 0.0).n, 1.0)
        # две заделки и q: u в середине = qL²/(8EA)
        project, result = solved("simple_4")
        self.assertAlmostEqual(values_at(project, result.displacements, 1, 0.5).u, 0.125)

    def test_invalid_arguments(self):
        project, result = solved("task_1")
        d = result.displacements
        for call in (lambda: values_at(project, d, 0, 0.0), lambda: values_at(project, d, 3, 0.0),
                     lambda: values_at(project, d, 1, -0.5), lambda: values_at(project, d, 1, 99.0),
                     lambda: values_at(project, d[:-1], 1, 0.0), lambda: sample_bar(project, d, 1, 1),
                     lambda: epure_series(project, d, "bogus")):
            with self.assertRaises(ValueError):
                call()

    def test_sample_bar_endpoints_and_count(self):
        project, result = solved("task_3")
        sample = sample_bar(project, result.displacements, 1, 11)
        self.assertEqual(len(sample), 11)
        self.assertEqual(sample[0].x_local, 0.0)
        self.assertAlmostEqual(sample[-1].x_local, project.bars[0].length)


class SectionsTests(unittest.TestCase):
    def setUp(self):
        self.project, self.result = solved("task_1")      # стержни длиной 3 и 2, узлы в X = 0, 3, 5

    def test_inside_bar_gives_one_value(self):
        found = sections_at_global(self.project, self.result.displacements, 1.0)
        self.assertEqual([s.bar for s in found], [1])
        self.assertAlmostEqual(found[0].x_local, 1.0)
        self.assertAlmostEqual(found[0].n, 8.0)

    def test_inner_node_gives_both_sides_with_force_jump(self):
        found = sections_at_global(self.project, self.result.displacements, 3.0)
        self.assertEqual([s.bar for s in found], [1, 2])
        self.assertAlmostEqual(found[0].n, 8.0)
        self.assertAlmostEqual(found[1].n, -18.0)             # скачок на 26 = F в узле 2
        self.assertAlmostEqual(found[0].u, found[1].u)

    def test_end_nodes_and_out_of_range(self):
        self.assertEqual(len(sections_at_global(self.project, self.result.displacements, 0.0)), 1)
        self.assertEqual(len(sections_at_global(self.project, self.result.displacements, 5.0)), 1)
        for x in (-0.1, 5.1):
            with self.assertRaises(ValueError):
                sections_at_global(self.project, self.result.displacements, x)


class EpureTests(unittest.TestCase):
    def test_series_shapes(self):
        project, result = solved("task_5")                    # q на стержнях 1 и 4
        d = result.displacements
        n_series = epure_series(project, d, "N")
        self.assertEqual([len(s) for s in n_series], [2, 2, 2, 2])
        u_series = epure_series(project, d, "u")
        self.assertEqual([len(s) for s in u_series], [41, 2, 2, 41])
        self.assertAlmostEqual(u_series[1][0][0], 1.0)        # стержень 2 начинается в X = 1
        self.assertAlmostEqual(u_series[3][-1][0], 6.0)


class AnalysisTests(unittest.TestCase):
    def test_strength_ok_and_margin(self):
        project, result = solved("task_1")                    # σ = 4 и 6, [σ] = 100
        a = analyze(project, result.displacements, result.equilibrium_error)
        self.assertTrue(a.all_ok)
        self.assertEqual(a.failing, [])
        self.assertEqual(a.governing_bar, 2)
        self.assertAlmostEqual(a.max_sigma, 6.0)
        self.assertAlmostEqual(a.min_margin, 100 / 6)
        self.assertAlmostEqual(a.max_u, 12.0)
        self.assertEqual(a.max_u_bar, 1)

    def test_strength_violation_in_kr_2(self):
        project, result = solved("kr_2")                      # [σ] = 1, напряжения больше
        a = analyze(project, result.displacements)
        self.assertFalse(a.all_ok)
        self.assertEqual(a.failing, [1, 2, 3])
        self.assertEqual(a.governing_bar, 3)
        self.assertAlmostEqual(a.max_sigma, 557 / 62 / 2)
        self.assertAlmostEqual(a.max_sigma_x, 8.0)            # правый конец, X = 3 + 2 + 3
        self.assertAlmostEqual(a.bars[0].margin, 1 / (125 / 62))

    def test_zero_stress_gives_infinite_margin(self):
        project = Project(bars=[Bar(1, 1, 1, 5)], supports={1})
        a = analyze(project, [0.0, 0.0])
        self.assertTrue(math.isinf(a.min_margin))
        self.assertTrue(a.all_ok)

    def test_max_displacement_matches_dense_sampling(self):
        for name in reference():
            with self.subTest(problem=name):
                project, result = solved(name)
                a = analyze(project, result.displacements)
                brute = max(abs(s.u) for p in range(1, project.n_bars + 1)
                            for s in sample_bar(project, result.displacements, p, 2001))
                self.assertGreaterEqual(a.max_u + 1e-12, brute)
                self.assertAlmostEqual(a.max_u, brute, delta=1e-5 * max(1.0, brute))

    def test_max_u_location_is_consistent(self):
        project, result = solved("simple_4")
        a = analyze(project, result.displacements)
        self.assertAlmostEqual(a.max_u, 0.125)
        self.assertAlmostEqual(a.max_u_x, 0.5)


class ReportTests(unittest.TestCase):
    def test_svg_is_well_formed_for_all_problems(self):
        for name in reference():
            with self.subTest(problem=name):
                project, result = solved(name)
                for component in ("N", "sigma", "u"):
                    root = ET.fromstring(epure_svg(project, result.displacements, component))
                    self.assertTrue(root.tag.endswith("svg"))

    def test_report_contents_and_escaping(self):
        project, result = solved("kr_2")
        project.title = "Задача <1> & «тест»"
        html_text = build_report_html(project, make_results(project, result))
        self.assertIn("Задача &lt;1&gt; &amp; «тест»", html_text)
        self.assertNotIn("<1>", html_text)
        self.assertEqual(html_text.count("<svg"), 3)
        self.assertIn("НЕ выполняется для стержней: 1, 2, 3", html_text)
        self.assertIn("-6.04839", html_text)                  # Δ₂ = −375/62
        self.assertIn("Узлы с опорами: 1, 4.", html_text)

    def test_report_for_ok_project(self):
        project, result = solved("task_2")
        html_text = build_report_html(project, make_results(project, result))
        self.assertIn("выполняется для всех стержней", html_text)
        self.assertIn("Проверка равновесия", html_text)

    def test_report_works_without_loads_and_with_zero_field(self):
        project = Project(bars=[Bar(1, 1, 1, 5)], supports={1}, title="пусто")
        result = solve(project)
        html_text = build_report_html(project, make_results(project, result))
        self.assertEqual(html_text.count("<svg"), 3)


if __name__ == "__main__":
    unittest.main()
