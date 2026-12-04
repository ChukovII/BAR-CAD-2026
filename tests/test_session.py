"""Тесты сессии: доступ к модулям, расчёт, устаревание и файлы результатов."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from fixtures import sample_project
from barcad.core.model import Bar, Project
from barcad.processor.results_file import ResultsFileError, load_results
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
        s.set_project(project or sample_project(), self.path)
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

    def test_valid_project_opens_processor_but_not_postprocessor(self):
        s = self.opened()
        self.assertTrue(s.processor_status()[0])
        ok, message = s.postprocessor_status()
        self.assertFalse(ok)
        self.assertIn("Нет результатов", message)
        self.assertEqual(s.project_description(), "Текущий проект: task.json")

    def test_warnings_do_not_block_processor(self):
        p = Project(bars=[Bar(1, 1, 1, 1)], supports={1}, forces={1: 5.0}, distributed={1: 1.0})
        ok, message = self.opened(p).processor_status()      # сила на опоре: только предупреждение
        self.assertTrue(ok)
        self.assertIn("Предупреждений: 1", message)

    def test_calculation_keeps_results_in_memory_and_writes_nothing(self):
        s = self.opened()
        results = s.calculate()
        self.assertEqual(len(results.displacements), 4)
        self.assertTrue(s.postprocessor_status()[0])
        self.assertEqual(os.listdir(self.dir), [])            # никаких файлов без команды пользователя

    def test_saving_project_with_same_data_keeps_results(self):
        s = self.opened()
        s.calculate()
        renamed = sample_project()
        renamed.title = "другое название"                      # название на расчёт не влияет
        s.save_project(renamed, self.path)
        self.assertTrue(s.postprocessor_status()[0])
        self.assertFalse(s.stale_results)

    def test_saving_changed_project_makes_results_stale(self):
        s = self.opened()
        s.calculate()
        changed = sample_project()
        changed.forces[4] = 12345.0
        s.save_project(changed, self.path)
        ok, message = s.postprocessor_status()
        self.assertFalse(ok)
        self.assertIn("устарели", message)
        self.assertTrue(s.stale_results)
        s.calculate()                                          # после нового расчёта всё актуально
        self.assertTrue(s.postprocessor_status()[0])
        self.assertFalse(s.stale_results)

    def test_opening_another_project_drops_results_without_stale_message(self):
        s = self.opened()
        s.calculate()
        other = Project(bars=[Bar(1, 1, 1, 1)], supports={1}, forces={2: 1.0})
        s.set_project(other, os.path.join(self.dir, "other.json"))
        ok, message = s.postprocessor_status()
        self.assertFalse(ok)
        self.assertIn("Нет результатов", message)
        self.assertFalse(s.stale_results)

    def test_save_and_load_results_file(self):
        s = self.opened()
        s.calculate()
        target = os.path.join(self.dir, "где-то", "res.json")
        os.makedirs(os.path.dirname(target))
        s.save_results(target)
        self.assertEqual(load_results(target), s.results)
        again = self.opened()                                  # новая сессия того же проекта
        self.assertFalse(again.postprocessor_status()[0])
        again.load_results_file(target)
        self.assertTrue(again.postprocessor_status()[0])
        self.assertEqual(again.results.displacements, s.results.displacements)

    def test_results_of_another_project_are_rejected(self):
        s = self.opened()
        s.calculate()
        target = os.path.join(self.dir, "res.json")
        s.save_results(target)
        other = self.opened(Project(bars=[Bar(2, 1, 1, 1)], supports={1}, forces={2: 1.0}))
        with self.assertRaises(ResultsFileError):
            other.load_results_file(target)
        self.assertIsNone(other.results)

    def test_results_file_errors(self):
        s = Session()
        with self.assertRaises(ResultsFileError):
            s.load_results_file(os.path.join(self.dir, "res.json"))      # нет проекта
        s = self.opened()
        with self.assertRaises(ProcessorError):
            s.save_results(os.path.join(self.dir, "res.json"))           # нечего сохранять
        broken = os.path.join(self.dir, "broken.json")
        with open(broken, "w", encoding="utf-8") as f:
            f.write("мусор")
        with self.assertRaises(ResultsFileError):
            s.load_results_file(broken)

    def test_clear_resets_everything_but_remembers_last_folder(self):
        s = self.opened()
        s.last_dir = self.dir
        s.calculate()
        s.clear()
        self.assertFalse(s.processor_status()[0])
        self.assertFalse(s.postprocessor_status()[0])
        self.assertEqual(s.last_dir, self.dir)

    def test_session_keeps_its_own_copy_of_the_project(self):
        project = sample_project()
        s = Session()
        s.set_project(project, self.path)
        project.forces[2] = 777.0
        self.assertEqual(s.project.forces[2], -5000.0)


if __name__ == "__main__":
    unittest.main()
