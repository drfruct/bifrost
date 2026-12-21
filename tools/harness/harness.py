"""Bifrost panel side: button boards, harnesses to the main board and the encoder wiring.

Button boards are perfboards from the main board's batch. Seen from the component side
with the front of the case towards the viewer, the left board (70 x 50) has letters A-X
along X and numbers 1-18 along Y, the right board (40 x 60) numbers 1-14 along X and
letters A-T along Y; A and 1 start at the front left corner. A hole is named "K7".

Usage: python3 tools/harness/harness.py cad/params.csv docs/hardware/harness
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "panel"), os.path.join(HERE, "..", "mainboard")]
from panel import BUTTONS_LEFT, BUTTONS_RIGHT, _boards, load_params  # noqa: E402

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWX"
PITCH = 2.54


def boards(p: dict) -> dict:
    """Board name -> dict(cx, cy, w, d, nx, ny, letters_on, buttons, rotated)."""
    out = {}
    for name, cx, cy, w, d in _boards(p):
        side = "l" if name == "BL" else "r"
        rows = BUTTONS_LEFT if side == "l" else BUTTONS_RIGHT
        x0 = p["btn_left_x"] if side == "l" else p["btn_right_x"]
        buttons = [(n, x0 + c * p["btn_pitch"], p["btn_y"] + r * p["btn_pitch"])
                   for r, names in enumerate(rows) for c, n in enumerate(names)]
        out[name] = dict(cx=cx, cy=cy, w=w, d=d, nx=int(p[f"brd_{side}_nx"]),
                         ny=int(p[f"brd_{side}_ny"]), letters_on="x" if side == "l" else "y",
                         buttons=buttons, rotated=side == "r")
    return out


def _origin(b):
    return b["cx"] - b["w"] / 2, b["cy"] - b["d"] / 2


def _grid0(b):
    return (b["w"] - (b["nx"] - 1) * PITCH) / 2, (b["d"] - (b["ny"] - 1) * PITCH) / 2


def hole_at(b: dict, x: float, y: float, tol: float = 0.01):
    """Grid hole at panel point (x, y) as (i, j) along X and Y, or None if off the grid."""
    ox, oy = _origin(b)
    gx, gy = _grid0(b)
    fi, fj = (x - ox - gx) / PITCH, (y - oy - gy) / PITCH
    i, j = round(fi), round(fj)
    if abs(fi - i) * PITCH > tol or abs(fj - j) * PITCH > tol:
        return None
    if not (0 <= i < b["nx"] and 0 <= j < b["ny"]):
        return None
    return i, j


def hole_name(b: dict, i: int, j: int) -> str:
    return f"{LETTERS[i]}{j + 1}" if b["letters_on"] == "x" else f"{LETTERS[j]}{i + 1}"


def hole_xy(b: dict, i: int, j: int) -> tuple:
    """Panel coordinates of grid hole (i, j)."""
    ox, oy = _origin(b)
    gx, gy = _grid0(b)
    return ox + gx + i * PITCH, oy + gy + j * PITCH


def pins(b: dict, bx: float, by: float) -> dict:
    """Pins of a button at (bx, by) as soldered: 12.7 x 5.08 on the grid. GND and SIG are
    diagonal, so they are always on different sides of the switch."""
    if b["rotated"]:
        lx, ly = PITCH, 5 * PITCH / 2
    else:
        lx, ly = 5 * PITCH / 2, PITCH
    return {"GND": (bx - lx, by - ly), "SIG": (bx + lx, by + ly),
            "NC1": (bx + lx, by - ly), "NC2": (bx - lx, by + ly)}


import mainboard as mb  # noqa: E402

SLACK = 40.0    # mm added to a harness wire for routing along the case and the stripped ends
ROUTE = 1.25    # straight 3D distance times this: wires go around parts, not through them
NET_OF_BUTTON = {"A/B": "BTN_AB", "MODE-": "BTN_MODEM", "MODE+": "BTN_MODEP",
                 "BAND-": "BTN_BANDM", "BAND+": "BTN_BANDP"}
HEADER_OF_BOARD = {"BL": "J2", "BR": "J3"}
# GND chain on each board: pairs of buttons whose GND legs a bare wire joins.
GND_CHAIN = {"BL": [("NB", "AGC"), ("AGC", "A/B"), ("NB", "SHIFT"), ("SHIFT", "STEP"),
                    ("STEP", "LOCK")],
             "BR": [("BAND-", "BAND+"), ("BAND-", "MODE-"), ("MODE-", "MODE+")]}
GND_ENTRY = {"BL": "NB", "BR": "BAND-"}   # the harness GND wire enters next to this button
ENC_LABELS = ["Громкость", "Zoom", "NR", "Фильтр"]
# Encoders share a harness in pairs: one XH plug, ground common to both.
ENC_HEADERS = {"J4": (1, 2), "J5": (3, 4)}
OPT_COLOURS = {"VBUS": "красный", "GND": "чёрный", "OPT_A": "зелёный", "OPT_B": "белый"}
LCD_PIN = {"CS": "1 /CS", "RES": "2 RES", "RS": "3 RS", "SCK": "4 SCK", "SI": "5 SI",
           "VDD": "6 VDD", "LEDA": "8 LEDA"}


def btn_net(name: str) -> str:
    return NET_OF_BUTTON.get(name, f"BTN_{name}")


def btn_title(name: str) -> str:
    """Designator and name, as on every drawing: "SW1 SHIFT"."""
    return f"{mb.SW[btn_net(name)]} {name}"


def _hole(b, xy):
    ij = hole_at(b, *xy)
    if ij is None:
        raise ValueError(f"point {xy} is off the grid")
    return ij


def layout(p: dict) -> dict:
    """Per board: pins of every button, harness entry holes and the GND chain, as grid
    (i, j). The harness wire of a line enters the hole next to the SIG leg, outwards
    along the 5.08 mm side: the legs stand 0.35 mm outside the 12 mm body, so that hole is
    free at every button, edge ones included. A solder bridge of an offcut joins them."""
    out = {}
    for name, b in boards(p).items():
        step = (1, 0) if b["rotated"] else (0, 1)
        btn = {}
        for n, bx, by in b["buttons"]:
            pn = {k: _hole(b, xy) for k, xy in pins(b, bx, by).items()}
            sig = pn["SIG"]
            gnd = pn["GND"]
            btn[n] = dict(pins=pn, entry=(sig[0] + step[0], sig[1] + step[1]),
                          gnd_entry=(gnd[0] - step[0], gnd[1] - step[1]), xy=(bx, by))
        out[name] = dict(board=b, buttons=btn)
    return out


def _main_xyz(p, hole):
    x, y = mb.panel_xy(p, hole)
    return x, y, -(p["panel_t"] + p["h_inner"]) + p["main_standoff"] + p["board_t"]


def _length(a, b):
    d = math.dist(a, b) * ROUTE + SLACK
    return int(math.ceil(d / 10.0) * 10)


def harness(p: dict) -> dict:
    """Header -> rows (position, net, main board hole, far end, length mm, note)."""
    lay = layout(p)
    zb = -(p["panel_t"] + p["btn_board_gap"] + p["board_t"])
    out = {}
    for bname, hdr in HEADER_OF_BOARD.items():
        L = lay[bname]
        b = L["board"]
        part = mb.PARTS[hdr]
        rows = []
        for pos in sorted(part.pins, key=int):
            net = part.nets[pos]
            if net == "GND":
                n = GND_ENTRY[bname]
                ij = L["buttons"][n]["gnd_entry"]
                far = f"{hole_name(b, *ij)} (земля, рядом с {n})"
            else:
                n = next(k for k in L["buttons"] if btn_net(k) == net)
                ij = L["buttons"][n]["entry"]
                far = f"{hole_name(b, *ij)} ({btn_title(n)})"
            x, y = hole_xy(b, *ij)
            rows.append((pos, net, part.pins[pos], far,
                         _length(_main_xyz(p, part.pins[pos]), (x, y, zb)), ""))
        out[hdr] = rows
    ze = -(p["panel_t"] + p["enc_body_depth"] + p["enc_pins"])
    pin_of = {"A": "A", "B": "B", "SW": "E"}

    def enc_xyz(k):
        return p["enc_x1"] + (k - 1) * p["enc_pitch"], p["enc_y"], ze

    for hdr, (k1, k2) in ENC_HEADERS.items():
        part = mb.PARTS[hdr]
        rows = []
        for pos in sorted(part.pins, key=int):
            net, hole = part.nets[pos], part.pins[pos]
            if net == "GND":
                # to the nearer encoder of the pair, a second wire on to the other one
                near = min((k1, k2), key=lambda k: math.dist(_main_xyz(p, hole), enc_xyz(k)))
                far_k = k2 if near == k1 else k1
                link = int(math.ceil((p["enc_pitch"] + 20) / 10.0) * 10)
                rows.append((pos, net, hole, f"E{near} вывод C, оттуда E{far_k} вывод C",
                             _length(_main_xyz(p, hole), enc_xyz(near)),
                             f"рогатка: провод E{near} C -- E{far_k} C, {link} мм"))
                continue
            e, sig = net.split("_")
            k = int(e[1:])
            rows.append((pos, net, hole, f"{e} вывод {pin_of[sig]}",
                         _length(_main_xyz(p, hole), enc_xyz(k)), ""))
        out[hdr] = rows
    part = mb.PARTS["J1"]
    lcd = (p["lcd_x"], p["lcd_y"] + p["lcd_pcb_d"] / 2 - 2,
           -(p["panel_t"] + p["lcd_glass_h"] + p["board_t"]))
    rows = []
    for pos in sorted(part.pins, key=int):
        net = part.nets[pos]
        far = f"A2 экран, вывод {LCD_PIN.get(net, '7 GND' if pos == '7' else '9 LEDK')}"
        rows.append((pos, net, part.pins[pos], far, _length(_main_xyz(p, part.pins[pos]), lcd), ""))
    out["J1"] = rows
    part = mb.PARTS["J8"]
    a = p["opt_gland_angle"]
    r = p["opt_body_d"] / 2 + p["opt_gland_len"]
    gland = (p["vfo_x"] + r * math.cos(a), p["vfo_y"] + r * math.sin(a),
             -(p["panel_t"] + p["opt_body_len"]) + p["opt_gland_z"])
    rows = []
    for pos in sorted(part.pins, key=int):
        net = part.nets[pos]
        colour = "оплётка (экран)" if pos == "5" else OPT_COLOURS[net]
        rows.append((pos, net, part.pins[pos], f"A3 оптика, кабель: {colour}",
                     _length(_main_xyz(p, part.pins[pos]), gland), "от ввода кабеля"))
    out["J8"] = rows
    return out


def board_wires(p: dict) -> dict:
    """Per board: (from hole, to hole, net, kind) on the solder side."""
    out = {}
    for bname, L in layout(p).items():
        b = L["board"]
        w = []
        for a, c in GND_CHAIN[bname]:
            w.append((L["buttons"][a]["pins"]["GND"], L["buttons"][c]["pins"]["GND"], "GND",
                      "провод в изоляции"))
        g = L["buttons"][GND_ENTRY[bname]]
        w.append((g["gnd_entry"], g["pins"]["GND"], "GND", "перемычка"))
        for n, v in L["buttons"].items():
            w.append((v["pins"]["SIG"], v["entry"], btn_net(n), "перемычка"))
        out[bname] = w
    return out


def check(p: dict) -> list:
    """Layout violations; empty when the boards can be built as drawn."""
    out = []
    for bname, L in layout(p).items():
        b = L["board"]
        used = {}
        for n, v in L["buttons"].items():
            for k, ij in list(v["pins"].items()) + [("вход", v["entry"])]:
                if ij in used:
                    out.append(f"{bname} {hole_name(b, *ij)}: {n} {k} и {used[ij]}")
                used[ij] = f"{n} {k}"
        g = L["buttons"][GND_ENTRY[bname]]["gnd_entry"]
        if g in used:
            out.append(f"{bname} {hole_name(b, *g)}: вход земли и {used[g]}")
        used[g] = "вход земли"
        for ij, what in used.items():
            x, y = hole_xy(b, *ij)
            for n, bx, by in b["buttons"]:
                if abs(x - bx) < p["btn_body"] / 2 and abs(y - by) < p["btn_body"] / 2:
                    out.append(f"{bname} {hole_name(b, *ij)} ({what}) под корпусом кнопки {n}")
            for sx in (-1, 1):
                for sy in (-1, 1):
                    mx = b["cx"] + sx * (b["w"] / 2 - p["brd_hole_inset"])
                    my = b["cy"] + sy * (b["d"] / 2 - p["brd_hole_inset"])
                    gap = math.hypot(x - mx, y - my) - p["m2_head_d"] / 2
                    if gap < 1.0:
                        out.append(f"{bname} {hole_name(b, *ij)} ({what}): до головки M2 {gap:.2f} мм")
    return out


# ---- drawings -------------------------------------------------------------------------

def _f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _board_svg(p, bname, L, ox, oy, mirror, wires):
    """One board at sheet offset (ox, oy) = its back left corner on the sheet."""
    b = L["board"]
    w, d = b["w"], b["d"]
    bx0, by0 = _origin(b)

    def sx(x):
        lx = x - bx0
        return ox + (w - lx if mirror else lx)

    def sy(y):
        return oy + d - (y - by0)

    s = [f'<rect x="{_f(ox)}" y="{_f(oy)}" width="{_f(w)}" height="{_f(d)}" class="edge"/>']
    for i in range(b["nx"]):
        for j in range(b["ny"]):
            x, y = hole_xy(b, i, j)
            s.append(f'<circle cx="{_f(sx(x))}" cy="{_f(sy(y))}" r="0.45" class="hole"/>')
    # silkscreen along the front edge and the left (or right, mirrored) edge
    for i in range(b["nx"]):
        x, _ = hole_xy(b, i, 0)
        t = LETTERS[i] if b["letters_on"] == "x" else str(i + 1)
        s.append(f'<text x="{_f(sx(x))}" y="{_f(oy + d + 2.2)}" class="silk">{t}</text>')
    for j in range(b["ny"]):
        _, y = hole_xy(b, 0, j)
        t = str(j + 1) if b["letters_on"] == "x" else LETTERS[j]
        lx = ox + w + 1.6 if mirror else ox - 1.6
        s.append(f'<text x="{_f(lx)}" y="{_f(sy(y) + 0.4)}" class="silk">{t}</text>')
    for kx in (-1, 1):
        for ky in (-1, 1):
            mx = b["cx"] + kx * (w / 2 - p["brd_hole_inset"])
            my = b["cy"] + ky * (d / 2 - p["brd_hole_inset"])
            s.append(f'<circle cx="{_f(sx(mx))}" cy="{_f(sy(my))}" r="{_f(p["brd_hole"] / 2)}" class="mount"/>')
    for n, v in L["buttons"].items():
        bx, by = v["xy"]
        hb = p["btn_body"] / 2
        if not mirror:
            s.append(f'<rect x="{_f(sx(bx) - hb)}" y="{_f(sy(by) - hb)}" width="{_f(2 * hb)}" '
                     f'height="{_f(2 * hb)}" class="body"/>')
            s.append(f'<circle cx="{_f(sx(bx))}" cy="{_f(sy(by))}" r="{_f(p["btn_cap_d"] / 2)}" class="cap"/>')
        s.append(f'<text x="{_f(sx(bx))}" y="{_f(sy(by) - 2.2)}" class="tag" text-anchor="middle">'
                 f'{mb.SW[btn_net(n)]}</text>')
        s.append(f'<text x="{_f(sx(bx))}" y="{_f(sy(by) + 0.9)}" class="name">{n}</text>')
        for k, ij in v["pins"].items():
            x, y = hole_xy(b, *ij)
            cls = {"GND": "gnd", "SIG": "sig"}.get(k, "nc")
            s.append(f'<circle cx="{_f(sx(x))}" cy="{_f(sy(y))}" r="0.85" class="{cls}"/>')
    for a, c, net, kind in wires:
        (x1, y1), (x2, y2) = hole_xy(b, *a), hole_xy(b, *c)
        cls = "bridge" if kind == "перемычка" else "wire"
        if mirror:
            s.append(f'<line x1="{_f(sx(x1))}" y1="{_f(sy(y1))}" x2="{_f(sx(x2))}" y2="{_f(sy(y2))}" class="{cls}"/>')
    hdr = HEADER_OF_BOARD[bname]
    for pos, net, _, far, _, _ in harness(p)[hdr]:
        ij = _hole(b, _entry_xy(L, b, net, bname))
        x, y = hole_xy(b, *ij)
        s.append(f'<rect x="{_f(sx(x) - 0.8)}" y="{_f(sy(y) - 0.8)}" width="1.6" height="1.6" class="entry"/>')
        s.append(f'<text x="{_f(sx(x) + 1.2)}" y="{_f(sy(y) + 2.6)}" class="tag">{hdr}.{pos}</text>')
    return s


def _entry_xy(L, b, net, bname):
    if net == "GND":
        return hole_xy(b, *L["buttons"][GND_ENTRY[bname]]["gnd_entry"])
    n = next(k for k in L["buttons"] if btn_net(k) == net)
    return hole_xy(b, *L["buttons"][n]["entry"])


STYLE = ('<style>text{font-family:Helvetica,Arial,sans-serif;fill:#000}'
         '.edge{fill:#eef3ea;stroke:#000;stroke-width:0.2}.hole{fill:#fff;stroke:#999;stroke-width:0.1}'
         '.mount{fill:#fff;stroke:#000;stroke-width:0.25}.body{fill:none;stroke:#555;stroke-width:0.2;'
         'stroke-dasharray:0.8 0.5}.cap{fill:none;stroke:#888;stroke-width:0.15}'
         '.gnd{fill:#000}.sig{fill:#c00}.nc{fill:#fff;stroke:#000;stroke-width:0.25}'
         '.entry{fill:none;stroke:#06c;stroke-width:0.35}.wire{stroke:#000;stroke-width:0.6}'
         '.bridge{stroke:#c00;stroke-width:1.0}.silk{font-size:1.1px;text-anchor:middle;fill:#666}'
         '.name{font-size:2.4px;text-anchor:middle;font-weight:bold}.tag{font-size:2px;fill:#06c}'
         '.t{font-size:3px}.s{font-size:2.2px}</style>')


def boards_svg(p: dict, mirror: bool) -> str:
    lay = layout(p)
    wires = board_wires(p)
    bl, br = lay["BL"]["board"], lay["BR"]["board"]
    W = 12 + bl["w"] + 18 + br["w"] + 12
    H = 22 + max(bl["d"], br["d"]) + 24
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(W)}mm" height="{_f(H)}mm" viewBox="0 0 {_f(W)} {_f(H)}">',
         STYLE]
    title = ("Bifrost, платы кнопок: вид снизу, сторона пайки (зеркально), 1:1" if mirror
             else "Bifrost, платы кнопок: вид сверху, сторона деталей, 1:1")
    s.append(f'<text x="12" y="7" class="t">{title}</text>')
    # mirrored: the right board is drawn on the left, as it lies when the panel is turned over
    order = [("BR", br), ("BL", bl)] if mirror else [("BL", bl), ("BR", br)]
    x = 12
    for name, b in order:
        s.append(f'<text x="{_f(x)}" y="13" class="s">{"левая" if name == "BL" else "правая"} плата '
                 f'{_f(b["w"])} x {_f(b["d"])}, шлейф {HEADER_OF_BOARD[name]}</text>')
        s += _board_svg(p, name, lay[name], x, 18, mirror, wires[name])
        x += b["w"] + 18
    y = 22 + max(bl["d"], br["d"]) + 6
    s.append(f'<text x="12" y="{_f(y)}" class="s">Передний край плат (к оператору) -- внизу. '
             'Чёрная нога -- земля, красная -- линия, белые не паяются к проводам.</text>')
    s.append(f'<text x="12" y="{_f(y + 3.5)}" class="s">Синий квадрат -- сюда впаивается провод шлейфа '
             '(J2.3 -- разъём J2, позиция 3).</text>')
    s.append(f'<text x="12" y="{_f(y + 7)}" class="s">'
             + ('Чёрная линия -- провод земли в изоляции (идёт поверх чужих ног), красная -- перемычка обрезком.'
                if mirror else 'Пунктир -- корпус кнопки 12 x 12, круг -- колпачок.') + '</text>')
    s.append(f'<path d="M12 {_f(H - 4)}H62M12 {_f(H - 5.5)}V{_f(H - 2.5)}M62 {_f(H - 5.5)}V{_f(H - 2.5)}" '
             'style="stroke:#000;stroke-width:0.3;fill:none"/>')
    s.append(f'<text x="64" y="{_f(H - 3)}" class="s">50 мм -- печатать 100%, проверить линейкой</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


def encoder_svg(p: dict) -> str:
    """EC11 from below, as it is soldered, front of the case at the bottom."""
    W, H = 120, 105
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
         STYLE, '<text x="6" y="8" class="t">EC11: вид снизу, со стороны выводов. Передний край пульта -- внизу.</text>']
    # drawn three times life size around (0, 0); seen from below with the front edge at the
    # bottom, left and right swap: A ends up on the right
    s.append('<g transform="translate(36 50) scale(3)">')
    s.append('<rect x="-5.9" y="-5.9" width="11.8" height="11.8" class="body"/>')
    pins = {"A": (2.5, 7.25), "C": (0, 7.25), "B": (-2.5, 7.25), "D": (2.5, -7.25), "E": (-2.5, -7.25)}
    for n, (x, y) in pins.items():
        cls = "gnd" if n in "CD" else "sig"
        s.append(f'<circle cx="{x}" cy="{y}" r="0.6" class="{cls}"/>')
        dy = 2.2 if y > 0 else -1.2
        s.append(f'<text x="{x}" y="{y + dy}" style="font-size:1.4px;text-anchor:middle;font-weight:bold">{n}</text>')
    s.append('<line x1="0" y1="7.25" x2="2.5" y2="-7.25" style="stroke:#000;stroke-width:0.25"/>')
    s.append('<text x="3.2" y="0.5" style="font-size:1.1px">перемычка C-D</text>')
    s.append('</g>')
    rows = [("1", "GND", "C"), ("2 / 5", "A", "A"), ("3 / 6", "B", "B"), ("4 / 7", "кнопка", "E")]
    for k, (pos, sig, pin) in enumerate(rows):
        y = 24 + k * 8
        s.append(f'<text x="70" y="{y}" class="s">позиция {pos} ({sig}) -- вывод {pin}</text>')
    s.append('<text x="70" y="58" class="s">2-4 -- первый энкодер пары, 5-7 -- второй;</text>')
    s.append('<text x="70" y="62" class="s">земля 1 -- на C обоих (рогатка).</text>')
    s.append('<text x="70" y="68" class="s">шлейф: E1 и E2 -- J4, E3 и E4 -- J5</text>')
    s.append(f'<text x="6" y="{H - 13}" class="s">Сверху сквозь панель: ряд A-C-B -- к оператору, '
             'A слева. На этом виде снизу A справа.</text>')
    s.append(f'<text x="6" y="{H - 9}" class="s">D и E -- контакты кнопки, равноправные: любой из них '
             'перемычкой на C, другой -- на позицию 4 (у второго энкодера пары 7).</text>')
    s.append(f'<text x="6" y="{H - 5}" class="s">Ручка считает не в ту сторону -- поменять местами '
             'провода позиций 2 и 3 (у второго 5 и 6).</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"



def encoder_chain(p: dict) -> list:
    """Per encoder: (name, knob, header, rows); a row is (EC11 pin, harness position, net,
    header hole, U1 pin, U1 hole, how the header hole reaches U1)."""
    u1 = mb.PARTS["U1"]
    u_of = {n: (pin, u1.pins[pin]) for pin, n in u1.nets.items() if n}
    links = {}
    for a, c in mb.WIRES:
        links.setdefault(a, []).append(c)
        links.setdefault(c, []).append(a)
    ec_pin = {"GND": "C (+D)", "A": "A", "B": "B", "SW": "E"}
    out = []
    for k in range(1, 5):
        hdr = next(j for j, pair in ENC_HEADERS.items() if k in pair)
        part = mb.PARTS[hdr]
        rows = []
        for pos in sorted(part.pins, key=int):
            net, hole = part.nets[pos], part.pins[pos]
            if net != "GND" and not net.startswith(f"E{k}_"):
                continue
            sig = "GND" if net == "GND" else net.split("_")[-1]
            upin, uhole = u_of[net]
            if uhole in links.get(hole, []):
                r, c = mb._rc(hole)
                r2, c2 = mb._rc(uhole)
                how = "перемычка" if abs(r - r2) + abs(c - c2) == 1 else "провод"
            else:
                how = "общая земля"
            rows.append((ec_pin[sig], pos, net, hole, upin, uhole, how))
        out.append((f"E{k}", ENC_LABELS[k - 1], hdr, rows))
    return out


def encoders_svg(p: dict) -> str:
    """The whole path of the four encoders, knob to dongle, on one A4 sheet (not to scale)."""
    W, H = 180, 262
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
         STYLE, '<text x="6" y="9" class="t">Энкодеры: от вывода EC11 до ноги PCF8575 (схема, не в масштабе)</text>']
    cols = [(8, "EC11"), (40, "шлейф, позиция"), (78, "разъём на плате"), (114, "по низу платы"),
            (146, "U1 (PCF8575)")]
    for x, t in cols:
        s.append(f'<text x="{x}" y="19" class="s" style="font-weight:bold">{t}</text>')
    y0 = 26
    for name, knob, hdr, rows in encoder_chain(p):
        s.append(f'<rect x="6" y="{y0 - 4}" width="{W - 12}" height="44" style="fill:none;stroke:#bbb;stroke-width:0.2"/>')
        s.append(f'<text x="8" y="{y0 + 1}" class="s" style="font-weight:bold">{name} {knob}</text>')
        for i, (ecp, pos, net, hole, upin, uhole, how) in enumerate(rows):
            y = y0 + 8 + i * 8
            cls = "gnd" if net == "GND" else "sig"
            colour = "#000" if net == "GND" else "#c00"
            s.append(f'<circle cx="10" cy="{y - 0.8}" r="1" class="{cls}"/>')
            s.append(f'<text x="13" y="{y}" class="s">{ecp}</text>')
            s.append(f'<line x1="28" y1="{y - 0.8}" x2="76" y2="{y - 0.8}" style="stroke:{colour};stroke-width:0.4"/>')
            s.append(f'<text x="40" y="{y - 1.6}" class="s">{hdr}.{pos} {"GND" if net == "GND" else net.split("_")[-1]}</text>')
            s.append(f'<text x="78" y="{y}" class="s">{hole}</text>')
            dash = "" if how != "общая земля" else ";stroke-dasharray:1 0.8"
            s.append(f'<line x1="88" y1="{y - 0.8}" x2="144" y2="{y - 0.8}" style="stroke:{colour};stroke-width:0.4{dash}"/>')
            s.append(f'<text x="114" y="{y - 1.6}" class="s">{how}</text>')
            s.append(f'<text x="146" y="{y}" class="s">{upin.replace("_1", "")} ({uhole})</text>')
        y0 += 50
    d = mb.PARTS["D"]
    dn = {n: pin for pin, n in d.nets.items() if n in ("SDA", "SCL", "INT")}
    y = y0 + 2
    for line in [
        "C и один вывод кнопки (D) -- земля; A, B и другой вывод кнопки (E) -- линии U1.",
        "Повернул ручку или нажал -- контакт замыкает линию на землю, U1 видит 0 вместо 1.",
        "Подтяжка к 3.3 В внутри PCF8575 (около 100 мкА), резисторы не нужны.",
        "U1 (адрес 0x20) по любому изменению опускает INT, донгл читает 16 линий по I2C:",
        f"SDA -> {dn.get('SDA', '?')}, SCL -> {dn.get('SCL', '?')}, INT -> {dn.get('INT', '?')} донгла "
        "(хвост J10 на торцевой разъём U1).",
        f"Пунктир -- общая земля: позиции 1 J4 и J5 соединены цепочкой и идут на GND U1 "
        f"({mb.PARTS['U1'].pins['GND_1']}).",
        "На панели E1-E4 -- ряд у заднего края справа от экрана, E1 ближе всех к экрану.",
    ]:
        s.append(f'<text x="6" y="{y}" class="s">{line}</text>')
        y += 4.5
    s.append("</svg>")
    return "\n".join(s) + "\n"


TITLES = {"J1": "J1 -- экран", "J2": "J2 -- левая плата кнопок", "J3": "J3 -- правая плата кнопок",
          "J4": "J4 -- E1 Громкость и E2 Zoom", "J5": "J5 -- E3 NR и E4 Фильтр",
          "J8": "J8 -- оптика (VFO)"}
XH_KIND = {"v": "прямой", "r-": "угловой", "r+": "угловой"}


def harness_md(p: dict) -> str:
    lay = layout(p)
    wires = board_wires(p)
    hs = harness(p)
    o = ["# Платы кнопок и шлейфы", "",
         "Файл генерирует `make harness` из `cad/params.csv` и распиновки разъёмов основной",
         "платы (`tools/mainboard`). Руками не править. Порядок работы -- [README.md](README.md).", "",
         "Отверстие макетки пишется как на шелкографии (\"F16\"); разъём с позицией -- через",
         "точку (\"J2.3\": разъём J2, позиция 3). Длины -- с запасом на укладку, резать по ним.", ""]
    o += ["## Платы кнопок", ""]
    for bname in ("BL", "BR"):
        L = lay[bname]
        b = L["board"]
        o += [f"### {'Левая' if bname == 'BL' else 'Правая'} плата, {_f(b['w'])} x {_f(b['d'])} "
              f"(шлейф {HEADER_OF_BOARD[bname]})", "",
              "| Кнопка | Нога на землю | Нога на линию | Другие две ноги |",
              "| --- | --- | --- | --- |"]
        for n, v in L["buttons"].items():
            pn = v["pins"]
            o.append(f"| {btn_title(n)} | {hole_name(b, *pn['GND'])} | {hole_name(b, *pn['SIG'])} | "
                     f"{hole_name(b, *pn['NC1'])}, {hole_name(b, *pn['NC2'])} -- только пайка |")
        o += ["", "Сторона пайки:", "", "| N | Откуда | Куда | Цепь | Чем | Длина, мм |",
              "| --- | --- | --- | --- | --- | --- |"]
        for k, (a, c, net, kind) in enumerate(wires[bname], 1):
            ln = math.dist(hole_xy(b, *a), hole_xy(b, *c))
            o.append(f"| {k} | {hole_name(b, *a)} | {hole_name(b, *c)} | {net} | {kind} | "
                     f"{int(math.ceil((ln + 10) / 5) * 5) if kind != 'перемычка' else '--'} |")
        o.append("")
    o += ["## Шлейфы", "",
          "Конец у основной платы -- вилка JST XH (корпус с обжатыми контактами) на её разъёме",
          "XH. Вилка входит только одной стороной: защёлка к защёлке. Позиция 1 -- квадрат на",
          "`../mainboard/top.pdf` и треугольник на корпусе разъёма.", ""]
    for hdr in ("J2", "J3", "J4", "J5", "J1", "J8"):
        part = mb.PARTS[hdr]
        n = len(part.pins)
        o += [f"### {TITLES[hdr]}", "",
              f"Вилка XH на {n}, разъём на плате {XH_KIND[part.xh]}.", "",
              "| Позиция | Цепь | Основная плата | Другой конец | Длина, мм | Примечание |",
              "| --- | --- | --- | --- | --- | --- |"]
        for pos, net, hole, far, ln, note in hs[hdr]:
            o.append(f"| {pos} | {net} | {hole} | {far} | {ln or '--'} | {note} |")
        if hdr in ENC_HEADERS:
            o += ["", "На каждом энкодере: перемычка с C на один из выводов кнопки (D), см.",
                  "`encoder.svg`. Земля одна на пару: провод позиции 1 идёт на C ближнего",
                  "энкодера, оттуда второй провод на C дальнего."]
        if hdr == "J8":
            o += ["", "Кабель оптики обрезать на эту длину от ввода, провода срастить с проводами",
                  "вилки XH под термоусадку. Цвета -- по наклейке энкодера (владелец, 2026-12-18)."]
        o.append("")
    usb = mb.PARTS["J12"]
    o += ["### J12 -- USB от гнезда J9 Type-C", "",
          "Вилка XH на 4, разъём на плате прямой. Провода паяются на площадки платки J9:",
          "V, D+, D-, G. D+ и D- скрутить между собой, длина -- до 15-20 см.", "",
          "| Позиция | Цепь | Основная плата | Другой конец |", "| --- | --- | --- | --- |"]
    pad = {"VBUS": "V", "D+": "D+", "D-": "D-", "GND": "G"}
    for pos in sorted(usb.pins, key=int):
        net = usb.nets[pos]
        o.append(f"| {pos} | {net} | {usb.pins[pos]} | J9, площадка {pad[net]} |")
    o.append("")
    return "\n".join(o)


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    p = load_params(argv[1])
    bad = check(p)
    if bad:
        print("Раскладка плат кнопок не проходит проверку:")
        for v in bad:
            print("  " + v)
        return 1
    os.makedirs(argv[2], exist_ok=True)
    for name, text in (("buttons-top.svg", boards_svg(p, False)),
                       ("buttons-bottom.svg", boards_svg(p, True)),
                       ("encoder.svg", encoder_svg(p)), ("encoders.svg", encoders_svg(p)),
                       ("harness.md", harness_md(p))):
        with open(os.path.join(argv[2], name), "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
