"""Тесты процессора и файла результатов."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.model import Bar, Project
from barcad.core.project_file import load_project
from barcad.core.sample import sample_project
from barcad.processor.results_file import (ResultsFileError, load_results, make_results,
                                           project_hash, results_path_for, save_results)
from barcad.processor.solver import ProcessorError, assemble, solve

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def reference():
    with open(os.path.join(EXAMPLES, "reference_results.json"), encoding="utf-8") as f:
        return json.load(f)["problems"]


def example(name) -> Project:
    return load_project(os.path.join(EXAMPLES, "projects", f"{name}.json"))


class AssembleTests(unittest.TestCase):
    def test_matrix_and_rhs_of_two_bars(self):
        p = Project(bars=[Bar(1, 2, 3, 9), Bar(2, 2, 3, 9)], supports={1},
                    forces={3: 5.0}, distributed={2: 4.0})
        a, b = assemble(p)
        k1, k2 = 3 * 2 / 1, 3 * 2 / 2
        np.testing.assert_allclose(a, [[k1, -k1, 0], [-k1, k1 + k2, -k2], [0, -k2, k2]])
        np.testing.assert_allclose(b, [0, 4.0, 4.0 + 5.0])     # q·L/2 = 4 на каждом конце

    def test_matrix_is_symmetric_tridiagonal_with_zero_row_sums(self):
        a, _ = assemble(sample_project())
        np.testing.assert_allclose(a, a.T)
        np.testing.assert_allclose(a.sum(axis=1), 0, atol=1e-6)
        self.assertEqual(np.count_nonzero(np.triu(a, 2)), 0)


class ReferenceProblemsTests(unittest.TestCase):
    def test_displacements_match_reference(self):
        for name, ref in reference().items():
            with self.subTest(problem=name):
                result = solve(example(name))
                np.testing.assert_allclose(result.displacements, ref["displacements"], atol=1e-9)

    def test_supported_nodes_do_not_move(self):
        for name in reference():
            with self.subTest(problem=name):
                project = example(name)
                result = solve(project)
                for node in project.supports:
                    self.assertEqual(result.displacements[node - 1], 0.0)

    def test_end_reactions_match_axial_forces(self):
        # заделка слева: R = -N в начале первого стержня; справа: R = N в конце последнего
        for name, ref in reference().items():
            with self.subTest(problem=name):
                project = example(name)
                result = solve(project)
                n = project.n_nodes
                if 1 in project.supports:
                    self.assertAlmostEqual(result.reactions[1], -ref["axial_forces"][0][0], places=9)
                if n in project.supports:
                    self.assertAlmostEqual(result.reactions[n], ref["axial_forces"][-1][1], places=9)

    def test_equilibrium_holds(self):
        for name in reference():
            with self.subTest(problem=name):
                result = solve(example(name))
                self.assertLess(result.equilibrium_error, 1e-12)
                self.assertAlmostEqual(sum(result.reactions.values()) + sum(result.rhs), 0.0, places=9)


class EdgeCaseTests(unittest.TestCase):
    def test_all_nodes_supported(self):
        p = Project(bars=[Bar(1, 1, 1, 9)], supports={1, 2}, distributed={1: 4.0})
        result = solve(p)
        self.assertEqual(result.displacements, [0.0, 0.0])
        self.assertEqual(result.reactions, {1: -2.0, 2: -2.0})
        self.assertEqual(result.equilibrium_error, 0.0)

    def test_no_loads_gives_zero_solution(self):
        p = Project(bars=[Bar(1, 1, 1, 9)], supports={1})
        result = solve(p)
        self.assertEqual(result.displacements, [0.0, 0.0])
        self.assertEqual(result.reactions, {1: 0.0})
        self.assertEqual(result.equilibrium_error, 0.0)

    def test_single_support_in_the_middle(self):
        p = Project(bars=[Bar(1, 1, 1, 9), Bar(1, 1, 1, 9)], supports={2}, forces={1: 1.0, 3: -1.0})
        result = solve(p)
        np.testing.assert_allclose(result.displacements, [1.0, 0.0, -1.0])
        self.assertAlmostEqual(result.reactions[2], 0.0)

    def test_very_different_stiffness(self):
        p = Project(bars=[Bar(1, 1e-6, 2e11, 1e9), Bar(1, 1, 2e11, 1e9)], supports={1}, forces={3: 1.0})
        result = solve(p)
        self.assertLess(result.equilibrium_error, 1e-9)

    def test_invalid_data_is_refused_with_issues(self):
        cases = {
            "нет опор": Project(bars=[Bar(1, 1, 1, 1)], forces={2: 1.0}),
            "нулевая длина": Project(bars=[Bar(0, 1, 1, 1)], supports={1}),
            "нет стержней": Project(),
            "сила в несуществующем узле": Project(bars=[Bar(1, 1, 1, 1)], supports={1}, forces={5: 1.0}),
            "nan": Project(bars=[Bar(float("nan"), 1, 1, 1)], supports={1}),
        }
        for label, project in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ProcessorError) as ctx:
                    solve(project)
                self.assertTrue(ctx.exception.issues)
                self.assertTrue(all(i.is_error for i in ctx.exception.issues))


class ResultsFileTests(unittest.TestCase):
    def test_roundtrip(self):
        p = example("task_3")
        results = make_results(p, solve(p))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.json")
            save_results(results, path)
            loaded = load_results(path)
        self.assertEqual(loaded, results)

    def test_hash_ignores_title_and_number_type_but_not_data(self):
        p = example("task_2")
        base = project_hash(p)
        p.title = "другое название"
        self.assertEqual(project_hash(p), base)
        q = example("task_2")
        q.bars[0].length = int(q.bars[0].length)          # 1 вместо 1.0
        self.assertEqual(project_hash(q), base)
        r = example("task_2"); r.bars[1].area = 5.0
        self.assertNotEqual(project_hash(r), base)
        s = example("task_2"); s.forces[2] = 3.5
        self.assertNotEqual(project_hash(s), base)
        t = example("task_2"); t.supports.add(2)
        self.assertNotEqual(project_hash(t), base)
        u = example("task_2"); u.distributed[1] = 1.0
        self.assertNotEqual(project_hash(u), base)

    def test_results_path(self):
        self.assertEqual(os.path.basename(results_path_for("/a/b/task.json")), "task.results.json")
        self.assertEqual(os.path.basename(results_path_for("KR2.json")), "KR2.results.json")

    def test_broken_files(self):
        with tempfile.TemporaryDirectory() as d:
            bad = {"a.json": "не json", "b.json": "[1]", "c.json": '{"version": 1}',
                   "d.json": '{"version": 7}'}
            for name, content in bad.items():
                path = os.path.join(d, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                with self.subTest(name=name):
                    with self.assertRaises(ResultsFileError):
                        load_results(path)


if __name__ == "__main__":
    unittest.main()
