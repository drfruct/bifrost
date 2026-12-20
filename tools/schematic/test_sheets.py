"""Tests for the schematic sheets: the drawing against the reference netlist, page fit,
text overlaps and the output files."""

import itertools
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import erc  # noqa: E402
import reference  # noqa: E402
import schematic  # noqa: E402
import sheet  # noqa: E402
import symbols  # noqa: E402

SHEETS = schematic.sheets()


def _cross(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class SheetsTest(unittest.TestCase):
    def test_no_problems(self):
        self.assertEqual(erc.problems(SHEETS), [])

    def test_no_extra_connections(self):
        exp = reference.expected()
        for g in erc.groups(SHEETS):
            self.assertTrue(any(g <= e for e in exp), sorted(g))
        for s in SHEETS:
            self.assertLessEqual(s.nc, reference.expected_nc(), s.title)

    def test_fits_a4(self):
        for s in SHEETS:
            x0, y0, x1, y1 = s.bbox_mm()
            self.assertTrue(0 <= x0 and 0 <= y0 and x1 <= sheet.AREA_MM[0] and y1 <= sheet.AREA_MM[1],
                            (s.title, s.bbox_mm()))
            self.assertFalse(_cross(s.drawing_bbox_mm(), sheet.TITLE_BOX), s.title)
            for box in s.texts:
                self.assertFalse(_cross(box, sheet.TITLE_BOX), (s.title, box))

    def test_texts_do_not_overlap(self):
        for s in SHEETS:
            for a, b in itertools.combinations(s.texts, 2):
                self.assertFalse(_cross(a, b), (s.title, a, b))

    def test_display_and_optics_sheets(self):
        titles = [s.title for s in SHEETS]
        self.assertEqual(titles[1:3], ["Экран", "Оптика (VFO)"])
        self.assertLessEqual({"A1", "J1", "A2", "R1"}, {p.ref for p in SHEETS[1].pins})
        self.assertLessEqual({"A1", "J8", "A3"}, {p.ref for p in SHEETS[2].pins})

    def test_complete(self):
        """Every connection of the controller is on the schematic, and nothing else."""
        self.assertEqual(len(SHEETS), 5)
        self.assertEqual(erc.groups(SHEETS), reference.expected())
        self.assertEqual(set().union(*(s.nc for s in SHEETS)), reference.expected_nc())

    def test_texts_clear_of_symbols(self):
        """A label at least half a millimetre away from any other part's symbol."""
        m = 0.5
        for s in SHEETS:
            for (ref, box) in s.symbol_boxes:
                grown = (box[0] - m, box[1] - m, box[2] + m, box[3] + m)
                for owner, t in zip(s.text_refs, s.texts):
                    if owner != ref:
                        self.assertFalse(_cross(t, grown), (s.title, ref, owner, t, box))

    def test_crossings_only_where_unavoidable(self):
        """Sheet 1: every I2C line branches to two modules, three crossings cannot be
        avoided. Everywhere else none."""
        allowed = {1: 3}
        for s in SHEETS:
            n = 0
            for a, b in itertools.combinations(s.segments, 2):
                (h, v) = (a, b) if a[0][1] == a[1][1] else (b, a)
                if h[0][1] != h[1][1] or v[0][0] != v[1][0]:
                    continue
                y, x = h[0][1], v[0][0]
                if (min(h[0][0], h[1][0]) < x < max(h[0][0], h[1][0])
                        and min(v[0][1], v[1][1]) < y < max(v[0][1], v[1][1])):
                    n += 1
            self.assertEqual(n, allowed.get(s.number, 0), s.title)

    def test_encoder_pins_lettered(self):
        """Which EC11 leg is which: the pin letters stand at every encoder."""
        words = SHEETS[3].words
        for letter in "ABCDE":
            self.assertEqual(words.count(letter), 4, letter)

    def test_main_removes_stale_sheets(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "sheet-9.svg"), "w").close()
            self.assertEqual(schematic.main(["x", d]), 0)
            names = sorted(f for f in os.listdir(d) if f.startswith("sheet-"))
            self.assertEqual(names, [f"sheet-{k}.svg" for k in range(1, len(SHEETS) + 1)])
            with open(os.path.join(d, "sheet-1.svg"), encoding="utf-8") as f:
                self.assertIn(f"Лист 1 из {len(SHEETS)}", f.read())


class TextWidthTest(unittest.TestCase):
    def test_uppercase_width_not_underestimated(self):
        """Helvetica capitals are wider than the average glyph: "SW8 MODE+" at 8 pt is
        about 16.9 mm."""
        self.assertGreaterEqual(sheet.text_width_mm("SW8 MODE+", 8), 16.0)
        self.assertLess(sheet.text_width_mm("ключ", 6), 9.0)


class SymbolsTest(unittest.TestCase):
    def test_button_pins_on_grid(self):
        s = sheet.Sheet(1, "t")
        pins = s.part("SW1", symbols.Button(), {"2": "top", "1": "bottom"}, at=(10, 10), label="SW1 SHIFT")
        self.assertEqual(pins["2"].xy, (10, 10))
        self.assertEqual(pins["1"].xy, (10, 14))

    def test_encoder_pins_on_grid(self):
        s = sheet.Sheet(1, "t")
        pins = s.part("E1", symbols.Encoder(), {k: k for k in "ABCDE"}, at=(10, 10), label="E1")
        self.assertEqual({k: p.xy for k, p in pins.items()},
                         {"A": (10, 10), "B": (10, 12), "E": (10, 14), "C": (16, 11), "D": (16, 14)})


if __name__ == "__main__":
    unittest.main()
