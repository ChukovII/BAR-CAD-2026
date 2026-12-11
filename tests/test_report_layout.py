"""Оформление отчёта: рисунок под ширину страницы, подписи таблиц, управление разрывами страниц."""
import unittest
import xml.etree.ElementTree as ET

from barcad.postprocessor.figure import build_figure_svg
from barcad.postprocessor.report import build_report_html, build_report_parts
from test_postprocessor import make_results, reference, solved


class FigureLayoutTests(unittest.TestCase):
    def test_figure_for_page_width_is_well_formed(self):
        for name in reference():
            with self.subTest(problem=name):
                project, result = solved(name)
                root = ET.fromstring(build_figure_svg(project, result.displacements, width=666))
                self.assertEqual(root.get("width"), "666")

    def test_dimension_labels_without_bar_circles(self):
        project, result = solved("task_5")
        svg = build_figure_svg(project, result.displacements)
        for i in range(1, project.n_bars + 1):
            self.assertIn(f"L{'₀₁₂₃₄₅₆₇₈₉'[i]} =", svg)
        self.assertNotIn('r="11"', svg)                 # кружков с номерами стержней больше нет
        self.assertIn("Times New Roman", svg)


class ReportLayoutTests(unittest.TestCase):
    def setUp(self):
        self.project, result = solved("kr_2")
        self.results = make_results(self.project, result)

    def test_every_table_has_a_lead(self):
        html, leads = build_report_parts(self.project, self.results, for_pdf=True)
        self.assertEqual(html.count("<table"), len(leads))
        for lead in leads:
            self.assertIn(lead, html)

    def test_page_break_goes_before_the_lead_of_that_table_only(self):
        html, leads = build_report_parts(self.project, self.results, for_pdf=True, page_breaks=frozenset({2}))
        self.assertEqual(html.count("page-break-before"), 1)
        self.assertIn(leads[2], html[html.index("page-break-before"):][:200])

    def test_strict_pdf_markup(self):
        html = build_report_html(self.project, self.results, for_pdf=True)
        self.assertIn("Times New Roman", html)
        self.assertNotIn("auto", html)
        self.assertIn("Таблица 1 — Стержни", html)
        self.assertIn("Рисунок 1 —", html)
        self.assertIn('bgcolor="#000000"', html)        # тонкая чёрная сетка, как в таблицах Word


if __name__ == "__main__":
    unittest.main()
