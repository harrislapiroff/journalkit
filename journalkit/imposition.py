"""Imposition: arranging a booklet's pages on folded, double-sided sheets.

A *signature* is a stack of sheets folded in half together. Each sheet is
twice the page width and carries four pages, two on each side. Printed
double-sided in the order :func:`sheets` gives, stacked as they come off the
printer and folded, every signature reads in order; several signatures are
sewn together to make a thicker book.

Pages are counted in reading order throughout. Arrangement only decides
which page lands on which half of which side of which sheet.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .units import fmt

STYLES = ("sequential", "signatures")
FLIPS = ("short", "long")
BINDING_KEYS = ("style", "sheets_per_signature", "flip", "proof")


@dataclass(frozen=True)
class Binding:
    style: str = "sequential"
    sheets_per_signature: int | None = None
    flip: str = "short"
    proof: bool = False

    @classmethod
    def parse(cls, data, where: str) -> "Binding":
        if data is None:
            return cls()
        if not isinstance(data, dict):
            raise ValueError("%s: binding must be a mapping, not %r" % (where, data))
        unknown = sorted(set(data) - set(BINDING_KEYS))
        if unknown:
            raise ValueError("%s: binding: unknown key(s) %s (known: %s)"
                             % (where, ", ".join(map(str, unknown)), ", ".join(BINDING_KEYS)))
        style = data.get("style", "sequential")
        if style not in STYLES:
            raise ValueError("%s: binding: unknown style %r (known: %s)"
                             % (where, style, ", ".join(STYLES)))
        flip = data.get("flip", "short")
        if flip not in FLIPS:
            raise ValueError("%s: binding: unknown flip %r (known: %s)"
                             % (where, flip, ", ".join(FLIPS)))
        sheets = data.get("sheets_per_signature")
        if sheets is not None and (isinstance(sheets, bool) or not isinstance(sheets, int)
                                   or sheets < 1):
            raise ValueError("%s: binding: sheets_per_signature must be a positive integer, "
                             "not %r" % (where, sheets))
        proof = data.get("proof", False)
        if not isinstance(proof, bool):
            raise ValueError("%s: binding: proof must be true or false, not %r" % (where, proof))
        if style == "sequential":
            extra = sorted(set(data) & {"sheets_per_signature", "flip", "proof"})
            if extra:
                raise ValueError("%s: binding: %s only apply to style: signatures"
                                 % (where, ", ".join(extra)))
        return cls(style=style, sheets_per_signature=sheets, flip=flip, proof=proof)


@dataclass(frozen=True)
class Side:
    """One side of a sheet: 0-based page indices, ``None`` for a blank."""

    left: int | None
    right: int | None


def sheets(count: int, sheets_per_signature: int | None = None) -> list[tuple[Side, Side]]:
    """``(front, back)`` for every sheet, in printing order.

    ``count`` pages (reading order, 0-based) are split into signatures of
    ``4 * sheets_per_signature`` pages — one signature for all of them when
    it is ``None`` — and the last signature is padded with blanks to a
    multiple of four. In a signature of ``n`` pages, sheet ``k`` (from 1)
    carries ``n−2k+2 | 2k−1`` on its front and ``2k | n−2k+1`` on its back,
    counting the signature's pages from 1.
    """
    if count < 1:
        return []
    size = 4 * sheets_per_signature if sheets_per_signature else 4 * math.ceil(count / 4)
    out = []
    for start in range(0, count, size):
        n = 4 * math.ceil(min(size, count - start) / 4)

        def page(number: int) -> int | None:  # 1-based within the signature
            index = start + number - 1
            return index if index < count else None

        for k in range(1, n // 4 + 1):
            out.append((Side(page(n - 2 * k + 2), page(2 * k - 1)),
                        Side(page(2 * k), page(n - 2 * k + 1))))
    return out


def blanks(count: int, sheets_per_signature: int | None = None) -> int:
    """How many blank pages :func:`sheets` adds to ``count`` pages."""
    return 4 * len(sheets(count, sheets_per_signature)) - count


_ROOT = re.compile(r"<svg\b[^>]*>", re.S)
_ID = re.compile(r"""\bid=(["'])([^"']+)\1""")


def _prefix_ids(svg: str, prefix: str) -> str:
    """Give every id in ``svg`` a prefix, and every reference to one.

    Two pages on a sheet are one document, so an id both define (an icon's
    gradient, a module's clip path) would otherwise resolve to whichever
    comes first.
    """
    ids = {m.group(2) for m in _ID.finditer(svg)}
    if not ids:
        return svg
    names = "|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True))
    svg = re.sub(r"""\bid=(["'])(%s)\1""" % names,
                 lambda m: "id=%s%s%s%s" % (m.group(1), prefix, m.group(2), m.group(1)), svg)
    svg = re.sub(r"url\(\s*#(%s)\s*\)" % names, lambda m: "url(#%s%s)" % (prefix, m.group(1)), svg)
    return re.sub(r"""(href=["'])#(%s)(["'])""" % names,
                  lambda m: "%s#%s%s%s" % (m.group(1), prefix, m.group(2), m.group(3)), svg)
_DECLARATION = re.compile(r"<\?xml[^>]*\?>\s*")


def _nest(svg: str, x: float, width: float, height: float, prefix: str = "") -> str:
    """A page's SVG as an ``<svg>`` element placed at ``x`` on a sheet.

    The page's own root carries its size in ``mm``; nested, it must be in
    the sheet's user units (also millimetres), or it would be scaled.
    """
    svg = _DECLARATION.sub("", svg, count=1)
    if prefix:
        svg = _prefix_ids(svg, prefix)
    root = ('<svg xmlns="http://www.w3.org/2000/svg" x="%s" y="0" width="%s" height="%s" '
            'viewBox="0 0 %s %s">' % (fmt(x), fmt(width), fmt(height), fmt(width), fmt(height)))
    return _ROOT.sub(root, svg, count=1)


def sheet_side(side: Side, pages: list[str], width: float, height: float, *,
               turn: bool = False, background: str | None = "#ffffff",
               title: str | None = None) -> str:
    """One side of a sheet as a standalone SVG, ``2·width`` by ``height`` mm.

    ``pages`` are the rendered pages' SVG text in reading order; ``turn``
    rotates the side 180° for a printer that flips on the long edge.
    """
    sheet_w = 2 * width
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',
        '     width="%smm" height="%smm" viewBox="0 0 %s %s">'
        % (fmt(sheet_w), fmt(height), fmt(sheet_w), fmt(height)),
    ]
    if title:
        lines.append("  <title>%s</title>" % title.replace("&", "&amp;").replace("<", "&lt;"))
    if background:
        lines.append('  <rect x="0" y="0" width="%s" height="%s" fill="%s"/>'
                     % (fmt(sheet_w), fmt(height), background))
    if turn:
        lines.append('  <g transform="rotate(180 %s %s)">' % (fmt(width), fmt(height / 2)))
    for index, x in ((side.left, 0.0), (side.right, width)):
        if index is not None:
            lines.append(_nest(pages[index], x, width, height, prefix="p%d-" % (index + 1)))
    if turn:
        lines.append("  </g>")
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
