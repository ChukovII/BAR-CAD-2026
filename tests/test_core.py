"""Тесты ядра препроцессора. Запуск: python -m unittest (или pytest)."""
import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core import diagnostics as dg
from barcad.core.calculator import bar_stiffness, node_coordinates, total_length
from barcad.core.model import Bar, Project
from barcad.core.project_file import ProjectFileError, load_project, save_project
from barcad.io_formats import text_format as tf

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "example1.txt")


def good_project() -> Project:
    return Project(
        bars=[Bar(1.0, 1e-4, 2e11, 1.6e8), Bar(2.0, 2e-4, 2e11, 1.6e8)],
        supports={1},
        forces={3: 10000.0},
        distributed={2: 500.0},
        title="тест",
    )


def codes(issues):
    return [i.code for i in issues]


class ModelTests(unittest.TestCase):
    def test_node_count(self):
        self.assertEqual(good_project().n_nodes, 3)
        self.assertEqual(Project().n_nodes, 0)


class DiagnosticsTests(unittest.TestCase):
    def test_valid_project_has_no_issues(self):
        self.assertEqual(dg.diagnose(good_project()), [])

    def test_no_bars(self):
        self.assertEqual(codes(dg.diagnose(Project())), [dg.NO_BARS])

    def test_no_supports(self):
        p = good_project()
        p.supports.clear()
        issues = dg.diagnose(p)
        self.assertIn(dg.NO_SUPPORTS, codes(issues))
        self.assertTrue(dg.has_errors(issues))

    def test_non_positive_values(self):
        p = good_project()
        p.bars[0].length = 0
        p.bars[1].area = -1
        self.assertEqual(codes(dg.diagnose(p)).count(dg.NOT_POSITIVE), 2)

    def test_nan_and_inf(self):
        p = good_project()
        p.bars[0].modulus = math.nan
        p.forces[3] = math.inf
        p.distributed[1] = math.nan
        self.assertEqual(codes(dg.diagnose(p)).count(dg.BAD_NUMBER), 3)

    def test_load_and_support_out_of_range(self):
        p = good_project()
        p.forces[4] = 1.0           # узлов только 3
        p.distributed[3] = 1.0      # стержней только 2
        p.supports.add(0)
        c = codes(dg.diagnose(p))
        self.assertIn(dg.FORCE_NODE_RANGE, c)
        self.assertIn(dg.DIST_BAR_RANGE, c)
        self.assertIn(dg.SUPPORT_NODE_RANGE, c)

    def test_only_invalid_support_means_not_fixed(self):
        p = good_project()
        p.supports = {7}
        c = codes(dg.diagnose(p))
        self.assertIn(dg.SUPPORT_NODE_RANGE, c)
        self.assertIn(dg.NO_SUPPORTS, c)

    def test_force_on_support_is_only_a_warning(self):
        p = good_project()
        p.forces = {1: 5.0}         # сила на опоре; погонная нагрузка остаётся
        issues = dg.diagnose(p)
        self.assertEqual(codes(issues), [dg.FORCE_AT_SUPPORT])
        self.assertFalse(dg.has_errors(issues))

    def test_no_loads_warning(self):
        p = good_project()
        p.forces.clear()
        p.distributed.clear()
        issues = dg.diagnose(p)
        self.assertEqual(codes(issues), [dg.NO_LOADS])
        self.assertFalse(dg.has_errors(issues))

    def test_only_distributed_load_is_enough(self):
        p = good_project()
        p.forces.clear()
        self.assertEqual(dg.diagnose(p), [])


class TextFormatTests(unittest.TestCase):
    def test_parse_example_file(self):
        p = tf.TextFormat().read(EXAMPLE)
        self.assertEqual(p.n_bars, 2)
        self.assertEqual(p.forces, {3: 10000.0})
        self.assertEqual(p.distributed, {2: 500.0})
        self.assertEqual(p.supports, {1})
        self.assertEqual(p.bars[1].area, 2e-4)
        self.assertEqual(dg.diagnose(p), [])

    def test_decimal_comma(self):
        p = tf.parse("[BARS]\n1,5 1e-4 2e11 1.6e8\n[SUPPORTS]\n1\n")
        self.assertEqual(p.bars[0].length, 1.5)

    def test_legacy_fifth_column_becomes_distributed_load(self):
        p = tf.parse("[BARS]\n1 1 1 1 0\n2 1 1 1 7.5\n")
        self.assertEqual(p.n_bars, 2)
        self.assertEqual(p.distributed, {2: 7.5})

    def test_roundtrip(self):
        p = good_project()
        self.assertEqual(tf.parse(tf.dumps(p)), p)

    def test_errors_report_line_number(self):
        with self.assertRaises(tf.FormatError) as ctx:
            tf.parse("[BARS]\n1 2 3 4\n1 abc 3 4\n")
        self.assertEqual(ctx.exception.line, 3)

    def test_bad_inputs(self):
        bad = [
            "1 2 3 4\n",                         # данные вне раздела
            "[WRONG]\n",                         # неизвестный раздел
            "[BARS]\n1 2 3\n",                   # мало чисел
            "[FORCES]\n2.5 10\n",                # номер узла не целый
            "[FORCES]\n2 10\n2 20\n",            # дубль силы
            "[DISTRIBUTED]\n1 5\n1 6\n",         # дубль погонной нагрузки
            "[DISTRIBUTED]\n1\n",                # нет значения
            "[BARS\n",                           # нет закрывающей скобки
        ]
        for text in bad:
            with self.subTest(text=text):
                with self.assertRaises(tf.FormatError):
                    tf.parse(text)

    def test_file_with_bom(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bom.txt")
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write("[BARS]\n1 1 1 1\n[SUPPORTS]\n1\n")
            self.assertEqual(tf.TextFormat().read(path).n_bars, 1)


class ProjectFileTests(unittest.TestCase):
    def test_roundtrip(self):
        p = good_project()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.json")
            save_project(p, path)
            self.assertEqual(load_project(path), p)

    def test_version_1_file_is_migrated(self):
        old = {"version": 1, "title": "старый",
               "bars": [{"length": 1, "area": 1, "modulus": 1, "allowable": 1, "q": 0.0},
                        {"length": 2, "area": 1, "modulus": 1, "allowable": 1, "q": 300.0}],
               "forces": {"3": 10.0}, "supports": [1]}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "old.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(old, f)
            p = load_project(path)
        self.assertEqual(p.distributed, {2: 300.0})
        self.assertEqual(p.forces, {3: 10.0})
        self.assertEqual(p.n_bars, 2)

    def test_broken_files(self):
        with tempfile.TemporaryDirectory() as d:
            for name, content in [("a.json", "не json"), ("b.json", "[1, 2]"),
                                  ("c.json", '{"version": 2}'),
                                  ("d.json", '{"version": 99, "bars": []}')]:
                path = os.path.join(d, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                with self.subTest(name=name):
                    with self.assertRaises(ProjectFileError):
                        load_project(path)


class CalculatorTests(unittest.TestCase):
    def test_values(self):
        p = good_project()
        self.assertAlmostEqual(bar_stiffness(p.bars[0]), 2e11 * 1e-4 / 1.0)
        self.assertEqual(total_length(p), 3.0)
        self.assertEqual(node_coordinates(p), [0.0, 1.0, 3.0])
        self.assertEqual(node_coordinates(Project()), [])


if __name__ == "__main__":
    unittest.main()
