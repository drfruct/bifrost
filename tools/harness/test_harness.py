"""Tests for the button boards and the harness tables."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import harness as h  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
P = h.load_params(os.path.join(ROOT, "cad", "params.csv"))


class BoardTest(unittest.TestCase):
    def test_button_pins_on_grid(self):
        """Every leg of every button lands in a hole of its perfboard."""
        bad = []
        for name, b in h.boards(P).items():
            for btn, bx, by in b["buttons"]:
                for pin, (x, y) in h.pins(b, bx, by).items():
                    if h.hole_at(b, x, y) is None:
                        bad.append(f"{name} {btn} {pin}")
        self.assertEqual(bad, [])

    def test_layout_is_clean(self):
        self.assertEqual(h.check(P), [])

    def test_check_catches_board_off_grid(self):
        """Without the half-pitch shift the right board's legs miss the holes."""
        with self.assertRaises(ValueError):
            h.layout(dict(P, brd_r_dy=0))

    def test_check_catches_screw_head_on_a_leg(self):
        """Mounting holes moved in towards the buttons put the M2 head on their legs."""
        bad = h.check(dict(P, brd_hole_inset=6))
        self.assertTrue(any("M2" in v for v in bad), bad)

    def test_right_board_holes_follow_the_shift(self):
        """Panel holes and printed bosses use the same shifted board centre."""
        from panel import holes
        br = [x for x in holes(P) if x.name.startswith("BR")]
        ys = sorted({round(x.y, 3) for x in br})
        b = h.boards(P)["BR"]
        self.assertAlmostEqual(ys[0], b["cy"] - b["d"] / 2 + P["brd_hole_inset"])
        self.assertAlmostEqual(b["cy"], P["btn_y"] + P["btn_pitch"] / 2 - 1.27)


class HarnessTest(unittest.TestCase):
    def test_positions_follow_main_board(self):
        """Every harness table lists its header's positions with the main board's nets."""
        hs = h.harness(P)
        for hdr, rows in hs.items():
            part = h.mb.PARTS[hdr]
            self.assertEqual([r[0] for r in rows], sorted(part.pins, key=int), hdr)
            for pos, net, hole, *_ in rows:
                self.assertEqual(hole, part.pins[pos], hdr)
                if part.nets[pos] is not None:
                    self.assertEqual(net, part.nets[pos], hdr)

    def test_every_button_wired_once(self):
        hs = h.harness(P)
        nets = [r[1] for hdr in ("J2", "J3") for r in hs[hdr] if r[1].startswith("BTN_")]
        want = sorted(h.btn_net(n) for b in h.boards(P).values() for n, _, _ in b["buttons"])
        self.assertEqual(sorted(nets), want)

    def test_every_button_grounded(self):
        """Each button's GND leg is reached by the board's GND chain."""
        for bname, L in h.layout(P).items():
            seen = {h.GND_ENTRY[bname]}
            for a, c in h.GND_CHAIN[bname]:
                self.assertIn(a, seen, bname)
                seen.add(c)
            self.assertEqual(seen, set(L["buttons"]), bname)

    def test_lengths_are_sane(self):
        for hdr, rows in h.harness(P).items():
            for pos, net, _, _, ln, _ in rows:
                if net != "ключ":
                    self.assertTrue(60 <= ln <= 300, f"{hdr}.{pos} {ln}")

    def test_encoder_chain_reaches_u1(self):
        """Every encoder line ends on its own U1 pin; nothing is left as 'common ground'
        except the GND position."""
        seen = set()
        for name, knob, hdr, rows in h.encoder_chain(P):
            for ecp, pos, net, hole, upin, uhole, how in rows:
                if net != "GND":
                    self.assertNotEqual(how, "общая земля", f"{hdr}.{pos}")
                    self.assertNotIn(upin, seen)
                    seen.add(upin)
        self.assertEqual(len(seen), 12)

    def test_buttons_carry_designators(self):
        md = h.harness_md(P)
        self.assertIn("SW1 SHIFT", md)
        self.assertIn("SW10 BAND+", md)
        self.assertIn("SW1", h.boards_svg(P, False))

    def test_outputs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(h.main(["harness.py", os.path.join(ROOT, "cad", "params.csv"), d]), 0)
            top = open(os.path.join(d, "buttons-top.svg"), encoding="utf-8").read()
            md = open(os.path.join(d, "harness.md"), encoding="utf-8").read()
            enc = open(os.path.join(d, "encoders.svg"), encoding="utf-8").read()
        self.assertIn('width="', top)
        self.assertIn("50 мм", top)
        for hdr in ("J1", "J2", "J3", "J4", "J5", "J8", "J12"):
            self.assertIn(f"### {hdr}", md)
        self.assertIn("зелёный", md)
        self.assertNotIn("Dupont", md)
        for pin in ("P00", "P05", "P13", h.mb.PARTS["U1"].pins["GND_1"]):
            self.assertIn(pin, enc)

    def test_encoders_in_pairs(self):
        """Two encoders per harness, ground shared and split at the encoders."""
        hs = h.harness(P)
        for hdr, (k1, k2) in h.ENC_HEADERS.items():
            nets = [r[1] for r in hs[hdr]]
            self.assertEqual(nets, ["GND"] + [f"E{k}_{s}" for k in (k1, k2) for s in ("A", "B", "SW")])
            self.assertIn("рогатка", hs[hdr][0][5])


if __name__ == "__main__":
    unittest.main()
