"""Тесты операций редактирования цепочки стержней."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.diagnostics import diagnose, has_errors
from barcad.core.editing import delete_bar, delete_bars, move_bar
from barcad.core.model import Bar, Project
from barcad.core.sample import sample_project
from barcad.ui import forms


def lengths(project):
    return [b.length for b in project.bars]


class DeleteTests(unittest.TestCase):
    def setUp(self):
        self.p = sample_project()   # стержни L=1, 2, 1.5; F2=-5000, F4=10000; q2=500; опора в 1

    def test_delete_middle_bar(self):
        new, notes = delete_bar(self.p, 2)
        self.assertEqual(lengths(new), [1.0, 1.5])
        self.assertEqual(new.forces, {2: -5000.0, 3: 10000.0})   # сила узла 4 перешла в узел 3
        self.assertEqual(new.distributed, {})                      # q удалённого стержня ушла
        self.assertEqual(new.supports, {1})
        self.assertTrue(any("Погонная нагрузка стержня 2" in n for n in notes))
        self.assertFalse(has_errors(diagnose(new)))

    def test_delete_last_bar(self):
        new, notes = delete_bar(self.p, 3)
        self.assertEqual(lengths(new), [1.0, 2.0])
        self.assertEqual(new.forces, {2: -5000.0, 3: 10000.0})
        self.assertEqual(new.distributed, {2: 500.0})
        self.assertEqual(notes, [])
        self.assertFalse(has_errors(diagnose(new)))

    def test_delete_first_bar(self):
        new, _ = delete_bar(self.p, 1)
        self.assertEqual(lengths(new), [2.0, 1.5])
        self.assertEqual(new.forces, {1: -5000.0, 3: 10000.0})
        self.assertEqual(new.distributed, {1: 500.0})
        self.assertEqual(new.supports, {1})

    def test_forces_of_merged_nodes_are_summed(self):
        p = Project(bars=[Bar(1, 1, 1, 1)] * 3, supports={1}, forces={2: 5.0, 3: 7.0})
        new, notes = delete_bar(p, 2)
        self.assertEqual(new.forces, {2: 12.0})
        self.assertEqual(len(notes), 1)
        self.assertIn("сложены", notes[0])

    def test_supports_follow_renumbering(self):
        p = Project(bars=[Bar(1, 1, 1, 1)] * 3, supports={1, 4})
        new, _ = delete_bar(p, 2)
        self.assertEqual(new.supports, {1, 3})
        new, _ = delete_bar(Project(bars=[Bar(1, 1, 1, 1)] * 3, supports={3}), 2)
        self.assertEqual(new.supports, {2})        # узлы 2 и 3 слились

    def test_delete_several(self):
        new, _ = delete_bars(self.p, {1, 3})
        self.assertEqual(lengths(new), [2.0])
        self.assertEqual(new.distributed, {1: 500.0})

    def test_delete_only_bar_clears_everything(self):
        p = Project(bars=[Bar(1, 1, 1, 1)], supports={1}, forces={2: 5.0},
                    distributed={1: 3.0}, title="t")
        new, notes = delete_bar(p, 1)
        self.assertEqual(new, Project(title="t"))
        self.assertTrue(notes)

    def test_input_not_modified_and_bad_number(self):
        before = copy.deepcopy(self.p)
        delete_bar(self.p, 2)
        self.assertEqual(self.p, before)
        for bad in (0, 4):
            with self.assertRaises(ValueError):
                delete_bar(self.p, bad)


class MoveTests(unittest.TestCase):
    def setUp(self):
        self.p = sample_project()

    def test_move_bar_with_its_loads(self):
        new = move_bar(self.p, 2, 3)           # порядок стержней: 1, 3, 2
        self.assertEqual(lengths(new), [1.0, 1.5, 2.0])
        self.assertEqual(new.forces, {3: -5000.0, 4: 10000.0})   # F2 уехала со стержнем 2
        self.assertEqual(new.distributed, {3: 500.0})
        self.assertEqual(new.supports, {1})                       # опора осталась на месте

    def test_move_first_bar_to_third(self):
        new = move_bar(self.p, 1, 3)           # порядок: 2, 3, 1
        self.assertEqual(lengths(new), [2.0, 1.5, 1.0])
        self.assertEqual(new.forces, {1: -5000.0, 4: 10000.0})
        self.assertEqual(new.distributed, {1: 500.0})

    def test_move_to_same_place_changes_nothing(self):
        self.assertEqual(move_bar(self.p, 2, 2), self.p)

    def test_move_and_back_restores_project(self):
        self.assertEqual(move_bar(move_bar(self.p, 1, 3), 3, 1), self.p)

    def test_total_load_is_conserved(self):
        new = move_bar(self.p, 1, 3)
        self.assertEqual(sum(new.forces.values()), sum(self.p.forces.values()))
        self.assertEqual(sum(new.distributed.values()), sum(self.p.distributed.values()))

    def test_input_not_modified_and_bad_number(self):
        before = copy.deepcopy(self.p)
        move_bar(self.p, 1, 3)
        self.assertEqual(self.p, before)
        with self.assertRaises(ValueError):
            move_bar(self.p, 1, 4)
        with self.assertRaises(ValueError):
            move_bar(self.p, 0, 1)


class RowMappingTests(unittest.TestCase):
    def test_blank_rows_do_not_count(self):
        rows = [["1", "1", "1", "1"], ["", "", "", ""], ["2", "2", "2", "2"]]
        self.assertEqual(forms.bar_numbers_for_rows(rows, [0]), {1})
        self.assertEqual(forms.bar_numbers_for_rows(rows, [1]), set())
        self.assertEqual(forms.bar_numbers_for_rows(rows, [0, 2]), {1, 2})


if __name__ == "__main__":
    unittest.main()
