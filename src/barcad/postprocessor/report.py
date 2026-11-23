"""Отчёт по решению задачи: самодостаточный HTML-файл с таблицами и эпюрами (SVG)."""
from __future__ import annotations

import html
import math

from ..core.calculator import node_coordinates
from ..core.model import Project
from ..processor.results_file import Results
from .fields import COMPONENT_NAMES, COMPONENTS, Analysis, analyze, epure_series

SVG_FILL = "#7da5d7"
SVG_STROKE = "#1f4e8c"


def _fmt(x) -> str:
    if isinstance(x, float) and math.isinf(x):
        return "∞"
    if not isinstance(x, (int, float)):
        return html.escape(str(x))
    return "0" if x == 0 else f"{x:.6g}"


def _table(headers: list[str], rows: list[list[str]], css: str = "") -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<table class="{css}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def epure_svg(project: Project, displacements, component: str,
              width: int = 900, height: int = 190) -> str:
    """Эпюра компоненты вдоль всей конструкции (абсцисса — глобальная координата)."""
    xs = node_coordinates(project)
    total = xs[-1]
    series = epure_series(project, displacements, component)
    v_max = max((abs(v) for s in series for _, v in s), default=0.0) or 1.0
    left, right, top, bottom = 70, 40, 34, 34
    plot_w = width - left - right
    base_y = top + (height - top - bottom) / 2
    half = (height - top - bottom) / 2 - 6

    def px(x: float) -> float:
        return left + x / total * plot_w

    def py(v: float) -> float:
        return base_y - v / v_max * half

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="12">',
             f'<text x="8" y="18" font-weight="bold">{html.escape(COMPONENT_NAMES[component])}</text>',
             f'<line x1="{left}" y1="{base_y:.1f}" x2="{left + plot_w}" y2="{base_y:.1f}" '
             f'stroke="#555" stroke-width="1"/>']
    for k, x in enumerate(xs, start=1):
        parts.append(f'<line x1="{px(x):.1f}" y1="{top - 6}" x2="{px(x):.1f}" y2="{height - bottom + 6}" '
                     f'stroke="#bbb" stroke-dasharray="3,3"/>')
        parts.append(f'<text x="{px(x):.1f}" y="{height - 10}" text-anchor="middle">{k}</text>')
    for points in series:
        coords = [(px(points[0][0]), base_y)] + [(px(x), py(v)) for x, v in points] \
                 + [(px(points[-1][0]), base_y)]
        text = " ".join(f"{a:.1f},{b:.1f}" for a, b in coords)
        parts.append(f'<polygon points="{text}" fill="{SVG_FILL}" fill-opacity="0.55" '
                     f'stroke="{SVG_STROKE}" stroke-width="1.5"/>')
        for x, v in (points[0], points[-1]):
            if v != 0:
                y = py(v) - 5 if v > 0 else py(v) + 14
                anchor = "start" if x == points[0][0] else "end"
                parts.append(f'<text x="{px(x):.1f}" y="{y:.1f}" text-anchor="{anchor}" '
                             f'fill="#222">{_fmt(v)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def build_report_html(project: Project, results: Results, analysis: Analysis | None = None,
                      project_name: str = "") -> str:
    d = results.displacements
    if analysis is None:
        analysis = analyze(project, d, results.equilibrium_error)
    xs = node_coordinates(project)
    title = project.title or project_name or "Расчёт стержневой системы"

    bars_in = [[str(i), _fmt(b.length), _fmt(b.area), _fmt(b.modulus), _fmt(b.allowable),
                _fmt(project.distributed.get(i, 0.0))]
               for i, b in enumerate(project.bars, start=1)]
    forces = [[str(n), _fmt(f)] for n, f in sorted(project.forces.items())]
    supports = ", ".join(str(n) for n in sorted(project.supports)) or "—"
    nodes = [[str(i + 1), _fmt(xs[i]), _fmt(d[i]),
              _fmt(results.reactions[i + 1]) if (i + 1) in results.reactions else ""]
             for i in range(len(d))]
    bars_out = [[str(a.bar), _fmt(a.n_start), _fmt(a.n_end), _fmt(a.sigma_start), _fmt(a.sigma_end),
                 _fmt(a.sigma_max), _fmt(a.allowable), _fmt(a.margin),
                 "выполнено" if a.ok else "НЕ ВЫПОЛНЕНО"] for a in analysis.bars]

    if analysis.all_ok:
        tightest = min(analysis.bars, key=lambda item: item.margin)
        verdict = (f"Условие прочности |σ| ≤ [σ] выполняется для всех стержней. Наименьший "
                   f"коэффициент запаса {_fmt(tightest.margin)} (стержень {tightest.bar}).")
        verdict_class = "ok"
    else:
        verdict = ("Условие прочности |σ| ≤ [σ] НЕ выполняется для стержней: "
                   + ", ".join(str(n) for n in analysis.failing) + ".")
        verdict_class = "bad"

    balance_ok = analysis.equilibrium_error <= 1e-9
    svgs = "\n".join(epure_svg(project, d, c) for c in COMPONENTS)

    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
body {{ font-family: sans-serif; max-width: 960px; margin: 24px auto; padding: 0 12px; color: #222; }}
h1 {{ font-size: 22px; }} h2 {{ font-size: 17px; margin-top: 28px; border-bottom: 1px solid #ccc; }}
table {{ border-collapse: collapse; margin: 8px 0; }}
th, td {{ border: 1px solid #bbb; padding: 4px 10px; text-align: right; }}
th {{ background: #eee; }}
.ok {{ color: #1d7a3a; font-weight: bold; }} .bad {{ color: #b3261e; font-weight: bold; }}
.meta {{ color: #666; font-size: 13px; }}
</style></head><body>
<h1>Отчёт по расчёту: {html.escape(title)}</h1>
<p class="meta">Расчёт выполнен: {html.escape(results.created or "—")}. Положительное направление
сил, нагрузок и перемещений — вдоль оси вправо. Единицы измерения — те, в которых введены данные.</p>

<h2>Исходные данные</h2>
{_table(["Стержень", "L", "A", "E", "[σ]", "q"], bars_in)}
{_table(["Узел", "F"], forces) if forces else "<p>Узловых сил нет.</p>"}
<p>Узлы с опорами: {supports}.</p>

<h2>Результаты расчёта (процессор)</h2>
{_table(["Узел", "x", "Δ — перемещение", "R — реакция опоры"], nodes)}
<p>Проверка равновесия: относительная невязка {analysis.equilibrium_error:.2e} —
{"выполнена" if balance_ok else "НЕ выполнена"}.</p>

<h2>Продольные силы и напряжения (постпроцессор)</h2>
{_table(["Стержень", "N в начале", "N в конце", "σ в начале", "σ в конце", "|σ|max", "[σ]",
         "Запас [σ]/|σ|max", "Прочность"], bars_out)}
<p class="{verdict_class}">{html.escape(verdict)}</p>
<p>Наибольшее по модулю напряжение |σ| = {_fmt(analysis.max_sigma)} (стержень
{analysis.governing_bar}, x = {_fmt(analysis.max_sigma_x)}). Наибольшее по модулю перемещение
|u| = {_fmt(analysis.max_u)} (стержень {analysis.max_u_bar}, x = {_fmt(analysis.max_u_x)}).</p>

<h2>Эпюры</h2>
{svgs}
</body></html>
"""


def analysis_text(analysis: Analysis) -> str:
    """Текстовое заключение по результатам расчёта (вкладка «Анализ»)."""
    lines = []
    if analysis.all_ok:
        lines.append("Проверка прочности |σ| ≤ [σ]: ВЫПОЛНЕНА для всех стержней.")
    else:
        lines.append("Проверка прочности |σ| ≤ [σ]: НЕ ВЫПОЛНЕНА для стержней "
                     + ", ".join(str(n) for n in analysis.failing) + ".")
    lines.append("")
    for a in analysis.bars:
        sign = "≤" if a.ok else ">"
        lines.append(f"Стержень {a.bar}: |σ|max = {_fmt(a.sigma_max)} {sign} [σ] = {_fmt(a.allowable)}, "
                     f"запас {_fmt(a.margin)}" + ("" if a.ok else "  ← прочность не обеспечена"))
    lines.append("")
    lines.append(f"Наибольшее по модулю напряжение: {_fmt(analysis.max_sigma)} — стержень "
                 f"{analysis.governing_bar}, координата X = {_fmt(analysis.max_sigma_x)}.")
    lines.append(f"Наименьший коэффициент запаса: {_fmt(analysis.min_margin)}.")
    lines.append(f"Наибольшее по модулю перемещение: {_fmt(analysis.max_u)} — стержень "
                 f"{analysis.max_u_bar}, координата X = {_fmt(analysis.max_u_x)}.")
    verdict = "выполнена" if analysis.equilibrium_error <= 1e-9 else "НЕ выполнена"
    lines.append(f"Проверка равновесия: относительная невязка {analysis.equilibrium_error:.2e} — {verdict}.")
    return "\n".join(lines)
