"""Оформленное заключение вкладки «Анализ» (без Qt)."""
import math
import unittest

from barcad.postprocessor.fields import Analysis, BarAnalysis
from barcad.ui.analysis_html import analysis_html


def _analysis(ok: bool) -> Analysis:
    bar = BarAnalysis(1, 1.25, 0.25, 1.25, 0.25, 1.25 if not ok else 0.5, 0.0, 1.0,
                      0.8 if not ok else 2.0, ok)
    return Analysis(bars=[bar], all_ok=ok, failing=[] if ok else [1], governing_bar=1, max_sigma=1.25,
                    max_sigma_x=0.0, min_margin=0.8 if not ok else 2.0, max_u=1.0, max_u_bar=2,
                    max_u_x=3.0, equilibrium_error=2.47e-17)


class AnalysisHtmlTests(unittest.TestCase):
    def test_failing_case(self):
        text = analysis_html(_analysis(False))
        self.assertIn("НЕ ВЫПОЛНЕНА", text)
        self.assertIn("для стержней 1.", text)
        self.assertIn("← прочность не обеспечена", text)
        self.assertIn("Проверка равновесия", text)

    def test_ok_case(self):
        text = analysis_html(_analysis(True))
        self.assertIn("ВЫПОЛНЕНА", text)
        self.assertNotIn("НЕ ВЫПОЛНЕНА", text)
        self.assertNotIn("← прочность", text)

    def test_escapes_html(self):
        self.assertNotIn("<script", analysis_html(_analysis(True)))


if __name__ == "__main__":
    unittest.main()
