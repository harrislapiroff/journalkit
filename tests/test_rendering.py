"""The dot lattice, label clearance, and text drawn from the font file."""

import re

from journalkit import fontmetrics, spec
from journalkit.geometry import Rect
from journalkit.modules import build
from journalkit.render import Renderer
from journalkit.svg import Canvas
from journalkit.units import mm
from support import EXAMPLE, close


# -------------------------------------------------------------------------- dots
def test_dots_are_page_anchored_and_strictly_inside(ctx):
    """@relation(JK-DOC-032, JK-REN-010, scope=function)"""
    top = list(ctx.dot_points(Rect(25, 142.5, 75, 20)))
    assert (30.0, 147.5) in [(round(x, 3), round(y, 3)) for x, y in top]
    # Nothing on the boundary: 25 and 100 are lattice columns, 142.5/162.5 rows.
    assert all(25 < x < 100 and 142.5 < y < 162.5 for x, y in top)

    # Two unrelated modules must sample the same lattice.
    other = list(ctx.dot_points(Rect(25, 25, 75, 22.5)))
    xs_a = {round(x, 3) for x, _ in top}
    xs_b = {round(x, 3) for x, _ in other}
    assert xs_a == xs_b
    assert all(close(y % 5, 2.5) for _, y in top + other)


def test_dot_spacing_override_per_module(ctx):
    """@relation(JK-REN-011, scope=function)"""
    fine = list(ctx.dot_points(Rect(25, 25, 10, 10), spacing=2.5))
    coarse = list(ctx.dot_points(Rect(25, 25, 10, 10)))
    assert len(fine) > len(coarse)


# -------------------------------------------------------------------------- label clearance
def test_dots_keep_clear_of_a_label(ctx):
    """A dot must never land in the ink of the label above it.

    @relation(JK-REN-012, scope=function)
    """
    # A box whose first lattice row (y=27.5) falls inside the label's cap band.
    # State the mode explicitly: the document's own theme may choose either.
    module = build({"type": "box", "label": "NOTES/REFLECTION", "dots": True,
                    "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    rect = Rect(25, 25, 75, 22.5)

    band = module.label_band(rect)
    assert band is not None
    baseline = rect.y + ctx.theme.mm("label.dy")
    assert band.y < baseline - module.cap_height("label") + 1e-9, "band must cover the cap"
    assert band.bottom > baseline, "band must cover the baseline"

    rows = {round(y, 2) for _, y in ctx.dot_points(rect)}
    kept = {round(y, 2) for _, y in ctx.dot_points(rect, exclude=[band])}
    assert 27.5 in rows and 27.5 not in kept, "the colliding row should be dropped"
    assert kept == {32.5, 37.5, 42.5}, "every other row must survive untouched"


def test_label_clearance_does_not_over_reach(ctx):
    """A label that already clears the first dot row must cost no dots.

    @relation(JK-REN-012, scope=function)
    """
    module = build({"type": "box", "label": "GRATITUDE", "dots": True,
                    "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    rect = Rect(25, 142.5, 75, 20)
    band = module.label_band(rect)
    rows = {round(y, 2) for _, y in ctx.dot_points(rect)}
    kept = {round(y, 2) for _, y in ctx.dot_points(rect, exclude=[band])}
    assert rows == kept == {147.5, 152.5, 157.5}


def test_unlabelled_module_reserves_nothing(ctx):
    """@relation(JK-REN-012, scope=function)"""
    module = build({"type": "box", "dots": True,
                    "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    assert module.label_band(Rect(25, 25, 75, 22.5)) is None


def test_label_clearance_modes(ctx):
    """@relation(JK-REN-012, scope=function)"""
    rect = Rect(25, 25, 75, 22.5)

    wide = build({"type": "box", "label": "MOOD", "dots": True,
                  "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    narrow = build({"type": "box", "label": "MOOD", "dots": True,
                    "theme": {"dots": {"reserve_label": "text"}}}, ctx)
    off = build({"type": "box", "label": "MOOD", "dots": True,
                 "theme": {"dots": {"reserve_label": "none"}}}, ctx)

    assert close(wide.label_band(rect).w, rect.w), "band spans the module"
    assert narrow.label_band(rect).w < rect.w, "text mode is narrower"
    assert off.label_band(rect) is None

    # Only the horizontal extent differs; both clear the same line.
    assert close(wide.label_band(rect).y, narrow.label_band(rect).y)
    # Text mode must still be wide enough to cover the drawn glyphs.  MOOD is
    # the case a character-count estimate gets wrong: measured ink is 9.34mm
    # but 4 chars x 0.75em is only 8.47mm, so an estimate would under-reserve.
    assert narrow.label_band(rect).w > 9.34


# -------------------------------------------------------------------------- fonts
def test_bundled_font_is_found_first():
    """The default family resolves to the copy inside the package, wherever
    the build runs and whatever else is installed.

    @relation(JK-REN-022, scope=function)
    """
    for weight in (400, 500, 700):
        metrics = fontmetrics.load("Montserrat", weight)
        assert metrics is not None
        assert fontmetrics.BUNDLED_FONTS in metrics.path.parents, metrics.path
        assert metrics.has_outlines


def test_text_is_drawn_as_outlines():
    """No <text> in the output: the page depends on no installed font.

    @relation(JK-REN-020, scope=function)
    """
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    pages = Renderer(document).render_all()
    for _, svg in pages:
        assert "<text" not in svg
        assert "<path" in svg

    metrics = fontmetrics.load("Montserrat", 500)
    size = mm("8pt")
    d = metrics.outline("MOOD", size)
    assert d.startswith("M") and "Q" in d and d.count("Z") >= 4, "four closed glyph contours at least"
    # Anchors shift the whole run: an end-anchored path ends at the origin.
    xs = [float(v) for v in re.findall(r"[ML](-?[\d.]+) ", metrics.outline("MOOD", size, anchor="end"))]
    assert max(xs) <= 0.05 and min(xs) < -8
    # Advance width is unchanged by outlining.
    assert close(metrics.text_width("MOOD", size), 9.5, 0.3)


def test_outline_can_be_switched_off(ctx):
    """@relation(JK-REN-021, scope=function)"""
    module = build({"type": "text", "text": "HELLO", "theme": {"font": {"outline": False}}}, ctx)
    canvas = Canvas(100, 100)
    module.draw(canvas, Rect(0, 0, 50, 5))
    svg = canvas.to_svg()
    assert "<text" in svg and "Montserrat" in svg


def test_font_metrics_are_read_from_the_font():
    """@relation(JK-REN-023, scope=function)"""
    metrics = fontmetrics.load("Montserrat", 500)
    assert metrics is not None, "bundled, so always present"
    assert metrics.units_per_em == 1000
    # Montserrat's published cap height, from the OS/2 table.
    assert close(metrics.cap_ratio, 0.7, 0.001)

    size = mm("8pt")
    # Measured from Inkscape's rendered ink, which excludes side bearings, so
    # the advance width must be a little wider than each of these.
    for text, ink in [("DATE", 7.36), ("MOOD", 9.34),
                      ("NOTES/REFLECTION", 28.85), ("GRATITUDE", 16.51)]:
        width = metrics.text_width(text, size)
        assert width > ink, "%s: advance %.2f must cover ink %.2f" % (text, width, ink)
        assert width < ink + 1.5, "%s: advance %.2f is far too generous" % (text, width)


def test_unknown_font_falls_back_without_raising(ctx):
    """@relation(JK-REN-024, scope=function)"""
    assert fontmetrics.load("NoSuchFamilyXYZ", 400) is None

    module = build({"type": "box", "label": "MOOD", "dots": True,
                    "theme": {"font": {"family": "NoSuchFamilyXYZ"},
                              "dots": {"reserve_label": "text"}}}, ctx)
    band = module.label_band(Rect(25, 25, 75, 22.5))
    assert band is not None and band.w > 0, "must still reserve something"
    assert close(module.cap_ratio("label"), 0.7), "falls back to the default ratio"
