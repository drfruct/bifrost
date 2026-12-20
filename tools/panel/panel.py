"""Bifrost front panel: hole list, layout checks and drilling template.

All sizes come from cad/params.csv. Coordinates: origin at the lower left corner of the
panel, X to the right, Y away from the operator, millimetres.

Usage: python3 tools/panel/panel.py cad/params.csv docs/hardware/panel
"""

import ast
import csv
import math
import operator
import os
import sys
from dataclasses import dataclass

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node, env):
    if isinstance(node, ast.Expression):
        return _eval(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        return env(node.id)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left, env), _eval(node.right, env))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand, env))
    raise ValueError(f"unsupported expression element: {ast.dump(node)}")


def load_params(path: str) -> dict:
    """Read name,expression rows; expressions may use other parameters and + - * / ( )."""
    with open(path, newline="", encoding="utf-8") as f:
        exprs = {row["name"]: row["expression"] for row in csv.DictReader(f)}
    values, busy = {}, set()

    def get(name):
        if name in values:
            return values[name]
        if name not in exprs:
            raise KeyError(f"unknown parameter {name}")
        if name in busy:
            raise ValueError(f"parameter cycle at {name}")
        busy.add(name)
        values[name] = _eval(ast.parse(exprs[name], mode="eval"), get)
        busy.discard(name)
        return values[name]

    for name in exprs:
        get(name)
    return values


@dataclass
class Hole:
    name: str
    x: float
    y: float
    d: float
    kind: str  # enc, vfo, vfo_bolt, btn, lcd, pillar, board


BUTTONS_LEFT = [["NB", "AGC", "A/B"], ["SHIFT", "STEP", "LOCK"]]  # lower row, upper row
BUTTONS_RIGHT = [["BAND-", "BAND+"], ["MODE-", "MODE+"]]
ENC_LABELS = ["Громкость", "Zoom", "NR", "Фильтр"]


def _boards(p):
    """Button boards as (name, cx, cy, w, d)."""
    pitch, y = p["btn_pitch"], p["btn_y"]
    return [
        ("BL", p["btn_left_x"] + pitch, y + pitch / 2, p["brd_l_w"], p["brd_l_d"]),
        ("BR", p["btn_right_x"] + pitch / 2, y + pitch / 2 + p["brd_r_dy"], p["brd_r_w"], p["brd_r_d"]),
    ]


def holes(p: dict) -> list:
    out = []
    for i in range(4):
        out.append(Hole(f"E{i + 1}", p["enc_x1"] + i * p["enc_pitch"], p["enc_y"],
                        p["enc_hole"], "enc"))
    out.append(Hole("VFO", p["vfo_x"], p["vfo_y"], p["opt_boss_hole"], "vfo"))
    r = p["opt_bolt_circle"] / 2
    for i in range(3):
        a = math.radians(90 + 120 * i)
        out.append(Hole(f"VFOB{i + 1}", p["vfo_x"] + r * math.cos(a), p["vfo_y"] + r * math.sin(a),
                        p["opt_bolt_hole"], "vfo_bolt"))
    pitch = p["btn_pitch"]
    for x0, rows in ((p["btn_left_x"], BUTTONS_LEFT), (p["btn_right_x"], BUTTONS_RIGHT)):
        for row, names in enumerate(rows):
            for col, name in enumerate(names):
                out.append(Hole(name, x0 + col * pitch, p["btn_y"] + row * pitch, p["btn_hole"], "btn"))
    hx, hy = p["lcd_hole_dx"] / 2, p["lcd_hole_dy"] / 2
    for i, (sx, sy) in enumerate([(-1, -1), (1, -1), (1, 1), (-1, 1)]):
        out.append(Hole(f"LCD{i + 1}", p["lcd_x"] + sx * hx, p["lcd_y"] + sy * hy, p["lcd_hole"], "lcd"))
    k = p["pillar_inset"]
    for i, (x, y) in enumerate([(k, k), (p["panel_w"] - k, k),
                                (p["panel_w"] - k, p["panel_d"] - k), (k, p["panel_d"] - k)]):
        out.append(Hole(f"P{i + 1}", x, y, p["pillar_hole"], "pillar"))
    for name, cx, cy, w, d in _boards(p):
        ix, iy = w / 2 - p["brd_hole_inset"], d / 2 - p["brd_hole_inset"]
        for i, (sx, sy) in enumerate([(-1, -1), (1, -1), (1, 1), (-1, 1)]):
            out.append(Hole(f"{name}{i + 1}", cx + sx * ix, cy + sy * iy, p["brd_hole"], "board"))
    return out


def _rect_gap(a, b):
    """Gap between two axis-aligned rects (x0, y0, x1, y1); negative when they overlap."""
    dx = max(b[0] - a[2], a[0] - b[2])
    dy = max(b[1] - a[3], a[1] - b[3])
    if dx < 0 and dy < 0:
        return max(dx, dy)
    return math.hypot(max(dx, 0), max(dy, 0))


def _circle_rect_gap(cx, cy, r, rect):
    nx = min(max(cx, rect[0]), rect[2])
    ny = min(max(cy, rect[1]), rect[3])
    if rect[0] <= cx <= rect[2] and rect[1] <= cy <= rect[3]:
        return -r
    return math.hypot(cx - nx, cy - ny) - r


def _centered(cx, cy, w, d):
    return (cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2)


def check_layout(p: dict) -> list:
    v = []
    H = holes(p)
    W, D, wall = p["panel_w"], p["panel_d"], p["wall_t"]

    for h in H:
        edge = min(h.x - h.d / 2, h.y - h.d / 2, W - h.x - h.d / 2, D - h.y - h.d / 2)
        if edge < wall + 2:
            v.append(f"{h.name}: до края панели {edge:.2f} мм, нужно не меньше {wall + 2:.2f}")

    vfo = (p["vfo_x"], p["vfo_y"])
    for h in H:
        if h.kind == "btn":
            gap = math.hypot(h.x - vfo[0], h.y - vfo[1]) - p["vfo_knob_d"] / 2 - p["btn_cap_d"] / 2
            if gap < 10:
                v.append(f"VFO и {h.name}: зазор между ручкой и колпачком {gap:.2f} мм, нужно 10")
        if h.kind == "enc":
            gap = math.hypot(h.x - vfo[0], h.y - vfo[1]) - p["vfo_knob_d"] / 2 - p["enc_knob_d"] / 2
            if gap < 10:
                v.append(f"VFO и {h.name}: зазор между ручками {gap:.2f} мм, нужно 10")

    encs = [h for h in H if h.kind == "enc"]
    for a, b in zip(encs, encs[1:]):
        gap = math.hypot(a.x - b.x, a.y - b.y) - p["enc_knob_d"]
        if gap < 12:
            v.append(f"{a.name} и {b.name}: зазор между ручками {gap:.2f} мм, нужно 12")

    rects = {name: _centered(cx, cy, w, d) for name, cx, cy, w, d in _boards(p)}
    rects["экран"] = _centered(p["lcd_x"], p["lcd_y"], p["lcd_pcb_w"], p["lcd_pcb_d"])
    opt_r = p["opt_body_d"] / 2

    wrench_r = (p["enc_nut_af"] * 1.155 + 6) / 2
    for e in encs:
        for name, rect in rects.items():
            gap = _circle_rect_gap(e.x, e.y, wrench_r, rect)
            if gap < 0:
                v.append(f"{e.name}: нет места под ключ для гайки, мешает плата {name} ({gap:.2f} мм)")
        gap = math.hypot(e.x - vfo[0], e.y - vfo[1]) - wrench_r - opt_r
        if gap < 0:
            v.append(f"{e.name}: нет места под ключ для гайки, мешает корпус оптики ({gap:.2f} мм)")

    names = list(rects)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            gap = _rect_gap(rects[a], rects[b])
            if gap < 3:
                v.append(f"платы {a} и {b}: зазор {gap:.2f} мм, нужно 3")
        gap = _circle_rect_gap(vfo[0], vfo[1], opt_r, rects[a])
        if gap < 3:
            v.append(f"корпус оптики (VFO) и плата {a}: зазор {gap:.2f} мм, нужно 3")

    pillar_r = p["pillar_af"] * 1.155 / 2
    for s in (h for h in H if h.kind == "lcd"):
        for q in (h for h in H if h.kind == "pillar"):
            gap = math.hypot(s.x - q.x, s.y - q.y) - 2 - pillar_r
            if gap < 2:
                v.append(f"винт экрана {s.name} и стойка {q.name}: зазор {gap:.2f} мм, нужно 2")

    skirt_top = p["btn_cap_top"] - p["btn_cap_h"] + p["btn_skirt_h"]
    gap = p["btn_board_gap"] - skirt_top
    if gap < p["btn_travel"] + 0.1:
        v.append(f"кнопки: юбка колпачка в {gap:.2f} мм от низа панели, нужно не меньше"
                 f" {p['btn_travel'] + 0.1:.2f} (иначе панель поджимает кнопку)")

    inner = (wall, wall, W - wall, D - wall)
    for name, cx, cy, w, d in _boards(p):
        r = _centered(cx, cy, w, d)
        gap = min(r[0] - inner[0], r[1] - inner[1], inner[2] - r[2], inner[3] - r[3])
        if gap < 2:
            v.append(f"плата {name}: до стенки {gap:.2f} мм, нужно 2")
    return v


def _f(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def _svg_open(p, title):
    W, D = _f(p["panel_w"]), _f(p["panel_d"])
    return [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{D}mm" viewBox="0 0 {W} {D}">',
        f"<title>{title}</title>",
        '<style>text{font-family:Helvetica,Arial,sans-serif;fill:#000}'
        ' .thin{stroke:#000;stroke-width:0.15;fill:none}</style>',
        f'<rect x="0" y="0" width="{W}" height="{D}" class="thin"/>',
    ]


def _hole_label(p, h, x, y, r):
    """Label to the upper right of the hole; to the upper left near the right edge or
    when the right side is taken by the VFO hole."""
    text = f"{h.name} {_f(h.d)}"
    if h.kind == "board" and h.name[-1] in "12":  # lower holes of a board: label below
        return f'<text x="{_f(x + r + 0.8)}" y="{_f(y + r + 2.6)}" font-size="2.2">{text}</text>'
    if h.kind == "btn":
        return (f'<text x="{_f(x)}" y="{_f(y + r + 3)}" font-size="2.2"'
                f' text-anchor="middle">{text}</text>')
    left = x + r + 0.8 + 2.2 * 0.6 * len(text) > p["panel_w"] - 1 or (
        h.kind == "vfo_bolt" and h.x < p["vfo_x"])
    if left:
        return (f'<text x="{_f(x - r - 0.8)}" y="{_f(y - r - 0.5)}" font-size="2.2"'
                f' text-anchor="end">{text}</text>')
    return f'<text x="{_f(x + r + 0.8)}" y="{_f(y - r - 0.5)}" font-size="2.2">{text}</text>'


def drill_svg(p: dict) -> str:
    D = p["panel_d"]
    s = _svg_open(p, "Bifrost: шаблон сверления панели 1:1")
    for h in holes(p):
        x, y, r = h.x, D - h.y, h.d / 2
        c = min(r + 1.5, 4)
        s.append(f'<g class="hole" id="hole-{h.name}">'
                 f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" class="thin"/>'
                 f'<path d="M{_f(x - c)} {_f(y)}H{_f(x + c)}M{_f(x)} {_f(y - c)}V{_f(y + c)}" class="thin"/>'
                 f'{_hole_label(p, h, x, y, r)}</g>')
    s.append('<g id="scale-100mm">'
             f'<path d="M20 {_f(D - 2)}H120M20 {_f(D - 3.5)}V{_f(D - 0.5)}M120 {_f(D - 3.5)}V{_f(D - 0.5)}"'
             ' style="stroke:#000;stroke-width:0.3;fill:none"/>'
             f'<text x="20" y="{_f(D - 4.2)}" font-size="2.6">'
             '100 мм -- печатать 100%, проверить линейкой</text></g>')
    s.append(f'<text x="125" y="{_f(D - 1.5)}" font-size="2.2">'
             'Bifrost, панель 240 x 140, вид сверху. Размеры отверстий в мм.</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


def labels_svg(p: dict) -> str:
    D = p["panel_d"]
    s = _svg_open(p, "Bifrost: подложка с подписями под прозрачную панель")
    text = {f"E{i + 1}": t for i, t in enumerate(ENC_LABELS)}
    text["VFO"] = "VFO"
    for h in holes(p):
        if h.kind in ("enc", "vfo", "btn"):
            x, y, r = h.x, D - h.y, h.d / 2
            s.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" class="thin"/>')
            label = text.get(h.name, h.name)
            if h.kind == "vfo":
                ly = y + p["vfo_knob_d"] / 2 + 4
            elif h.kind == "enc":
                ly = y + p["enc_knob_d"] / 2 + 4
            else:
                ly = y + p["btn_cap_d"] / 2 + 3.5
            s.append(f'<text x="{_f(x)}" y="{_f(ly)}" font-size="3" text-anchor="middle">{label}</text>')
    va_w, va_d = p["lcd_win_w"], p["lcd_win_d"]
    cx, cy = p["lcd_x"], D - (p["lcd_y"] + p["lcd_win_dy"])
    s.append(f'<rect x="{_f(cx - va_w / 2)}" y="{_f(cy - va_d / 2)}" width="{_f(va_w)}"'
             f' height="{_f(va_d)}" class="thin" id="lcd-window"/>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    p = load_params(argv[1])
    os.makedirs(argv[2], exist_ok=True)
    for name, fn in (("drill-template.svg", drill_svg), ("labels.svg", labels_svg)):
        with open(os.path.join(argv[2], name), "w", encoding="utf-8") as f:
            f.write(fn(p))
    problems = check_layout(p)
    for line in problems:
        print("Нарушение раскладки:", line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
