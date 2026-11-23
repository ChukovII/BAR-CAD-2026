"""Тесты математики графиков и текста анализа."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.project_file import load_project
from barcad.postprocessor.fields import analyze
from barcad.postprocessor.report import analysis_text
from barcad.processor.solver import solve
from barcad.ui.plot_math import nice_ticks, split_by_sign

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples", "projects")


class SplitBySignTests(unittest.TestCase):
    def test_single_sign_gives_one_run(self):
        runs = split_by_sign([(0, 1), (1, 3)])
        self.assertEqual(runs, [(1, [(0, 1), (1, 3)])])
        self.assertEqual(split_by_sign([(0, -1), (2, -5)])[0][0], -1)

    def test_crossing_adds_zero_point_and_two_runs(self):
        runs = split_by_sign([(0, 1), (1, -1)])
        self.assertEqual([r[0] for r in runs], [1, -1])
        self.assertEqual(runs[0][1], [(0, 1), (0.5, 0.0)])
        self.assertEqual(runs[1][1], [(0.5, 0.0), (1, -1)])

    def test_asymmetric_crossing_position(self):
        runs = split_by_sign([(0, 3), (4, -1)])
        self.assertAlmostEqual(runs[0][1][-1][0], 3.0)             # 3 / (3 + 1) · 4

    def test_passing_exactly_through_zero_point(self):
        runs = split_by_sign([(0, 2), (1, 0), (2, -2)])
        self.assertEqual([r[0] for r in runs], [1, -1])
        self.assertEqual(runs[0][1][-1], (1, 0))
        self.assertEqual(runs[1][1][0], (1, 0))

    def test_zero_prefix_and_all_zero(self):
        runs = split_by_sign([(0, 0), (1, 0), (2, 4)])
        self.assertEqual(runs, [(1, [(0, 0), (1, 0), (2, 4)])])
        self.assertEqual(split_by_sign([(0, 0), (1, 0)])[0][0], 0)

    def test_several_crossings(self):
        runs = split_by_sign([(0, 1), (1, -1), (2, 1)])
        self.assertEqual([r[0] for r in runs], [1, -1, 1])


class NiceTicksTests(unittest.TestCase):
    def test_unit_interval(self):
        self.assertEqual(nice_ticks(0, 1), [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])

    def test_ticks_stay_in_range_and_increase(self):
        for lo, hi in [(-3, 9), (0, 12), (-0.07, 0.31), (1e5, 1.7e5), (-2e-6, 5e-6), (0, 1e11)]:
            with self.subTest(lo=lo, hi=hi):
                ticks = nice_ticks(lo, hi)
                self.assertGreaterEqual(len(ticks), 2)
                self.assertTrue(all(lo - 1e-9 * abs(hi) <= t <= hi + 1e-9 * abs(hi) for t in ticks))
                self.assertEqual(ticks, sorted(ticks))

    def test_zero_is_a_tick_for_symmetric_range(self):
        self.assertIn(0.0, nice_ticks(-3, 9))

    def test_degenerate(self):
        self.assertEqual(nice_ticks(2, 2), [2])
        self.assertEqual(nice_ticks(5, 1), nice_ticks(1, 5))


class AnalysisTextTests(unittest.TestCase):
    def text(self, name):
        project = load_project(os.path.join(EXAMPLES, f"{name}.json"))
        result = solve(project)
        return analysis_text(analyze(project, result.displacements, result.equilibrium_error))

    def test_ok_case(self):
        text = self.text("task_1")
        self.assertIn("ВЫПОЛНЕНА для всех стержней", text)
        self.assertIn("Стержень 2: |σ|max = 6 ≤ [σ] = 100", text)

    def test_failing_case(self):
        text = self.text("kr_2")
        self.assertIn("НЕ ВЫПОЛНЕНА для стержней 1, 2, 3", text)
        self.assertIn("прочность не обеспечена", text)
        self.assertIn("Проверка равновесия", text)


if __name__ == "__main__":
    unittest.main()
