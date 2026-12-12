"""Рисунок для отчёта: расчётная схема и под ней эпюры N, σ, u (SVG).

Расчётная схема повторяет схему в приложении: стрелки погонной нагрузки q по оси стержня и
подпись над ним, более толстая стрелка узловой силы поверх них с подписью под стрелкой, узлы
в квадратах на выносных линиях, размерные линии длин L₁, L₂, …

Эпюры заштрихованы вертикальными линиями: синие – положительные значения, красные – отрицательные.
Рисунок использует только возможности SVG Tiny (линии, многоугольники, текст),
поэтому одинаково выводится и в браузере, и через QSvgRenderer в PDF.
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
FORCE_LEN = 46.0
DIM_HEAD = 10.0
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
FONT_FAMILY = "'Times New Roman', Times, serif"
HATCH_SPACING = 4.0

# Единые размеры: все подписи схемы (q, F, L) – одним шрифтом, все числа на эпюрах другим.
# Если подписи не помещаются, рисунок строится на более широком «холсте» и целиком масштабируется
FONT = 13.0               # подписи схемы q, F, L
VALUE_FONT = 12.0         # числа на эпюрах
LINE_H = FONT + 4         # шаг рядов подписей схемы
VALUE_LINE_H = VALUE_FONT + 3
NODE_SIZE = 20.0          # сторона квадрата с номером узла
LEFT, RIGHT = 92, 66      # поля рисунка слева и справа
MAX_DESIGN_WIDTH = 1400.0
PANEL_HEIGHT = 170.0
PANEL_HALF = 45.0         # высота самого большого значения эпюры над/под осью
VALUE_ROWS = 2
SUPPORT_HALF = BAR_HEIGHT / 2 + 12


def format_value(x) -> str:
    if isinstance(x, float) and math.isinf(x):
        return "∞"
    if not isinstance(x, (int, float)):
        return html.escape(str(x))
    return "0" if x == 0 else f"{x:.6g}"


def _text(x: float, y: float, text: str, size: float = 12, anchor: str = "start",
          color: str = "#222222", bold: bool = False) -> str:
    weight = ' font-weight="bold"' if bold else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" text-anchor="{anchor}" '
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


def _clamp(x: float, low: float, high: float) -> float:
    return max(low, min(high, x))


def _tw(text: str, size: float, bold: bool = False) -> float:
    return len(text) * size * (0.62 if bold else 0.56) + 2


class _Rows:
    """Ряды подписей: подпись попадает в первый ряд, где её горизонтальный отрезок не пересекается с уже поставленными"""

    def __init__(self) -> None:
        self.rows: list[list[tuple[float, float]]] = []

    def free(self, r: int, x0: float, x1: float, gap: float = 4.0) -> bool:
        if r >= len(self.rows):
            return True
        return all(x1 + gap <= a or x0 - gap >= b for a, b in self.rows[r])

    def take(self, r: int, x0: float, x1: float) -> None:
        while len(self.rows) <= r:
            self.rows.append([])
        self.rows[r].append((x0, x1))

    def assign(self, x0: float, x1: float, gap: float = 4.0) -> int:
        r = 0
        while not self.free(r, x0, x1, gap):
            r += 1
        self.take(r, x0, x1)
        return r

    @property
    def count(self) -> int:
        return len(self.rows)


def _q_text(q: float) -> str:
    return f"q = {format_value(abs(q))}"


def _f_text(node: int, force: float) -> str:
    return f"F{node} = {format_value(abs(force))}"


def _l_text(i: int, length: float) -> str:
    return f"L{str(i + 1).translate(SUBSCRIPTS)} = {format_value(length)}"


def _needed_width(project: Project, layout) -> float:
    need = 0.0
    for i, bar in enumerate(project.bars):
        frac = layout.node_pos[i + 1] - layout.node_pos[i]
        w = NODE_SIZE + 6
        if _finite(bar.length):
            w = max(w, _tw(_l_text(i, bar.length), FONT, True) + 6)
        q = project.distributed.get(i + 1)
        if _finite(q) and q != 0:
            w = max(w, _tw(_q_text(q), FONT, True) + 4)
        need = max(need, w / frac)
    return LEFT + RIGHT + need


def _scheme(project: Project, layout, node_x, top: float) -> tuple[list[str], float, float]:
    """Расчётная схема в координатах холста"""
    n_nodes = len(layout.node_pos)
    n_bars = len(project.bars)
    heights = [BAR_HEIGHT * t for t in layout.thickness]
    max_h = max(heights, default=BAR_HEIGHT)
    spans = [node_x(i + 1) - node_x(i) for i in range(n_bars)]
    min_span = min(spans, default=100.0)
    node_size = _clamp(min_span * 0.9, 8.0, NODE_SIZE)
    node_font = node_size * 0.6

    q_items = []
    for bar_no, q in sorted(project.distributed.items()):
        if isinstance(bar_no, int) and 1 <= bar_no <= n_bars and _finite(q) and q != 0:
            q_items.append((bar_no - 1, q))
    f_items = []
    for node, force in sorted(project.forces.items()):
        if isinstance(node, int) and 1 <= node <= n_nodes and _finite(force) and force != 0:
            f_items.append((node, force))

    ahead_spans = []
    for node, force in f_items:
        if force > 0 and node - 1 < n_bars:
            ahead_spans.append(spans[node - 1])
        elif force < 0 and node >= 2:
            ahead_spans.append(spans[node - 2])
    force_len = _clamp(0.85 * min(ahead_spans), 12.0, FORCE_LEN) if ahead_spans else FORCE_LEN
    force_head = _clamp(force_len * 0.25, 5.0, 10.0)

    q_rows = _Rows()
    q_place = []
    for i, q in q_items:
        text = _q_text(q)
        xm = (node_x(i) + node_x(i + 1)) / 2
        w = _tw(text, FONT, True)
        q_place.append((i, q, text, xm, q_rows.assign(xm - w / 2, xm + w / 2)))

    f_rows = _Rows()
    f_place = []
    for node, force in f_items:
        text = _f_text(node, force)
        w = _tw(text, FONT, True)
        x = node_x(node - 1)
        d = 1 if force > 0 else -1
        cx = _clamp(x + d * force_len / 2, w / 2 + 2, node_x(n_nodes - 1) + RIGHT - w / 2 - 2)
        f_place.append((node, force, text, d, cx, f_rows.assign(cx - w / 2, cx + w / 2)))

    y0 = top + max(58.0, SUPPORT_HALF + 3 + FONT + 4 + max(q_rows.count - 1, 0) * LINE_H)
    f_bottom = y0 + max_h / 2 + 4 + f_rows.count * LINE_H
    row_nodes = max(y0 + BAR_HEIGHT / 2 + 22, f_bottom + 4 + node_size / 2)
    row_dim = row_nodes + node_size / 2 + 27
    out: list[str] = []

    for i, h in enumerate(heights):
        out.append(f'<rect x="{node_x(i):.1f}" y="{y0 - h / 2:.1f}" width="{spans[i]:.1f}" '
                   f'height="{h:.1f}" fill="{BAR_FILL}" stroke="#222222" stroke-width="1.5"/>')

    # выносные линии узлов
    for k in range(n_nodes):
        adjacent = [heights[i] for i in (k - 1, k) if 0 <= i < n_bars]
        x = node_x(k)
        out.append(_line(x, y0 + max(adjacent, default=0.0) / 2 + 2, x, row_dim + 9, "#8a8a8a", 0.9))

    # погонные нагрузки
    q_half = _clamp(min((spans[i] for i, _ in q_items), default=60.0) / 6.0, 3.0, 8.0)
    q_head = _clamp(q_half * 0.7, 3.0, 6.0)
    for i, q, text, xm, row in q_place:
        inset = _clamp(spans[i] / 10, 2.0, 6.0)
        xa, xb = node_x(i) + inset, node_x(i + 1) - inset
        if xb - xa >= 10:
            d = 1 if q > 0 else -1
            count = max(2, int((xb - xa) / (q_half * 2.9)))
            step = (xb - xa) / count
            for j in range(count):
                cx = xa + (j + 0.5) * step
                out.append(_arrow(cx - d * q_half, y0, cx + d * q_half, y0, Q_COLOR, 1.5, q_head))
        out.append(_text(xm, y0 - SUPPORT_HALF - 3 - row * LINE_H, text, size=FONT, anchor="middle",
                         color=Q_COLOR, bold=True))

    for node in sorted(project.supports):
        if not (isinstance(node, int) and 1 <= node <= n_nodes):
            continue
        x = node_x(node - 1)
        side = 1 if (node == n_nodes and n_nodes > 1) else -1
        out.append(_line(x, y0 - SUPPORT_HALF, x, y0 + SUPPORT_HALF, "#222222", 3))
        x_left, x_right = min(x, x + side * 10), max(x, x + side * 10)
        t = -SUPPORT_HALF
        while t < SUPPORT_HALF:
            out.append(_line(x_left, y0 + t + 8, x_right, y0 + t, "#222222", 1.1))
            t += 8

    # узлы на оси
    for k in range(n_nodes):
        if (k + 1) not in project.supports:
            out.append(f'<circle cx="{node_x(k):.1f}" cy="{y0:.1f}" r="{3.2 * node_size / 22:.1f}" fill="#222222"/>')

    # сосредоточенные силы
    for node, force, text, d, cx, row in f_place:
        x = node_x(node - 1)
        out.append(_arrow(x, y0, x + d * force_len, y0, FORCE_COLOR, 2.2, force_head))
        out.append(_text(cx, y0 + max_h / 2 + 4 + FONT + row * LINE_H, text, size=FONT, anchor="middle",
                         color=FORCE_COLOR, bold=True))

    # номера узлов в квадратах
    half_node = node_size / 2
    for k in range(n_nodes):
        x = node_x(k)
        out.append(f'<rect x="{x - half_node:.1f}" y="{row_nodes - half_node:.1f}" width="{node_size:.1f}" '
                   f'height="{node_size:.1f}" fill="#ffffff" stroke="#222222" stroke-width="1.2"/>')
        out.append(_text(x, row_nodes + node_font * 0.36, str(k + 1), size=node_font, anchor="middle"))

    # размерные линии длин
    head = _clamp(min_span / 5.0, 5.0, DIM_HEAD)
    above, below = _Rows(), _Rows()
    for i, bar in enumerate(project.bars):
        xa, xb = node_x(i), node_x(i + 1)
        xm = (xa + xb) / 2
        if spans[i] >= 2 * head + 4:
            out.append(_arrow(xm, row_dim, xa + 1, row_dim, "#222222", 1.4, head))
            out.append(_arrow(xm, row_dim, xb - 1, row_dim, "#222222", 1.4, head))
        if not _finite(bar.length):
            continue
        text = _l_text(i, bar.length)
        w = _tw(text, FONT, True)
        if above.free(0, xm - w / 2, xm + w / 2):
            above.take(0, xm - w / 2, xm + w / 2)
            out.append(_text(xm, row_dim - 8, text, size=FONT, anchor="middle", bold=True))
        else:
            r = below.assign(xm - w / 2, xm + w / 2)
            out.append(_text(xm, row_dim + 8 + FONT + r * LINE_H, text, size=FONT, anchor="middle", bold=True))

    bottom = row_dim + (14 + below.count * LINE_H if below.count else 24)
    if layout.distorted:
        out.append(_text(10, bottom + 8, "Схема не в масштабе: слишком короткие стержни увеличены "
                                         "для наглядности.", size=12, color="#555555"))
        bottom += 18
    return out, bottom, y0


def build_figure_svg(project: Project, displacements, width: int = 900) -> str:
    """Рисунок: расчётная схема, под ней эпюры N, σ и u с вертикальной штриховкой"""
    layout = compute_layout(project)
    if layout is None:
        raise ValueError("Рисунок построить нельзя: проверьте длины стержней.")
    xs = node_coordinates(project)
    design_w = _clamp(_needed_width(project, layout), float(width), max(float(width), MAX_DESIGN_WIDTH))
    plot_w = design_w - LEFT - RIGHT

    def node_x(k: int) -> float:
        return LEFT + layout.node_pos[k] * plot_w

    def bar_x(bar_no: int, x_global: float) -> float:
        return LEFT + map_x(project, layout, bar_no, x_global, xs) * plot_w

    scheme, scheme_bottom, _ = _scheme(project, layout, node_x, 10)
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

        def py(v: float) -> float:
            return base_y - v / v_max * PANEL_HALF

        body.append(_text(10, base_y - 6, SYMBOLS[component], size=17, bold=True))
        body.append(_text(10, base_y + 12, f"max {format_value(v_max)}", size=12, color="#444444"))
        body.append(_line(node_x(0) - 20, base_y, node_x(len(layout.node_pos) - 1) + 20, base_y,
                          "#444444", 1.2))

        labels: list[tuple[float, float, str]] = []
        for bar_no, points in enumerate(series, start=1):
            for sign, run in split_by_sign(points):
                color = POS_COLOR if sign > 0 else NEG_COLOR if sign < 0 else ZERO_COLOR
                run_px = [(bar_x(bar_no, x), py(v)) for x, v in run]
                for x, y_base, y_curve in hatch_segments(run_px, base_y, HATCH_SPACING, LEFT):
                    body.append(_line(x, y_base, x, y_curve, color, 0.7))
                outline = [(run_px[0][0], base_y)] + run_px + [(run_px[-1][0], base_y)]
                body.append('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in outline)
                            + f'" fill="none" stroke="{color}" stroke-width="1.5"/>')
            span = node_x(bar_no) - node_x(bar_no - 1)
            (x_a, v_a), (x_b, v_b) = points[0], points[-1]
            nonzero = [((x_a, v_a), True), ((x_b, v_b), False)]
            nonzero = [(point, at_start) for point, at_start in nonzero if point[1] != 0]
            flat = len(nonzero) == 2 and abs(v_a - v_b) <= 1e-9 * max(abs(v_a), abs(v_b))
            if flat and span < 2 * _tw(format_value(round(v_a, 12)), VALUE_FONT) + 10:
                labels.append((bar_x(bar_no, (x_a + x_b) / 2), v_a, "middle"))
                continue
            for (x, v), at_start in nonzero:
                labels.append((bar_x(bar_no, x) + (3 if at_start else -3), v, "start" if at_start else "end"))

        # числа на эпюре
        placed_boxes: list[tuple[float, float, float, float]] = []
        for x, v, anchor in sorted(labels, key=lambda item: item[0]):
            done = False
            for digits in (6, 5, 4, 3):
                text = format_value(round(v, 12)) if digits == 6 else f"{v:.{digits}g}"
                w = _tw(text, VALUE_FONT)
                lo = x if anchor == "start" else x - w if anchor == "end" else x - w / 2
                for r in range(VALUE_ROWS):
                    y = py(v) - 6 - r * VALUE_LINE_H if v > 0 else py(v) + VALUE_FONT + 3 + r * VALUE_LINE_H
                    box = (lo - 2, y - VALUE_FONT, lo + w + 2, y + 3)
                    if any(box[0] < o[2] and box[2] > o[0] and box[1] < o[3] and box[3] > o[1]
                           for o in placed_boxes):
                        continue
                    placed_boxes.append(box)
                    body.append(_text(x, y, text, size=VALUE_FONT, anchor=anchor))
                    done = True
                    break
                if done:
                    break

    svg_h = height
    out_h = svg_h * width / design_w
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{out_h:.0f}" '
            f'viewBox="0 0 {design_w:.0f} {svg_h:.0f}" font-family="{FONT_FAMILY}">'
            f'<rect x="0" y="0" width="{design_w:.0f}" height="{svg_h:.0f}" fill="#ffffff"/>'
            + "".join(body) + "</svg>")
