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

TABLE_LINE = "#000000"       # линии таблиц, как в Word: тонкие чёрные
HEADER_FILL = "#f0f0f0"


def _table(headers: list[str], rows: list[list[str]], flat: bool = False, width: str = "100%") -> str:
    """Таблица со всеми границами и выравниванием по центру. flat=True (для PDF): сетка в
    1 пиксель — фон таблицы чёрный, ячейки белые, между ними зазор (обычный border=1
    QTextDocument рисует «объёмной» рамкой). Для браузера границы задаёт CSS."""
    if flat:
        head = "".join(f'<th bgcolor="{HEADER_FILL}" align="center">{html.escape(h)}</th>' for h in headers)
        body = "".join("<tr>" + "".join(f'<td align="center" bgcolor="#ffffff">{c}</td>' for c in row)
                       + "</tr>" for row in rows)
        return (f'<table border="0" cellspacing="1" cellpadding="5" bgcolor="{TABLE_LINE}" width="{width}">'
                f"<tr>{head}</tr>{body}</table>")
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table style="width:{width}"><tr>{head}</tr>{body}</table>'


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
body { font-family: 'Times New Roman', Times, serif; font-size: 12pt; max-width: 960px; margin: 24px auto;
       padding: 0 12px; color: #000; }
h1 { font-size: 17pt; text-align: center; } h2 { font-size: 14pt; margin-top: 24px; }
table { border-collapse: collapse; margin: 6px 0 10px 0; }
th, td { border: 1px solid #000; padding: 4px 8px; text-align: center; font-size: 11pt; }
th { background: #f0f0f0; }
"""
# Для QTextDocument (PDF) убраны max-width и «margin: auto»: он трактует auto как реальный
# отступ и сдвигает содержимое. Остальное (шрифт, заголовки) — как в браузерной версии.
PDF_STYLE = """
body { font-family: 'Times New Roman', Times, serif; font-size: 12pt; color: #000000; }
h1 { font-size: 17pt; font-weight: bold; }
h2 { font-size: 14pt; font-weight: bold; margin-top: 20px; margin-bottom: 4px; }
p { margin-top: 0px; margin-bottom: 6px; }
th, td { font-size: 11pt; }
"""


def build_report_html(project: Project, results: Results, analysis: Analysis | None = None,
                      project_name: str = "", figure_html: str | None = None,
                      for_pdf: bool = False, page_breaks=frozenset()) -> str:
    """HTML-текст отчёта. figure_html — чем заменить рисунок (для PDF это тег <img>);
    по умолчанию рисунок вставляется как встроенный SVG. for_pdf — разметка для QTextDocument."""
    return build_report_parts(project, results, analysis, project_name, figure_html, for_pdf,
                              page_breaks)[0]


def build_report_parts(project: Project, results: Results, analysis: Analysis | None = None,
                       project_name: str = "", figure_html: str | None = None, for_pdf: bool = False,
                       page_breaks=frozenset()) -> tuple[str, list[str]]:
    """(HTML, leads). leads[k] — начало блока k-й таблицы (заголовок раздела или подпись таблицы):
    экспорт в PDF находит его в документе и, если таблица попала на границу страниц, добавляет
    k в page_breaks, чтобы блок целиком перешёл на следующую страницу."""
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
              _fmt(results.reactions[i + 1]) if (i + 1) in results.reactions else "—"]
             for i in range(len(d))]
    bars_out = [[str(a.bar), _fmt(a.n_start), _fmt(a.n_end), _fmt(a.sigma_start), _fmt(a.sigma_end),
                 _fmt(a.sigma_max), _fmt(a.allowable), _fmt(a.margin),
                 "выполнено" if a.ok else "не выполнено"] for a in analysis.bars]

    if analysis.all_ok:
        tightest = min(analysis.bars, key=lambda item: item.margin)
        verdict = (f"Условие прочности |σ| ≤ [σ] выполняется для всех стержней. Наименьший "
                   f"коэффициент запаса {_fmt(tightest.margin)} (стержень {tightest.bar}).")
    else:
        verdict = ("Условие прочности |σ| ≤ [σ] НЕ выполняется для стержней: "
                   + ", ".join(str(n) for n in analysis.failing) + ".")
    balance_ok = analysis.equilibrium_error <= 1e-9

    leads: list[str] = []
    counter = [0]

    def block(text: str, headers: list[str], rows: list[list[str]], width: str = "100%",
              heading: str | None = None) -> str:
        """Подпись «Таблица N — …» и таблица. heading — заголовок раздела прямо перед подписью:
        он и подпись образуют единый блок, и началом блока считается заголовок."""
        k = counter[0]
        counter[0] += 1
        caption = html.escape(f"Таблица {k + 1} — {text}")
        new_page = "; page-break-before:always" if k in page_breaks else ""
        if heading is not None:
            leads.append(f"{heading}")
            top = f'<h2 style="margin-top:20px{new_page}">{html.escape(heading)}</h2>'
            return top + f'<p style="margin-top:0px; margin-bottom:3px">{caption}</p>' \
                + _table(headers, rows, for_pdf, width)
        leads.append(f"Таблица {k + 1} — {text}")
        return (f'<p style="margin-top:12px; margin-bottom:3px{new_page}">{caption}</p>'
                + _table(headers, rows, for_pdf, width))

    # раздел 2 — исходные данные: таблица стержней (с заголовком раздела) и узловые силы
    t_bars = block("Стержни", ["Стержень", "L", "A", "E", "[σ]", "q"], bars_in,
                   heading="2 Исходные данные")
    if forces:
        t_forces = block("Узловые силы", ["Узел", "F"], forces, width="40%")
    else:
        t_forces = '<p>Узловых сил нет.</p>'
    t_nodes = block("Перемещения узлов и реакции опор",
                    ["Узел", "x", "Δ — перемещение", "R — реакция опоры"], nodes,
                    heading="3 Результаты расчёта (процессор)")
    t_out = block("Продольные силы и напряжения в стержнях",
                  ["Стержень", "N в начале", "N в конце", "σ в начале", "σ в конце", "|σ|max", "[σ]",
                   "Запас [σ]/|σ|max", "Прочность"], bars_out,
                  heading="4 Продольные силы и напряжения (постпроцессор)")
    style = PDF_STYLE if for_pdf else SCREEN_STYLE

    figure_caption = ("Рисунок 1 — Расчётная схема и эпюры продольных сил N, нормальных напряжений σ "
                      "и перемещений u")
    html_text = f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{style}</style></head><body>
<h1 align="center">Отчёт по расчёту: {html.escape(title)}</h1>
<p>Расчёт выполнен: {html.escape(results.created or "—")}. Положительное направление
сил, нагрузок и перемещений — вдоль оси вправо. Единицы измерения — те, в которых введены данные.</p>

<h2>1 Расчётная схема и эпюры</h2>
<p align="center">{figure_html}</p>
<p align="center">{figure_caption}</p>

{t_bars}
{t_forces}
<p>Узлы с опорами: {supports}.</p>

{t_nodes}
<p>Проверка равновесия: относительная невязка {analysis.equilibrium_error:.2e} —
{"выполнена" if balance_ok else "НЕ выполнена"}.</p>

{t_out}
<p style="margin-top:8px"><b>{html.escape(verdict)}</b></p>
<p>Наибольшее по модулю напряжение |σ| = {_fmt(analysis.max_sigma)} (стержень
{analysis.governing_bar}, x = {_fmt(analysis.max_sigma_x)}). Наибольшее по модулю перемещение
|u| = {_fmt(analysis.max_u)} (стержень {analysis.max_u_bar}, x = {_fmt(analysis.max_u_x)}).</p>
</body></html>
"""
    return html_text, leads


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
