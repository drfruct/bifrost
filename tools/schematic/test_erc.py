"""Tests for the connectivity check: nets come from the drawing's geometry, not from what
the drawing code claims."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import erc  # noqa: E402
from sheet import Sheet  # noqa: E402


def one_pin(s, ref, at, side):
    """Module with a single pin X on the given side."""
    return s.module(ref, ref, at=at, **{side: ["X"]})["X"]


def pair(s, refs=("U1", "U2")):
    """U1.X on the left, U2.X on the right, same row; nothing joined yet."""
    a = one_pin(s, refs[0], (0, 0), "right")
    b = one_pin(s, refs[1], (30, 0), "left")
    return a, b


def has(problems, *words):
    return any(all(w in p for w in words) for p in problems)


class GeometryTest(unittest.TestCase):
    def test_wire_joins_pins(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X")})})
        self.assertEqual(erc.problems([s]), [])

    def test_crossing_without_dot_does_not_join(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        up = one_pin(s, "U4", (19, -10), "bottom")
        down = one_pin(s, "U5", (19, 10), "top")
        self.assertEqual(up.xy[0], down.xy[0])
        self.assertTrue(a.xy[0] < up.xy[0] < b.xy[0])
        s.wire(up.xy, down.xy)
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X")}),
                                           frozenset({("U4", "X"), ("U5", "X")})})
        self.assertEqual(erc.problems([s]), [])

    def test_t_junction_needs_dot(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        c = one_pin(s, "U3", (14, 10), "top")
        joint = (c.xy[0], a.xy[1])
        s.wire(c.xy, joint)
        self.assertTrue(has(erc.problems([s]), "T-стык без точки"))
        s.dot(joint)
        self.assertEqual(erc.problems([s]), [])
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X"), ("U3", "X")})})

    def test_two_nets_on_one_line_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        up = one_pin(s, "U4", (19, -10), "bottom")
        down = one_pin(s, "U5", (23, 10), "top")
        y = a.xy[1]
        s.wire(up.xy, (12, up.xy[1]), (12, y), (24, y), down.xy)
        self.assertTrue(has(erc.problems([s]), "наложение"))

    def test_labels_join_across_sheets(self):
        s1, s2 = Sheet(1, "a"), Sheet(2, "b")
        a1, b1 = pair(s1)
        a2, b2 = pair(s2, refs=("U6", "U7"))
        s1.noconnect(b1)
        s2.noconnect(b2)
        for s, a, other in ((s1, a1, 2), (s2, a2, 1)):
            end = (a.xy[0] + 2, a.xy[1])
            s.wire(a.xy, end)
            s.label(end, "SDA", sheet=other)
        self.assertEqual(erc.groups([s1, s2]), {frozenset({("U1", "X"), ("U6", "X")})})
        self.assertEqual(erc.problems([s1, s2]), [])

    def test_ground_symbols_join(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.ground(a.xy)
        s.ground(b.xy)
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X")})})
        self.assertEqual(erc.problems([s]), [])

    def test_supply_and_ground_do_not_join(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        c = one_pin(s, "U3", (0, 10), "right")
        s.ground(a.xy)
        s.ground(b.xy)
        s.supply(c.xy, "VDD")
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X")})})
        self.assertEqual(erc.problems([s]), [])   # a lone pin on a supply is connected

    def test_one_group_two_names_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        s.label(a.xy, "SDA")
        s.label(b.xy, "SCL")
        self.assertTrue(has(erc.problems([s]), "разные имена", "SCL", "SDA"))

    def test_dangling_pin_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        self.assertTrue(has(erc.problems([s]), "U1.X", "висит"))
        s.noconnect(a)
        s.noconnect(b)
        self.assertEqual(erc.problems([s]), [])

    def test_noconnect_on_wired_pin_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        s.noconnect(a)
        self.assertTrue(has(erc.problems([s]), "U1.X", "не подключено"))

    def test_label_on_nothing_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        s.label((50, 50), "SDA")
        self.assertTrue(has(erc.problems([s]), "SDA", "ни к чему не подключена"))

    def test_pin_on_a_passing_wire_needs_dot(self):
        """A wire drawn straight across a pin's end does not reach the pin without a dot."""
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        c = one_pin(s, "U3", (14, 3), "top")
        self.assertEqual(c.xy[1], a.xy[1])          # the pin's end sits on the wire
        self.assertTrue(a.xy[0] < c.xy[0] < b.xy[0])
        self.assertTrue(has(erc.problems([s]), "T-стык без точки"))
        s.dot(c.xy)
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("U2", "X"), ("U3", "X")})})

    def test_dangling_wire_end_is_a_problem(self):
        """A wire end touching nothing reads as a connection to whatever is drawn there."""
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        s.wire((a.xy[0] + 3, a.xy[1]), (a.xy[0] + 3, a.xy[1] + 5))   # T with a dot, loose lower end
        s.dot((a.xy[0] + 3, a.xy[1]))
        self.assertTrue(has(erc.problems([s]), "конец провода", "ни к чему не подключён"))

    def test_wire_onto_module_edge_is_a_problem(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, b.xy)
        s.noconnect(a)
        s.noconnect(b)
        s.wire((10, 1), (10, 6))       # ends on nothing in particular
        self.assertTrue(has(erc.problems([s]), "конец провода"))

    def test_offgrid_point_rejected(self):
        s = Sheet(1, "t")
        with self.assertRaises(ValueError):
            s.wire((0, 0), (0.30000000004, 0))

    def test_near_grid_float_accepted(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        s.wire(a.xy, (b.xy[0] + 1e-9, b.xy[1]))
        self.assertEqual(erc.problems([s]), [])

    def test_through_connector_joins_both_sides(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        j = s.connector("J5", "j", [("1", "1")], at=(14, -2))["1"]
        self.assertEqual(len(j.points), 2)
        (lx, ly), (rx, ry) = j.points
        s.wire(a.xy, (a.xy[0] + 2, a.xy[1]), (a.xy[0] + 2, ly), (lx, ly))
        s.wire((rx, ry), (b.xy[0] - 2, ry), (b.xy[0] - 2, b.xy[1]), b.xy)
        self.assertEqual(erc.groups([s]), {frozenset({("U1", "X"), ("J5", "1"), ("U2", "X")})})
        self.assertEqual(erc.problems([s]), [])

    def test_connector_key_is_not_connected(self):
        s = Sheet(1, "t")
        j = s.connector("J5", "j", [("1", "1"), ("2", "2")], at=(0, 0), key="2")
        s.ground(j["1"].points[0])
        self.assertIn(("J5", "2"), s.nc)
        self.assertEqual(erc.problems([s]), [])


class PageTest(unittest.TestCase):
    def test_page_is_a4_landscape(self):
        s = Sheet(1, "Проба")
        pair(s)
        svg = s.svg(3)
        self.assertIn('width="297mm"', svg)
        self.assertIn('height="210mm"', svg)
        self.assertIn("Лист 1 из 3", svg)
        self.assertIn("IEC 60617", svg)
        self.assertIn("Проба", svg)

    def test_bbox_follows_the_drawing(self):
        s = Sheet(1, "t")
        a, b = pair(s)
        x0, y0, x1, y1 = s.bbox_mm()
        self.assertLess(x0, x1)
        self.assertLess(y0, y1)
        self.assertGreaterEqual(x1 - x0, (b.xy[0] - a.xy[0]) * 2.54)

    def test_texts_recorded(self):
        s = Sheet(1, "t")
        pair(s)
        self.assertTrue(s.texts)
        for x0, y0, x1, y1 in s.texts:
            self.assertLess(x0, x1)
            self.assertLess(y0, y1)


if __name__ == "__main__":
    unittest.main()
