"""Рисунок для отчёта: расчётная схема и под ней эпюры N, σ, u (SVG).

Расчётная схема повторяет схему в приложении: стрелки погонной нагрузки q по оси стержня и
подпись над ним, более толстая стрелка узловой силы поверх них с подписью под стрелкой, узлы
в квадратах на выносных линиях, размерные линии длин L₁, L₂, … (для печати — тёмным по белому).

Эпюры заштрихованы вертикальными линиями (как в учебных примерах): синие — положительные
значения, красные — отрицательные. Рисунок использует только возможности SVG Tiny (линии,
многоугольники, текст), поэтому одинаково выводится и в браузере, и через QSvgRenderer в PDF.
"""
from __future__ import annotations

import html
import math

from ..core.calculator import node_coordinates
from ..core.model import Project
from ..core.plot_math import hatch_segments, split_by_sign
from ..core.scheme_layout import compute_layout, map_x
from .fields import COMPONENTS, epure_series

POS_COLOR = "#2f5fa8"
NEG_COLOR = "#b03030"
ZERO_COLOR = "#777777"
BAR_FILL = "#e4ebf5"
FORCE_COLOR = "#c9462c"
Q_COLOR = "#2563b8"
SYMBOLS = {"N": "N", "sigma": "σ", "u": "u"}
BAR_HEIGHT = 44.0
FORCE_LEN = 52.0
DIM_HEAD = 10.0
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
FONT_FAMILY = "'Times New Roman', Times, serif"
PANEL_HEIGHT = 150.0
HATCH_SPACING = 4.0
CHAR_WIDTH = 6.6          # примерная ширина символа 13-пиксельного шрифта Times


def format_value(x) -> str:
    """Число для отчёта: 6 значащих цифр, ∞ для бесконечности, без «-0»."""
    if isinstance(x, float) and math.isinf(x):
        return "∞"
    if not isinstance(x, (int, float)):
        return html.escape(str(x))
    return "0" if x == 0 else f"{x:.6g}"


def _text(x: float, y: float, text: str, size: int = 12, anchor: str = "start",
          color: str = "#222222", bold: bool = False) -> str:
    weight = ' font-weight="bold"' if bold else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}"{weight}>{html.escape(text)}</text>')


def _line(x1, y1, x2, y2, color="#222222", width=1.0, dash: str | None = None) -> str:
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{color}" stroke-width="{width}"{extra}/>')


def _arrow(x1, y1, x2, y2, color, width=2.0, head=8.0) -> str:
    angle = math.atan2(y2 - y1, x2 - x1)
    left = (x2 - head * math.cos(angle - 0.45), y2 - head * math.sin(angle - 0.45))
    right = (x2 - head * math.cos(angle + 0.45), y2 - head * math.sin(angle + 0.45))
    return (_line(x1, y1, x2, y2, color, width)
            + f'<polygon points="{x2:.1f},{y2:.1f} {left[0]:.1f},{left[1]:.1f} '
              f'{right[0]:.1f},{right[1]:.1f}" fill="{color}"/>')


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _scheme(project: Project, layout, node_x, width: int, top: float) -> tuple[list[str], float, float]:
    """Расчётная схема. Возвращает (элементы, y нижней границы блока, y оси)."""
    n_nodes = len(layout.node_pos)
    n_bars = len(project.bars)
    heights = [BAR_HEIGHT * t for t in layout.thickness]
    y0 = top + 58
    row_nodes = y0 + BAR_HEIGHT / 2 + 22
    row_dim = row_nodes + 38
    out: list[str] = []

    for i, h in enumerate(heights):
        out.append(f'<rect x="{node_x(i):.1f}" y="{y0 - h / 2:.1f}" width="{node_x(i + 1) - node_x(i):.1f}" '
                   f'height="{h:.1f}" fill="{BAR_FILL}" stroke="#222222" stroke-width="1.5"/>')

    # выносные линии узлов
    for k in range(n_nodes):
        adjacent = [heights[i] for i in (k - 1, k) if 0 <= i < n_bars]
        x = node_x(k)
        out.append(_line(x, y0 + max(adjacent, default=0.0) / 2 + 2, x, row_dim + 9, "#8a8a8a", 0.9))

    # погонные нагрузки: стрелки по оси на всю длину стержня, подпись над ним
    for bar_no, q in sorted(project.distributed.items()):
        if not (isinstance(bar_no, int) and 1 <= bar_no <= n_bars and _finite(q) and q != 0):
            continue
        i = bar_no - 1
        xa, xb = node_x(i) + 6, node_x(i + 1) - 6
        if xb - xa < 14:
            continue
        d = 1 if q > 0 else -1
        count = max(2, int((xb - xa) / 26))
        step = (xb - xa) / count
        for j in range(count):
            cx = xa + (j + 0.5) * step
            out.append(_arrow(cx - d * 9, y0, cx + d * 9, y0, Q_COLOR, 1.5, 6))
        out.append(_text((xa + xb) / 2, y0 - heights[i] / 2 - 8, f"q = {format_value(abs(q))}",
                         size=13, anchor="middle", color=Q_COLOR))

    half = BAR_HEIGHT / 2 + 12
    for node in sorted(project.supports):
        if not (isinstance(node, int) and 1 <= node <= n_nodes):
            continue
        x = node_x(node - 1)
        side = 1 if (node == n_nodes and n_nodes > 1) else -1
        out.append(_line(x, y0 - half, x, y0 + half, "#222222", 3))
        x_left, x_right = min(x, x + side * 10), max(x, x + side * 10)
        t = -half
        while t < half:
            out.append(_line(x_left, y0 + t + 8, x_right, y0 + t, "#222222", 1.1))
            t += 8

    # узлы на оси (кроме опор)
    for k in range(n_nodes):
        if (k + 1) not in project.supports:
            out.append(f'<circle cx="{node_x(k):.1f}" cy="{y0:.1f}" r="3.2" fill="#222222"/>')

    # узловые силы: толстая стрелка поверх q, подпись под стрелкой
    taken: list[tuple[float, float, float, float]] = []
    for node, force in sorted(project.forces.items()):
        if not (isinstance(node, int) and 1 <= node <= n_nodes and _finite(force) and force != 0):
            continue
        x = node_x(node - 1)
        d = 1 if force > 0 else -1
        tip = x + d * FORCE_LEN
        out.append(_arrow(x, y0, tip, y0, FORCE_COLOR, 3.6, 14))
        label = f"F{node} = {format_value(abs(force))}"
        tw = CHAR_WIDTH * len(label) + 4
        cx = min(max(x + d * (FORCE_LEN / 2 + 4), tw / 2 + 4), width - tw / 2 - 4)
        for shift in (0.0, 17.0, 34.0):
            box = (cx - tw / 2, y0 + 8 + shift, cx + tw / 2, y0 + 24 + shift)
            if not any(box[0] < o[2] and box[2] > o[0] and box[1] < o[3] and box[3] > o[1] for o in taken):
                break
        taken.append(box)
        out.append(_text(cx, y0 + 20 + shift, label, size=13, anchor="middle", color=FORCE_COLOR))

    # номера узлов в квадратах
    for k in range(n_nodes):
        x = node_x(k)
        out.append(f'<rect x="{x - 11:.1f}" y="{row_nodes - 11:.1f}" width="22" height="22" fill="#ffffff" '
                   f'stroke="#222222" stroke-width="1.2"/>')
        out.append(_text(x, row_nodes + 5, str(k + 1), size=13, anchor="middle"))

    # размерные линии длин: L₁ = …
    for i, bar in enumerate(project.bars):
        xa, xb = node_x(i), node_x(i + 1)
        xm = (xa + xb) / 2
        span = xb - xa
        if span >= 2 * DIM_HEAD + 4:
            out.append(_arrow(xm, row_dim, xa + 1, row_dim, "#222222", 1.4, DIM_HEAD))
            out.append(_arrow(xm, row_dim, xb - 1, row_dim, "#222222", 1.4, DIM_HEAD))
        if _finite(bar.length):
            text = f"L{str(i + 1).translate(SUBSCRIPTS)} = {format_value(bar.length)}"
            wide = span >= 8.4 * len(text) + 16
            out.append(_text(xm, row_dim - 8 if wide else row_dim + 22, text, size=16, anchor="middle", bold=True))

    bottom = row_dim + 34
    if layout.distorted:
        out.append(_text(10, bottom + 8, "Схема не в масштабе: слишком короткие стержни увеличены "
                                         "для наглядности.", size=12, color="#555555"))
        bottom += 18
    return out, bottom, y0


def build_figure_svg(project: Project, displacements, width: int = 900) -> str:
    """Рисунок: расчётная схема, под ней эпюры N, σ и u с вертикальной штриховкой."""
    layout = compute_layout(project)
    if layout is None:
        raise ValueError("Рисунок построить нельзя: проверьте длины стержней.")
    xs = node_coordinates(project)
    left, right = 92, 66
    plot_w = width - left - right

    def node_x(k: int) -> float:
        return left + layout.node_pos[k] * plot_w

    def bar_x(bar_no: int, x_global: float) -> float:
        return left + map_x(project, layout, bar_no, x_global, xs) * plot_w

    scheme, scheme_bottom, _ = _scheme(project, layout, node_x, width, 10)
    panels_top = scheme_bottom + 10
    height = panels_top + PANEL_HEIGHT * len(COMPONENTS) + 10

    body: list[str] = list(scheme)
    # вертикальные линии узлов через все эпюры
    for k in range(len(layout.node_pos)):
        body.append(_line(node_x(k), scheme_bottom - 4, node_x(k), height - 8, "#999999", 0.9, "3,3"))

    for index, component in enumerate(COMPONENTS):
        series = epure_series(project, displacements, component)
        v_max = max((abs(v) for points in series for _, v in points), default=0.0) or 1.0
        panel_top = panels_top + index * PANEL_HEIGHT
        base_y = panel_top + PANEL_HEIGHT / 2
        half = PANEL_HEIGHT / 2 - 22

        def py(v: float) -> float:
            return base_y - v / v_max * half

        body.append(_text(10, base_y - 6, SYMBOLS[component], size=17, bold=True))
        body.append(_text(10, base_y + 12, f"max {format_value(v_max)}", size=12, color="#444444"))
        body.append(_line(node_x(0) - 20, base_y, node_x(len(layout.node_pos) - 1) + 20, base_y,
                          "#444444", 1.2))

        for bar_no, points in enumerate(series, start=1):
            for sign, run in split_by_sign(points):
                color = POS_COLOR if sign > 0 else NEG_COLOR if sign < 0 else ZERO_COLOR
                run_px = [(bar_x(bar_no, x), py(v)) for x, v in run]
                for x, y_base, y_curve in hatch_segments(run_px, base_y, HATCH_SPACING, left):
                    body.append(_line(x, y_base, x, y_curve, color, 0.7))
                outline = [(run_px[0][0], base_y)] + run_px + [(run_px[-1][0], base_y)]
                body.append('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in outline)
                            + f'" fill="none" stroke="{color}" stroke-width="1.5"/>')
            for x, v in (points[0], points[-1]):
                if v != 0:
                    at_start = x == points[0][0]
                    y = py(v) - 6 if v > 0 else py(v) + 15
                    body.append(_text(bar_x(bar_no, x) + (3 if at_start else -3), y, format_value(v),
                                      size=12, anchor="start" if at_start else "end"))

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.0f}" '
            f'viewBox="0 0 {width} {height:.0f}" font-family="{FONT_FAMILY}">'
            f'<rect x="0" y="0" width="{width}" height="{height:.0f}" fill="#ffffff"/>'
            + "".join(body) + "</svg>")
