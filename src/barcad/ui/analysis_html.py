"""Текст заключения для вкладки «Анализ» с оформлением (HTML). Без Qt, проверяется тестами."""
from __future__ import annotations

import html

from ..postprocessor.fields import Analysis
from ..postprocessor.figure import format_value as fmt
from .theme import tokens as T

EQUILIBRIUM_TOLERANCE = 1e-9


def _bold(text: str) -> str:
    return f'<span style="font-weight:600; color:{T.TEXT}">{html.escape(text)}</span>'


def _colored(text: str, color: str) -> str:
    return f'<span style="font-weight:600; color:{color}">{html.escape(text)}</span>'


def _line(content: str, top: int = 3) -> str:
    return f'<p style="margin:{top}px 0 0 0; font-size:14px; color:{T.TEXT2}">{content}</p>'


def analysis_html(analysis: Analysis) -> str:
    """Те же строки, что в текстовом заключении отчёта, но с выделением главного."""
    parts: list[str] = []
    if analysis.all_ok:
        verdict = _colored("ВЫПОЛНЕНА", T.OK) + " для всех стержней."
    else:
        failing = ", ".join(str(n) for n in analysis.failing)
        verdict = _colored("НЕ ВЫПОЛНЕНА", T.ERR) + f" для стержней {html.escape(failing)}."
    parts.append(f'<p style="margin:0; font-size:18px; font-weight:600; color:{T.TEXT}">'
                 f'Проверка прочности |σ| ≤ [σ]: {verdict}</p>')

    for index, a in enumerate(analysis.bars):
        sign = "≤" if a.ok else ">"
        text = (f"{_bold(f'Стержень {a.bar}:')} |σ|max = {_bold(fmt(a.sigma_max))} {sign} "
                f"[σ] = {html.escape(fmt(a.allowable))}, запас {_bold(fmt(a.margin))}")
        if not a.ok:
            text += "  " + _colored("← прочность не обеспечена", T.ERR)
        parts.append(_line(text, top=14 if index == 0 else 3))

    parts.append(_line(f"Наибольшее по модулю напряжение: {_bold(fmt(analysis.max_sigma))} — стержень "
                       f"{analysis.governing_bar}, координата X = {html.escape(fmt(analysis.max_sigma_x))}.", top=14))
    parts.append(_line(f"Наименьший коэффициент запаса: {_bold(fmt(analysis.min_margin))}."))
    parts.append(_line(f"Наибольшее по модулю перемещение: {_bold(fmt(analysis.max_u))} — стержень "
                       f"{analysis.max_u_bar}, координата X = {html.escape(fmt(analysis.max_u_x))}."))
    if analysis.equilibrium_error <= EQUILIBRIUM_TOLERANCE:
        balance = "выполнена"
    else:
        balance = _colored("НЕ выполнена", T.ERR)
    parts.append(_line(f"Проверка равновесия: относительная невязка {analysis.equilibrium_error:.2e} — {balance}."))
    return "".join(parts)
