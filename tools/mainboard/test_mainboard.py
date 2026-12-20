"""Tests for the main board layout: holes, nets, wires, clearances and the drawings."""

import os
import re
import sys
import tempfile
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "panel"))

from mainboard import (PARTS, WIRES, boxes, bottom_svg, check, connected_nets,  # noqa: E402
                       hole_xy, panel_xy, top_svg, wires_md)
from panel import load_params  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
P = load_params(os.path.join(ROOT, "cad", "params.csv"))

# Dongle edge pads from docs/hardware/pca10059/README.md, pad 1 at the far end.
DONGLE_TOP = ["GND", None, None, "SCK", "SI", "SCL", "SDA", "OPT_A", "OPT_B", "OPT_A"]
DONGLE_BOTTOM = ["GND", "INT", "RES", "CS", "RS", None, None, "GND", "VDD", None]

# Harness pinouts from the spec section "Шлейфы панели"; None = key position.
HARNESSES = {
    "J1": ["CS", "RES", "RS", "SCK", "SI", "VDD", "GND", "LEDA", "GND", None],
    "J2": ["GND", "BTN_SHIFT", "BTN_STEP", "BTN_LOCK", "BTN_NB", "BTN_AGC", "BTN_AB"],
    "J3": ["GND", "BTN_MODEM", "BTN_MODEP", "BTN_BANDM", "BTN_BANDP"],
    "J4": ["GND", "E1_A", "E1_B", "E1_SW"],
    "J5": ["GND", "E2_A", "E2_B", "E2_SW"],
    "J6": ["GND", "E3_A", "E3_B", "E3_SW"],
    "J7": ["GND", "E4_A", "E4_B", "E4_SW"],
    "J8": ["VBUS", "GND", "OPT_A", "OPT_B", "GND", None],
}

# Expander lines from the spec section "Расширители".
U1_LINES = {"P00": "E1_A", "P01": "E1_B", "P02": "E1_SW", "P03": "E2_A", "P04": "E2_B",
            "P05": "E2_SW", "P06": "E3_A", "P07": "E3_B", "P10": "E3_SW", "P11": "E4_A",
            "P12": "E4_B", "P13": "E4_SW"}
U2_LINES = {"P00": "BTN_SHIFT", "P01": "BTN_STEP", "P02": "BTN_LOCK", "P03": "BTN_NB",
            "P04": "BTN_AGC", "P05": "BTN_AB", "P06": "BTN_MODEM", "P07": "BTN_MODEP",
            "P10": "BTN_BANDM", "P11": "BTN_BANDP"}

SPEC_NETS = {"GND", "VDD", "VBUS", "LEDA", "D+", "D-", "SDA", "SCL", "INT", "SCK", "SI", "CS",
             "RES", "RS", "OPT_A", "OPT_B"} | set(U1_LINES.values()) | set(U2_LINES.values())


class ParamsTest(unittest.TestCase):
    def test_params_added(self):
        for name, value in {"pbs_h": 8.5, "pls_base": 2.5, "dupont_h": 14, "pls_r_reach": 8.5,
                            "pcf_w": 21, "pcf_l": 32, "pcf_edge": 1.55, "pcf_end": 7.49,
                            "pcf_top": 3, "dongle_l": 46.04, "dongle_w": 15.24,
                            "dongle_pad0": 5.715, "dongle_t": 1.6, "dongle_top": 2.5,
                            "m2_head_d": 3.8, "dfu_x": 130}.items():
            self.assertAlmostEqual(P[name], value, msg=name)


class HolesTest(unittest.TestCase):
    def test_hole_xy(self):
        self.assertEqual(tuple(round(v, 2) for v in hole_xy(P, "A1")), (6.98, 3.33))
        self.assertEqual(tuple(round(v, 2) for v in hole_xy(P, "V27")), (73.02, 56.67))
        self.assertEqual(tuple(round(v, 2) for v in panel_xy(P, "U14")), (130.0, 127.13))

    def test_holes_on_board_and_unique(self):
        used = Counter(h for part in PARTS.values() for h in part.pins.values())
        self.assertEqual([h for h, n in used.items() if n > 1], [])
        for h in used:
            self.assertRegex(h, r"^[A-V]([1-9]|1\d|2[0-7])$")


class NetsTest(unittest.TestCase):
    def test_dongle_pins_match_spec(self):
        d = PARTS["D"]
        rows = "UTSRQPONML"
        for i, net in enumerate(DONGLE_TOP):
            hole = f"{rows[i]}17"
            pin = [k for k, v in d.pins.items() if v == hole][0]
            self.assertEqual(d.nets[pin], net, hole)
        for i, net in enumerate(DONGLE_BOTTOM):
            hole = f"{rows[i]}11"
            pin = [k for k, v in d.pins.items() if v == hole][0]
            self.assertEqual(d.nets[pin], net, hole)

    def test_expander_lines_match_spec(self):
        for name, lines in (("U1", U1_LINES), ("U2", U2_LINES)):
            for pin, net in lines.items():
                self.assertEqual(PARTS[name].nets[pin], net, f"{name}.{pin}")

    def test_nets_connected(self):
        nets = connected_nets()
        self.assertEqual(set(nets), SPEC_NETS)
        for net, groups in nets.items():
            self.assertEqual(len(groups), 1, f"{net} is split: {groups}")

    def test_every_wire_end_is_a_pin(self):
        used = {h for part in PARTS.values() for h in part.pins.values()}
        for a, b in WIRES:
            self.assertIn(a, used)
            self.assertIn(b, used)
        self.assertEqual(len(set(map(frozenset, WIRES))), len(WIRES), "duplicate wire")

    def test_harness_pinouts(self):
        for name, nets in HARNESSES.items():
            part = PARTS[name]
            self.assertEqual([part.nets[str(i + 1)] for i in range(len(nets))], nets, name)

    def test_power_connectors_keyed(self):
        wired = {h for w in WIRES for h in w}
        for name in ("J1", "J8"):
            part = PARTS[name]
            last = str(len(part.pins))
            self.assertIsNone(part.nets[last], name)
            self.assertTrue(part.key, name)
            self.assertNotIn(part.pins[last], wired, name)

    def test_power_headers_are_sockets(self):
        """A smaller Dupont housing seats on part of a longer pin header, so a key cannot
        keep the other harnesses off the 5 V ones (review 2026-12-17). The board side of
        J1 and J8 is a socket, every other harness header is pins: no harness but their
        own can mate with them."""
        for name in ("J1", "J8"):
            self.assertTrue(PARTS[name].socket, name)
        for name in ("J2", "J3", "J4", "J5", "J6", "J7"):
            self.assertFalse(PARTS[name].socket, name)

    def test_dongle_vbus_pin_cut(self):
        """The dongle edge VBUS pad is live; its header pin is cut so the L11 socket next
        to SCL (L10) and VDD (M11) stays dead."""
        self.assertIn("VBUS", PARTS["D"].cut)
        self.assertIsNone(PARTS["D"].nets["VBUS"])

    def test_pin_counts_unique(self):
        counts = [len(PARTS[n].pins) for n in ("J1", "J2", "J3", "J4", "J8")]
        self.assertEqual(len(set(counts)), len(counts), counts)

    def test_shield_goes_to_dongle_ground(self):
        shield = PARTS["J8"].pins["5"]
        ends = [b if a == shield else a for a, b in WIRES if shield in (a, b)]
        self.assertEqual(len(ends), 1)
        dongle_side = {PARTS["D"].pins[k] for k, v in PARTS["D"].nets.items() if v == "GND"}
        dongle_side.add(PARTS["USB"].pins["GND"])
        self.assertIn(ends[0], dongle_side)


class ClearanceTest(unittest.TestCase):
    def test_layout_clean(self):
        self.assertEqual(check(P), [])

    def test_parts_do_not_collide(self):
        self.assertEqual([m for m in check(P) if "collide" in m], [])

    def test_mounting_holes_clear(self):
        self.assertEqual([m for m in check(P) if "mounting" in m], [])

    def test_tall_parts_clear_ec11(self):
        self.assertEqual([m for m in check(P) if "EC11" in m], [])

    def test_check_sees_a_collision(self):
        q = dict(P, main_standoff=8)
        self.assertTrue([m for m in check(q) if "EC11" in m])

    def test_dongle_faces_dfu(self):
        d = [b for b in boxes(P) if b.name == "D"][0]
        x0 = P["main_x"] - P["main_w"] / 2
        self.assertAlmostEqual(x0 + (d.x0 + d.x1) / 2, P["dfu_x"])
        self.assertLessEqual(d.y1, P["main_d"])
        self.assertGreaterEqual(d.y1, P["main_d"] - 1)


class OutputTest(unittest.TestCase):
    def test_outputs(self):
        for svg in (top_svg(P), bottom_svg(P)):
            self.assertIn(f'width="{P["main_w"]:g}"', svg)
            for name in PARTS:
                if PARTS[name].label:
                    self.assertIn(PARTS[name].label, svg, name)
        md = wires_md(P)
        rows = [line for line in md.splitlines() if re.match(r"^\| \d+ \|", line)]
        self.assertEqual(len(rows), len(WIRES))

    def test_every_wire_on_one_sheet(self):
        """The solder side is split into sheets; each wire is bold on exactly one of them,
        and the sheets go in assembly order (wire numbers never go back)."""
        import mainboard as m
        sheets = [m.wire_sheet(w) for w in m._ordered_wires()]
        self.assertEqual(len(sheets), len(WIRES))
        self.assertEqual(sorted(set(sheets)), list(range(len(m.SHEETS))))
        stages = [m._wire_stage(w) for w in m._ordered_wires()]
        self.assertEqual(stages, sorted(stages))
        for k in range(len(m.SHEETS)):
            bold = len(re.findall(r'font-weight="bold">\d+</text>', bottom_svg(P, k)))
            self.assertEqual(bold, sheets.count(k), m.SHEETS[k][0])

    def test_schematic_names_every_net(self):
        """Every net on the board appears on the schematic at least twice: a lone label
        would be a wire to nowhere."""
        import mainboard as m
        svg = m.nets_svg(P)
        nets = {n for part in PARTS.values() for n in part.nets.values() if n}
        for n in nets:
            self.assertGreaterEqual(len(re.findall(rf'font-weight="bold">{re.escape(n)}</text>', svg)), 2, n)

    def test_designators(self):
        """Every document names a part the same way: designator first, as on the IEC schematic."""
        import mainboard as m
        self.assertEqual(m.REF, {"D": "A1", "USB": "A1", "TYPEC": "J9", "RL": "R1",
                                 "T10": "J10", "T11": "J11"})
        for key, ref in m.REF.items():
            self.assertEqual(m.PARTS[key].label.split()[0], ref, key)
        self.assertEqual(m.PARTS["D"].label, "A1 донгл")
        self.assertEqual(m.PARTS["TYPEC"].label, "J9 Type-C")
        self.assertEqual(m.PARTS["RL"].label, "R1 подсветка")
        self.assertEqual(m.SW, {"BTN_SHIFT": "SW1", "BTN_STEP": "SW2", "BTN_LOCK": "SW3",
                                "BTN_NB": "SW4", "BTN_AGC": "SW5", "BTN_AB": "SW6",
                                "BTN_MODEM": "SW7", "BTN_MODEP": "SW8", "BTN_BANDM": "SW9",
                                "BTN_BANDP": "SW10"})
        self.assertEqual(m.DEST["J1"], "к A2 экрану")
        self.assertEqual(m.DEST["J8"], "к A3 оптике (VFO)")

    def test_nets_sheet_replaces_overview(self):
        """The net-label overview is the net map now; the name schematic belongs to the IEC one."""
        import mainboard as m
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(m.main(["x", os.path.join(ROOT, "cad", "params.csv"), d]), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "nets.svg")))
            self.assertFalse(os.path.exists(os.path.join(d, "schematic.svg")))
            with open(os.path.join(d, "nets.svg"), encoding="utf-8") as f:
                self.assertIn("карта цепей", f.read())

    def test_bridges_are_offcuts(self):
        """Four side-by-side blobs on F-I 18-19 would join VBUS to D+."""
        self.assertNotIn("капл", wires_md(P))

    def test_resistor_wires_in_display_stage(self):
        """The backlight resistor goes in with the display; a wire to its hole soldered
        earlier would plug the hole and leave 5 V on a loose end."""
        rows = [r for r in wires_md(P).splitlines() if re.match(r"^\| \d+ \|", r)]
        touching = [r for r in rows if "| D9 |" in r or "| D13 |" in r]
        self.assertEqual(len(touching), 2)
        for r in touching:
            self.assertIn("| экран |", r)

    def test_holes_and_pins_in_separate_columns(self):
        """Hole U2 and module U2 must not read alike."""
        self.assertIn("| Откуда | Вывод | Куда | Вывод |", wires_md(P))

    def test_follows_board_width(self):
        q = dict(P, main_w=100, main_grid_x0=(100 - 26 * P["main_pitch"]) / 2)
        self.assertEqual(tuple(round(v, 2) for v in hole_xy(q, "A1")), (16.98, 3.33))
        self.assertEqual(tuple(round(v, 2) for v in panel_xy(q, "U14")), (130.0, 127.13))
        self.assertEqual(check(q), [])


if __name__ == "__main__":
    unittest.main()
