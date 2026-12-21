"""Bifrost controller: circuit diagram to IEC 60617, A4 landscape sheets.

Connections come from the main board PARTS and the harness constants (see reference.py);
this file holds only where things stand on each sheet. tools/schematic/test_sheets.py
checks every sheet against the reference netlist.

Usage: .venv/bin/python tools/schematic/schematic.py docs/hardware/schematic
"""

import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reference  # noqa: E402,F401  (puts tools/mainboard and tools/harness on sys.path)
import harness as h  # noqa: E402
import mainboard as mb  # noqa: E402
import schemdraw.elements as elm  # noqa: E402
from sheet import Sheet, first_row  # noqa: E402
import symbols  # noqa: E402

POWER, DISPLAY, OPTICS, ENCODERS, BUTTONS = 1, 2, 3, 4, 5

U_TOP = ["VDD"]
U_BOTTOM = ["GND"]


def _nc_pins(key, side_pins):
    """PARTS pins of a part with no net, in the order given."""
    return [p for p in side_pins if mb.PARTS[key].nets.get(p) is None]


def sheet_power() -> Sheet:
    s = Sheet(POWER, "Питание, USB, шина I2C")
    usb = [("VBUS", "VBUS"), ("D+", "D+"), ("D-", "D-"), ("GND", "GND")]
    j9 = s.module("J9", "J9 Type-C", right=usb, at=(0, 6))
    j12p = mb.PARTS["J12"]
    pos = sorted(j12p.pins, key=int)
    j12 = s.connector("J12", "J12", [(p, p) for p in pos], at=(10, 6))
    free = _nc_pins("D", ["P0.09", "P0.10", "P0.29", "P0.31"])
    a1 = s.module("A1", "A1 донгл nRF52840 (часть)", left=usb,
                  right=["P0.20", "P0.22", "P1.10"] + free,
                  bottom=[("VDD_OUT", "VDD OUT")], at=(18, 6), width=10)
    for p in pos:
        net = j12p.nets[p]
        s.wire(j9[net].xy, j12[p].points[0])
        s.wire(j12[p].points[1], a1[net].xy)
    vbus_tap = (7, j9["VBUS"].xy[1])
    s.dot(vbus_tap)
    s.supply(vbus_tap, "VBUS")
    gnd_tap = (7, j9["GND"].xy[1])
    s.dot(gnd_tap)
    s.ground(gnd_tap)
    for p in free:
        s.noconnect(a1[p])
    s.supply(a1["VDD_OUT"].xy, "VDD", direction="down")

    bus = [("SDA", "P0.20", 36), ("SCL", "P0.22", 34), ("INT", "P1.10", 32)]
    tail = [(n, str(i + 1)) for i, (n, _, _) in enumerate(bus)]
    j10 = s.connector("J10", "J10", [(n, lb) for n, lb in tail], at=(42, 6))
    j11 = s.connector("J11", "J11", [(n, lb) for n, lb in tail], at=(42, 26))
    for net, pin, x in bus:
        start, top_end, low_end = a1[pin].xy, j10[net].points[0], j11[net].points[0]
        s.wire(start, top_end)
        s.dot((x, start[1]))
        s.wire((x, start[1]), (x, low_end[1]), low_end)

    for ref, j, addr in (("U1", j10, "0x20"), ("U2", j11, "0x21")):
        y = j["SDA"].points[1][1] - first_row(U_TOP)
        u = s.module(ref, f"{ref} PCF8575, {addr} (часть)", left=[n for n, _, _ in bus],
                     top=U_TOP, bottom=U_BOTTOM, at=(52, y))
        for net, _, _ in bus:
            s.wire(j[net].points[1], u[net].xy)
        s.supply(u["VDD"].xy, "VDD")
        s.ground(u["GND"].xy)

    s.note("Адреса: U1 -- 0x20 (A0-A2 на GND), U2 -- 0x21 (A0 на VDD).")
    s.note("На модулях PCF8575 запаяна перемычка VCC-VDD: питание +3,3 В от VDD OUT донгла, "
           "шина I2C на уровне 3,3 В.")
    s.note("INT обоих модулей -- открытый сток, выходы объединены; подтяжка внутри донгла (P1.10).")
    s.note("+5 В -- VBUS гнезда J9, +3,3 В -- VDD OUT донгла A1. Одинаковые символы питания на всех "
           "листах -- одна цепь.")
    s.note("J9 стоит в задней стенке, его кабель с вилкой XH входит в J12 на основной плате.")
    return s


LCD_NAMES = ["/CS", "RES", "RS", "SCK", "SI", "VDD", "GND", "LEDA", "LEDK",
             "IC_SCK", "IC_CS", "IC_SDO", "IC_SDI"]          # GMG12864-06D pins 1-13


def _dongle_lines(nets):
    """Dongle edge pins carrying the given nets, in that order."""
    d = mb.PARTS["D"]
    return [next(p for p, n in d.nets.items() if n == net) for net in nets]


def sheet_display() -> Sheet:
    s = Sheet(DISPLAY, "Экран")
    j1p = mb.PARTS["J1"]
    signals = [j1p.nets[str(k)] for k in range(1, 6)]          # CS, RES, RS, SCK, SI
    a1 = s.module("A1", "A1 донгл nRF52840 (часть)", right=_dongle_lines(signals), at=(4, 6), width=10)
    pos = [str(k) for k in range(1, len(j1p.pins) + 1)]
    j1 = s.connector("J1", "J1", [(p, p) for p in pos], at=(36, 6))
    a2 = s.module("A2", "A2 экран GMG12864-06D",
                  left=[(str(k), f"{k} {n}") for k, n in enumerate(LCD_NAMES, 1)], at=(48, 6))
    for p, line in zip(pos[:5], _dongle_lines(signals)):
        s.wire(a1[line].xy, j1[p].points[0])
    wired = pos
    for p in wired:
        s.wire(j1[p].points[1], a2[p].xy)
    for pid, pin in a2.items():                                 # font chip pins 10-13
        if pid not in wired:
            s.noconnect(pin)
    vdd = next(p for p in pos if j1p.nets[p] == "VDD")
    s.supply(j1[vdd].points[0], "VDD", direction="left")
    # R1 sits right at J1:8, +5 V below it; each GND position gets its own symbol: the
    # lower one is the last row, the upper one is led left past R1's label, so nothing
    # crosses
    leda = next(p for p in pos if j1p.nets[p] == "LEDA")
    lx, ly = j1[leda].points[0]
    r1 = s.part("R1", elm.Resistor(), {"2": "start", "1": "end"}, at=(lx - 3, ly),
                label="R1 47-220 Ом")
    s.supply(r1["2"].xy, "VBUS", direction="down")
    gnd_hi, gnd_lo = [p for p in pos if j1p.nets[p] == "GND"]
    s.ground(j1[gnd_lo].points[0], direction="left")
    hx, hy = j1[gnd_hi].points[0]
    s.wire((hx, hy), (hx - 14, hy))
    s.ground((hx - 14, hy))
    s.note("Подсветка экрана (LEDA) питается от +5 В через R1: она берёт до 80 мА, регулятор донгла "
           "столько не даёт.")
    s.note("Номинал R1 (47-220 Ом) уточняется на живом экране. LEDK (вывод 9) -- на земле.")
    s.note("Выводы 10-13 экрана (микросхема шрифта) не подключаются.")
    return s


def sheet_optics() -> Sheet:
    s = Sheet(OPTICS, "Оптика (VFO)")
    j8p = mb.PARTS["J8"]
    d = mb.PARTS["D"]
    opt_a = [p for p, n in d.nets.items() if n == "OPT_A"]   # P0.17 (counter) and P0.13 (QDEC)
    first, second = sorted(opt_a, key=lambda p: p != "P0.13")  # P0.13 first, as on the dongle
    opt_b = _dongle_lines(["OPT_B"])[0]
    a1 = s.module("A1", "A1 донгл nRF52840 (часть)", right=[first, second, opt_b], at=(4, 8), width=10)
    pos = [str(k) for k in range(1, len(j8p.pins) + 1)]
    j8 = s.connector("J8", "J8", [(p, p) for p in pos], at=(36, 7))
    colours = dict(h.OPT_COLOURS)
    pin_of = {"VBUS": "VCC", "GND": "GND", "OPT_A": "A", "OPT_B": "B"}
    far = []
    for p in pos:
        net = j8p.nets[p]
        if p == "5":
            far.append((p, "SHIELD", "SHIELD (оплётка)"))
        else:
            far.append((p, pin_of[net], f"{pin_of[net]} ({colours[net]})"))
    a3 = s.module("A3", "A3 оптический энкодер LPD3806", left=[(pid, lb) for _, pid, lb in far], at=(48, 7))
    for p, pid, _ in far:
        s.wire(j8[p].points[1], a3[pid].xy)
    pa = next(p for p in pos if j8p.nets[p] == "OPT_A")
    pb = next(p for p in pos if j8p.nets[p] == "OPT_B")
    ya = j8[pa].points[0][1]
    s.wire(a1[second].xy, j8[pa].points[0])
    s.wire(a1[first].xy, (20, a1[first].xy[1]), (20, ya))
    s.dot((20, ya))
    s.wire(a1[opt_b].xy, j8[pb].points[0])
    pv = next(p for p in pos if j8p.nets[p] == "VBUS")
    s.supply(j8[pv].points[0], "VBUS")
    # J8:2 climbs to its own ground clear of the +5 V label, J8:5 is the last row: no
    # ground bus across the signal rows
    gnd_hi, gnd_lo = [p for p in pos if j8p.nets[p] == "GND"]
    _ground_up(s, j8[gnd_hi].points[0], dx=3)
    s.ground(j8[gnd_lo].points[0], direction="left")
    s.note("Канал A оптики идёт на две ноги донгла: P0.13 считает аппаратный декодер (QDEC), "
           "P0.17 даёт прерывание.")
    s.note("Провода кабеля оптики -- по цветам наклейки энкодера; оплётка на земле через J8:5.")
    return s


def _ground_up(s, p, dx=1):
    """Ground for a connector's top position: the wire climbs three cells, dx cells left of
    the pin, and the symbol hangs there, clear of the signal rows below."""
    x, y = p
    s.wire(p, (x - dx, y), (x - dx, y - 3))
    s.ground((x - dx, y - 3), direction="right")


def _fan_in(s, src, dst, channels):
    """Wires from module pins to connector pins further down: each line drops in its own
    channel, lower lines in channels further left, so no two lines cross."""
    it = iter(channels)
    for a, b in zip(src, dst):
        if a[1] == b[1]:
            s.wire(a, b)
        else:
            c = next(it)
            s.wire(a, (c, a[1]), (c, b[1]), b)


PCF_ORDER = [f"P0{i}" for i in range(8)] + [f"P1{i}" for i in range(8)]


def _pcf_part(s, key, title):
    part = mb.PARTS[key]
    u = s.module(key, title, right=PCF_ORDER, at=(4, 9 if key == "U1" else 16), width=8)
    for p in PCF_ORDER:
        if part.nets[p] is None:
            s.noconnect(u[p])
    return u, {net: p for p, net in part.nets.items() if net}


def sheet_encoders() -> Sheet:
    s = Sheet(ENCODERS, "Энкодеры")
    u1, line_of = _pcf_part(s, "U1", "U1 PCF8575, 0x20 (часть)")
    jx, xf, ex, bus = 30, 34, 40, 48
    src, dst, blocks = [], [], []
    for b, hdr in enumerate(h.ENC_HEADERS):
        jp = mb.PARTS[hdr]
        pos = sorted(jp.pins, key=int)
        y = 9 + 24 * b                                         # row of position 1 (GND)
        j = s.connector(hdr, hdr, [(p, p) for p in pos], at=(jx, y - 1))
        for p in pos:
            if jp.nets[p] != "GND":
                src.append(u1[line_of[jp.nets[p]]].xy)
                dst.append(j[p].points[0])
        blocks.append((hdr, j, jp, pos, y))
    _fan_in(s, src, dst, range(26, 0, -1))
    for hdr, j, jp, pos, y in blocks:
        net_pos = {jp.nets[p]: p for p in pos}
        g = j[net_pos["GND"]]
        _ground_up(s, g.points[0])
        gf = g.points[1]
        s.wire(gf, (xf + 1, gf[1]), (xf + 1, y - 2), (bus, y - 2), (bus, y + 19))
        s.ground((bus, y + 19))
        # the first encoder of the pair beside positions 2-4, the second one 12 rows lower;
        # its lines drop in the channels left of the first one's, so nothing crosses
        channels = [{"B": xf + 5, "E": xf + 4}, {"A": xf + 3, "B": xf + 2, "E": xf + 1}]
        for i, k in enumerate(h.ENC_HEADERS[hdr]):
            e, ey = f"E{k}", y + 1 + 12 * i
            enc = s.part(e, symbols.Encoder(), {c: c for c in "ABCDE"}, at=(ex, ey),
                         label=f"{e} {h.ENC_LABELS[k - 1]}", label_at=(bus + 1, ey + 2))
            far = {pin: j[net_pos[f"{e}_{sig}"]].points[1] for pin, sig in (("A", "A"), ("B", "B"), ("E", "SW"))}
            for pin in "ABE":
                a, b = far[pin], enc[pin].xy
                c = channels[i].get(pin)
                if c is None:
                    s.wire(a, b)
                else:
                    s.wire(a, (c, a[1]), (c, b[1]), b)
            for pin in ("C", "D"):
                p = enc[pin].xy
                s.wire(p, (bus, p[1]))
                s.dot((bus, p[1]))
    s.note("Подтяжки внутри PCF8575; контакт энкодера замыкает линию на землю.")
    s.note("Энкодеры подключены парами: E1 и E2 -- шлейф J4, E3 и E4 -- J5; земля пары общая.")
    s.note("У каждого EC11 вывод C и вывод кнопки D соединены перемычкой.")
    free = [p for p in PCF_ORDER if mb.PARTS["U1"].nets[p] is None]
    s.note(f"Свободны {free[0]}-{free[-1]} U1.")
    return s


def _button_name(net):
    back = {v: k for k, v in h.NET_OF_BUTTON.items()}
    return back.get(net, net.replace("BTN_", ""))


def sheet_buttons() -> Sheet:
    s = Sheet(BUTTONS, "Кнопки")
    u2, line_of = _pcf_part(s, "U2", "U2 PCF8575, 0x21 (часть)")
    jx, xf = 24, 28
    src, dst, blocks = [], [], []
    for hdr, y, top in (("J2", 16, 7), ("J3", 40, 31)):        # position 1 row, button top row
        jp = mb.PARTS[hdr]
        pos = sorted(jp.pins, key=int)
        j = s.connector(hdr, hdr, [(p, p) for p in pos], at=(jx, y - 1))
        for p in pos:
            if jp.nets[p] != "GND":
                src.append(u2[line_of[jp.nets[p]]].xy)
                dst.append(j[p].points[0])
        blocks.append((j, jp, pos, top))
    _fan_in(s, src, dst, range(19, 0, -1))
    for j, jp, pos, top in blocks:
        lines = [p for p in pos if jp.nets[p] != "GND"]
        gnd = next(p for p in pos if jp.nets[p] == "GND")
        _ground_up(s, j[gnd].points[0])
        xs = [34 + 10 * k for k in range(len(lines))]
        bus_y = top - 2
        gf = j[gnd].points[1]
        s.wire(gf, (xf + 3, gf[1]), (xf + 3, bus_y), (xs[-1], bus_y))
        for x, p in zip(xs, lines):
            net = jp.nets[p]
            sw = mb.SW[net]
            b = s.part(sw, symbols.Button(), {"2": "top", "1": "bottom"}, at=(x, top),
                       label=f"{sw} {_button_name(net)}", label_side="right")
            a = j[p].points[1]
            s.wire(a, (x, a[1]), b["1"].xy)
            s.wire(b["2"].xy, (x, bus_y))
            if x != xs[-1]:
                s.dot((x, bus_y))
    s.note("Подтяжки внутри PCF8575; кнопка замыкает линию на землю.")
    s.note("Земли кнопок на каждой плате соединены цепочкой и идут на позицию 1 своего шлейфа.")
    free = [p for p in PCF_ORDER if mb.PARTS["U2"].nets[p] is None]
    s.note(f"Свободны {free[0]}-{free[-1]} U2.")
    return s


def sheets() -> list:
    return [sheet_power(), sheet_display(), sheet_optics(), sheet_encoders(), sheet_buttons()]


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "sheet-*.svg")):
        os.remove(old)
    all_sheets = sheets()
    for s in all_sheets:
        with open(os.path.join(out, f"sheet-{s.number}.svg"), "w", encoding="utf-8") as f:
            f.write(s.svg(len(all_sheets)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
