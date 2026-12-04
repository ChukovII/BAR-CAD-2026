"""Тесты математики графиков и текста анализа."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.project_file import load_project
from barcad.postprocessor.fields import analyze
from barcad.postprocessor.report import analysis_text
from barcad.processor.solver import solve
from barcad.core.plot_math import (clamp_window, hatch_segments, nice_bounds, nice_ticks,
                                   pan_range, split_by_sign, zoom_range)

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


class HatchTests(unittest.TestCase):
    def test_triangle_hatch_positions_and_heights(self):
        run = [(0.0, 100.0), (20.0, 60.0)]                    # кривая поднимается над базой y = 100
        segments = hatch_segments(run, 100.0, 5.0)
        self.assertEqual([round(s[0], 6) for s in segments], [5.0, 10.0, 15.0, 20.0])
        self.assertEqual(segments[0], (5.0, 100.0, 90.0))
        self.assertAlmostEqual(segments[-1][2], 60.0)

    def test_common_grid_for_neighbouring_runs(self):
        left = hatch_segments([(0.0, 90.0), (12.0, 90.0)], 100.0, 5.0, origin=3.0)
        right = hatch_segments([(12.0, 80.0), (30.0, 80.0)], 100.0, 5.0, origin=3.0)
        xs = [s[0] for s in left + right]
        self.assertTrue(all(abs((x - 3.0) / 5.0 - round((x - 3.0) / 5.0)) < 1e-9 for x in xs))
        self.assertEqual(len(xs), len(set(round(x, 6) for x in xs)))     # граничный штрих не удваивается

    def test_zero_height_and_degenerate_runs(self):
        self.assertEqual(hatch_segments([(0.0, 100.0), (30.0, 100.0)], 100.0, 4.0), [])
        self.assertEqual(hatch_segments([(5.0, 90.0)], 100.0, 4.0), [])
        self.assertEqual(hatch_segments([(5.0, 90.0), (5.0, 80.0)], 100.0, 4.0), [])
        self.assertEqual(hatch_segments([(0.0, 90.0), (9.0, 90.0)], 100.0, 0), [])

    def test_hatch_follows_curve(self):
        run = [(0.0, 100.0), (10.0, 80.0), (20.0, 100.0)]
        heights = {s[0]: s[2] for s in hatch_segments(run, 100.0, 5.0)}
        self.assertAlmostEqual(heights[5.0], 90.0)
        self.assertAlmostEqual(heights[10.0], 80.0)
        self.assertAlmostEqual(heights[15.0], 90.0)


class NiceBoundsTests(unittest.TestCase):
    def test_bounds_include_zero_and_end_on_ticks(self):
        self.assertEqual(nice_bounds(0.0, 1.25), (0.0, 1.25))
        lo, hi = nice_bounds(-0.75, 1.25)
        self.assertLessEqual(lo, -0.75)
        self.assertGreaterEqual(hi, 1.25)
        self.assertIn(lo, nice_ticks(lo, hi))
        self.assertIn(hi, nice_ticks(lo, hi))

    def test_bounds_exceed_data_by_less_than_one_step(self):
        for lo, hi in [(0.1, 7.3), (-3.2, 0.4), (-1e-5, 4e-5), (2.0, 90.0)]:
            with self.subTest(lo=lo, hi=hi):
                a, b = nice_bounds(lo, hi)
                step = nice_ticks(a, b)[1] - nice_ticks(a, b)[0]
                self.assertLess(b - max(hi, 0.0), step + 1e-12)
                self.assertLess(min(lo, 0.0) - a, step + 1e-12)

    def test_all_zero_data(self):
        self.assertEqual(nice_bounds(0.0, 0.0), (-1.0, 1.0))


class ZoomTests(unittest.TestCase):
    def test_zoom_in_keeps_anchor_in_place(self):
        lo, hi = zoom_range(0.0, 10.0, 4.0, 2.0, 0.0, 10.0, 20.0)
        self.assertAlmostEqual(hi - lo, 5.0)
        self.assertAlmostEqual((4.0 - lo) / (hi - lo), 0.4)      # якорь на том же месте окна

    def test_zoom_out_is_limited_by_full_range(self):
        self.assertEqual(zoom_range(2.0, 4.0, 3.0, 0.01, 0.0, 10.0, 20.0), (0.0, 10.0))

    def test_zoom_in_is_limited_by_max_zoom(self):
        lo, hi = 0.0, 10.0
        for _ in range(200):
            lo, hi = zoom_range(lo, hi, (lo + hi) / 2, 1.25, 0.0, 10.0, 20.0)
        self.assertAlmostEqual(hi - lo, 10.0 / 20.0)             # не уже 1/20 полного диапазона

    def test_window_stays_inside_full_range(self):
        lo, hi = zoom_range(0.0, 10.0, 0.5, 4.0, 0.0, 10.0, 20.0)
        self.assertGreaterEqual(lo, 0.0)
        self.assertLessEqual(hi, 10.0)

    def test_pan_is_clamped(self):
        self.assertEqual(pan_range(2.0, 4.0, 100.0, 0.0, 10.0), (8.0, 10.0))
        self.assertEqual(pan_range(2.0, 4.0, -100.0, 0.0, 10.0), (0.0, 2.0))
        self.assertEqual(pan_range(2.0, 4.0, 1.5, 0.0, 10.0), (3.5, 5.5))

    def test_clamp_window_wider_than_full(self):
        self.assertEqual(clamp_window(-5.0, 20.0, 0.0, 10.0), (0.0, 10.0))

    def test_degenerate_input_is_ignored(self):
        self.assertEqual(zoom_range(1.0, 1.0, 1.0, 2.0, 0.0, 10.0, 20.0), (1.0, 1.0))
        self.assertEqual(zoom_range(0.0, 10.0, 5.0, 0.0, 0.0, 10.0, 20.0), (0.0, 10.0))


class AnalysisTextTests(unittest.TestCase):
    def text(self, name, allowable=None):
        project = load_project(os.path.join(EXAMPLES, f"{name}.json"))
        if allowable is not None:
            for bar in project.bars:
                bar.allowable = allowable
        result = solve(project)
        return analysis_text(analyze(project, result.displacements, result.equilibrium_error))

    def test_ok_case(self):
        text = self.text("task_1", allowable=100.0)
        self.assertIn("ВЫПОЛНЕНА для всех стержней", text)
        self.assertIn("Стержень 2: |σ|max = 6 ≤ [σ] = 100", text)

    def test_failing_case(self):
        text = self.text("kr_2")
        self.assertIn("НЕ ВЫПОЛНЕНА для стержней 1, 2, 3", text)
        self.assertIn("прочность не обеспечена", text)
        self.assertIn("Проверка равновесия", text)


if __name__ == "__main__":
    unittest.main()
