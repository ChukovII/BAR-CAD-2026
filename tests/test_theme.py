"""Тема оформления: проверки без Qt (цвета и таблица стилей – обычные строки)."""
import re
import unittest

from barcad.ui.theme import tokens
from barcad.ui.theme.qss import build_qss, chevron_svg, color_map


class ThemeTests(unittest.TestCase):
    def test_all_tokens_are_hex_colors(self):
        for name, value in color_map().items():
            self.assertRegex(value, r"^#[0-9A-Fa-f]{6}$", name)

    def test_qss_has_no_unresolved_placeholders(self):
        qss = build_qss("C:/tmp/chevron.svg")
        self.assertNotIn("$", qss)
        self.assertIn(tokens.ACCENT, qss)
        self.assertIn("C:/tmp/chevron.svg", qss)

    def test_qss_braces_balanced(self):
        qss = build_qss("x.svg")
        self.assertEqual(qss.count("{"), qss.count("}"))
        for chunk in re.findall(r"\{([^{}]*)\}", qss):       # каждое свойство заканчивается «;»
            for declaration in filter(str.strip, chunk.split(";")):
                self.assertIn(":", declaration, declaration)

    def test_chevron_is_svg(self):
        self.assertTrue(chevron_svg().startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
