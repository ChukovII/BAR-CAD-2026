"""Отчёт по решению задачи: HTML (с рисунком в SVG) или тот же HTML для печати в PDF.

Разметка намеренно простая (атрибуты таблиц, инлайн-стили), чтобы её одинаково выводили
и браузер, и QTextDocument при записи PDF.
"""
from __future__ import annotations

import html

from ..core.calculator import node_coordinates
from ..core.model import Project
from ..processor.results_file import Results
from .fields import Analysis, analyze
from .figure import build_figure_svg, format_value as _fmt

OK_STYLE = "color:#1d7a3a;font-weight:bold"
BAD_STYLE = "color:#b3261e;font-weight:bold"
TABLE_ATTRS = 'border="1" cellspacing="0" cellpadding="4"'


def _table(headers: list[str], rows: list[list[str]], flat: bool = False) -> str:
    """Таблица. flat=True (для PDF): плоская сетка в 1 пиксель — фон таблицы серый, ячейки
    белые, между ними зазор. Обычный border=1 QTextDocument рисует «объёмной» рамкой."""
    if flat:
        head = "".join(f'<th bgcolor="#eeeeee">{html.escape(h)}</th>' for h in headers)
        body = "".join("<tr>" + "".join(f'<td align="right" bgcolor="#ffffff">{c}</td>' for c in row)
                       + "</tr>" for row in rows)
        return (f'<table border="0" cellspacing="1" cellpadding="4" bgcolor="#999999">'
                f"<tr>{head}</tr>{body}</table>")
    head = "".join(f'<th bgcolor="#eeeeee">{html.escape(h)}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f'<td align="right">{cell}</td>' for cell in row) + "</tr>"
                   for row in rows)
    return f"<table {TABLE_ATTRS}><tr>{head}</tr>{body}</table>"


def resolve_report_target(path: str, selected_filter: str = "") -> tuple[str, str]:
    """Формат отчёта и итоговое имя файла по введённому имени и выбранному фильтру диалога.

    Расширение .pdf или .html/.htm в имени главнее фильтра; без расширения (или с другим)
    формат берётся из фильтра, а расширение дописывается. Возвращает ("pdf"|"html", путь).
    """
    lower = path.lower()
    if lower.endswith(".pdf"):
        return "pdf", path
    if lower.endswith((".html", ".htm")):
        return "html", path
    if "pdf" in selected_filter.lower():
        return "pdf", path + ".pdf"
    return "html", path + ".html"


SCREEN_STYLE = """
body { font-family: sans-serif; max-width: 960px; margin: 24px auto; padding: 0 12px; color: #222; }
h1 { font-size: 22px; } h2 { font-size: 17px; margin-top: 28px; border-bottom: 1px solid #ccc; }
table { border-collapse: collapse; margin: 8px 0; }
th, td { padding: 4px 10px; }
"""
# Для QTextDocument (PDF) убраны max-width и «margin: auto»: он трактует auto как реальный
# отступ и сдвигает содержимое. Остальное (шрифт, заголовки, таблицы) — как в браузерной версии.
PDF_STYLE = """
body { font-family: sans-serif; color: #222; }
h1 { font-size: 22px; } h2 { font-size: 17px; margin-top: 28px; border-bottom: 1px solid #ccc; }
th, td { padding: 4px 10px; }
"""


def build_report_html(project: Project, results: Results, analysis: Analysis | None = None,
                      project_name: str = "", figure_html: str | None = None,
                      for_pdf: bool = False) -> str:
    """HTML-текст отчёта. figure_html — чем заменить рисунок (для PDF это тег <img>);
    по умолчанию рисунок вставляется как встроенный SVG. for_pdf — разметка для QTextDocument."""
    d = results.displacements
    if analysis is None:
        analysis = analyze(project, d, results.equilibrium_error)
    if figure_html is None:
        figure_html = build_figure_svg(project, d)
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
        verdict_style = OK_STYLE
    else:
        verdict = ("Условие прочности |σ| ≤ [σ] НЕ выполняется для стержней: "
                   + ", ".join(str(n) for n in analysis.failing) + ".")
        verdict_style = BAD_STYLE

    balance_ok = analysis.equilibrium_error <= 1e-9
    forces_html = _table(["Узел", "F"], forces, for_pdf) if forces else "<p>Узловых сил нет.</p>"
    style = PDF_STYLE if for_pdf else SCREEN_STYLE

    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{style}</style></head><body>
<h1>Отчёт по расчёту: {html.escape(title)}</h1>
<p style="color:#666666">Расчёт выполнен: {html.escape(results.created or "—")}. Положительное направление
сил, нагрузок и перемещений — вдоль оси вправо. Единицы измерения — те, в которых введены данные.</p>

<h2>Расчётная схема и эпюры</h2>
<p>{figure_html}</p>

<h2>Исходные данные</h2>
{_table(["Стержень", "L", "A", "E", "[σ]", "q"], bars_in, for_pdf)}
{forces_html}
<p>Узлы с опорами: {supports}.</p>

<h2>Результаты расчёта (процессор)</h2>
{_table(["Узел", "x", "Δ — перемещение", "R — реакция опоры"], nodes, for_pdf)}
<p>Проверка равновесия: относительная невязка {analysis.equilibrium_error:.2e} —
{"выполнена" if balance_ok else "НЕ выполнена"}.</p>

<h2>Продольные силы и напряжения (постпроцессор)</h2>
{_table(["Стержень", "N в начале", "N в конце", "σ в начале", "σ в конце", "|σ|max", "[σ]",
         "Запас [σ]/|σ|max", "Прочность"], bars_out, for_pdf)}
<p style="{verdict_style}">{html.escape(verdict)}</p>
<p>Наибольшее по модулю напряжение |σ| = {_fmt(analysis.max_sigma)} (стержень
{analysis.governing_bar}, x = {_fmt(analysis.max_sigma_x)}). Наибольшее по модулю перемещение
|u| = {_fmt(analysis.max_u)} (стержень {analysis.max_u_bar}, x = {_fmt(analysis.max_u_x)}).</p>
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
