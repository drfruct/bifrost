"""Bifrost main board: part placement on the perfboard, wiring, checks and 1:1 drawings.

The perfboard grid follows its silkscreen, seen from the component side with the front of
the case towards the viewer: columns A-Z and one more A from the left edge, rows 1-22 from
the front edge. The drawings call the 27th column AA, so that no two columns share a name.
A hole is named column first, then row: "Q21" (column Q, row 21). Board sizes come from
cad/params.csv (main_*); board coordinates are millimetres from the left front corner of
the board.

Usage: python3 tools/mainboard/mainboard.py cad/params.csv docs/hardware/mainboard
"""

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "panel"))
from panel import load_params  # noqa: E402

COLS = [chr(ord("A") + i) for i in range(26)] + ["AA"]   # silkscreen: A-Z, then A again
EC11_MARGIN = 2.0   # around the EC11 body footprint, for its pins
EC11_CLEAR = 2.0    # between EC11 pins and anything under them, for the wires on them
WIRE_SLACK = 10.0   # added to a wire's grid length for bends and stripped ends


def hole(col: int, row: int) -> str:
    """Hole name from the column (1-27 from the left) and the row (1-22 from the front)."""
    return f"{COLS[col - 1]}{row}"


def _rc(name: str) -> tuple:
    """(row index from the front, 0-based; column from the left, 1-based)."""
    m = re.fullmatch(r"([A-Z]+)(\d+)", name)
    return int(m.group(2)) - 1, COLS.index(m.group(1)) + 1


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
    internal: list = field(default_factory=list)  # pin groups joined on the part itself
    cut: tuple = ()                               # header pins cut off the part
    xh: str = ""   # harness header: "v" upright XH, "r-" / "r+" right-angle XH facing -X / +X


def _part(label, pins_nets, internal=(), cut=(), xh=""):
    return Part(label, {k: h for k, h, _ in pins_nets}, {k: n for k, _, n in pins_nets},
                list(internal), tuple(cut), xh)


def _column(col, row0, nets, step=1):
    """Header along a board column; pin 1 at row0, the next pins towards row0 + step."""
    return [(str(i + 1), hole(col, row0 + step * i), n) for i, n in enumerate(nets)]


def _row(row, col0, nets, step=1):
    """Header along a board row; pin 1 at col0, the next pins towards col0 + step."""
    return [(str(i + 1), hole(col0 + step * i, row), n) for i, n in enumerate(nets)]


def _dongle():
    """PCA10059 on pin headers in PBS sockets: far (DFU) end to the back wall, USB plug to
    the front. Its top pad row lands in column Q (17), the bottom row in column K (11);
    pad 1 of each row is in row 21."""
    top = ["GND", None, None, "SCK", "SI", "SCL", "SDA", "OPT_A", "OPT_B", "OPT_A"]
    top_pins = ["GND", "P0.10", "P0.09", "P1.00", "P0.24", "P0.22", "P0.20", "P0.17",
                "P0.15", "P0.13"]
    bot = ["GND", "INT", "RES", "CS", "RS", None, None, "GND", "VDD", None]
    bot_pins = ["GND1", "P1.10", "P1.13", "P1.15", "P0.02", "P0.29", "P0.31", "GND8",
                "VDD_OUT", "VBUS"]
    rows = range(21, 11, -1)
    pins = [(n, hole(17, r), net) for n, r, net in zip(top_pins, rows, top)]
    pins += [(n, hole(11, r), net) for n, r, net in zip(bot_pins, rows, bot)]
    # The edge VBUS pad is live (same net as the back pads); its header pin is cut so the
    # K12 socket between SCL (J12) and VDD (K13) carries nothing.
    return _part("A1 донгл", pins, internal=[["GND", "GND1", "GND8"]], cut=["VBUS"])


def _pcf(label, col_p1, col_p0, lines, wired_side):
    """PCF8575 module in PBS sockets, end header to the front. The P1x pin row lands in
    col_p1 (left), the P0x row in col_p0; row 13 is GND, row 14 is VDD, P17..P10 and
    P00..P07 follow. GND and VDD are joined on the module, only one side is wired."""
    rows = range(13, 23)
    p1 = ["GND_1", "VDD_1"] + [f"P1{7 - i}" for i in range(8)]
    p0 = ["GND_0", "VDD_0"] + [f"P0{i}" for i in range(8)]

    def net(pin):
        if pin[:3] in ("GND", "VDD"):
            return pin[:3] if pin.endswith(wired_side) else None
        return lines.get(pin)

    pins = [(n, hole(col_p1, r), net(n)) for n, r in zip(p1, rows)]
    pins += [(n, hole(col_p0, r), net(n)) for n, r in zip(p0, rows)]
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
    # Harness headers, JST XH, spec section "Шлейфы панели". Pin 1 first in the list.
    # Right-angle ones stand in the edge columns with the body off the board edge: next
    # to the module sockets in columns B and Z an upright XH has no room.
    "J1": _part("J1 экран", _column(1, 20,
                ["CS", "RES", "RS", "SCK", "SI", "VDD", "GND", "LEDA", "GND"], step=-1), xh="r-"),
    "J2": _part("J2 кнопки слева", _column(1, 3,
                ["GND", "BTN_SHIFT", "BTN_STEP", "BTN_LOCK", "BTN_NB", "BTN_AGC", "BTN_AB"]),
                xh="r-"),
    "J3": _part("J3 кнопки справа", _row(2, 7,
                ["GND", "BTN_MODEM", "BTN_MODEP", "BTN_BANDM", "BTN_BANDP"], step=-1), xh="v"),
    "J4": _part("J4 E1+E2", _column(27, 14, ["GND", "E1_A", "E1_B", "E1_SW",
                                             "E2_A", "E2_B", "E2_SW"]), xh="r+"),
    "J5": _part("J5 E3+E4", _column(27, 3, ["GND", "E3_A", "E3_B", "E3_SW",
                                            "E4_A", "E4_B", "E4_SW"]), xh="r+"),
    "J8": _part("J8 оптика", _row(2, 18, ["VBUS", "GND", "OPT_A", "OPT_B", "GND"]), xh="v"),
    # The cable from the J9 Type-C socket in the back wall plugs in here.
    "J12": _part("J12 USB", _column(19, 6, ["VBUS", "D+", "D-", "GND"]), xh="v"),
    # Tails soldered into the board: I2C to the PCF8575 end headers, USB to the dongle.
    "T10": _part("J10", [("SDA", "R11", "SDA"), ("SCL", "R12", "SCL"), ("INT", "R13", "INT")]),
    "T11": _part("J11", [("SDA", "J11", "SDA"), ("SCL", "J12", "SCL"), ("INT", "J13", "INT")]),
    "USB": _part("A1 хвост USB", [("VBUS", "Q6", "VBUS"), ("D+", "Q7", "D+"),
                                ("D-", "Q8", "D-"), ("GND", "Q9", "GND")]),
    "RL": _part("R1 подсветка", [("1", "I4", "LEDA"), ("2", "M4", "VBUS")]),
}

# Designators of parts whose PARTS key is not their designator; the IEC schematic and every
# drawing use these.
REF = {"D": "A1", "USB": "A1", "RL": "R1", "T10": "J10", "T11": "J11"}
# Harness headers in the order the drawings and tables list them.
HEADERS = ["J1", "J2", "J3", "J4", "J5", "J8", "J12"]
# Button designators follow the U2 lines: P00..P07, then P10, P11.
SW = {PARTS["U2"].nets[pin]: f"SW{k}" for k, pin in enumerate(
    sorted(pin for pin, net in PARTS["U2"].nets.items() if net and net.startswith("BTN_")), 1)}

# Wires and bridges on the solder side, in assembly order within each net.
WIRES = [
    # ground
    ("K14", "I13"), ("I13", "A12"), ("A12", "A14"), ("A12", "A3"), ("A3", "G2"),
    ("Q9", "S9"), ("Q9", "K14"), ("S9", "S13"), ("S13", "AA14"), ("AA14", "AA3"),
    ("AA3", "S2"), ("V2", "Q9"),
    # logic supply, 3.3 V from the dongle
    ("K13", "I14"), ("I14", "A15"), ("K13", "S14"),
    # USB and 5 V
    ("Q6", "S6"), ("Q7", "S7"), ("Q8", "S8"), ("S6", "R2"), ("Q6", "M4"),
    # I2C and the interrupt
    ("Q15", "R11"), ("Q15", "J11"), ("Q16", "R12"), ("Q16", "J12"), ("K20", "J13"),
    ("J13", "R13"),
    # display
    ("Q18", "A17"), ("Q17", "A16"), ("K18", "A20"), ("K19", "A19"), ("K17", "A18"),
    ("I4", "A13"),
    # optical encoder; P0.17 counts the A channel
    ("Q12", "Q14"), ("Q12", "T2"), ("Q13", "U2"),
    # encoders
    ("Z15", "AA15"), ("Z16", "AA16"), ("Z17", "AA17"), ("Z18", "AA18"), ("Z19", "AA19"),
    ("Z20", "AA20"), ("Z21", "AA4"), ("Z22", "AA5"), ("S22", "AA6"), ("S21", "AA7"),
    ("S20", "AA8"), ("S19", "AA9"),
    # buttons
    ("I15", "A4"), ("I16", "A5"), ("I17", "A6"), ("I18", "A7"), ("I19", "A8"),
    ("I20", "A9"), ("I21", "F2"), ("I22", "E2"), ("B22", "D2"), ("B21", "C2"),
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


def _xh(p, name):
    """JST XH header with its plug on, from the seller drawing (cad/params.csv, xh_*).
    Upright: the shroud around the pin row, the plug on top. Right-angle: the legs on the
    board, the body behind them off the pin row, opening outwards, the plug sticking out of
    it; returns the legs and the body with the plug as two boxes."""
    part = PARTS[name]
    xs, ys = zip(*(hole_xy(p, h) for h in part.pins.values()))
    n, end = len(part.pins), p["xh_end"]
    along_x = max(xs) - min(xs) > max(ys) - min(ys)
    if part.xh == "v":
        half = p["xh_v_half"]
        if along_x:
            return [Box(name, min(xs) - end, ys[0] - half, max(xs) + end, ys[0] + half, 0,
                        p["xh_v_mated"])]
        return [Box(name, xs[0] - half, min(ys) - end, xs[0] + half, max(ys) + end, 0,
                    p["xh_v_mated"])]
    side = -1 if part.xh == "r-" else 1
    x, y0, y1 = xs[0], min(ys) - end, max(ys) + end
    a, b = x + side * p["xh_r_leg"], x + side * (p["xh_r_leg"] + p["xh_r_d"] + p["xh_r_plug"])
    legs = Box(f"{name}.legs", min(x, a), min(ys) - 0.5, max(x, a), max(ys) + 0.5, 0,
               p["pls_base"])
    return [legs, Box(name, min(a, b), y0, max(a, b), y1, 0, p["xh_r_h"])]


def boxes(p: dict) -> list:
    """Outlines of everything above the board, board coordinates, z from the board top."""
    pitch, out = p["main_pitch"], []
    # dongle and its sockets
    for col in (11, 17):
        out.append(_strip(p, f"D.pbs{col}", [hole(col, 12), hole(col, 21)], p["pbs_h"]))
    cx = (hole_xy(p, hole(11, 21))[0] + hole_xy(p, hole(17, 21))[0]) / 2
    y1 = hole_xy(p, hole(11, 21))[1] + p["dongle_pad0"]
    z0 = p["pbs_h"] + p["pls_base"]
    out.append(Box("D", cx - p["dongle_w"] / 2, y1 - p["dongle_l"], cx + p["dongle_w"] / 2, y1,
                   z0, z0 + p["dongle_t"] + p["dongle_top"]))
    # PCF8575 modules, their sockets and the I2C plug on the end header
    for name, c1, c0, tail in (("U1", 19, 26, "J10"), ("U2", 2, 9, "J11")):
        for col in (c1, c0):
            out.append(_strip(p, f"{name}.pbs{col}", [hole(col, 13), hole(col, 22)], p["pbs_h"]))
        x0 = hole_xy(p, hole(c1, 13))[0] - p["pcf_edge"]
        y0 = hole_xy(p, hole(c1, 13))[1] - p["pcf_end"]
        top = p["pbs_h"] + p["pls_base"] + p["board_t"]
        out.append(Box(name, x0, y0, x0 + p["pcf_w"], y0 + p["pcf_l"], p["pbs_h"],
                       top + p["pcf_top"]))
        hx = hole_xy(p, hole(c1, 13))[0] + p["pcf_hdr_dx"]
        tip = y0 + p["pcf_hdr_dy"] - p["pls_r_reach"]
        out.append(Box(tail, hx - 2.5 * pitch, tip - p["dupont_h"] + p["dupont_mate"],
                       hx + 2.5 * pitch, y0, top, top + 2 * pitch))
    # harness headers, JST XH
    for name in HEADERS:
        out += _xh(p, name)
    # backlight resistor lying on the board
    (ax, ay), (bx, by) = (hole_xy(p, h) for h in PARTS["RL"].pins.values())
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


def _svg(p, title, flipped):
    """Sheet frame. Flipped: the solder side as it lies after turning the board over its
    front edge, towards you: columns stay A-AA from the left, row 1 goes to the top."""
    W, D = p["main_w"], p["main_d"]
    CW, CH = W + 2 * MARGIN, D + MARGIN + 16

    def X(x):
        return MARGIN + x

    def Y(y):
        return MARGIN + (y if flipped else D - y)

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
    rows, cols = int(p["main_rows"]), int(p["main_cols"])
    for r in range(1, rows + 1):
        for c in range(1, cols + 1):
            x, y = hole_xy(p, hole(c, r))
            s.append(f'<circle cx="{_f(X(x))}" cy="{_f(Y(y))}" r="0.45" fill="#ccc"/>')
    for r in range(1, rows + 1):
        x, y = hole_xy(p, hole(1, r))
        x2, _ = hole_xy(p, hole(cols, r))
        # close to the edge columns: the right-angle XH bodies stand just outside them
        for xx, anchor in ((X(x) - 1.1, "end"), (X(x2) + 1.1, "start")):
            s.append(f'<text x="{_f(xx)}" y="{_f(Y(y) + 0.6)}" font-size="1.6"'
                     f' text-anchor="{anchor}" fill="#777">{r}</text>')
    for c in range(1, cols + 1):
        x, _ = hole_xy(p, hole(c, 1))
        s.append(f'<text x="{_f(X(x))}" y="{_f(Y(0) + (-0.8 if flipped else 2.0))}"'
                 f' font-size="1.3" text-anchor="middle" fill="#777">{COLS[c - 1]}</text>')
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
    W, row_c = p["main_w"], hole_xy(p, hole(1, 3))[1]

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
    for name in (n for n in HEADERS if PARTS[n].xh.startswith("r")):
        b = bx[name]
        x = (b.x0 + 0) / 2 if b.x0 < 0 else (W + b.x1) / 2
        s.append(_text(X(x), Y((b.y0 + b.y1) / 2), PARTS[name].label, 1.9, rotate=True))
    for name in ("J3", "J8", "RL"):
        x, _ = centre(bx[name])
        s.append(_text(X(x), Y(row_c), PARTS[name].label, 1.8))
    x, _ = hole_xy(p, hole(18, 1))          # the free column between the tail and J12
    b = bx["J12"]
    s.append(_text(X(x), Y((b.y0 + b.y1) / 2), PARTS["J12"].label, 1.4, rotate=True))


def _pins(s, p, X, Y):
    for part in PARTS.values():
        for pin, h in part.pins.items():
            x, y = hole_xy(p, h)
            net = part.nets[pin]
            if pin in part.cut:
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


def _pin_names(s, p, X, Y):
    """Signal names next to the harness header pins, on the side away from the board."""
    W = p["main_w"]
    for name in HEADERS:
        part = PARTS[name]
        for pin, h in part.pins.items():
            net = part.nets[pin]
            if net is None:
                continue
            x, y = hole_xy(p, h)
            label = net.replace("BTN_", "").replace("OPT_", "")
            if name == "J12":         # no room by J10; the order is in the USB line on top
                continue
            if _rc(h)[0] <= 1 and name in ("J3", "J8"):   # front rows: below, rotated
                s.append(f'<text x="{_f(X(x) + 0.5)}" y="{_f(Y(y) + 1.4)}" font-size="1.05"'
                         f' text-anchor="end" fill="{_colour(net)}"'
                         f' transform="rotate(-90 {_f(X(x) + 0.5)} {_f(Y(y) + 1.4)})">{label}</text>')
            elif x < W / 2:
                s.append(f'<text x="{_f(X(x) + 1.1)}" y="{_f(Y(y) + 0.4)}" font-size="1.05"'
                         f' fill="{_colour(net)}">{label}</text>')
            else:
                s.append(f'<text x="{_f(X(x) - 1.1)}" y="{_f(Y(y) + 0.4)}" font-size="1.05"'
                         f' text-anchor="end" fill="{_colour(net)}">{label}</text>')


def _span(name):
    """First and last hole of a part, "Q6-Q9"."""
    holes = list(PARTS[name].pins.values())
    return f"{holes[0]}-{holes[-1]}"


def top_svg(p: dict) -> str:
    """Component side, 1:1: parts, pins, pin 1 (square) and cut pins (red cross)."""
    s, X, Y, CW, CH = _svg(p, "Bifrost: основная плата, вид сверху", False)
    for b in boxes(p):
        if not b.name.endswith(".legs"):   # the legs box only keeps other parts off the pins
            s.append(_box_rect(b, X, Y, ".pbs" in b.name))
    _labels(s, p, X, Y)
    _pins(s, p, X, Y)
    _pin_names(s, p, X, Y)
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 14)}" font-size="3">'
             'Основная плата, вид сверху (сторона деталей)</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 9.5)}" font-size="2">'
             'Квадрат -- контакт 1, крест -- штырь откушен. XH угловые: J1, J2, J4, J5;'
             ' прямые: J3, J8, J12.</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 6.5)}" font-size="2">'
             f'USB: {_span("USB")} -- {PARTS["USB"].label}, {_span("J12")} --'
             f' {PARTS["J12"].label}, кабель от J9 Type-C (VBUS, D+, D-, GND снизу вверх).</text>')
    _scale(s, X, Y, p, CH, "50 мм. Печатать 100%, без вписывания в страницу.")
    s.append("</svg>")
    return "\n".join(s) + "\n"


# Solder side sheets: each shows one group of wires bold, in assembly order.
SHEETS = [
    ("земля", lambda w, n: _wire_stage(w) == 0 and n == "GND"),
    ("3.3 В", lambda w, n: _wire_stage(w) == 0 and n == "VDD"),
    ("USB и 5 В", lambda w, n: _wire_stage(w) == 0),
    ("I2C и INT", lambda w, n: _wire_stage(w) == 1),
    ("экран", lambda w, n: _wire_stage(w) == 2),
    ("оптика", lambda w, n: _wire_stage(w) == 3),
    ("энкодер E1", lambda w, n: n.startswith("E1_")),
    ("энкодер E2", lambda w, n: n.startswith("E2_")),
    ("энкодер E3", lambda w, n: n.startswith("E3_")),
    ("энкодер E4", lambda w, n: n.startswith("E4_")),
    ("кнопки, левая плата (J2)", lambda w, n: n in set(PARTS["J2"].nets.values())),
    ("кнопки, правая плата (J3)", lambda w, n: True),
]


def wire_sheet(w) -> int:
    net = _net_of(w[0])
    return next(i for i, (_, f) in enumerate(SHEETS) if f(w, net))


def _normal(xa, ya, xb, yb):
    """Unit normal of a segment, always pointing up the sheet (or left for a vertical one),
    so that bowed wires of one sheet bend the same way and never cross each other."""
    dx, dy = xb - xa, yb - ya
    ln = (dx * dx + dy * dy) ** 0.5
    nx, ny = -dy / ln, dx / ln
    if ny > 0 or (ny == 0 and nx > 0):
        nx, ny = -nx, -ny
    return nx, ny


def _path(X, Y, a, b, bow):
    """A wire as drawn: straight, or bowed sideways when it would run over another wire's
    end on the same sheet."""
    (xa, ya), (xb, yb) = (X(a[0]), Y(a[1])), (X(b[0]), Y(b[1]))
    if not bow:
        return f"M{_f(xa)} {_f(ya)}L{_f(xb)} {_f(yb)}"
    nx, ny = _normal(xa, ya, xb, yb)
    cx, cy = (xa + xb) / 2 + nx * bow, (ya + yb) / 2 + ny * bow
    return f"M{_f(xa)} {_f(ya)}Q{_f(cx)} {_f(cy)} {_f(xb)} {_f(yb)}"


def _seg_dist(pt, a, b):
    (px, py), (ax, ay), (bx, by) = pt, a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def _crowded(p, sheet):
    """Wires of a sheet whose straight line runs over an end of another wire of the same
    sheet (and so would look joined to it): only these are drawn bowed."""
    ws = [w for w in WIRES if wire_sheet(w) == sheet]
    out = set()
    for w in ws:
        a, b = hole_xy(p, w[0]), hole_xy(p, w[1])
        for v in ws:
            if v == w:
                continue
            for h in v:
                if h in w:
                    continue
                if _seg_dist(hole_xy(p, h), a, b) < 1.0:
                    out.add(w)
    return out


def bottom_svg(p: dict, sheet: int = None) -> str:
    """Solder side, board turned over its front edge, 1:1: wires numbered as in wires.md. With a sheet, only that
    sheet's wires are drawn bold, bowed apart, with the holes at their ends named; earlier
    sheets (already soldered) stay faint, later ones are left out."""
    s, X, Y, CW, CH = _svg(p, "Bifrost: основная плата, вид снизу", True)
    for b in boxes(p):
        if b.z0 == 0 and not b.name.endswith(".legs"):
            s.append(_box_rect(b, X, Y, True))
    _labels(s, p, X, Y)
    named = set()
    k = 0
    crowded = _crowded(p, sheet) if sheet is not None else set()
    for n, (a, b) in enumerate(_ordered_wires(), 1):
        sh = wire_sheet((a, b))
        if sheet is not None and sh > sheet:
            continue
        faint = sheet is not None and sh < sheet
        ha, hb = hole_xy(p, a), hole_xy(p, b)
        net = _net_of(a)
        (ra, ca), (rb, cb) = _rc(a), _rc(b)
        neighbours = abs(ra - rb) + abs(ca - cb) == 1
        bow = 0
        if (a, b) in crowded and not faint and not neighbours:
            k += 1
            span = ((ha[0] - hb[0]) ** 2 + (ha[1] - hb[1]) ** 2) ** 0.5
            bow = max(1.6, 0.14 * span) + 1.3 * (k - 1)
        colour = "#c8c8c8" if faint else _colour(net)
        width = "0.3" if faint else ("0.35" if sheet is None else "0.55")
        s.append(f'<path d="{_path(X, Y, ha, hb, bow)}" fill="none" stroke="{colour}"'
                 f' stroke-width="{width}" stroke-opacity="0.85"/>')
        if faint:
            continue
        (xa, ya), (xb, yb) = ha, hb
        t = 0.3 if n % 2 else 0.7
        tx, ty = X(xa) + (X(xb) - X(xa)) * t, Y(ya) + (Y(yb) - Y(ya)) * t
        if bow:
            nx, ny = _normal(X(xa), Y(ya), X(xb), Y(yb))
            f2 = 2 * t * (1 - t) * bow   # quadratic curve: offset at t is 2t(1-t) of the bow
            tx, ty = tx + nx * f2, ty + ny * f2
        size = "1.4" if sheet is None else "2"
        s.append(f'<text x="{_f(tx)}" y="{_f(ty + 0.7)}" font-size="{size}" text-anchor="middle"'
                 f' fill="{_colour(net)}" stroke="#fff" stroke-width="0.45"'
                 f' paint-order="stroke" font-weight="bold">{n}</text>')
        if sheet is not None:
            for h, (hx, hy) in ((a, ha), (b, hb)):
                if h in named:
                    continue
                named.add(h)
                s.append(f'<text x="{_f(X(hx) + 0.9)}" y="{_f(Y(hy) - 0.9)}" font-size="1.4"'
                         f' fill="#222" stroke="#fff" stroke-width="0.35" paint-order="stroke">{h}</text>')
    _pins(s, p, X, Y)
    head = ("Основная плата, вид снизу (сторона пайки)" if sheet is None else
            f"Основная плата снизу, лист {sheet + 1} из {len(SHEETS)}: {SHEETS[sheet][0]}")
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 14)}" font-size="3">{head}</text>')
    if sheet is not None:
        s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 3)}" font-size="1.8" fill="#555">'
                 'Серые -- уже припаянные этапы. У концов проводов -- имена отверстий.</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 9.5)}" font-size="2">'
             'Номера проводов -- как в wires.md. Чёрный -- GND, оранжевый -- 3.3 В,'
             ' красный -- 5 В.</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN - 6.5)}" font-size="2">'
             f'USB: {_span("USB")} -- {PARTS["USB"].label}, {_span("J12")} --'
             f' {PARTS["J12"].label}, кабель от J9 Type-C (VBUS, D+, D-, GND сверху вниз).</text>')
    s.append(f'<text x="{_f(MARGIN)}" y="{_f(MARGIN + p["main_d"] + 7)}" font-size="2"'
             ' font-weight="bold">Плата перевёрнута через передний край к себе: ряд 1 сверху,'
             ' буквы слева направо.</text>')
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


# ---- schematic ------------------------------------------------------------------------

DEST = {"J1": "к A2 экрану", "J2": "к левой плате кнопок", "J3": "к правой плате кнопок",
        "J4": "к E1 Громкость и E2 Zoom", "J5": "к E3 NR и E4 Фильтр",
        "J8": "к A3 оптике (VFO)", "J12": "к J9 Type-C в задней стенке"}
PITCH_S = 3.2   # schematic pin spacing, mm
STUB = 7.0


def _sym(s, x, y, w, title, left, right, note=""):
    """Box with pins: left/right are lists of (pin name, net or None). Net labels sit at
    the stub ends; equal names are one net. Returns the box height."""
    n = max(len(left), len(right))
    h = n * PITCH_S + 2
    s.append(f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w)}" height="{_f(h)}"'
             ' fill="#fafafa" stroke="#000" stroke-width="0.3"/>')
    s.append(f'<text x="{_f(x + w / 2)}" y="{_f(y - 1.4)}" font-size="2.6" text-anchor="middle"'
             f' font-weight="bold">{title}</text>')
    if note:
        s.append(f'<text x="{_f(x + w / 2)}" y="{_f(y + h + 3)}" font-size="1.9"'
                 f' text-anchor="middle" fill="#555">{note}</text>')
    for side, pins in ((-1, left), (1, right)):
        for i, (name, net) in enumerate(pins):
            py = y + 2 + i * PITCH_S + PITCH_S / 2
            px = x if side < 0 else x + w
            ex = px + side * STUB
            colour = _colour(net)
            s.append(f'<line x1="{_f(px)}" y1="{_f(py)}" x2="{_f(ex)}" y2="{_f(py)}"'
                     f' stroke="{colour if net else "#bbb"}" stroke-width="0.3"/>')
            s.append(f'<text x="{_f(px - side * 1)}" y="{_f(py + 0.7)}" font-size="1.9"'
                     f' text-anchor="{"start" if side < 0 else "end"}">{name}</text>')
            label = net if net else "--"
            s.append(f'<text x="{_f(ex + side * 0.8)}" y="{_f(py + 0.7)}" font-size="1.9"'
                     f' text-anchor="{"end" if side < 0 else "start"}" fill="{colour}"'
                     f' font-weight="bold">{label}</text>')
    return h


def nets_svg(p: dict) -> str:
    """Main board net map: every part with net labels at its pins, A4 landscape."""
    W, H = 287, 200
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
         '<style>text{font-family:Helvetica,Arial,sans-serif;fill:#000}</style>',
         '<text x="4" y="7" font-size="3.4">Bifrost, основная плата: карта цепей</text>',
         '<text x="4" y="11.5" font-size="2.1" fill="#444">Одинаковые имена цепей у выводов -- '
         'один провод. Где он идёт по плате -- листы монтажа по этапам и wires.md.</text>']
    d = PARTS["D"]
    dn = dict(d.nets)
    left = [("VBUS (оборот)", "VBUS"), ("D+ (оборот)", "D+"), ("D- (оборот)", "D-"),
            ("GND", "GND"), ("VDD OUT 3.3 В", "VDD")]
    right = [(pin, dn[pin]) for pin in ("P0.20", "P0.22", "P1.10", "P1.15", "P1.13", "P0.02",
                                        "P1.00", "P0.24", "P0.13", "P0.17", "P0.15")]
    _sym(s, 22, 26, 34, "A1 донгл nRF52840", left, right,
         "P0.13 и P0.17 -- оба на канал A оптики")
    _sym(s, 22, 98, 26, "J9 Type-C", [], [("V", "VBUS"), ("D+", "D+"), ("D-", "D-"), ("G", "GND")],
         f"кабель с вилкой XH в J12 ({_span('J12')})")
    s.append('<text x="22" y="132" font-size="2.6" font-weight="bold">R1 подсветка 47-220 Ом</text>')
    s.append('<line x1="22" y1="137" x2="30" y2="137" stroke="#d00" stroke-width="0.3"/>'
             '<rect x="30" y="135.5" width="10" height="3" fill="none" stroke="#000" stroke-width="0.3"/>'
             '<line x1="40" y1="137" x2="48" y2="137" stroke="#d00" stroke-width="0.3"/>'
             '<text x="21" y="137.7" font-size="1.9" text-anchor="end" fill="#d00" font-weight="bold">VBUS</text>'
             '<text x="49" y="137.7" font-size="1.9" fill="#d00" font-weight="bold">LEDA</text>'
             f'<text x="22" y="142" font-size="1.9" fill="#555">{PARTS["RL"].pins["2"]} --'
             f' {PARTS["RL"].pins["1"]}, лёжа на плате</text>')
    for k, (key, addr) in enumerate((("U1", "0x20, A0-A2 на GND"), ("U2", "0x21, A0 на VDD"))):
        u = PARTS[key]
        lines = dict(u.nets)
        left = [("VDD", "VDD"), ("GND", "GND"), ("SDA", "SDA"), ("SCL", "SCL"), ("INT", "INT")]
        right = [(f"P0{i}", lines.get(f"P0{i}")) for i in range(8)] + \
                [(f"P1{i}", lines.get(f"P1{i}")) for i in range(8)]
        _sym(s, 100, 26 + k * 86, 26, u.label, left, right,
             f"PCF8575, адрес {addr}; SDA, SCL, INT -- хвостом J{10 + k} на торцевой разъём")
    x0, y = 178, 22
    col = 0
    for name in ("J1", "J2", "J3", "J8", "J4", "J5", "J12"):
        part = PARTS[name]
        pins = [(f"{pin}", part.nets[pin]) for pin in sorted(part.pins, key=int)]
        hgt = len(pins) * PITCH_S + 2
        if name == "J4":   # the encoder headers and USB in the second column
            col += 1
            y = 22
        bx = x0 + col * 56
        _sym(s, bx, y + 4, 10, name, [], pins, "")
        s.append(f'<text x="{_f(bx + 5)}" y="{_f(y + 4 + hgt + 2.8)}" font-size="1.9"'
                 f' text-anchor="middle" fill="#555">{DEST[name]}</text>')
        y += hgt + 12
    s.append("</svg>")
    return "\n".join(s) + "\n"


def pair_svg(a: str, b: str) -> str:
    """Two 1:1 sheets one above the other on an A4 page area (180 x 267 mm)."""
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="180mm" height="267mm" viewBox="0 0 180 267">']
    for k, text in enumerate((a, b)):
        if not text:
            continue
        body = text.split("\n", 1)[1]                     # drop the XML declaration
        head, rest = body.split(">", 1)
        import re
        w = float(re.search(r'width="([\d.]+)mm"', head).group(1))
        h = float(re.search(r'height="([\d.]+)mm"', head).group(1))
        head = re.sub(r'width="[\d.]+mm"', f'width="{_f(w)}"', head)
        head = re.sub(r'height="[\d.]+mm"', f'height="{_f(h)}"', head)
        head = head.replace("<svg ", f'<svg x="{_f((180 - w) / 2)}" y="{_f(2 + k * 133)}" ', 1)
        out.append(head + ">" + rest)
    out.append("</svg>")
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
    files = [("top.svg", top_svg(p)), ("bottom.svg", bottom_svg(p)),
             ("nets.svg", nets_svg(p)), ("wires.md", wires_md(p))]
    sheets = [bottom_svg(p, i) for i in range(len(SHEETS))]
    files += [(f"bottom-{i + 1:02d}.svg", t) for i, t in enumerate(sheets)]
    files += [(f"bottom-pair-{k // 2 + 1}.svg", pair_svg(sheets[k], sheets[k + 1] if k + 1 < len(sheets) else ""))
              for k in range(0, len(sheets), 2)]
    for name, text in files:
        with open(os.path.join(argv[2], name), "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
