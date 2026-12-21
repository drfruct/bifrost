"""Tests for the reference netlist built from the main board PARTS and the harness."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reference  # noqa: E402


def group(pin):
    return next(g for g in reference.expected() if pin in g)


class ReferenceTest(unittest.TestCase):
    def test_known_nets(self):
        self.assertEqual(group(("R1", "1")), {("R1", "1"), ("J1", "8"), ("A2", "8")})
        self.assertEqual(group(("A1", "VDD_OUT")),
                         {("A1", "VDD_OUT"), ("U1", "VDD"), ("U2", "VDD"), ("J1", "6"), ("A2", "6")})
        self.assertEqual(group(("A1", "P0.20")),
                         {("A1", "P0.20"), ("J10", "SDA"), ("J11", "SDA"), ("U1", "SDA"), ("U2", "SDA")})
        self.assertEqual(group(("SW1", "1")), {("SW1", "1"), ("J2", "2"), ("U2", "P00")})
        self.assertEqual(group(("E3", "E")), {("E3", "E"), ("J5", "4"), ("U1", "P10")})
        self.assertEqual(group(("E2", "A")), {("E2", "A"), ("J4", "5"), ("U1", "P03")})
        self.assertEqual(group(("A1", "P0.13")),
                         {("A1", "P0.13"), ("A1", "P0.17"), ("J8", "3"), ("A3", "A")})
        self.assertEqual(group(("J9", "D+")), {("J9", "D+"), ("J12", "2"), ("A1", "D+")})
        gnd = group(("A1", "GND"))
        for pin in [("A3", "SHIELD"), ("J8", "5"), ("SW10", "2"), ("E4", "C"), ("E4", "D"),
                    ("A2", "9"), ("U2", "GND"), ("J9", "GND"), ("J12", "4"), ("J4", "1")]:
            self.assertIn(pin, gnd)
        self.assertEqual(group(("J9", "VBUS")),
                         {("J9", "VBUS"), ("J12", "1"), ("A1", "VBUS"), ("R1", "2"), ("J8", "1"),
                          ("A3", "VCC")})

    def test_not_connected(self):
        nc = reference.expected_nc()
        for pin in [("A1", "P0.09"), ("A1", "P0.10"), ("A1", "P0.29"), ("A1", "P0.31"),
                    ("U1", "P14"), ("U1", "P17"), ("U2", "P12"), ("U2", "P17"),
                    ("A2", "10"), ("A2", "13")]:
            self.assertIn(pin, nc)
        self.assertFalse(any(p in g for g in reference.expected() for p in nc))

    def test_folded_pins_do_not_appear(self):
        """Pins the schematic folds into one (GND_0, VDD_1, GND1, GND8) or never draws (the cut
        edge VBUS) do not show up under their PARTS names."""
        pins = set().union(*reference.expected()) | reference.expected_nc()
        for pin in [("U1", "GND_1"), ("U1", "VDD_0"), ("U2", "GND_0"), ("A1", "GND1"),
                    ("A1", "GND8"), ("D", "VBUS"), ("RL", "1"), ("J12", "VBUS")]:
            self.assertNotIn(pin, pins)

    def test_every_panel_device_present(self):
        refs = {r for g in reference.expected() for r, _ in g}
        for r in ["SW1", "SW10", "E1", "E4", "A2", "A3", "J9", "J10", "J11", "J12", "R1"]:
            self.assertIn(r, refs)


if __name__ == "__main__":
    unittest.main()
