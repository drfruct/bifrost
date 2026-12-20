"""Tests for the classic circuit diagram sheets."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import schematic as sc  # noqa: E402
import mainboard as mb  # noqa: E402

POWER = {"GND", "VDD", "VBUS"}


class SchematicTest(unittest.TestCase):
    def test_every_signal_drawn_in_full(self):
        """Every signal net is wired on a sheet, and the sheet reaches every board hole the
        layout gives that net: no pin is left out of the picture."""
        drawn = {}
        for title, left, rights, wired in sc.sheets():
            pts, _, _ = sc._place(left, rights)
            for net, ends in sc._wired(left, rights, wired).items():
                holes = set()
                for e in ends:
                    block = left if e[0] == "L" else next(b for b in rights if b["name"] == e[0])
                    holes.add(block["pins"][e[1]]["hole"])
                drawn.setdefault(net, set()).update(holes)
        board = {}
        for part in mb.PARTS.values():
            for pin, net in part.nets.items():
                if net and net not in POWER and net != "LEDA":
                    board.setdefault(net, set()).add(part.pins[pin])
        for net, holes in board.items():
            self.assertIn(net, drawn, net)
            self.assertEqual(drawn[net], holes, net)

    def test_fewest_crossings(self):
        """Small sheets: the channel order must be the best of all orders (on I2C every net
        branches to two modules, three crossings cannot be avoided). Large sheets: none."""
        import itertools
        for title, left, rights, wired in sc.sheets():
            pts, _, _ = sc._place(left, rights)
            nets = sc._wired(left, rights, wired)
            _, crossings = sc._channels(nets, pts)
            if len(nets) <= 6:
                lo, hi = sc.LEFT_X + sc.LEFT_W + sc.STUB + 12, sc.RIGHT_X - sc.STUB - 30
                step = (hi - lo) / max(1, len(nets) - 1)
                best = min(sc._crossings(sc._segments(nets, pts, {n: lo + i * step for i, n in enumerate(order)}))
                           for order in itertools.permutations(nets))
                self.assertEqual(crossings, best, title)
            else:
                self.assertEqual(crossings, 0, title)

    def test_buttons_carry_designators(self):
        self.assertIn("SW1 SHIFT", sc.sheet_svg(5))
        self.assertIn("SW10 BAND+", sc.sheet_svg(5))

    def test_sheets_fit_a4(self):
        for k, (title, left, rights, wired) in enumerate(sc.sheets()):
            pts, lh, boxes = sc._place(left, rights)
            bottom = max([sc.TOP + lh] + [y + len(b["pins"]) * sc.PIN + 4 for b, y in boxes])
            self.assertLess(bottom, sc.H - 10, title)


if __name__ == "__main__":
    unittest.main()
