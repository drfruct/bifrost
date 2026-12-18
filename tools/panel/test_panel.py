"""Tests for the panel layout, its checks and the drilling template."""

import math
import os
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from panel import check_layout, drill_svg, holes, labels_svg, load_params  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
P = load_params(os.path.join(ROOT, "cad", "params.csv"))


class PanelTest(unittest.TestCase):
    def test_derived_params(self):
        self.assertAlmostEqual(P["h_inner"], 36.2)
        self.assertAlmostEqual(P["btn_board_gap"], 8.5)

    def test_hole_count_and_kinds(self):
        kinds = Counter(h.kind for h in holes(P))
        self.assertEqual(kinds, {"enc": 4, "vfo": 1, "vfo_bolt": 3, "btn": 10,
                                 "lcd": 4, "pillar": 4, "board": 8})

    def test_known_positions(self):
        H = {h.name: h for h in holes(P)}
        self.assertEqual((H["E1"].x, H["E4"].x, H["E1"].y), (115, 220, 110))
        self.assertAlmostEqual(H["LOCK"].x, 67.72)
        self.assertAlmostEqual(H["LOCK"].y, 59.86)
        self.assertAlmostEqual(H["BAND+"].x, 219.86)
        self.assertEqual(H["BAND+"].y, 37)
        self.assertAlmostEqual(H["LCD1"].x, 17.85)
        self.assertAlmostEqual(H["LCD1"].y, 81.75)
        self.assertEqual((H["VFO"].x, H["VFO"].y, H["VFO"].d), (150, 45, 20.2))

    def test_vfo_bolts_on_circle(self):
        for h in (h for h in holes(P) if h.kind == "vfo_bolt"):
            self.assertAlmostEqual(math.hypot(h.x - 150, h.y - 45), 15.0)

    def test_buttons_on_perfboard_grid(self):
        xs = sorted({h.x for h in holes(P) if h.kind == "btn"})
        for a, b in zip(xs, xs[1:]):
            if b - a < 30:
                self.assertAlmostEqual((b - a) / 2.54, 9.0)

    def test_layout_is_clean(self):
        self.assertEqual(check_layout(P), [])

    def test_knob_too_close_is_reported(self):
        bad = dict(P, btn_right_x=190)  # gap from VFO knob to cap drops to about 4.8 mm
        self.assertTrue(any("VFO" in v for v in check_layout(bad)))

    def test_ec11_nut_has_wrench_room(self):
        bad = dict(P, lcd_x=80)  # LCD board slides under E1
        self.assertTrue(any("E1" in v for v in check_layout(bad)))

    def test_button_not_preloaded_by_panel(self):
        # With 8 mm standoffs the cap skirt (top 8.05 mm above the board) presses into
        # the panel underside; a tact switch travels only about 0.25 mm.
        bad = dict(P, btn_board_gap=8.0)
        self.assertTrue(any("юбка" in v for v in check_layout(bad)))

    def test_hole_follows_parameter(self):
        self.assertEqual({h.d for h in holes(dict(P, btn_hole=13.0)) if h.kind == "btn"}, {13.0})

    def test_template_has_scale_bar(self):
        svg = drill_svg(P)
        self.assertIn('width="240mm"', svg)
        self.assertIn('viewBox="0 0 240 140"', svg)
        self.assertIn('id="scale-100mm"', svg)
        self.assertIn("100%", svg)

    def test_template_marks_every_hole(self):
        self.assertEqual(drill_svg(P).count('class="hole"'), len(holes(P)))

    def test_labels_name_every_control(self):
        svg = labels_svg(P)
        for name in ["Громкость", "Zoom", "NR", "Фильтр", "VFO", "SHIFT", "BAND+"]:
            self.assertIn(name, svg)

    def test_main_board_clears_ec11_pins(self):
        """Wires are soldered to EC11 pins above the dongle; 3.6 mm was too tight for that."""
        gap = (P["h_inner"] - P["main_standoff"] - P["board_t"] - P["main_stack"]
               - P["enc_body_depth"] - P["enc_pins"])
        self.assertGreaterEqual(gap, 5)

    def test_lcd_boss_clears_glass(self):
        """LCD screw bosses sit next to the glass corners; glass tolerance is +-0.2 mm."""
        gap = (P["lcd_hole_dy"] - P["lcd_glass_d"]) / 2 - P["pr_lcd_boss_d"] / 2
        self.assertGreaterEqual(gap, 0.3)

    def test_lcd_window_is_display_glass(self):
        """Ver 2.2 glass measured on the part: 62 x 32 above the dark COG ledge; the 58 x 28
        V.A on the drawing belongs to another glass."""
        import re
        m = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"'
                      r' class="thin" id="lcd-window"/>', labels_svg(P))
        x, y, w, h = map(float, m.groups())
        self.assertEqual((w, h), (62, 32))
        self.assertAlmostEqual(x + w / 2, 47)
        self.assertAlmostEqual(P["panel_d"] - (y + h / 2), 103 + 2.9)

    def test_lcd_window_clears_bosses(self):
        """The window must not cut into the LCD screw bosses under the panel."""
        win_top = P["lcd_win_dy"] + P["lcd_win_d"] / 2
        win_bottom = P["lcd_win_dy"] - P["lcd_win_d"] / 2
        boss_r = P["pr_lcd_boss_d"] / 2
        self.assertGreaterEqual(P["lcd_hole_dy"] / 2 - boss_r - win_top, 0.3)
        self.assertGreaterEqual(win_bottom - (-P["lcd_hole_dy"] / 2 + boss_r), 0.3)

    def test_dfu_hole_follows_dongle_height(self):
        import csv
        with open(os.path.join(ROOT, "cad", "params.csv"), newline="", encoding="utf-8") as f:
            exprs = {r["name"]: r["expression"] for r in csv.DictReader(f)}
        # the DFU button sits on the dongle board edge: dongle in PBS sockets on PLS pins
        for name in ("pbs_h", "pls_base", "dongle_t"):
            self.assertIn(name, exprs["dfu_z"])
        self.assertNotIn("main_stack", exprs["dfu_z"])

    def test_button_boards_match_main_board(self):
        """Owner, 2026-12-18: button perfboards come from the main board batch: 2.2 mm holes,
        centre 2 mm from the edges, M2 only (M3 would leave 0.4 mm to the edge)."""
        self.assertEqual(P["brd_hole"], P["main_hole"])
        self.assertEqual(P["brd_hole_inset"], P["main_hole_inset"])

    def test_main_stack_is_pcf_module(self):
        """The tallest part under the EC11 encoders is a PCF8575 module in its sockets."""
        self.assertAlmostEqual(P["main_stack"],
                               P["pbs_h"] + P["pls_base"] + P["board_t"] + P["pcf_top"])


def _segments(svg_path):
    """Horizontal and vertical wire segments of the wiring diagram, one list per element."""
    import re
    with open(svg_path, encoding="utf-8") as f:
        text = f.read()
    out = []
    for m in re.finditer(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', text):
        x1, y1, x2, y2 = map(float, m.groups())
        out.append([(x1, y1, x2, y2)])
    for m in re.finditer(r'<polyline points="([^"]+)"', text):
        pts = [tuple(map(float, p.split(","))) for p in m.group(1).split()]
        out.append([(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])])
    return out


class WiringTest(unittest.TestCase):
    def test_no_two_wires_overlap(self):
        """Two different wires drawn on top of each other read as one net: a short."""
        elems = _segments(os.path.join(ROOT, "docs", "hardware", "wiring.svg"))
        bad = []
        for i, a in enumerate(elems):
            for b in elems[i + 1:]:
                for (ax1, ay1, ax2, ay2) in a:
                    for (bx1, by1, bx2, by2) in b:
                        if (ax1, ay1, ax2, ay2) == (bx1, by1, bx2, by2):
                            continue  # the same wire drawn twice (outlined white wire)
                        if ay1 == ay2 == by1 == by2:
                            lo = max(min(ax1, ax2), min(bx1, bx2))
                            hi = min(max(ax1, ax2), max(bx1, bx2))
                        elif ax1 == ax2 == bx1 == bx2:
                            lo = max(min(ay1, ay2), min(by1, by2))
                            hi = min(max(ay1, ay2), max(by1, by2))
                        else:
                            continue
                        if hi - lo > 0.5:
                            bad.append(((ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2)))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
