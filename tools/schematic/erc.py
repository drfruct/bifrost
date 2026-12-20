"""Connectivity check of the schematic: rebuilds the nets from the sheets' geometry.

Rules (IEC 60617 drawing practice):
- a wire joins what its ends touch: other wire ends, pin ends, labels, supply symbols;
- an end, pin or label lying inside another wire joins it only with a dot there;
  without a dot it is a drawing error ("T-стык без точки");
- two wires crossing inside each other never join;
- a pin drawn with two ends (a through connector position) joins both sides;
- labels and supply symbols with the same name join across all sheets;
- the same pin drawn on several sheets is one pin.
"""


class _Union:
    def __init__(self):
        self.parent = {}

    def find(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def _inside(p, seg):
    """p strictly between the ends of an orthogonal segment."""
    (ax, ay), (bx, by) = seg
    if ax == bx == p[0]:
        return min(ay, by) < p[1] < max(ay, by)
    if ay == by == p[1]:
        return min(ax, bx) < p[0] < max(ax, bx)
    return False


def _overlap(s, t):
    """Collinear orthogonal segments sharing more than a point."""
    (ax, ay), (bx, by) = s
    (cx, cy), (dx, dy) = t
    if ax == bx == cx == dx:
        lo, hi = max(min(ay, by), min(cy, dy)), min(max(ay, by), max(cy, dy))
        return hi > lo
    if ay == by == cy == dy:
        lo, hi = max(min(ax, bx), min(cx, dx)), min(max(ax, bx), max(cx, dx))
        return hi > lo
    return False


def _build(sheets):
    u = _Union()
    problems = []
    for s in sheets:
        n = s.number
        node = lambda p: (n, p)  # noqa: E731
        for a, b in s.segments:
            u.union(node(a), node(b))
        points = {p for seg in s.segments for p in seg}
        points |= {p for pin in s.pins for p in pin.points if (pin.ref, pin.name) not in s.nc}
        points |= {p for p, _ in s.labels}
        points |= s.dots
        reported = set()
        for p in sorted(points):
            for seg in s.segments:
                if _inside(p, seg):
                    if p in s.dots:
                        u.union(node(p), node(seg[0]))
                    elif p not in reported:
                        reported.add(p)
                        problems.append(f"лист {n}: T-стык без точки в {p}")
        for pin in s.pins:
            for p in pin.points:
                u.union(("pin", pin.ref, pin.name), node(p))
        for p, name in s.labels:
            u.union(("net", name), node(p))
    return u, problems


def groups(sheets) -> set:
    """Sets of connected pins (ref, id); pins left alone are not listed."""
    u, _ = _build(sheets)
    by_root = {}
    for s in sheets:
        for pin in s.pins:
            if (pin.ref, pin.name) in s.nc:
                continue
            by_root.setdefault(u.find(("pin", pin.ref, pin.name)), set()).add((pin.ref, pin.name))
    return {frozenset(g) for g in by_root.values() if len(g) >= 2}


def problems(sheets) -> list:
    u, out = _build(sheets)
    names, members = {}, {}
    for s in sheets:
        for p, name in s.labels:
            names.setdefault(u.find((s.number, p)), set()).add(name)
        for pin in s.pins:
            if (pin.ref, pin.name) not in s.nc:
                members.setdefault(u.find(("pin", pin.ref, pin.name)), set()).add((pin.ref, pin.name))
    for root, ns in names.items():
        if len(ns) > 1:
            out.append("в одной цепи разные имена: " + ", ".join(sorted(ns)))
    for s in sheets:
        n = s.number
        for i, a in enumerate(s.segments):
            for b in s.segments[i + 1:]:
                if _overlap(a, b) and u.find((n, a[0])) != u.find((n, b[0])):
                    out.append(f"лист {n}: наложение проводов разных цепей {a} и {b}")
        touch = {p for seg in s.segments for p in seg} | {p for pin in s.pins for p in pin.points}
        ends = {}
        for seg in s.segments:
            for p in seg:
                ends[p] = ends.get(p, 0) + 1
        anchored = {p for pin in s.pins for p in pin.points} | {p for p, _ in s.labels}
        for p, count in sorted(ends.items()):
            if count == 1 and p not in anchored and not (
                    p in s.dots and any(_inside(p, seg) for seg in s.segments)):
                if not any(_inside(p, seg) for seg in s.segments):   # T without dot is reported above
                    out.append(f"лист {n}: конец провода в {p} ни к чему не подключён")
        for p, name in s.labels:
            if p not in touch and not any(_inside(p, seg) for seg in s.segments):
                out.append(f"лист {n}: метка {name} в {p} ни к чему не подключена")
        for pin in s.pins:
            key = (pin.ref, pin.name)
            root = u.find(("pin", pin.ref, pin.name))
            joined = len(members.get(root, ())) >= 2 or root in names
            if key in s.nc:
                wired = any(p in touch_wires(s) for p in pin.points) or joined
                if wired:
                    out.append(f"лист {n}: вывод {pin.ref}.{pin.name} помечен «не подключено», но подключён")
            elif not joined:
                out.append(f"лист {n}: вывод {pin.ref}.{pin.name} висит")
    return out


def touch_wires(s) -> set:
    """Points where a wire or a label ends on this sheet."""
    return {p for seg in s.segments for p in seg} | {p for p, _ in s.labels}
