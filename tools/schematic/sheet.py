"""One A4 landscape sheet of the IEC 60617 schematic, drawn with schemdraw.

Every primitive records its geometry (pins, wire segments, dots, labels, not-connected
marks, text boxes) so erc.py can rebuild the nets from the picture itself.

Coordinates are grid cells: integers, x to the right, y down, one cell = 2.54 mm. Grid
(0, 0) sits at ORIGIN_MM inside the drawing area; the area is 287 x 200 mm, placed 5 mm
from the page corner, as on the assembly sheets.

Geometry of the drawn parts (what tests and sheet layouts rely on):
- module box from (x, y) to (x + w, y + h); top and bottom pin names stand rotated inside
  the box in zones tz and bz cells deep (0 without such pins), so
  h = max(len(left), len(right), 1) + 1 + tz + bz; left pin i ends at
  (x - 2, y + 1 + tz + i), right pin i at (x + w + 2, y + 1 + tz + i), top pin j at
  (x + 1 + j, y - 2), bottom pin j at (x + 1 + j, y + h + 2);
- connector box from (x, y) to (x + w, y + n + 1); position i is a through pin with two
  ends, (x - 2, y + 1 + i) on the board side and (x + w + 2, y + 1 + i) on the far side.
"""

import math
import re
from dataclasses import dataclass

import schemdraw
import schemdraw.elements as elm
from schemdraw.segments import Segment, SegmentText

GRID_MM = 2.54
AREA_MM = (287.0, 200.0)
PAGE_MM = (297.0, 210.0)
AREA_AT_MM = (5.0, 5.0)              # area corner on the page
ORIGIN_MM = (8.0, 16.0)              # grid (0, 0) inside the area
TITLE_BOX = (187.0, 180.0, 287.0, 200.0)   # x0, y0, x1, y1 in area mm
PRODUCT = "Bifrost, пульт: схема электрическая принципиальная"
STANDARD = "IEC 60617"
DATE = "2026-12-20"
REVISION = "1"

PT = 7.2                             # schemdraw points per grid cell at 0.1 inch per unit
MM_PER_PT = 25.4 / 72
FONT_PT = 6.0                        # pin names, net labels
TITLE_PT = 8.0                       # part titles
PIN_PT = 5.0                         # pin letters drawn inside a symbol
NOTE_PT = 8.0                        # notes at the bottom: font-size 2.8 mm
FONT = "Helvetica"
NOTES_TOP_MM = 180.0                 # first note baseline in the area; notes go down 4 mm each
NOTE_STEP_MM = 4.0
CHAR_W = 0.55                        # average glyph width / font size, for text boxes
STUB = 2
LW = 1.0
SYMBOL_SCALE = 2.5                   # schemdraw ground and supply symbols are tiny at this scale
SUPPLY_TEXT = {"VDD": "+3,3 В", "VBUS": "+5 В"}

schemdraw.config(inches_per_unit=0.1, fontsize=FONT_PT, font=FONT, lw=LW, margin=0.5)
schemdraw.svgconfig.text = "text"
elm.style(elm.STYLE_IEC)


def grid(v) -> int:
    """A grid coordinate; anything off the grid is a drawing bug, not a rounding issue."""
    r = round(v)
    if abs(v - r) > 1e-6:
        raise ValueError(f"точка не на сетке: {v}")
    return int(r)


def gxy(p) -> tuple:
    return grid(p[0]), grid(p[1])


def _s(p):
    """Grid (y down) to schemdraw (y up)."""
    return (p[0], -p[1])


def _mm(x, y):
    """Grid to area millimetres."""
    return ORIGIN_MM[0] + x * GRID_MM, ORIGIN_MM[1] + y * GRID_MM


# Helvetica advance widths in em, rounded; anything not listed counts as a lowercase letter
_WIDE = set("ABCDEFGHKNOPQRSTUVXYZАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ+=")
_NARROW = set("ijlrtfI.,:;'|!()[]/-")


def text_width_mm(text, pt) -> float:
    em = sum(0.88 if c in "MWmwЖШЩЮмшщжю" else 0.70 if c in _WIDE else 0.28 if c == " "
             else 0.28 if c in _NARROW else 0.56 if c.isdigit() else 0.54 for c in text)
    return em * pt * MM_PER_PT


def _text_w(text, pt):
    return text_width_mm(text, pt)


@dataclass(frozen=True)
class Pin:
    ref: str
    name: str
    label: str
    points: tuple

    @property
    def xy(self):
        return self.points[0]


def _id_label(item):
    return (item, item) if isinstance(item, str) else item


def _zone(labels) -> int:
    """Cells taken inside a module box by rotated top or bottom pin names."""
    if not labels:
        return 0
    cell = CHAR_W * FONT_PT * MM_PER_PT / GRID_MM
    return math.ceil(max(len(_id_label(p)[1]) for p in labels) * cell + 0.6)


def first_row(top=()) -> int:
    """Row of a module's first side pin below its box top: lets a sheet line up a module
    with top pins against a connector."""
    return 1 + _zone(top)


class Sheet:
    def __init__(self, number: int, title: str):
        self.number = number
        self.title = title
        self.pins: list = []
        self.segments: list = []
        self.dots: set = set()
        self.labels: list = []
        self.nc: set = set()
        self.texts: list = []
        self.text_refs: list = []          # part each text belongs to, None for free text
        self.words: list = []              # the texts themselves, in drawing order
        self.symbol_boxes: list = []       # (ref, box in area mm) of schemdraw symbols
        self.notes: list = []
        self.drawing = schemdraw.Drawing(show=False)
        self._canvas = elm.Element()
        self.drawing.add(self._canvas.at((0, 0)).right())

    # ---- low level ------------------------------------------------------------------
    def _line(self, *pts, lw=LW, ls="-"):
        self._canvas.segments.append(Segment([_s(p) for p in pts], lw=lw, ls=ls))

    def _text(self, xy, text, pt=FONT_PT, halign="left", valign="center", rotation=0, ref=None):
        """Text at a grid point (floats allowed); its box goes to self.texts."""
        self._canvas.segments.append(SegmentText(_s(xy), text, align=(halign, valign),
                                                 rotation=rotation, fontsize=pt))
        self.text_refs.append(ref)
        self.words.append(text)
        w, h = _text_w(text, pt), pt * MM_PER_PT
        x, y = _mm(*xy)
        if rotation == 90:      # reads upwards: "right" ends at the point, "left" starts there
            y0 = {"left": y - w, "center": y - w / 2, "right": y}[halign]
            self.texts.append((x - h / 2, y0, x + h / 2, y0 + w))
            return
        x0 = {"left": x, "center": x - w / 2, "right": x - w}[halign]
        y0 = {"top": y, "center": y - h / 2, "bottom": y - h}[valign]
        self.texts.append((x0, y0, x0 + w, y0 + h))

    def _pin(self, ref, name, label, *points):
        pin = Pin(ref, name, label, tuple(gxy(p) for p in points))
        self.pins.append(pin)
        return pin

    # ---- parts ----------------------------------------------------------------------
    def module(self, ref, title, left=(), right=(), top=(), bottom=(), at=(0, 0), width=None) -> dict:
        x, y = gxy(at)
        left, right = [_id_label(p) for p in left], [_id_label(p) for p in right]
        top, bottom = [_id_label(p) for p in top], [_id_label(p) for p in bottom]
        cell = CHAR_W * FONT_PT * MM_PER_PT / GRID_MM
        tz, bz = _zone(top), _zone(bottom)
        h = max(len(left), len(right), 1) + 1 + tz + bz
        longest = (max((len(lb) for _, lb in left), default=0)
                   + max((len(lb) for _, lb in right), default=0))
        w = max(4, len(top) + 1, len(bottom) + 1, math.ceil(longest * cell + 1.5))
        if width:
            w = max(w, grid(width))
        self._line((x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y))
        pins = {}
        for i, (pid, lb) in enumerate(left):
            py = y + 1 + tz + i
            self._line((x - STUB, py), (x, py))
            self._text((x + 0.4, py), lb, ref=ref)
            pins[pid] = self._pin(ref, pid, lb, (x - STUB, py))
        for i, (pid, lb) in enumerate(right):
            py = y + 1 + tz + i
            self._line((x + w, py), (x + w + STUB, py))
            self._text((x + w - 0.4, py), lb, halign="right", ref=ref)
            pins[pid] = self._pin(ref, pid, lb, (x + w + STUB, py))
        for j, (pid, lb) in enumerate(top):
            px = x + 1 + j
            self._line((px, y - STUB), (px, y))
            self._text((px, y + 0.4), lb, rotation=90, halign="right", ref=ref)
            pins[pid] = self._pin(ref, pid, lb, (px, y - STUB))
        for j, (pid, lb) in enumerate(bottom):
            px = x + 1 + j
            self._line((px, y + h), (px, y + h + STUB))
            self._text((px, y + h - 0.4), lb, rotation=90, halign="left", ref=ref)
            pins[pid] = self._pin(ref, pid, lb, (px, y + h + STUB))
        ty = y - (STUB + 4.0 if top else 0.6)   # above the supply symbols on top pins
        self._text((x + w / 2, ty), title, pt=TITLE_PT, halign="center", valign="bottom", ref=ref)
        return pins

    def connector(self, ref, title, pins, at, key=None) -> dict:
        x, y = gxy(at)
        pins = [_id_label(p) for p in pins]
        cell = CHAR_W * FONT_PT * MM_PER_PT / GRID_MM
        w = max(2, math.ceil(max(len(lb) for _, lb in pins) * cell + 1))
        h = len(pins) + 1
        self._line((x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y))
        out = {}
        for i, (pid, lb) in enumerate(pins):
            py = y + 1 + i
            self._text((x + w / 2, py), lb, halign="center", ref=ref)
            if pid == key:
                self._text((x + w + 0.5, py), "ключ", ref=ref)
                self.nc.add((ref, pid))
            else:
                self._line((x - STUB, py), (x, py))
                self._line((x + w, py), (x + w + STUB, py))
            out[pid] = self._pin(ref, pid, lb, (x - STUB, py), (x + w + STUB, py))
        self._text((x + w / 2, y - 0.6), title, pt=TITLE_PT, halign="center", valign="bottom", ref=ref)
        return out

    def part(self, ref, element, pins: dict, at, label="", label_side="left", direction="right",
             label_at=None) -> dict:
        """Any schemdraw element, its origin at a grid point, drawn to the right or down;
        pins maps pin id to the element's anchor name. The label stands beside the symbol,
        left or right of it, level with its middle."""
        e = element.at(_s(gxy(at)))
        e = e.down() if direction == "down" else e.right()
        self.drawing.add(e)
        out = {}
        for pid, anchor in pins.items():
            p = e.absanchors[anchor]
            out[pid] = self._pin(ref, pid, pid, (p[0], -p[1]))
        bb = e.get_bbox(transform=True)
        self.symbol_boxes.append((ref, (*_mm(bb.xmin, -bb.ymax), *_mm(bb.xmax, -bb.ymin))))
        ox, oy = gxy(at)
        for pid, (dx, dy) in getattr(element, "pin_text", {}).items():
            self._text((ox + dx, oy - dy), pid, pt=PIN_PT, halign="center", ref=ref)
        if label and label_at:
            self._text(gxy(label_at), label, pt=TITLE_PT, ref=ref)
        elif label:
            ym = -(bb.ymin + bb.ymax) / 2
            if label_side == "left":
                self._text((bb.xmin - 0.4, ym), label, pt=TITLE_PT, halign="right", ref=ref)
            else:
                self._text((bb.xmax + 0.4, ym), label, pt=TITLE_PT, ref=ref)
        return out

    # ---- connections ----------------------------------------------------------------
    def wire(self, *points):
        pts = [gxy(p) for p in points]
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            if a[0] != b[0] and a[1] != b[1]:
                raise ValueError(f"провод не по сетке: {a} -> {b}")
            self.segments.append((a, b))
        self._line(*pts)

    def dot(self, xy):
        p = gxy(xy)
        self.dots.add(p)
        self.drawing.add(elm.Dot(radius=0.15).at(_s(p)))

    def label(self, xy, net, sheet=None, side="right"):
        p = gxy(xy)
        self.labels.append((p, net))
        text = f"{net} \u2192 {sheet}" if sheet else net
        if side == "right":
            self._text((p[0] + 0.3, p[1] - 0.45), text)
        elif side == "left":
            self._text((p[0] - 0.3, p[1] - 0.45), text, halign="right")
        else:   # above a vertical wire end
            self._text((p[0], p[1] - 0.5), text, halign="center", valign="bottom")

    def ground(self, xy, direction="down"):
        p = gxy(xy)
        self.labels.append((p, "GND"))
        lead = {"down": (0, 1), "left": (-1, 0), "right": (1, 0), "up": (0, 1)}[direction]
        end = (p[0] + lead[0], p[1] + lead[1])
        self._line(p, end)
        self.drawing.add(elm.Ground(lead=False).at(_s(end)).scale(SYMBOL_SCALE))

    def supply(self, xy, net, direction="up"):
        if net not in SUPPLY_TEXT:
            raise ValueError(f"нет символа питания для {net}")
        p = gxy(xy)
        self.labels.append((p, net))
        lead = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[direction]
        end = (p[0] + lead[0], p[1] + lead[1])
        self._line(p, end)
        sym = elm.Vdd(lead=False).at(_s(end)).scale(SYMBOL_SCALE)
        # the bar is horizontal in schemdraw's own frame: turn it only across a side lead
        if direction in ("left", "right"):
            sym = sym.theta(90)
            if direction == "left":
                self._text((end[0] - 0.7, end[1]), SUPPLY_TEXT[net], halign="right")
            else:
                self._text((end[0] + 0.7, end[1]), SUPPLY_TEXT[net])
        elif direction == "down":
            self._text((end[0], end[1] + 0.6), SUPPLY_TEXT[net], halign="center", valign="top")
        else:
            self._text((end[0], end[1] - 0.6), SUPPLY_TEXT[net], halign="center", valign="bottom")
        self.drawing.add(sym)

    def noconnect(self, pin: Pin):
        self.nc.add((pin.ref, pin.name))
        x, y = pin.xy
        d = 0.35
        self._line((x - d, y - d), (x + d, y + d))
        self._line((x - d, y + d), (x + d, y - d))

    def note(self, text):
        self.notes.append(text)
        k = len(self.notes) - 1
        if k > 4:
            raise ValueError("на листе не больше пяти примечаний")
        y = NOTES_TOP_MM + k * NOTE_STEP_MM
        self.texts.append((2.0, y - 2.5, 2.0 + _text_w(text, NOTE_PT), y))
        self.text_refs.append(None)
        self.words.append(text)

    # ---- output ---------------------------------------------------------------------
    def drawing_bbox_mm(self) -> tuple:
        """The schemdraw drawing alone, without the notes at the bottom."""
        bb = self.drawing.get_bbox()
        x0, y0 = _mm(bb.xmin, -bb.ymax)
        x1, y1 = _mm(bb.xmax, -bb.ymin)
        return x0, y0, x1, y1

    def bbox_mm(self) -> tuple:
        x0, y0, x1, y1 = self.drawing_bbox_mm()
        for tx0, ty0, tx1, ty1 in self.texts:
            x0, y0, x1, y1 = min(x0, tx0), min(y0, ty0), max(x1, tx1), max(y1, ty1)
        return x0, y0, x1, y1

    def svg(self, total: int) -> str:
        inner = self.drawing.get_imagedata("svg").decode()
        inner = re.sub(r"^<\?xml[^>]*>\s*", "", inner)
        m = re.search(r'viewBox="([-\d.e]+) ([-\d.e]+) ([-\d.e]+) ([-\d.e]+)"', inner)
        vx, vy, vw, vh = (float(v) for v in m.groups())
        ax, ay = AREA_AT_MM[0] + ORIGIN_MM[0], AREA_AT_MM[1] + ORIGIN_MM[1]
        open_tag = (f'<svg x="{ax + vx * MM_PER_PT:.3f}" y="{ay + vy * MM_PER_PT:.3f}" '
                    f'width="{vw * MM_PER_PT:.3f}" height="{vh * MM_PER_PT:.3f}" '
                    f'viewBox="{vx} {vy} {vw} {vh}" overflow="visible">')
        inner = re.sub(r"^<svg[^>]*>", open_tag, inner, count=1)
        W, H = PAGE_MM
        bx, by = AREA_AT_MM
        tx0, ty0, tx1, ty1 = TITLE_BOX
        tx0, tx1, ty0, ty1 = tx0 + bx, tx1 + bx, ty0 + by, ty1 + by
        row = (ty1 - ty0) / 3
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{W:g}mm" height="{H:g}mm" viewBox="0 0 {W:g} {H:g}">',
               f'<style>text{{font-family:{FONT},Arial,sans-serif;fill:#000}}</style>',
               f'<text x="{bx + 2:g}" y="{by + 6:g}" font-size="4">{self.title}</text>',
               inner]
        for k, text in enumerate(self.notes):
            y = by + NOTES_TOP_MM + k * NOTE_STEP_MM
            out.append(f'<text x="{bx + 2:g}" y="{y:g}" font-size="2.8">{text}</text>')
        out += [f'<rect x="{tx0:g}" y="{ty0:g}" width="{tx1 - tx0:g}" height="{ty1 - ty0:g}" '
                'fill="none" stroke="#000" stroke-width="0.5"/>',
                f'<line x1="{tx0:g}" y1="{ty0 + row:g}" x2="{tx1:g}" y2="{ty0 + row:g}" stroke="#000" stroke-width="0.25"/>',
                f'<line x1="{tx0:g}" y1="{ty0 + 2 * row:g}" x2="{tx1:g}" y2="{ty0 + 2 * row:g}" stroke="#000" stroke-width="0.25"/>',
                f'<text x="{tx0 + 2:g}" y="{ty0 + row - 2:g}" font-size="2.8">{PRODUCT}</text>',
                f'<text x="{tx0 + 2:g}" y="{ty0 + 2 * row - 2:g}" font-size="3.4" font-weight="bold">{self.title}</text>',
                f'<text x="{tx0 + 2:g}" y="{ty1 - 2:g}" font-size="2.8">Лист {self.number} из {total}'
                f' \u00b7 {STANDARD} \u00b7 {DATE} \u00b7 ревизия {REVISION}</text>',
                '</svg>']
        return "\n".join(out) + "\n"
