#!/usr/bin/env python3
"""Draw the signature-binding diagrams in docs/assets/diagrams/.

    .venv/bin/python tools/diagrams.py

Page numbers come from ``journalkit.imposition.sheets``, the function that
imposes real booklets, so a diagram can't disagree with the output. Rerun
after changing the imposition and commit the SVGs.
"""

from __future__ import annotations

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
SHADE = "#f1efed"
FONT = "Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif"

PW, PH = 34, 48  # a page, in diagram units


class Drawing:
    def __init__(self, width: float, height: float, title: str):
        self.width, self.height = width, height
        self.items = ['<title>%s</title>' % title,
                      '<rect width="%g" height="%g" rx="8" fill="%s"/>' % (width, height, PAPER)]

    def add(self, item: str) -> None:
        self.items.append(item)

    def text(self, x, y, s, size=11, anchor="middle", fill=INK, weight=400, rotate=None):
        transform = ' transform="rotate(%g %g %g)"' % (rotate, x, y) if rotate else ""
        self.add('<text x="%g" y="%g" font-size="%g" text-anchor="%s" fill="%s" '
                 'font-weight="%d"%s>%s</text>' % (x, y, size, anchor, fill, weight, transform, s))

    def line(self, x1, y1, x2, y2, stroke=INK, width=1.2, dash=None):
        dashes = ' stroke-dasharray="%s"' % dash if dash else ""
        self.add('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="%g"%s/>'
                 % (x1, y1, x2, y2, stroke, width, dashes))

    def page(self, x, y, number, *, upside_down=False, blank=False, w=PW, h=PH):
        """One page with its number at the foot, as a folio would sit."""
        self.add('<rect x="%g" y="%g" width="%g" height="%g" fill="%s" stroke="%s" '
                 'stroke-width="1.2"/>' % (x, y, w, h, SHADE if blank else PAPER, INK))
        label = "blank" if blank else str(number)
        size = 8 if blank else 13
        cx, cy = x + w / 2, y + h / 2 + size * 0.35
        self.text(cx, cy, label, size=size, fill=SOFT if blank else INK, weight=600,
                  rotate=180 if upside_down else None)
        if upside_down:  # rotate about the visual centre, not the baseline
            self.items[-1] = self.items[-1].replace(
                'rotate(180 %g %g)' % (cx, cy), 'rotate(180 %g %g)' % (cx, y + h / 2))

    def sheet(self, x, y, left, right, *, upside_down=False, w=PW, h=PH):
        """A sheet side: two pages and the fold between them."""
        if upside_down:
            left, right = right, left
        for i, number in enumerate((left, right)):
            self.page(x + i * w, y, None if number is None else number + 1,
                      upside_down=upside_down, blank=number is None, w=w, h=h)
        self.line(x + w, y - 4, x + w, y + h + 4, stroke=ACCENT, width=1.2, dash="3 2")

    def folded(self, cx, mid, count, gap, length, label=None):
        """A signature seen end on: ``count`` sheets folded and nested.

        The fold is at the left; the outermost sheet is the first.
        """
        for k in range(count):
            r = (count - k) * gap
            top, bottom = mid - r, mid + r
            self.add('<path d="M %g %g L %g %g A %g %g 0 0 0 %g %g L %g %g" fill="none" '
                     'stroke="%s" stroke-width="1.4" stroke-linecap="round"/>'
                     % (cx + length, top, cx, top, r, r, cx, bottom, cx + length, bottom, INK))

    def save(self, name: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %g %g" width="%g" '
               'height="%g" font-family="%s">\n%s\n</svg>\n'
               % (self.width, self.height, self.width, self.height, FONT.replace('"', "'"),
                  "\n".join(self.items)))
        (OUT / name).write_text(svg)
        print("wrote %s" % (OUT / name).relative_to(ROOT))


def sheet_diagram():
    """A page; a sheet's two sides; the four pages it carries."""
    d = Drawing(560, 150, "A page, and a sheet holding four pages")
    (front, back), = sheets(4)
    d.page(30, 40, "1")
    d.text(30 + PW / 2, 26, "a page", anchor="middle", fill=SOFT)
    for i, (side, label) in enumerate(((front, "sheet, front"), (back, "sheet, back"))):
        x = 140 + i * 130
        d.sheet(x, 40, side.left, side.right)
        d.text(x + PW, 26, label, fill=SOFT)
    d.text(140 + PW, 112, "fold", fill=ACCENT, size=10)
    # folded: one sheet, end on
    d.folded(420, 64, 1, 18, 90)
    for y, (outer, inner) in ((46, (1, 2)), (82, (3, 4))):
        d.text(518, y + 4, "%d · %d" % (outer, inner), anchor="start", size=11, weight=600)
    d.text(465, 26, "folded", fill=SOFT)
    d.text(280, 140, "Two pages a side, four a sheet. Folded, the sheet reads 1, 2, 3, 4.",
           size=10, fill=SOFT)
    d.save("sheet.svg")


def signature_diagram():
    """Three sheets imposed for one 12-page signature, then folded."""
    count = 12
    plan = sheets(count)
    d = Drawing(600, 40 + len(plan) * 66, "Three sheets folded into a 12-page signature")
    d.text(115, 26, "front", fill=SOFT)
    d.text(235, 26, "back", fill=SOFT)
    for k, (front, back) in enumerate(plan):
        y = 40 + k * 66
        d.text(20, y + PH / 2 + 4, "sheet %d" % (k + 1), anchor="start", fill=SOFT, size=10)
        d.sheet(81, y, front.left, front.right)
        d.sheet(201, y, back.left, back.right)
    # end-on: nested, outermost first
    mid = 40 + (len(plan) * 66 - 18) / 2
    gap = 22
    d.folded(400, mid, len(plan), gap, 110)
    d.text(455, 26, "folded and nested", fill=SOFT)
    for k in range(len(plan)):
        r = (len(plan) - k) * gap
        top, bottom = 2 * k + 1, count - 2 * k
        d.text(520, mid - r + 4, "%d · %d" % (top, top + 1), anchor="start", weight=600)
        d.text(520, mid + r + 4, "%d · %d" % (bottom - 1, bottom), anchor="start", weight=600)
    d.text(400 - len(plan) * gap - 6, mid + 4, "fold", anchor="end", fill=ACCENT, size=10)
    d.save("signature.svg")


def assembly_diagram():
    """The example journal: 34 pages, four sheets a signature."""
    count, per = 34, 4
    plan = sheets(count, per)
    groups = [plan[i:i + per] for i in range(0, len(plan), per)]
    d = Drawing(620, 330, "Printed sheets, gathered into signatures and sewn")

    # top: the PDF's sheets, grouped
    d.text(20, 28, "journal.pdf, printed double-sided: %d sheets" % len(plan),
           anchor="start", fill=SOFT)
    x = 20
    first = 1
    for g, group in enumerate(groups):
        x0 = x
        for front, _ in group:
            d.add('<rect x="%g" y="44" width="50" height="36" fill="%s" stroke="%s" '
                  'stroke-width="1.2"/>' % (x, PAPER, INK))
            d.line(x + 25, 40, x + 25, 84, stroke=ACCENT, dash="3 2")
            x += 57
        pages = [n for front, back in group
                 for n in (front.left, front.right, back.left, back.right) if n is not None]
        last = max(pages) + 1
        d.add('<path d="M %g 98 v 6 h %g v -6" fill="none" stroke="%s" stroke-width="1"/>'
              % (x0, x - 8 - x0, SOFT))
        pad = len(group) * 4 - len(pages)
        span = "pages %d–%d" % (first, last) + (" + %d blank" % pad if pad else "")
        d.text((x0 + x - 8) / 2, 120, "signature %d" % (g + 1), weight=600)
        d.text((x0 + x - 8) / 2, 134, span, size=10, fill=SOFT)
        first = last + 1
        x += 16

    # bottom: the signatures stacked and sewn through their folds
    d.text(20, 170, "folded, stacked in order and sewn through the folds",
           anchor="start", fill=SOFT)
    cx, gap = 120, 5
    y = 190
    stitches = []
    first = 1
    for g, group in enumerate(groups):
        r = len(group) * gap
        mid = y + r
        d.folded(cx, mid, len(group), gap, 300)
        stitches.append((cx - r, mid))
        pages = [n for front, back in group
                 for n in (front.left, front.right, back.left, back.right) if n is not None]
        last = max(pages) + 1
        pad = len(group) * 4 - len(pages)
        d.text(cx + 312, mid + 4, "signature %d · pages %d–%d" % (g + 1, first, last)
               + (" + %d blank" % pad if pad else ""), anchor="start", size=10)
        first = last + 1
        y += 2 * r + 12
    # the thread: in and out of each fold along the spine
    xs = min(x for x, _ in stitches) - 14
    path = "M %g %g" % (xs, stitches[0][1] - 18)
    for x, mid in stitches:
        path += " L %g %g L %g %g" % (xs, mid, x + 2, mid)
        path += " M %g %g" % (xs, mid)
    path += " L %g %g" % (xs, y - 4)
    d.add('<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-dasharray="4 3"/>'
          % (path, ACCENT))
    d.text(xs - 6, (190 + y) / 2, "thread", anchor="end", fill=ACCENT, size=10)
    assert blanks(count, per) == 2
    d.save("assembly.svg")


def flip_diagram():
    """How the back of a sheet is drawn for each printer setting."""
    (front, back), = sheets(4)
    d = Drawing(600, 190, "flip: short and flip: long")
    for i, (style, edge, turned) in enumerate((("flip: short", "short edge", False),
                                              ("flip: long", "long edge", True))):
        x = 20 + i * 300
        d.text(x, 26, style, anchor="start", weight=600)
        d.text(x + 34, 52, "front", fill=SOFT, size=10)
        d.sheet(x, 62, front.left, front.right)
        d.text(x + 34 + 150, 52, "back, as drawn", fill=SOFT, size=10)
        d.sheet(x + 150, 62, back.left, back.right, upside_down=turned)
        # the edge the printer turns the sheet over, on the front
        if turned:
            d.line(x - 2, 62, x + 2 * PW + 2, 62, stroke=ACCENT, width=3)
        else:
            d.line(x, 60, x, 62 + PH + 2, stroke=ACCENT, width=3)
        d.add('<path d="M %g %g q 40 -22 74 0" fill="none" stroke="%s" stroke-width="1.2" '
              'marker-end="url(#arrow)"/>' % (x + 76, 84, SOFT))
        d.text(x, 140, "printer turns the sheet", anchor="start", size=10, fill=SOFT)
        d.text(x, 154, "over its %s" % edge, anchor="start", size=10, fill=ACCENT)
        d.text(x, 172, "back drawn %s" % ("upside down" if turned else "upright"),
               anchor="start", size=10, fill=SOFT)
    d.items.insert(1, '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" '
                      'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                      '<path d="M 0 0 L 8 4 L 0 8 z" fill="%s"/></marker></defs>' % SOFT)
    d.save("flip.svg")


if __name__ == "__main__":
    sheet_diagram()
    signature_diagram()
    assembly_diagram()
    flip_diagram()
