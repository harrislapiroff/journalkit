"""Landscape pages: content turned a quarter turn, the sheet left alone."""

import re

import pytest

from journalkit import spec
from journalkit.checks import check_grid
from journalkit.render import Frame, Renderer
from support import close, write_document


@pytest.fixture
def landscape_document(tmp_path):
    """Load a one-page landscape document, on the side given."""
    def load(side="right"):
        return spec.load(write_document("""
document: land
page: {size: [105, 170], margins: {top: 2, bottom: 8, inner: 16, outer: 5}}
grid: {module: 2, dots: {spacing: 4, origin: [0, 2]}}
decorations: [{type: rule, edge: inner, offset: 4}]
templates:
  cal:
    side: %s
    orientation: landscape
    content: [{type: box, height: fill, dots: true}]
""" % side, tmp_path, "%s.yaml" % side))
    return load


def test_frame_round_trips_and_puts_the_binding_at_the_bottom():
    """@relation(JK-DOC-041, scope=function)"""
    for side, binding_x in (("right", 0.0), ("left", 105.0)):
        frame = Frame.for_page(105, 170, side, "landscape")
        width, height = frame.size
        assert (width, height) == (170, 105)
        for u, v in ((0, 0), (12.5, 40), (170, 105)):
            back = frame.to_local(*frame.to_page(u, v))
            assert close(back[0], u) and close(back[1], v)
        # The bottom edge of the turned drawing lies along the binding.
        assert close(frame.to_page(30, height)[0], binding_x)
        assert close(frame.to_page(150, height)[0], binding_x)
    assert Frame.for_page(105, 170, "right", "portrait").transform is None


@pytest.mark.parametrize("side", ["right", "left"])
def test_landscape_turns_the_content_but_not_the_sheet(landscape_document, side):
    """@relation(JK-DOC-041, JK-DOC-042, scope=function)"""
    document = landscape_document(side)
    renderer = Renderer(document)
    page_spec = document.pages[0]
    _, sheet = renderer.sheet_rect(page_spec)
    page, content = renderer.content_rect(page_spec)
    # Modules lay out across the long side…
    assert (page.w, page.h) == (document.height, document.width)
    assert close(content.w, sheet.h) and close(content.h, sheet.w)
    # …and land back exactly on the margins of the sheet.
    assert renderer.frame(page_spec).rect_to_page(content) == sheet

    svg = renderer.render_all()[0][1]
    assert 'transform="matrix(' in svg
    # The binding rule is sheet furniture: drawn outside the turned group,
    # in the binding margin, exactly where a portrait page puts it.
    before = svg.split('transform="matrix(')[0]
    x = float(re.search(r'<line x1="([\d.]+)"', before).group(1))
    expected = sheet.x - 4 if side == "right" else sheet.right + 4
    assert close(x, expected)


def test_landscape_dots_stay_on_the_sheet_lattice(landscape_document):
    """@relation(JK-DOC-042, scope=function)"""
    document = landscape_document("right")
    _, ctx = Renderer(document).render_page(document.pages[0])
    frame = ctx.frame
    points = list(ctx.dot_points(ctx.content))
    assert points
    for u, v in points:
        assert ctx.content.contains_point(u, v)
        x, y = frame.to_page(u, v)
        assert close(x % 4, 0) or close(x % 4, 4)
        assert close((y - 2) % 4, 0) or close((y - 2) % 4, 4)


def test_landscape_dot_origin_override_is_in_turned_coordinates(landscape_document):
    """@relation(JK-DOC-043, scope=function)"""
    document = landscape_document("right")
    _, ctx = Renderer(document).render_page(document.pages[0])
    # An origin given by a module on its side is a point as the module sees
    # it: the lattice passes through u ≡ 0, v ≡ 1 in turned coordinates.
    points = list(ctx.dot_points(ctx.content, origin=(0, 1)))
    assert points
    for u, v in points:
        assert close(u % 4, 0) or close(u % 4, 4)
        assert close((v - 1) % 4, 0) or close((v - 1) % 4, 4)


def test_landscape_debug_overlay_is_drawn_on_the_sheet(landscape_document):
    """@relation(JK-CLI-013, JK-DOC-042, scope=function)"""
    document = landscape_document("right")
    canvas, _ = Renderer(document, debug=True).render_page(document.pages[0])
    svg = canvas.to_svg()
    overlay = svg.split("debug overlay")[1].split("</g>")[0]
    xs = [float(x) for x in re.findall(r'<line x1="([\d.]+)" y1="0"', overlay)]
    assert xs and all(close(x % document.grid, 0) or close(x % document.grid, document.grid)
                      for x in xs), "debug grid lines sit on the sheet's module grid"
    # Drawn on the sheet, before (outside) the turned content group.
    assert svg.index("debug overlay") < svg.index('transform="matrix(')


def test_unknown_orientation_is_an_error(tmp_path):
    """@relation(JK-DOC-040, scope=function)"""
    path = write_document("templates: {p: {orientation: sideways, content: []}}", tmp_path)
    with pytest.raises(ValueError, match="sideways"):
        spec.load(path)


def test_grid_check_measures_landscape_against_the_sheet(tmp_path):
    """@relation(JK-CLI-041, scope=function)"""
    # The recto's margins (16 and 5 on a 105mm sheet) put its text block on
    # the 2mm lattice at x=16; turned coordinates count from the far edge,
    # where it is 5mm in. Only the verso, whose left margin is 5, is askew.
    notes = {}
    for side in ("right", "left"):
        path = write_document("""
page: {size: [105, 170], margins: {top: 2, bottom: 8, inner: 16, outer: 5}}
grid: {module: 2}
templates: {cal: {side: %s, orientation: landscape, content: [{type: box, height: fill}]}}
""" % side, tmp_path, "%s.yaml" % side)
        lines = []
        assert check_grid([path], out=lines.append) == 0
        notes[side] = [line for line in lines if "off the lattice" in line]
    assert not notes["right"], notes["right"]
    assert notes["left"] and "x+1.00" in notes["left"][0]
