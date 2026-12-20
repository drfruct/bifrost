"""Bifrost main board as a classic circuit diagram: one A4 sheet per function, wires drawn
from pin to pin, ground and supplies as symbols. Built from the same PARTS as the layout.

Usage: python3 tools/mainboard/schematic.py cad/params.csv docs/hardware/mainboard
"""

import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "panel")]
import mainboard as mb  # noqa: E402
from panel import load_params  # noqa: E402

W, H = 287.0, 200.0
PIN = 5.0          # pin spacing
STUB = 5.0         # pin stub outside a box
LEFT_X, LEFT_W = 30.0, 44.0
RIGHT_X, RIGHT_W = 205.0, 16.0
TOP = 34.0
SUPPLY = {"VDD": "+3.3 В", "VBUS": "+5 В"}
COLOUR = {"GND": "#000", "VDD": "#c66a00", "VBUS": "#c00"}


def _f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _pin(part, pin, label=None, far=""):
    p = mb.PARTS[part]
    return dict(label=label or pin, net=p.nets[pin], hole=p.pins[pin], far=far)


def _u(part, pins):
    return [_pin(part, n, n) for n in pins]


def _tail(t, u):
    """SDA, SCL, INT of a module reach the board through its tail."""
    return [dict(label=n, net=n, hole=mb.PARTS[t].pins[n], far="") for n in ("SDA", "SCL", "INT")] + \
        [dict(label="VDD", net="VDD", hole=mb.PARTS[u].pins["VDD_1" if u == "U1" else "VDD_0"], far=""),
         dict(label="GND", net="GND", hole=mb.PARTS[u].pins["GND_1" if u == "U1" else "GND_0"], far="")]


ENC_FAR = {"GND": "C и D", "A": "A", "B": "B", "SW": "E"}
LCD_FAR = {"CS": "1 /CS", "RES": "2 RES", "RS": "3 RS", "SCK": "4 SCK", "SI": "5 SI",
           "VDD": "6 VDD", "LEDA": "8 LEDA"}
OPT_FAR = {"VBUS": "красный", "OPT_A": "зелёный", "OPT_B": "белый"}


def _header(name, far):
    part = mb.PARTS[name]
    out = []
    for pin in sorted(part.pins, key=int):
        net = part.nets[pin]
        out.append(dict(label=pin, net=net if net else ("ключ" if part.key else None),
                        hole=part.pins[pin], far=far(pin, net)))
    return dict(name=name, title=f"{name} {mb.DEST[name]}", pins=out)


def _btn_far(pin, net):
    if net == "GND":
        return "земля кнопок"
    name = net.replace("BTN_", "").replace("MODEM", "MODE-").replace("MODEP", "MODE+") \
        .replace("BANDM", "BAND-").replace("BANDP", "BAND+").replace("AB", "A/B")
    return f"{mb.SW[net]} {name}"


def sheets():
    """(title, left block, right blocks, nets drawn as wires even if they are supplies)."""
    d = "D"
    return [
        ("Питание и USB",
         dict(name="TYPEC", title="J9 Type-C", pins=[
             dict(label="V", net="VBUS", hole="F19", far=""), dict(label="D+", net="D+", hole="G19", far=""),
             dict(label="D-", net="D-", hole="H19", far=""), dict(label="G", net="GND", hole="I19", far="")]),
         [dict(name="USB", title="A1 донгл, площадки оборота", pins=[
             dict(label="VBUS", net="VBUS", hole="F18", far=""), dict(label="D+", net="D+", hole="G18", far=""),
             dict(label="D-", net="D-", hole="H18", far=""), dict(label="UGND", net="GND", hole="I18", far="")]),
          dict(name="DV", title="A1 донгл, край", pins=[
              _pin(d, "VDD_OUT", "VDD OUT", "питает U1, U2, экран"), _pin(d, "GND", "GND")])],
         {"VBUS", "GND"}),
        ("I2C и прерывание",
         dict(name="D", title="A1 донгл nRF52840", pins=[_pin(d, "P0.20"), _pin(d, "P0.22"), _pin(d, "P1.10")]),
         [dict(name="U1", title="U1 PCF8575, 0x20", pins=_tail("T10", "U1")),
          dict(name="U2", title="U2 PCF8575, 0x21", pins=_tail("T11", "U2"))],
         set()),
        ("Экран",
         dict(name="D", title="A1 донгл nRF52840", pins=[_pin(d, n) for n in ("P1.15", "P1.13", "P0.02", "P1.00", "P0.24")]),
         [_header("J1", lambda pin, net: LCD_FAR.get(net, "9 LEDK" if pin == "9" else "7 GND" if net == "GND" else ""))],
         set()),
        ("Оптика (VFO)",
         dict(name="D", title="A1 донгл nRF52840", pins=[_pin(d, n) for n in ("P0.13", "P0.17", "P0.15")]),
         [_header("J8", lambda pin, net: "оплётка" if pin == "5" else OPT_FAR.get(net, "чёрный" if net == "GND" else ""))],
         set()),
        ("Энкодеры",
         dict(name="U1", title="U1 PCF8575, 0x20", pins=_u("U1", ["P00", "P01", "P02", "P03", "P04", "P05",
                                                                   "P06", "P07", "P10", "P11", "P12", "P13"])),
         [_header(j, lambda pin, net, k=k: ("E%d " % k) + ENC_FAR["GND" if net == "GND" else net.split("_")[-1]])
          for k, j in enumerate(["J4", "J5", "J6", "J7"], 1)],
         set()),
        ("Кнопки",
         dict(name="U2", title="U2 PCF8575, 0x21", pins=_u("U2", ["P00", "P01", "P02", "P03", "P04", "P05",
                                                                   "P06", "P07", "P10", "P11"])),
         [_header("J2", _btn_far), _header("J3", _btn_far)],
         set()),
    ]


def _place(left, rights):
    """Pin coordinates. Right blocks are stacked; their pins sit half a pitch off the left
    block's, so a horizontal wire of one net never lies on another's."""
    pts = {}
    lh = len(left["pins"]) * PIN + 4
    for i, pn in enumerate(left["pins"]):
        pts[("L", i)] = (LEFT_X + LEFT_W + STUB, TOP + 4 + i * PIN)
    y = TOP + PIN / 2
    boxes = []
    for b in rights:
        h = len(b["pins"]) * PIN + 4
        boxes.append((b, y))
        for i, pn in enumerate(b["pins"]):
            pts[(b["name"], i)] = (RIGHT_X - STUB, y + 4 + i * PIN)
        y += h + 12
    return pts, lh, boxes


def _wired(left, rights, power_wired):
    nets = {}
    for i, pn in enumerate(left["pins"]):
        if pn["net"]:
            nets.setdefault(pn["net"], []).append(("L", i))
    for b in rights:
        for i, pn in enumerate(b["pins"]):
            if pn["net"] and pn["net"] != "ключ":
                nets.setdefault(pn["net"], []).append((b["name"], i))
    out = {}
    for n, ends in nets.items():
        if (n in ("GND", "VDD", "VBUS") and n not in power_wired) or len(ends) < 2:
            continue
        out[n] = ends
    return out


def _segments(net_ends, pts, chan):
    segs = []
    for n, ends in net_ends.items():
        xc = chan[n]
        ys = [pts[e][1] for e in ends]
        segs.append((n, "v", xc, min(ys), max(ys)))
        for e in ends:
            x, y = pts[e]
            segs.append((n, "h", y, min(x, xc), max(x, xc)))
    return segs


def _crossings(segs):
    c = 0
    for a, b in itertools.combinations(segs, 2):
        if a[0] == b[0] or a[1] == b[1]:
            continue
        h, v = (a, b) if a[1] == "h" else (b, a)
        if v[3] < h[2] < v[4] and h[3] < v[2] < h[4]:
            c += 1
    return c


def _channels(net_ends, pts):
    """Vertical channel per net between the blocks; tries a few orders and keeps the one
    with the fewest crossings."""
    names = list(net_ends)
    lo, hi = LEFT_X + LEFT_W + STUB + 12, RIGHT_X - STUB - 30
    def src(n):
        return min(pts[e][1] for e in net_ends[n] if e[0] == "L") if any(e[0] == "L" for e in net_ends[n]) else 0
    def dst(n):
        ys = [pts[e][1] for e in net_ends[n] if e[0] != "L"]
        return sum(ys) / len(ys) if ys else 0
    orders = [sorted(names, key=k) for k in (
        src, lambda n: -src(n), dst, lambda n: -dst(n),
        lambda n: (dst(n) < src(n), -src(n) if dst(n) >= src(n) else src(n)),
        lambda n: (dst(n) >= src(n), src(n) if dst(n) < src(n) else -src(n)))]
    best = None
    for order in orders:
        step = (hi - lo) / max(1, len(order) - 1) if len(order) > 1 else 0
        chan = {n: lo + i * step for i, n in enumerate(order)}
        c = _crossings(_segments(net_ends, pts, chan))
        if best is None or c < best[0]:
            best = (c, chan)
    return best[1], best[0]


def _symbol(net, x, y, direction):
    """Supply or ground symbol at the end of a pin stub; direction -1 = to the left."""
    col = COLOUR.get(net, "#000")
    x2 = x + direction * 6
    s = [f'<line x1="{_f(x)}" y1="{_f(y)}" x2="{_f(x2)}" y2="{_f(y)}" stroke="{col}" stroke-width="0.35"/>']
    if net == "GND":
        for k, half in enumerate((2.4, 1.6, 0.8)):
            xx = x2 + direction * k * 0.9
            s.append(f'<line x1="{_f(xx)}" y1="{_f(y - half)}" x2="{_f(xx)}" y2="{_f(y + half)}" stroke="#000" stroke-width="0.35"/>')
    elif net in SUPPLY:
        s.append(f'<line x1="{_f(x2)}" y1="{_f(y - 2)}" x2="{_f(x2)}" y2="{_f(y + 2)}" stroke="{col}" stroke-width="0.5"/>')
        anchor = "end" if direction < 0 else "start"
        s.append(f'<text x="{_f(x2 + direction * 1.2)}" y="{_f(y + 0.9)}" font-size="2.6" text-anchor="{anchor}"'
                 f' fill="{col}" font-weight="bold">{SUPPLY[net]}</text>')
    return s


def sheet_svg(k: int) -> str:
    title, left, rights, power_wired = sheets()[k]
    pts, lh, boxes = _place(left, rights)
    net_ends = _wired(left, rights, power_wired)
    chan, crossings = _channels(net_ends, pts)
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(W)}mm" height="{_f(H)}mm" viewBox="0 0 {_f(W)} {_f(H)}">',
         '<style>text{font-family:Helvetica,Arial,sans-serif;fill:#000}</style>',
         f'<text x="8" y="10" font-size="4">Основная плата, схема {k + 1} из {len(sheets())}: {title}</text>',
         '<text x="8" y="15.5" font-size="2.3" fill="#444">Точка -- соединение, пересечение без точки -- '
         'провода не соединены. Серым у вывода -- отверстие на макетке, справа -- что на другом конце шлейфа.</text>']
    # left block, pins on its right side
    s.append(f'<rect x="{_f(LEFT_X)}" y="{_f(TOP)}" width="{_f(LEFT_W)}" height="{_f(lh)}" fill="#fafafa" stroke="#000" stroke-width="0.4"/>')
    s.append(f'<text x="{_f(LEFT_X + LEFT_W / 2)}" y="{_f(TOP - 2)}" font-size="3" text-anchor="middle" font-weight="bold">{left["title"]}</text>')
    for i, pn in enumerate(left["pins"]):
        x, y = pts[("L", i)]
        s.append(f'<line x1="{_f(x - STUB)}" y1="{_f(y)}" x2="{_f(x)}" y2="{_f(y)}" stroke="#000" stroke-width="0.35"/>')
        s.append(f'<text x="{_f(x - STUB - 1)}" y="{_f(y + 0.9)}" font-size="2.6" text-anchor="end">{pn["label"]}</text>')
        s.append(f'<text x="{_f(x - STUB + 0.5)}" y="{_f(y - 0.8)}" font-size="1.7" fill="#888">{pn["hole"]}</text>')
        if pn["net"] in ("GND", "VDD", "VBUS") and pn["net"] not in power_wired:
            s += _symbol(pn["net"], x, y, 1)
        if pn.get("far"):
            s.append(f'<text x="{_f(LEFT_X - 2)}" y="{_f(y + 0.9)}" font-size="2.2" text-anchor="end" fill="#555">{pn["far"]}</text>')
    # right blocks, pins on their left side
    for b, y0 in boxes:
        h = len(b["pins"]) * PIN + 4
        s.append(f'<rect x="{_f(RIGHT_X)}" y="{_f(y0)}" width="{_f(RIGHT_W)}" height="{_f(h)}" fill="#fafafa" stroke="#000" stroke-width="0.4"/>')
        s.append(f'<text x="{_f(RIGHT_X)}" y="{_f(y0 - 1.6)}" font-size="3" font-weight="bold">{b["title"]}</text>')
        for i, pn in enumerate(b["pins"]):
            x, y = pts[(b["name"], i)]
            s.append(f'<line x1="{_f(x)}" y1="{_f(y)}" x2="{_f(x + STUB)}" y2="{_f(y)}" stroke="#000" stroke-width="0.35"/>')
            s.append(f'<text x="{_f(x + STUB + 1)}" y="{_f(y + 0.9)}" font-size="2.6">{pn["label"]}</text>')
            s.append(f'<text x="{_f(x + 0.3)}" y="{_f(y - 0.8)}" font-size="1.7" fill="#888">{pn["hole"]}</text>')
            if pn.get("far"):
                s.append(f'<text x="{_f(RIGHT_X + RIGHT_W + 2)}" y="{_f(y + 0.9)}" font-size="2.4" fill="#333">{pn["far"]}</text>')
            net = pn["net"]
            if net == "ключ":
                s.append(f'<text x="{_f(x - 1)}" y="{_f(y + 0.9)}" font-size="2.2" text-anchor="end" fill="#999">ключ</text>')
            elif net in ("GND", "VDD", "VBUS") and net not in power_wired:
                s += _symbol(net, x, y, -1)
            elif net == "LEDA":   # backlight resistor from +5 V
                rx = x - 22
                s.append(f'<line x1="{_f(x)}" y1="{_f(y)}" x2="{_f(rx + 10)}" y2="{_f(y)}" stroke="#c00" stroke-width="0.35"/>')
                s.append(f'<rect x="{_f(rx)}" y="{_f(y - 1.3)}" width="10" height="2.6" fill="#fff" stroke="#000" stroke-width="0.35"/>')
                s.append(f'<text x="{_f(rx + 5)}" y="{_f(y - 2)}" font-size="2" text-anchor="middle">R 47-220 Ом (D9-D13)</text>')
                s += _symbol("VBUS", rx, y, -1)
    # wires
    for n, ends in net_ends.items():
        xc = chan[n]
        col = COLOUR.get(n, "#1565c0")
        ys = sorted(pts[e][1] for e in ends)
        s.append(f'<line x1="{_f(xc)}" y1="{_f(ys[0])}" x2="{_f(xc)}" y2="{_f(ys[-1])}" stroke="{col}" stroke-width="0.45"/>')
        for e in ends:
            x, y = pts[e]
            s.append(f'<line x1="{_f(x)}" y1="{_f(y)}" x2="{_f(xc)}" y2="{_f(y)}" stroke="{col}" stroke-width="0.45"/>')
            if ys[0] < y < ys[-1] or (len(ends) > 2 and ys.count(y) > 1):
                s.append(f'<circle cx="{_f(xc)}" cy="{_f(y)}" r="0.9" fill="{col}"/>')
        # net name on the channel
        s.append(f'<text x="{_f(xc + 0.8)}" y="{_f((ys[0] + ys[-1]) / 2 + 0.8)}" font-size="2" fill="{col}"'
                 f' stroke="#fff" stroke-width="0.4" paint-order="stroke">{n}</text>')
    notes = {1: "Адреса: U1 -- A0, A1, A2 на GND (0x20); U2 -- A0 на VDD (0x21). INT у модулей с открытым стоком, "
                "соединены вместе.",
             3: "Канал A оптики идёт на две ноги донгла: P0.13 считает аппаратный декодер, P0.17 -- прерывание.",
             4: "Подтяжки внутри PCF8575; контакт замыкает линию на землю. P14-P17 U1 свободны.",
             5: "Подтяжки внутри PCF8575; кнопка замыкает линию на землю. P12-P17 U2 свободны."}
    if k in notes:
        s.append(f'<text x="8" y="{_f(H - 6)}" font-size="2.4" fill="#444">{notes[k]}</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    load_params(argv[1])
    os.makedirs(argv[2], exist_ok=True)
    for k in range(len(sheets())):
        with open(os.path.join(argv[2], f"schematic-{k + 1}.svg"), "w", encoding="utf-8") as f:
            f.write(sheet_svg(k))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
