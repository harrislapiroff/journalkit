#!/usr/bin/env python3
"""Draw the signature-binding diagrams in docs/assets/diagrams/.

    .venv/bin/python tools/diagrams.py

Line drawings in a fixed orthographic view, so sheets, folds and stacks read
as objects. Page numbers come from ``journalkit.imposition.sheets``, the
function that imposes real booklets, so a diagram can't disagree with the
output. Rerun after changing the imposition and commit the SVGs.

Coordinates are 3D, in diagram units: x across a sheet (its fold at x = 0),
y along the fold, away from the viewer, and z up.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from journalkit.imposition import blanks, sheets  # noqa: E402

OUT = ROOT / "docs" / "assets" / "diagrams"

INK = "#231F20"
SOFT = "#8a8587"
ACCENT = "#c1121f"
PAPER = "#ffffff"
SHADE = "#f1eeeb"
FONT = "Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif"

W, D = 50, 66          # a page: width across the sheet, depth along the fold
# The camera: in front of the sheets, to the left and above, so the spine of
# a booklet lying cover up (its left side) faces the viewer.
AZIMUTH, ELEVATION = math.radians(26), math.radians(44)
_ca, _sa = math.cos(AZIMUTH), math.sin(AZIMUTH)
_ce, _se = math.cos(ELEVATION), math.sin(ELEVATION)
EX = (_ca, -_sa * _se)     # screen offset of one unit of x, y and z
EY = (-_sa, -_ca * _se)
EZ = (0.0, -_ce)
MARGIN = 18


def plus(*vectors):
    return tuple(sum(c) for c in zip(*vectors))


def times(v, k):
    return tuple(c * k for c in v)


class Drawing:
    def __init__(self, title: str):
        self.title = title
        self.items: list[str] = []
        self.origin = (0.0, 0.0)
        self.box = [math.inf, math.inf, -math.inf, -math.inf]

    # -- projection ------------------------------------------------------
    def at(self, x, y):
        """Put the 3D origin at screen point (x, y)."""
        self.origin = (x, y)

    def p(self, point):
        x, y, z = point
        ox, oy = self.origin
        return (ox + x * EX[0] + y * EY[0] + z * EZ[0],
                oy + x * EX[1] + y * EY[1] + z * EZ[1])

    def v(self, vector):
        x, y, z = vector
        return (x * EX[0] + y * EY[0] + z * EZ[0], x * EX[1] + y * EY[1] + z * EZ[1])

    def track(self, x, y):
        b = self.box
        b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)

    # -- primitives ------------------------------------------------------
    def add(self, item: str) -> None:
        self.items.append(item)

    def text(self, x, y, s, size=11, anchor="start", fill=SOFT, weight=400):
        width = len(s) * size * 0.56
        left = {"start": x, "middle": x - width / 2, "end": x - width}[anchor]
        self.track(left, y - size)
        self.track(left + width, y + 3)
        self.add('<text x="%.1f" y="%.1f" font-size="%g" text-anchor="%s" fill="%s" '
                 'font-weight="%d">%s</text>' % (x, y, size, anchor, fill, weight, s))

    def path(self, points3d, stroke=INK, width=1.3, dash=None, arrow=False, close=False,
             fill="none"):
        pts = [self.p(q) for q in points3d]
        for q in pts:
            self.track(*q)
        d = "M " + " L ".join("%.1f %.1f" % q for q in pts) + (" Z" if close else "")
        extra = ' stroke-dasharray="%s"' % dash if dash else ""
        extra += ' marker-end="url(#arrow)"' if arrow else ""
        self.add('<path d="%s" fill="%s" stroke="%s" stroke-width="%g" '
                 'stroke-linejoin="round" stroke-linecap="round"%s/>'
                 % (d, fill, stroke, width, extra))

    def line(self, a, b, **kw):
        self.path([a, b], **kw)

    def face(self, corners, fill=PAPER):
        self.path(corners, close=True, fill=fill)

    def arc(self, centre, u, v, radius, start, end, steps=24, **kw):
        """A circular arc in the plane of unit vectors ``u`` and ``v``."""
        points = []
        for i in range(steps + 1):
            t = math.radians(start + (end - start) * i / steps)
            points.append(plus(centre, times(u, radius * math.cos(t)),
                               times(v, radius * math.sin(t))))
        self.path(points, **kw)

    def arrow(self, a, b, bend=16):
        (x1, y1), (x2, y2) = a, b
        self.track(x1, y1)
        self.track(x2, y2)
        self.add('<path d="M %.1f %.1f Q %.1f %.1f %.1f %.1f" fill="none" stroke="%s" '
                 'stroke-width="1.3" marker-end="url(#arrow)"/>'
                 % (x1, y1, (x1 + x2) / 2, (y1 + y2) / 2 - bend, x2, y2, SOFT))

    def printed(self, centre, u, v, s, size=15):
        """``s`` printed on a surface: ``u`` along its baseline, ``v`` up.

        A surface seen from behind still shows its text reading forwards.
        """
        su, sv = self.v(u), self.v(v)
        if su[0] * -sv[1] - su[1] * -sv[0] < 0:
            su = (-su[0], -su[1])
        cx, cy = self.p(centre)
        self.add('<text transform="matrix(%.3f %.3f %.3f %.3f %.1f %.1f)" y="%.1f" '
                 'font-size="%g" text-anchor="middle" fill="%s" font-weight="600">%s</text>'
                 % (su[0], su[1], -sv[0], -sv[1], cx, cy, size * 0.36, size, INK, s))

    # -- objects ---------------------------------------------------------
    def sheet(self, left, right, z=0.0, numbers=True):
        """A sheet lying flat, its two pages either side of the fold."""
        self.face([(-W, 0, z), (W, 0, z), (W, D, z), (-W, D, z)])
        self.line((0, -4, z), (0, D + 4, z), stroke=ACCENT, dash="3 3")
        if numbers:
            for x, n in ((-W / 2, left), (W / 2, right)):
                self.printed((x, D / 2, z), (1, 0, 0), (0, 1, 0), number(n))

    def folding(self, left, right, angle, z=0.0):
        """A sheet folded into a V, ``angle`` degrees up from flat.

        ``left`` and ``right`` are the pages on its inner faces.
        """
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        for side, n in ((-1, left), (1, right)):
            tip = (side * W * c, 0, z + W * s)
            self.face([(0, 0, z), tip, plus(tip, (0, D, 0)), (0, D, z)])
            self.printed(plus((0, D / 2, z), times((side * c, 0, s), W / 2)),
                         (side * c, 0, s), (0, 1, 0), number(n))
        self.line((0, -4, z), (0, D + 4, z), stroke=ACCENT, dash="3 3")

    def booklet(self, z, thickness, folds=1, cover=None):
        """A closed booklet lying cover up, its spine (the folds) at x = 0."""
        t = thickness
        a, b = (0, 0, z), (W, 0, z)
        self.face([plus(a, (0, 0, t)), plus(b, (0, 0, t)), plus(b, (0, D, t)),
                   plus(a, (0, D, t))])                                     # cover
        self.face([a, b, plus(b, (0, 0, t)), plus(a, (0, 0, t))])           # fore edge… front
        self.face([a, plus(a, (0, 0, t)), plus(a, (0, D, t)), plus(a, (0, D, 0))],
                  fill=SHADE)                                               # spine
        for i in range(1, folds):
            zz = z + t * i / folds
            self.line((0, 0, zz), (0, D, zz), stroke=SOFT, width=0.7)
        if cover is not None:
            self.printed((W / 2, D / 2, z + t), (1, 0, 0), (0, 1, 0), cover)

    # -- output ----------------------------------------------------------
    def save(self, name: str) -> None:
        x0, y0, x1, y1 = self.box
        x0, y0, w, h = x0 - MARGIN, y0 - MARGIN, x1 - x0 + 2 * MARGIN, y1 - y0 + 2 * MARGIN
        head = ['<title>%s</title>' % self.title,
                '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" '
                'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                '<path d="M 0 0 L 8 4 L 0 8 z" fill="%s"/></marker></defs>' % SOFT,
                '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>'
                % (x0, y0, w, h, PAPER)]
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%.1f %.1f %.1f %.1f" '
               'width="%.0f" height="%.0f" font-family="%s">\n%s\n</svg>\n'
               % (x0, y0, w, h, w, h, FONT.replace('"', "'"), "\n".join(head + self.items)))
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text(svg)
        print("wrote %s" % (OUT / name).relative_to(ROOT))


def number(index):
    """A page index from imposition (0-based, None for a blank) as printed."""
    return "" if index is None else str(index + 1)


def caption(d, x, y, lines):
    for i, s in enumerate(lines):
        d.text(x, y + i * 15, s, size=11)


# ---------------------------------------------------------------- diagrams
def sheet_diagram():
    """One sheet: printed, folded, closed."""
    (front, back), = sheets(4)
    d = Drawing("One sheet carries four pages: printed, folded and closed")
    d.at(60, 140)
    d.sheet(front.left, front.right)
    caption(d, 0, 200, ["printed: pages 4 and 1", "on the front, 2 and 3 on the back"])
    d.at(300, 140)
    d.folding(back.left, back.right, 38)
    x, y = d.p((0, -4, 0))
    d.text(x - 6, y + 12, "fold", anchor="end", fill=ACCENT, size=11)
    caption(d, 245, 200, ["folded in half:", "2 and 3 face each other inside"])
    d.at(490, 140)
    d.booklet(0, 6, cover="1")
    caption(d, 480, 200, ["closed: page 1 is the cover;", "it reads 1, 2, 3, 4"])
    d.arrow((160, 60), (225, 60))
    d.arrow((390, 60), (455, 60))
    d.save("sheet.svg")


def signature_diagram():
    """Three sheets of a 12-page signature: printed, then folded and nested."""
    plan = sheets(12)
    d = Drawing("Three sheets fold and nest into a 12-page signature")
    rise = 70
    # left: the sheets as printed, fronts up, sheet 1 on top
    d.at(70, 300)
    for k in reversed(range(len(plan))):
        z = (len(plan) - 1 - k) * rise
        d.sheet(plan[k][0].left, plan[k][0].right, z=z)
        x, y = d.p((W, 0, z))
        d.text(x + 10, y + 4, "sheet %d" % (k + 1), size=11, fill=INK, weight=600)
    caption(d, 0, 345, ["printed, fronts up:", "each sheet carries two pages",
                        "from the start and two from the end"])
    # right: folded, the inner sheets lifted out of the outer ones
    d.at(390, 300)
    for k, (_, back) in enumerate(plan):
        d.folding(back.left, back.right, 34, z=k * rise)
        x, y = d.p((W * math.cos(math.radians(34)), 0, k * rise + W * math.sin(math.radians(34))))
        d.text(x + 10, y + 8, "sheet %d" % (k + 1), size=11, fill=INK, weight=600)
    d.line((0, -4, 0), (0, -4, (len(plan) - 1) * rise), stroke=SOFT, width=0.9, dash="2 3")
    caption(d, 330, 345, ["folded and dropped one inside the next:",
                          "6 and 7 meet at the centre,",
                          "and the signature reads 1 to 12"])
    d.arrow((215, 150), (285, 150))
    d.save("signature.svg")


def assembly_diagram():
    """The example journal: nine sheets, three signatures, one book."""
    count, per = 34, 4
    plan = sheets(count, per)
    groups = [plan[i:i + per] for i in range(0, len(plan), per)]
    spans, first = [], 1
    for group in groups:
        pages = [n for front, back in group
                 for n in (front.left, front.right, back.left, back.right) if n is not None]
        pad = len(group) * 4 - len(pages)
        last = max(pages) + 1
        spans.append("pages %d–%d" % (first, last) + (" + %d blank" % pad if pad else ""))
        first = last + 1
    d = Drawing("Printed sheets gathered into signatures, stacked and sewn")

    # left: the printed sheets in piles, signature 1 on top
    d.at(60, 330)
    z = 0.0
    for g in reversed(range(len(groups))):
        bottom = z
        for _ in groups[g]:
            d.sheet(None, None, z=z, numbers=False)
            z += 5
        x, y = d.p((W, 0, bottom))
        d.text(x + 12, y - 4, "signature %d" % (g + 1), fill=INK, weight=600)
        d.text(x + 12, y + 11, "%d sheet%s · %s" % (len(groups[g]),
                                                    "" if len(groups[g]) == 1 else "s",
                                                    spans[g]))
        z += 50
    caption(d, 0, 380, ["journal.pdf printed: %d sheets," % len(plan),
                        "gathered %d to a signature" % per])

    # right: each pile folded, the signatures stacked and sewn
    d.at(470, 330)
    z = 0.0
    levels = []
    for g in reversed(range(len(groups))):
        t = 12 + 7 * len(groups[g])
        d.booklet(z, t, folds=len(groups[g]), cover="1" if g == 0 else None)
        levels.append((g, z, z + t))
        z += t
    # the thread runs inside each fold, out at the head and tail, and on to
    # the next signature: on the spine it reads as one line, zigzagging up
    route = []
    for i, (g, lo, hi) in enumerate(levels):
        mid = (lo + hi) / 2
        ends = (6, D - 6) if i % 2 == 0 else (D - 6, 6)
        route += [(0, ends[0], mid), (0, ends[1], mid)]
    d.path(route, stroke=ACCENT, width=1.8, dash="5 3")
    for g, lo, hi in levels:
        x, y = d.p((W, 0, (lo + hi) / 2))
        d.text(x + 12, y + 4, "signature %d" % (g + 1), fill=INK)
    x, y = d.p((0, 0, levels[0][2] / 2))
    d.text(x - 10, y + 4, "thread", anchor="end", fill=ACCENT)
    caption(d, 410, 380, ["each pile folded, the signatures stacked", "and sewn through the folds"])
    d.arrow((300, 200), (370, 200))
    assert blanks(count, per) == 2
    d.save("assembly.svg")


def flip_diagram():
    """Which edge the printer turns over, and how the back is drawn for it."""
    (front, back), = sheets(4)
    d = Drawing("flip: short and flip: long")
    for i, (style, edge, long_edge) in enumerate((("flip: short", "short", False),
                                                 ("flip: long", "long", True))):
        x0 = i * 360
        d.text(x0, 10, style, size=13, fill=INK, weight=600)
        d.at(x0 + 70, 230)
        d.sheet(front.left, front.right)
        if long_edge:   # over the far long edge: about the x axis at y = D
            d.path([(-W, D, 0), (-W, D, D), (W, D, D), (W, D, 0)], stroke=SOFT,
                   width=1, dash="3 3")                     # the sheet, half turned
            d.line((-W - 10, D, 0), (W + 10, D, 0), stroke=ACCENT, width=3)
            d.arc((W * 0.5, D, 0), (0, -1, 0), (0, 0, 1), D, 8, 80, stroke=SOFT,
                  arrow=True)
        else:           # over the left short edge: about the y axis at x = -W
            d.path([(-W, 0, 0), (-W, 0, 2 * W), (-W, D, 2 * W), (-W, D, 0)], stroke=SOFT,
                   width=1, dash="3 3")                     # the sheet, half turned
            d.line((-W, -10, 0), (-W, D + 10, 0), stroke=ACCENT, width=3)
            d.arc((-W, D * 0.5, 0), (1, 0, 0), (0, 0, 1), 2 * W, 6, 82, stroke=SOFT,
                  arrow=True)
        caption(d, x0, 296, ["the printer turns each sheet", "over its %s edge" % edge])
        # the back, as journal.pdf draws it
        bx, by = x0 + 215, 150
        d.text(bx + 34, by - 14, "the back, in the PDF", anchor="middle")
        order = (back.right, back.left) if long_edge else (back.left, back.right)
        for j, n in enumerate(order):
            cx, cy = bx + j * 34 + 17, by + 23
            d.track(bx, by)
            d.track(bx + 68, by + 46)
            d.add('<rect x="%.1f" y="%.1f" width="34" height="46" fill="%s" stroke="%s" '
                  'stroke-width="1.3"/>' % (bx + j * 34, by, PAPER, INK))
            turn = ' transform="rotate(180 %.1f %.1f)"' % (cx, cy) if long_edge else ""
            d.add('<text x="%.1f" y="%.1f" font-size="15" text-anchor="middle" '
                  'font-weight="600" fill="%s"%s>%s</text>' % (cx, cy + 5, INK, turn, number(n)))
        d.add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.3" '
              'stroke-dasharray="3 3"/>' % (bx + 34, by - 4, bx + 34, by + 50, ACCENT))
        d.text(bx + 34, by + 68, "drawn upside down" if long_edge else "drawn upright",
               anchor="middle")
        d.text(bx + 34, by + 83, "so it prints the right way up", anchor="middle")
    d.save("flip.svg")


if __name__ == "__main__":
    sheet_diagram()
    signature_diagram()
    assembly_diagram()
    flip_diagram()
