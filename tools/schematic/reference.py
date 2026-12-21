"""Reference netlist of the whole controller in schematic terms: (designator, pin id).

Built only from the main board PARTS (tools/mainboard) and the harness constants
(tools/harness); the schematic sheets are checked against it. How PARTS pins map to the
symbols is in the IEC schematic spec, section "Символы модулей и как они сопоставляются
с PARTS".
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "mainboard"), os.path.join(HERE, "..", "harness"),
                os.path.join(HERE, "..", "panel")]
import harness as h  # noqa: E402
import mainboard as mb  # noqa: E402

USB_NETS = ["VBUS", "D+", "D-", "GND"]          # J9 Type-C pins, cabled to J12 1-4
TAIL_OF = {"T10": "U1", "T11": "U2"}           # I2C tail -> module it plugs into
OPT_PIN = {"VBUS": "VCC", "GND": "GND", "OPT_A": "A", "OPT_B": "B"}
LCD_UNUSED = ["10", "11", "12", "13"]          # IC_SCK, IC_CS, IC_SDO, IC_SDI: font chip, not wired


def symbol_pin(key: str, pin: str):
    """PARTS (key, pin) -> (designator, id) on the schematic, or None if not drawn."""
    part = mb.PARTS[key]
    ref = mb.REF.get(key, key)
    if pin in part.cut:
        return None
    for g in part.internal:
        if pin in g:
            return ref, g[0]
    if key in ("U1", "U2") and pin[:4] in ("GND_", "VDD_"):
        return ref, pin[:3]
    return ref, pin


def _nets() -> dict:
    nets = {}

    def add(net, pin):
        nets.setdefault(net, set()).add(pin)

    for key, part in mb.PARTS.items():
        for pin, net in part.nets.items():
            sp = symbol_pin(key, pin)
            if net and sp:
                add(net, sp)
        if key in TAIL_OF:                       # module side of the I2C tail
            for pin, net in part.nets.items():
                add(net, (TAIL_OF[key], pin))
    for net in USB_NETS:                         # the Type-C socket in the back wall
        add(net, ("J9", net))
    for net, sw in mb.SW.items():
        add(net, (sw, "1"))
        add("GND", (sw, "2"))
    for k in range(1, 5):
        e = f"E{k}"
        add(f"E{k}_A", (e, "A"))
        add(f"E{k}_B", (e, "B"))
        add(f"E{k}_SW", (e, "E"))
        add("GND", (e, "C"))
        add("GND", (e, "D"))
    for net, text in h.LCD_PIN.items():
        add(net, ("A2", text.split()[0]))
    add("GND", ("A2", "7"))
    add("GND", ("A2", "9"))                      # LEDK
    for net, pin in OPT_PIN.items():
        add(net, ("A3", pin))
    add("GND", ("A3", "SHIELD"))
    return nets


def expected() -> set:
    return {frozenset(g) for g in _nets().values()}


def expected_nc() -> set:
    """Pins drawn with a not-connected mark."""
    out = set()
    for key, part in mb.PARTS.items():
        for pin, net in part.nets.items():
            if net is None and not (key in ("U1", "U2") and pin[:4] in ("GND_", "VDD_")):
                sp = symbol_pin(key, pin)
                if sp:
                    out.add(sp)
    out |= {("A2", p) for p in LCD_UNUSED}
    return out
