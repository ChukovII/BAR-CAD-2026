"""Тесты сессии: доступ к модулям, расчёт, устаревание результатов."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barcad.core.model import Bar, Project
from barcad.core.project_file import save_project
from barcad.core.sample import sample_project
from barcad.processor.results_file import results_path_for
from barcad.processor.solver import ProcessorError
from barcad.ui.session import Session


class SessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, "task.json")

    def tearDown(self):
        self._tmp.cleanup()

    def opened(self, project=None) -> Session:
        s = Session()
        project = project or sample_project()
        save_project(project, self.path)
        s.set_project(project, self.path)
        return s

    def test_without_project_nothing_is_available(self):
        s = Session()
        ok_proc, msg_proc = s.processor_status()
        ok_post, msg_post = s.postprocessor_status()
        self.assertFalse(ok_proc)
        self.assertFalse(ok_post)
        self.assertIn("файл проекта", msg_proc)
        self.assertIn("файл проекта", msg_post)
        self.assertIn("не выбран", s.project_description())
        with self.assertRaises(ProcessorError):
            s.calculate()

    def test_project_with_errors_blocks_processor(self):
        bad = Project(bars=[Bar(1, 1, 1, 1)], forces={2: 1.0})       # нет опор
        s = self.opened(bad)
        ok, message = s.processor_status()
        self.assertFalse(ok)
        self.assertIn("ошибки", message)
        with self.assertRaises(ProcessorError):
            s.calculate()
        self.assertIsNone(s.results)
        self.assertFalse(os.path.exists(results_path_for(self.path)))

    def test_valid_project_opens_processor_but_not_postprocessor(self):
        s = self.opened()
        self.assertTrue(s.processor_status()[0])
        ok, message = s.postprocessor_status()
        self.assertFalse(ok)
        self.assertIn("Нет результатов", message)
        self.assertEqual(s.project_description(), "Текущий проект: task.json")

    def test_warnings_do_not_block_processor(self):
        p = Project(bars=[Bar(1, 1, 1, 1)], supports={1}, forces={1: 5.0}, distributed={1: 1.0})
        s = self.opened(p)                      # сила на опоре: только предупреждение
        ok, message = s.processor_status()
        self.assertTrue(ok)
        self.assertIn("Предупреждений: 1", message)

    def test_calculation_saves_results_and_opens_postprocessor(self):
        s = self.opened()
        results = s.calculate()
        self.assertTrue(os.path.exists(results_path_for(self.path)))
        self.assertEqual(len(results.displacements), 4)
        self.assertTrue(s.postprocessor_status()[0])

    def test_results_are_found_when_project_is_reopened(self):
        self.opened().calculate()
        again = Session()
        again.set_project(sample_project(), self.path)
        self.assertTrue(again.postprocessor_status()[0])

    def test_changed_project_makes_results_stale(self):
        self.opened().calculate()
        changed = sample_project()
        changed.forces[4] = 12345.0
        again = Session()
        again.set_project(changed, self.path)
        ok, message = again.postprocessor_status()
        self.assertFalse(ok)
        self.assertIn("устарели", message)
        self.assertTrue(again.stale_results)
        again.calculate()                              # после нового расчёта всё снова актуально
        self.assertTrue(again.postprocessor_status()[0])
        self.assertFalse(again.stale_results)

    def test_title_change_keeps_results_valid(self):
        self.opened().calculate()
        renamed = sample_project()
        renamed.title = "новое название"
        again = Session()
        again.set_project(renamed, self.path)
        self.assertTrue(again.postprocessor_status()[0])

    def test_corrupted_results_file_is_ignored(self):
        with open(results_path_for(self.path), "w", encoding="utf-8") as f:
            f.write("мусор")
        s = self.opened()
        self.assertIsNone(s.results)
        self.assertFalse(s.stale_results)
        self.assertIn("Нет результатов", s.postprocessor_status()[1])

    def test_clear_resets_everything(self):
        s = self.opened()
        s.calculate()
        s.clear()
        self.assertFalse(s.processor_status()[0])
        self.assertFalse(s.postprocessor_status()[0])
        self.assertIsNone(s.results_path)

    def test_failed_save_keeps_results_in_memory(self):
        s = Session()
        s.set_project(sample_project(), os.path.join(self.dir, "нет_такой_папки", "task.json"))
        with self.assertRaises(OSError):
            s.calculate()
        self.assertIsNotNone(s.results)

    def test_session_keeps_its_own_copy_of_the_project(self):
        project = sample_project()
        s = Session()
        s.set_project(project, self.path)
        project.forces[2] = 777.0
        self.assertEqual(s.project.forces[2], -5000.0)


if __name__ == "__main__":
    unittest.main()
