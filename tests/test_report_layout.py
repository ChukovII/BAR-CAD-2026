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
        self.assertIn("Таблица 1. Стержни", html)
        self.assertIn("Рисунок 1.", html)
        self.assertIn('bgcolor="#262626"', html)        # сплошная тёмная сетка в стиле таблиц Word


if __name__ == "__main__":
    unittest.main()


class DenseSchemeTests(unittest.TestCase):
    """Десятки стержней: подписи не накладываются и не выходят за рисунок."""

    @staticmethod
    def _project(n: int):
        from barcad.core.model import Bar, Project
        bars = [Bar(1.0 + (i % 3), 1, 1, 9) for i in range(n)]
        return Project(bars=bars, supports={1, n + 1}, forces={k: (-1) ** k * (k + 3.5) for k in range(2, n + 1, 3)},
                       distributed={k: (-1) ** k * (k + 1.25) for k in range(1, n + 1, 2)}, title="много стержней")

    def test_labels_do_not_overlap_and_stay_inside(self):
        from barcad.processor.solver import solve
        ns = "{http://www.w3.org/2000/svg}"
        for count in (10, 24, 40):
            with self.subTest(bars=count):
                project = self._project(count)
                svg = build_figure_svg(project, solve(project).displacements, width=666)
                root = ET.fromstring(svg)
                canvas_w = float(root.get("viewBox").split()[2])        # координаты текста – в системе viewBox
                self.assertEqual(root.get("width"), "666")
                boxes = []
                for t in root.iter(ns + "text"):
                    x, y, size = float(t.get("x")), float(t.get("y")), float(t.get("font-size"))
                    if not t.text or not t.text.startswith(("F", "q", "L")):
                        continue
                    w = len(t.text) * size * 0.5
                    anchor = t.get("text-anchor")
                    left = x - w / 2 if anchor == "middle" else x - w if anchor == "end" else x
                    boxes.append((left, y - size, left + w, y, t.text))
                for box in boxes:
                    self.assertGreaterEqual(box[0], 0)
                    self.assertLessEqual(box[2], canvas_w + 1)
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        overlap = a[0] < b[2] - 1 and a[2] > b[0] + 1 and a[1] < b[3] - 1 and a[3] > b[1] + 1
                        self.assertFalse(overlap, f"{a[4]} накладывается на {b[4]}")


class UniformSizeTests(unittest.TestCase):
    """Подписи одного вида имеют один размер шрифта, стрелки – одну длину, даже на сложной схеме."""
    ns = "{http://www.w3.org/2000/svg}"

    @staticmethod
    def _complex():
        from barcad.core.model import Bar, Project
        lengths = [3, 2, 3, 2, 3, 4, 3, 2, 3, 3]
        bars = [Bar(l, 1, 1, 9) for l in lengths]
        return Project(bars=bars, supports={1, 11}, forces={2: -2.0, 3: -3.0, 5: -4.0, 8: -8.0},
                       distributed={2: 2.0, 3: 3.0, 6: -7.0, 8: 5.0, 9: 5.0, 10: 4.0})

    def _sizes(self, svg, prefixes):
        root = ET.fromstring(svg)
        return {float(t.get("font-size")) for t in root.iter(self.ns + "text")
                if t.text and t.text.startswith(prefixes)}

    def test_scheme_labels_have_one_size_on_complex_scheme(self):
        from barcad.processor.solver import solve
        project = self._complex()
        for width in (666, 900):
            svg = build_figure_svg(project, solve(project).displacements, width=width)
            self.assertEqual(len(self._sizes(svg, ("F", "q", "L"))), 1)

    def test_epure_numbers_have_one_size(self):
        from barcad.processor.solver import solve
        project = self._complex()
        svg = build_figure_svg(project, solve(project).displacements, width=666)
        root = ET.fromstring(svg)
        sizes = {float(t.get("font-size")) for t in root.iter(self.ns + "text")
                 if t.text and t.text[0] in "-0123456789" and not t.text.isdigit()}
        self.assertEqual(len(sizes), 1)

    def test_force_arrows_have_one_length(self):
        from barcad.processor.solver import solve
        project = self._complex()
        svg = build_figure_svg(project, solve(project).displacements, width=666)
        root = ET.fromstring(svg)
        lengths = {round(abs(float(ln.get("x2")) - float(ln.get("x1"))), 1) for ln in root.iter(self.ns + "line")
                   if ln.get("stroke") == "#c9462c"}
        self.assertEqual(len(lengths), 1)
