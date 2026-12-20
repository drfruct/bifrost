"""IEC 60617 symbols schemdraw does not draw in IEC style: push button and the EC11 encoder.

Coordinates are grid cells in schemdraw's frame (y up); every pin anchor sits on a grid
node, so a symbol placed at a grid point keeps its pins on the grid.
"""

from schemdraw.elements import Element
from schemdraw.segments import Segment, SegmentCircle

GAP = 1.5                     # open contact: cells between the two terminal leads
BLADE = (-0.7, 1.4)           # blade from the lower contact up and left
LINK_LS = "--"
OUTLINE_LW = 0.6


def _make_contact(el, x, top, bottom, lead=1.5):
    """Make contact (IEC 60617 S00227) on a vertical line at x: terminal leads from top
    down by `lead` and from the gap's lower end down to bottom, the open blade in the gap.
    Returns the blade's middle, where an operator link attaches."""
    low = top - lead - GAP
    el.segments.append(Segment([(x, top), (x, top - lead)]))
    el.segments.append(Segment([(x, low), (x, bottom)]))
    tip = (x + BLADE[0], low + BLADE[1])
    el.segments.append(Segment([(x, low), tip]))
    return (x + BLADE[0] / 2, low + BLADE[1] / 2)


def _push(el, mid, x_head, side):
    """Push operator: dashed link from the blade to a bracket head at x_head."""
    el.segments.append(Segment([mid, (x_head, mid[1])], ls=LINK_LS))
    s = 0.25 * side
    el.segments.append(Segment([(x_head + s, mid[1] + 0.45), (x_head, mid[1] + 0.45),
                                (x_head, mid[1] - 0.45), (x_head + s, mid[1] - 0.45)]))


class Button(Element):
    """Push button, make contact with a push operator (S00227 + S00254), drawn vertically:
    anchors "top" and "bottom", four cells apart, the operator on the left."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        mid = _make_contact(self, 0, 0, -4)
        _push(self, mid, -1.6, 1)
        self.anchors["top"] = (0, 0)
        self.anchors["bottom"] = (0, -4)


def _make_contact_h(el, y, left, right, lead=1.5):
    """Horizontal make contact on row y: leads from left to left + lead and from the gap's
    right end to right, the open blade rising from the left lead. Returns the blade's middle."""
    hinge = left + lead
    el.segments.append(Segment([(left, y), (hinge, y)]))
    el.segments.append(Segment([(hinge + GAP, y), (right, y)]))
    tip = (hinge + GAP - 0.1, y + 0.7)
    el.segments.append(Segment([(hinge, y), tip]))
    return ((hinge + tip[0]) / 2, (y + tip[1]) / 2)


class Encoder(Element):
    """EC11 incremental encoder with push switch, drawn horizontally: make contacts A-C and
    B-C on one shaft (a dashed link up to the rotary operator), the push switch E-D below
    them, all in a dashed outline. Signals on the left, two cells apart: A at the origin,
    B and E two and four cells lower; on the right, six cells across, common C one cell
    lower than A and switch D level with E."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        ma = _make_contact_h(self, 0, 0, 5)
        mb = _make_contact_h(self, -2, 0, 5)
        self.segments.append(Segment([(5, 0), (5, -2)]))
        self.segments.append(Segment([(5, -1), (6, -1)]))
        self.segments.append(SegmentCircle((5, -1), 0.12, fill=True))
        self.segments.append(Segment([(ma[0], 1.2), mb], ls=LINK_LS))
        self.segments.append(Segment([(ma[0] - 0.45, 1.2), (ma[0] + 0.45, 1.2)]))   # rotary operator
        me = _make_contact_h(self, -4, 0, 6)
        self.segments.append(Segment([me, (me[0], -4.9)], ls=LINK_LS))
        self.segments.append(Segment([(me[0] - 0.3, -4.65), (me[0] - 0.3, -4.9), (me[0] + 0.3, -4.9),
                                      (me[0] + 0.3, -4.65)]))
        self.segments.append(Segment([(0.9, 1.6), (5.5, 1.6), (5.5, -5.3), (0.9, -5.3), (0.9, 1.6)],
                                     ls=LINK_LS, lw=OUTLINE_LW))
        for name, xy in {"A": (0, 0), "B": (0, -2), "E": (0, -4), "C": (6, -1), "D": (6, -4)}.items():
            self.anchors[name] = xy
        # pin letters of the EC11, above each terminal lead (offsets in this element's frame)
        self.pin_text = {"A": (0.4, 0.45), "B": (0.4, -1.55), "E": (0.4, -3.55),
                         "C": (6.0, -0.55), "D": (6.0, -3.55)}
