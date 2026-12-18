"""Bifrost main board: part placement on the perfboard, wiring, checks and 1:1 drawings.

The perfboard grid follows its silkscreen: rows A-V from the front edge, columns 1-27 from
the left edge, seen from the component side with the front of the case towards the viewer.
A hole is named "U17" (row U, column 17). Board sizes come from cad/params.csv (main_*);
board coordinates are millimetres from the left front corner of the board.

Usage: python3 tools/mainboard/mainboard.py cad/params.csv docs/hardware/mainboard
"""

import os
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "panel"))
from panel import load_params  # noqa: E402

ROWS = "ABCDEFGHIJKLMNOPQRSTUV"
EC11_MARGIN = 2.0   # around the EC11 body footprint, for its pins
EC11_CLEAR = 2.0    # between EC11 pins and anything under them, for the wires on them
WIRE_SLACK = 10.0   # added to a wire's grid length for bends and stripped ends


def _hole(row: str, col: int) -> str:
    return f"{row}{col}"


def _rc(name: str) -> tuple:
    return ROWS.index(name[0]), int(name[1:])


def hole_xy(p: dict, name: str) -> tuple:
    r, c = _rc(name)
    return p["main_grid_x0"] + (c - 1) * p["main_pitch"], p["main_grid_y0"] + r * p["main_pitch"]


def panel_xy(p: dict, name: str) -> tuple:
    x, y = hole_xy(p, name)
    return p["main_x"] - p["main_w"] / 2 + x, p["main_y"] - p["main_d"] / 2 + y


@dataclass
class Part:
    label: str
    pins: dict                                    # pin -> hole
    nets: dict                                    # pin -> net, None = not connected
    key: bool = False                             # last position is a key (pin pulled)
    internal: list = field(default_factory=list)  # pin groups joined on the part itself
    socket: bool = False                          # board side is a socket, the harness has pins
    cut: tuple = ()                               # header pins cut off the part


def _part(label, pins_nets, key=False, internal=(), socket=False, cut=()):
    return Part(label, {k: h for k, h, _ in pins_nets}, {k: n for k, _, n in pins_nets},
                key, list(internal), socket, tuple(cut))


def _column(col, rows, nets):
    """Header along a board column; pin 1 at rows[0]."""
    return [(str(i + 1), _hole(r, col), n) for i, (r, n) in enumerate(zip(rows, nets))]


def _row(row, col0, nets, step=1):
    """Header along a board row; pin 1 at col0, the next pins towards col0 + step."""
    return [(str(i + 1), _hole(row, col0 + step * i), n) for i, n in enumerate(nets)]


def _dongle():
    """PCA10059 on pin headers in PBS sockets: far (DFU) end to the back wall, USB plug to
    the front. Its top pad row lands in column 17, the bottom row in column 11; pad 1 of
    each row is in row U."""
    top = ["GND", None, None, "SCK", "SI", "SCL", "SDA", "OPT_A", "OPT_B", "OPT_A"]
    top_pins = ["GND", "P0.10", "P0.09", "P1.00", "P0.24", "P0.22", "P0.20", "P0.17",
                "P0.15", "P0.13"]
    bot = ["GND", "INT", "RES", "CS", "RS", None, None, "GND", "VDD", None]
    bot_pins = ["GND1", "P1.10", "P1.13", "P1.15", "P0.02", "P0.29", "P0.31", "GND8",
                "VDD_OUT", "VBUS"]
    rows = "UTSRQPONML"
    pins = [(n, _hole(r, 17), net) for n, r, net in zip(top_pins, rows, top)]
    pins += [(n, _hole(r, 11), net) for n, r, net in zip(bot_pins, rows, bot)]
    # The edge VBUS pad is live (same net as the back pads); its header pin is cut so the
    # L11 socket between SCL (L10) and VDD (M11) carries nothing.
    return _part("донгл", pins, internal=[["GND", "GND1", "GND8"]], cut=["VBUS"])


def _pcf(label, col_p1, col_p0, lines, wired_side):
    """PCF8575 module in PBS sockets, end header to the front. The P1x pin row lands in
    col_p1 (left), the P0x row in col_p0; row M is GND, row N is VDD, P17..P10 and
    P00..P07 follow. GND and VDD are joined on the module, only one side is wired."""
    rows = "MNOPQRSTUV"
    p1 = ["GND_1", "VDD_1"] + [f"P1{7 - i}" for i in range(8)]
    p0 = ["GND_0", "VDD_0"] + [f"P0{i}" for i in range(8)]

    def net(pin):
        if pin[:3] in ("GND", "VDD"):
            return pin[:3] if pin.endswith(wired_side) else None
        return lines.get(pin)

    pins = [(n, _hole(r, col_p1), net(n)) for n, r in zip(p1, rows)]
    pins += [(n, _hole(r, col_p0), net(n)) for n, r in zip(p0, rows)]
    return _part(label, pins)


PARTS = {
    "D": _dongle(),
    "U1": _pcf("U1 энкодеры", 19, 26,
               {"P00": "E1_A", "P01": "E1_B", "P02": "E1_SW", "P03": "E2_A", "P04": "E2_B",
                "P05": "E2_SW", "P06": "E3_A", "P07": "E3_B", "P10": "E3_SW", "P11": "E4_A",
                "P12": "E4_B", "P13": "E4_SW"}, "_1"),
    "U2": _pcf("U2 кнопки", 2, 9,
               {"P00": "BTN_SHIFT", "P01": "BTN_STEP", "P02": "BTN_LOCK", "P03": "BTN_NB",
                "P04": "BTN_AGC", "P05": "BTN_AB", "P06": "BTN_MODEM", "P07": "BTN_MODEP",
                "P10": "BTN_BANDM", "P11": "BTN_BANDP"}, "_0"),
    # Harness headers, spec section "Шлейфы панели". Pin 1 first in the list.
    "J1": _part("J1 экран", _column(1, "UTSRQPONML",
                ["CS", "RES", "RS", "SCK", "SI", "VDD", "GND", "LEDA", "GND", None]), key=True,
                socket=True),
    "J2": _part("J2 кнопки слева", _column(1, "CDEFGHI",
                ["GND", "BTN_SHIFT", "BTN_STEP", "BTN_LOCK", "BTN_NB", "BTN_AGC", "BTN_AB"])),
    "J3": _part("J3 кнопки справа", _row("B", 7,
                ["GND", "BTN_MODEM", "BTN_MODEP", "BTN_BANDM", "BTN_BANDP"], step=-1)),
    "J4": _part("J4 E1", _column(27, "NOPQ", ["GND", "E1_A", "E1_B", "E1_SW"])),
    "J5": _part("J5 E2", _column(27, "RSTU", ["GND", "E2_A", "E2_B", "E2_SW"])),
    "J6": _part("J6 E3", _column(27, "GHIJ", ["GND", "E3_A", "E3_B", "E3_SW"])),
    "J7": _part("J7 E4", _column(27, "EDCB", ["GND", "E4_A", "E4_B", "E4_SW"])),
    "J8": _part("J8 оптика", _row("B", 18, ["VBUS", "GND", "OPT_A", "OPT_B", "GND", None]),
                key=True, socket=True),
    # Tails soldered into the board: I2C to the PCF8575 end headers, USB to the dongle.
    "T10": _part("J10", [("SDA", "K18", "SDA"), ("SCL", "L18", "SCL"), ("INT", "M18", "INT")]),
    "T11": _part("J11", [("SDA", "K10", "SDA"), ("SCL", "L10", "SCL"), ("INT", "M10", "INT")]),
    "USB": _part("хвост USB донгла", [("VBUS", "F18", "VBUS"), ("D+", "G18", "D+"),
                                ("D-", "H18", "D-"), ("GND", "I18", "GND")]),
    "TYPEC": _part("провода Type-C", [("V", "F19", "VBUS"), ("D+", "G19", "D+"), ("D-", "H19", "D-"),
                              ("G", "I19", "GND")]),
    "RL": _part("R подсветки", [("1", "D9", "LEDA"), ("2", "D13", "VBUS")]),
}

# Wires and bridges on the solder side, in assembly order within each net.
WIRES = [
    # ground
    ("N11", "M9"), ("M9", "M1"), ("M1", "O1"), ("M1", "C1"), ("C1", "B7"),
    ("I18", "I19"), ("I18", "N11"), ("I19", "M19"), ("M19", "N27"), ("N27", "R27"),
    ("N27", "G27"), ("G27", "E27"), ("E27", "B19"), ("B22", "I18"),
    # logic supply, 3.3 V from the dongle
    ("M11", "N9"), ("N9", "P1"), ("M11", "N19"),
    # USB and 5 V
    ("F18", "F19"), ("G18", "G19"), ("H18", "H19"), ("F19", "B18"), ("F18", "D13"),
    # I2C and the interrupt
    ("O17", "K18"), ("O17", "K10"), ("P17", "L18"), ("P17", "L10"), ("T11", "M10"),
    ("M10", "M18"),
    # display
    ("R17", "R1"), ("Q17", "Q1"), ("R11", "U1"), ("S11", "T1"), ("Q11", "S1"), ("D9", "N1"),
    # optical encoder; P0.17 counts the A channel
    ("L17", "N17"), ("L17", "B20"), ("M17", "B21"),
    # encoders
    ("O26", "O27"), ("P26", "P27"), ("Q26", "Q27"),
    ("R26", "S27"), ("S26", "T27"), ("T26", "U27"),
    ("U26", "H27"), ("V26", "I27"), ("V19", "J27"),
    ("U19", "D27"), ("T19", "C27"), ("S19", "B27"),
    # buttons
    ("O9", "D1"), ("P9", "E1"), ("Q9", "F1"), ("R9", "G1"), ("S9", "H1"), ("T9", "I1"),
    ("U9", "B6"), ("V9", "B5"), ("V2", "B4"), ("U2", "B3"),
]

STAGES = [
    ("питание и USB", {"GND", "VDD", "VBUS", "D+", "D-"}),
    ("I2C", {"SDA", "SCL", "INT"}),
    ("экран", {"SCK", "SI", "CS", "RES", "RS", "LEDA"}),
    ("оптика", {"OPT_A", "OPT_B"}),
    ("энкодеры", None),  # E*
    ("кнопки", None),    # BTN_*
]


def _stage(net):
    for i, (_, nets) in enumerate(STAGES[:4]):
        if net in nets:
            return i
    return 4 if net.startswith("E") else 5


def _pin_at():
    return {h: (name, pin) for name, part in PARTS.items() for pin, h in part.pins.items()}


def _net_of(hole):
    name, pin = _pin_at()[hole]
    return PARTS[name].nets[pin]


def _components():
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    for part in PARTS.values():
        for h in part.pins.values():
            find(h)
        for group in part.internal:
            for pin in group[1:]:
                union(part.pins[group[0]], part.pins[pin])
    for a, b in WIRES:
        union(a, b)
    return find


def connected_nets() -> dict:
    """Net -> list of connected hole groups holding its pins; one group = fully wired."""
    find = _components()
    groups = {}
    for part in PARTS.values():
        for pin, h in part.pins.items():
            net = part.nets[pin]
            if net is not None:
                groups.setdefault(net, {}).setdefault(find(h), set()).add(h)
    return {net: [sorted(g) for g in comps.values()] for net, comps in groups.items()}


@dataclass
class Box:
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    z0: float
    z1: float


def _strip(p, name, holes, z1):
    xs, ys = zip(*(hole_xy(p, h) for h in holes))
    half = p["main_pitch"] / 2
    return Box(name, min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half, 0, z1)


def _angled(p, name, holes, side):
    """Right-angle header on a board edge, pointing outwards (side -1 left, +1 right):
    pins with a Dupont housing on them, or a socket with the harness pins in it."""
    b = _strip(p, name, holes, 2 * p["main_pitch"])
    body = p["pbs_h"] if PARTS[name].socket else p["pls_r_reach"]
    reach = body - p["dupont_mate"] + p["dupont_h"]
    if side < 0:
        b.x0 -= reach
    else:
        b.x1 += reach
    return b


def boxes(p: dict) -> list:
    """Outlines of everything above the board, board coordinates, z from the board top."""
    pitch, out = p["main_pitch"], []
    # dongle and its sockets
    for col in (11, 17):
        out.append(_strip(p, f"D.pbs{col}", [f"L{col}", f"U{col}"], p["pbs_h"]))
    cx = (hole_xy(p, "U11")[0] + hole_xy(p, "U17")[0]) / 2
    y1 = hole_xy(p, "U11")[1] + p["dongle_pad0"]
    z0 = p["pbs_h"] + p["pls_base"]
    out.append(Box("D", cx - p["dongle_w"] / 2, y1 - p["dongle_l"], cx + p["dongle_w"] / 2, y1,
                   z0, z0 + p["dongle_t"] + p["dongle_top"]))
    # PCF8575 modules, their sockets and the I2C plug on the end header
    for name, c1, c0, tail in (("U1", 19, 26, "J10"), ("U2", 2, 9, "J11")):
        for col in (c1, c0):
            out.append(_strip(p, f"{name}.pbs{col}", [f"M{col}", f"V{col}"], p["pbs_h"]))
        x0 = hole_xy(p, f"M{c1}")[0] - p["pcf_edge"]
        y0 = hole_xy(p, f"M{c1}")[1] - p["pcf_end"]
        top = p["pbs_h"] + p["pls_base"] + p["board_t"]
        out.append(Box(name, x0, y0, x0 + p["pcf_w"], y0 + p["pcf_l"], p["pbs_h"],
                       top + p["pcf_top"]))
        hx = hole_xy(p, f"M{c1}")[0] + p["pcf_hdr_dx"]
        tip = y0 + p["pcf_hdr_dy"] - p["pls_r_reach"]
        out.append(Box(tail, hx - 2.5 * pitch, tip - p["dupont_h"] + p["dupont_mate"],
                       hx + 2.5 * pitch, y0, top, top + 2 * pitch))
    # harness headers
    for name in ("J1", "J2"):
        out.append(_angled(p, name, list(PARTS[name].pins.values()), -1))
    for name in ("J4", "J5", "J6", "J7"):
        out.append(_angled(p, name, list(PARTS[name].pins.values()), +1))
    for name in ("J3", "J8"):
        base = p["pbs_h"] if PARTS[name].socket else p["pls_base"]
        out.append(_strip(p, name, list(PARTS[name].pins.values()), base + p["dupont_h"]))
    # backlight resistor lying on the board
    (ax, ay), (bx, by) = hole_xy(p, "D9"), hole_xy(p, "D13")
    r = p["res_d"] / 2
    out.append(Box("RL", ax, ay - r, bx, by + r, 0, p["res_d"]))
    return out


EPS = 1e-6  # boxes that only touch (side by side housings) do not collide


def _overlap(a, b):
    return (a.x0 < b.x1 - EPS and b.x0 < a.x1 - EPS and a.y0 < b.y1 - EPS
            and b.y0 < a.y1 - EPS and a.z0 < b.z1 - EPS and b.z0 < a.z1 - EPS)


def _rect_circle_gap(b, cx, cy, r):
    dx = max(b.x0 - cx, 0, cx - b.x1)
    dy = max(b.y0 - cy, 0, cy - b.y1)
    return (dx * dx + dy * dy) ** 0.5 - r


def check(p: dict) -> list:
    """Layout violations; an empty list means the board can be built as drawn."""
    out = []
    at = {}
    for name, part in PARTS.items():
        for pin, h in part.pins.items():
            r, c = _rc(h)
            if not (0 <= r < p["main_rows"] and 1 <= c <= p["main_cols"]):
                out.append(f"off the grid: {name}.{pin} {h}")
            if h in at:
                out.append(f"hole used twice: {h} {at[h]} and {name}.{pin}")
            at[h] = f"{name}.{pin}"
    for a, b in WIRES:
        for h in (a, b):
            if h not in at:
                out.append(f"wire end on an empty hole: {h}")
            elif _net_of(h) is None:
                out.append(f"wire on a pin without a net: {at[h]}")
    find = _components()
    nets_in = {}
    for part in PARTS.values():
        for pin, h in part.pins.items():
            if part.nets[pin] is not None:
                nets_in.setdefault(find(h), set()).add(part.nets[pin])
    for nets in nets_in.values():
        if len(nets) > 1:
            out.append(f"short: {' + '.join(sorted(nets))}")
    for net, groups in connected_nets().items():
        if len(groups) > 1:
            out.append(f"net {net} is split: {groups}")

    bx = boxes(p)
    for i, a in enumerate(bx):
        for b in bx[i + 1:]:
            if _overlap(a, b):
                out.append(f"collide: {a.name} / {b.name}")
    i, W, D = p["main_hole_inset"], p["main_w"], p["main_d"]
    for cx, cy in ((i, i), (W - i, i), (i, D - i), (W - i, D - i)):
        for b in bx:
            if b.z0 < p["pls_base"] and _rect_circle_gap(b, cx, cy, p["m2_head_d"] / 2) < 0:
                out.append(f"mounting hole ({cx:g}, {cy:g}) under {b.name}")
    limit = (p["h_inner"] - p["main_standoff"] - p["board_t"] - p["enc_body_depth"]
             - p["enc_pins"] - EC11_CLEAR)
    ox, oy = p["main_x"] - W / 2, p["main_y"] - D / 2
    half = p["enc_body"] / 2 + EC11_MARGIN
    for k in range(4):
        ex, ey = p["enc_x1"] + k * p["enc_pitch"] - ox, p["enc_y"] - oy
        for b in bx:
            if (b.x0 < ex + half and ex - half < b.x1 and b.y0 < ey + half and ey - half < b.y1
                    and b.z1 > limit):
                out.append(f"EC11 E{k + 1}: {b.name} is {b.z1:.1f} mm high, limit {limit:.1f}")
    return out


# ---------------------------------------------------------------- drawings

MARGIN = 22.0
NET_COLOURS = {"GND": "#000", "VDD": "#d97a00", "VBUS": "#d00", "LEDA": "#d00"}


def _f(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def _colour(net):
    return NET_COLOURS.get(net, "#1565c0" if net else "#999")


def _svg(p, title, mirror):
    W, D = p["main_w"], p["main_d"]
    CW, CH = W + 2 * MARGIN, D + MARGIN + 16

    def X(x):
        return MARGIN + (W - x if mirror else x)

    def Y(y):
        return MARGIN + D - y

    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(CW)}mm" height="{_f(CH)}mm"'
         f' viewBox="0 0 {_f(CW)} {_f(CH)}">',
         f"<title>{title}</title>",
         '<style>text{font-family:Helvetica,Arial,sans-serif;fill:#000}'
         ' .t{stroke:#000;stroke-width:0.15;fill:none}</style>',
         f'<rect x="{_f(MARGIN)}" y="{_f(MARGIN)}" width="{_f(W)}" height="{_f(D)}"'
         ' class="t" stroke-width="0.3"/>']
    i = p["main_hole_inset"]
    for cx, cy in ((i, i), (W - i, i), (i, D - i), (W - i, D - i)):
        s.append(f'<circle cx="{_f(X(cx))}" cy="{_f(Y(cy))}" r="{_f(p["main_hole"] / 2)}"'
                 ' class="t"/>')
    for r in range(int(p["main_rows"])):
        for c in range(1, int(p["main_cols"]) + 1):
            x, y = hole_xy(p, _hole(ROWS[r], c))
            s.append(f'<circle cx="{_f(X(x))}" cy="{_f(Y(y))}" r="0.45" fill="#ccc"/>')
    for r in range(int(p["main_rows"])):
        x, y = hole_xy(p, _hole(ROWS[r], 1))
        x2, _ = hole_xy(p, _hole(ROWS[r], int(p["main_cols"])))
        for xx, anchor in ((X(x) + (2.2 if mirror else -2.2), "end" if not mirror else "start"),
                           (X(x2) + (-2.2 if mirror else 2.2), "start" if not mirror else "end")):
            s.append(f'<text x="{_f(xx)}" y="{_f(Y(y) + 0.6)}" font-size="1.6"'
                     f' text-anchor="{anchor}" fill="#777">{ROWS[r]}</text>')
    for c in range(1, int(p["main_cols"]) + 1):
        x, _ = hole_xy(p, _hole("A", c))
        s.append(f'<text x="{_f(X(x))}" y="{_f(Y(0) - 0.6)}" font-size="1.3"'
                 f' text-anchor="middle" fill="#777">{c}</text>')
    return s, X, Y, CW, CH


def _scale(s, X, Y, p, CH, text):
    x0 = MARGIN
    y = CH - 5
    s.append(f'<line x1="{_f(x0)}" y1="{_f(y)}" x2="{_f(x0 + 50)}" y2="{_f(y)}"'
             ' stroke="#000" stroke-width="0.3"/>')
    for t in range(0, 51, 10):
        s.append(f'<line x1="{_f(x0 + t)}" y1="{_f(y - 1.2)}" x2="{_f(x0 + t)}" y2="{_f(y)}"'
                 ' stroke="#000" stroke-width="0.2"/>')
    s.append(f'<text x="{_f(x0)}" y="{_f(y + 3.2)}" font-size="2.2">{text}</text>')


def _box_rect(b, X, Y, dash):
    xa, xb = sorted((X(b.x0), X(b.x1)))
    ya, yb = sorted((Y(b.y0), Y(b.y1)))
    d = ' stroke-dasharray="1,0.6"' if dash else ""
    return (f'<rect x="{_f(xa)}" y="{_f(ya)}" width="{_f(xb - xa)}" height="{_f(yb - ya)}"'
            f' class="t"{d}/>')


def _text(x, y, text, size=2.2, rotate=False, anchor="middle"):
    rot = f' transform="rotate(-90 {_f(x)} {_f(y)})"' if rotate else ""
    return (f'<text x="{_f(x)}" y="{_f(y + size * 0.35)}" font-size="{_f(size)}"'
            f' text-anchor="{anchor}"{rot}>{text}</text>')


def _labels(s, p, X, Y):
    """Part labels clear of the pins: modules and plugs inside their outline, edge headers
    on the part outside the board, row headers and the resistor one row above them."""
    bx = {b.name: b for b in boxes(p)}
    W, row_c = p["main_w"], hole_xy(p, "C1")[1]

    def centre(b):
        return (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2

    for name in ("U1", "U2", "T10", "T11"):
        b = bx[{"T10": "J10", "T11": "J11"}.get(name, name)]
        x, y = centre(b)
        s.append(_text(X(x), Y(y), PARTS[name].label))
    b = bx["D"]
    x, y = centre(b)
    s.append(_text(X(x), Y(y), PARTS["D"].label, rotate=True))
    s.append(_text(X(x), Y(b.y1 - 3), "торец DFU", 1.6))
    s.append(_text(X(x), Y(b.y0 + 3), "вилка USB", 1.6))
    for name in ("J1", "J2", "J4", "J5", "J6", "J7"):
        b = bx[name]
        x = (b.x0 + 0) / 2 if b.x0 < 0 else (W + b.x1) / 2
        s.append(_text(X(x), Y((b.y0 + b.y1) / 2), PARTS[name].label, 1.9, rotate=True))
    for name in ("J3", "J8", "RL"):
        x, _ = centre(bx[name])
        s.append(_text(X(x), Y(row_c), PARTS[name].label, 1.8))
    x, y = hole_xy(p, "E18")
    s.append(_text(X(x + p["main_pitch"] / 2), Y(y), "USB", 1.5))


def _pins(s, p, X, Y):
    for part in PARTS.values():
        last = str(len(part.pins))
        for pin, h in part.pins.items():
            x, y = hole_xy(p, h)
            net = part.nets[pin]
            if (part.key and pin == last) or pin in part.cut:
                d = 0.8
                s.append(f'<path d="M{_f(X(x) - d)},{_f(Y(y) - d)}L{_f(X(x) + d)},{_f(Y(y) + d)}'
                         f'M{_f(X(x) - d)},{_f(Y(y) + d)}L{_f(X(x) + d)},{_f(Y(y) - d)}"'
                         ' stroke="#d00" stroke-width="0.3"/>')
            elif pin == "1" and part.label.startswith("J"):
                s.append(f'<rect x="{_f(X(x) - 0.75)}" y="{_f(Y(y) - 0.75)}" width="1.5"'
                         f' height="1.5" fill="{_colour(net)}"/>')
            else:
                s.append(f'<circle cx="{_f(X(x))}" cy="{_f(Y(y))}" r="0.7"'
                         f' fill="{_colour(net)}"/>')


def top_svg(p: dict) -> str:
    """Component side, 1:1: parts, pins, pin 1 (square) and keys (red cross)."""
    s, X, Y, CW, CH = _svg(p, "Bifrost: основная плата, вид сверху", False)
    for b in boxes(p):
        s.append(_box_rect(b, X, Y, ".pbs" in b.name))
    _labels(s, p, X, Y)
    _pins(s, p, X, Y)
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 14)}" font-size="3">'
             'Основная плата, вид сверху (сторона деталей)</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 9.5)}" font-size="2">'
             'Квадрат -- первый контакт, красный крест -- штыря нет (ключ или откушен).'
             ' J1, J8 -- гнёзда.</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 6.5)}" font-size="2">'
             f'USB: F18-I18 -- {PARTS["USB"].label}, F19-I19 -- {PARTS["TYPEC"].label}'
             ' (VBUS, D+, D-, GND снизу вверх).</text>')
    _scale(s, X, Y, p, CH, "50 мм. Печатать 100%, без вписывания в страницу.")
    s.append("</svg>")
    return "\n".join(s) + "\n"


def bottom_svg(p: dict) -> str:
    """Solder side, mirrored, 1:1: wires numbered as in wires.md."""
    s, X, Y, CW, CH = _svg(p, "Bifrost: основная плата, вид снизу", True)
    for b in boxes(p):
        if b.z0 == 0:
            s.append(_box_rect(b, X, Y, True))
    _labels(s, p, X, Y)
    for n, (a, b) in enumerate(_ordered_wires(), 1):
        (xa, ya), (xb, yb) = hole_xy(p, a), hole_xy(p, b)
        net = _net_of(a)
        s.append(f'<line x1="{_f(X(xa))}" y1="{_f(Y(ya))}" x2="{_f(X(xb))}" y2="{_f(Y(yb))}"'
                 f' stroke="{_colour(net)}" stroke-width="0.35" stroke-opacity="0.8"/>')
        t = 0.3 if n % 2 else 0.7
        tx, ty = X(xa) + (X(xb) - X(xa)) * t, Y(ya) + (Y(yb) - Y(ya)) * t
        s.append(f'<text x="{_f(tx)}" y="{_f(ty + 0.5)}" font-size="1.4" text-anchor="middle"'
                 f' fill="{_colour(net)}" stroke="#fff" stroke-width="0.35"'
                 f' paint-order="stroke">{n}</text>')
    _pins(s, p, X, Y)
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 14)}" font-size="3">'
             'Основная плата, вид снизу (сторона пайки, зеркально)</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 9.5)}" font-size="2">'
             'Номера проводов -- как в wires.md. Чёрный -- GND, оранжевый -- 3.3 В,'
             ' красный -- 5 В. Перед -- снизу.</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 6.5)}" font-size="2">'
             f'USB: F18-I18 -- {PARTS["USB"].label}, F19-I19 -- {PARTS["TYPEC"].label}'
             ' (VBUS, D+, D-, GND снизу вверх).</text>')
    _scale(s, X, Y, p, CH, "50 мм. Печатать 100%, без вписывания в страницу.")
    s.append("</svg>")
    return "\n".join(s) + "\n"


def _wire_stage(w):
    """The backlight resistor goes in with the display, so do the wires to its holes."""
    if set(w) & set(PARTS["RL"].pins.values()):
        return 2
    return _stage(_net_of(w[0]))


def _ordered_wires():
    return sorted(WIRES, key=_wire_stage)


def wires_md(p: dict) -> str:
    at = _pin_at()
    out = ["# Провода основной платы", "",
           "Генерируется `make mainboard` из `tools/mainboard/mainboard.py`, руками не править.",
           "Номера совпадают с `bottom.pdf`. Длина -- по сетке плюс 10 мм на загибы и зачистку.",
           "Перемычка -- голый обрезок вывода резистора между соседними отверстиями, лёжа на",
           "площадках; соседние перемычки не касаются друг друга, после пайки прозвонить соседние",
           "ряды. Провод через чужое отверстие не проходит, только поверху и в изоляции.", "",
           "| N | Этап | Откуда | Вывод | Куда | Вывод | Цепь | Длина, мм |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n, (a, b) in enumerate(_ordered_wires(), 1):
        (ra, ca), (rb, cb) = _rc(a), _rc(b)
        steps = abs(ra - rb) + abs(ca - cb)
        if steps == 1:  # side by side; a diagonal neighbour gets a wire, a blob would touch
            length = "перемычка"
        else:
            length = str(int(round((steps * p["main_pitch"] + WIRE_SLACK) / 5) * 5))
        net = _net_of(a)

        def where(h):
            name, pin = at[h]
            return f"{h} | {PARTS[name].label.split()[0]} {pin}"

        out.append(f"| {n} | {STAGES[_wire_stage((a, b))][0]} | {where(a)} | {where(b)} |"
                   f" {net} | {length} |")
    return "\n".join(out) + "\n"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    p = load_params(argv[1])
    problems = check(p)
    if problems:
        print("Раскладка основной платы не проходит проверки:")
        for m in problems:
            print("  " + m)
        return 1
    os.makedirs(argv[2], exist_ok=True)
    for name, text in (("top.svg", top_svg(p)), ("bottom.svg", bottom_svg(p)),
                       ("wires.md", wires_md(p))):
        with open(os.path.join(argv[2], name), "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
