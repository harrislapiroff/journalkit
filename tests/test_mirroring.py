"""Inner/outer margins, and pages and decorations that mirror with them."""

import re

from journalkit import spec
from journalkit.geometry import Rect
from journalkit.render import Renderer, resolve_placement
from support import EXAMPLE, close


def _rects(svg: str):
    out = []
    for tag in re.findall(r"<rect [^>]*/>", svg):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        out.append(tuple(round(float(attrs[k]), 2) for k in ("x", "y", "width", "height")))
    return out


def test_margins_mirror():
    """@relation(JK-DOC-022, scope=function)"""
    margins = spec.Margins.parse({"top": 2.5, "bottom": 7.5, "inner": 25, "outer": 5})
    assert margins.for_side("right") == (2.5, 5.0, 7.5, 25.0)
    assert margins.for_side("left") == (2.5, 25.0, 7.5, 5.0)


def test_explicit_left_right_disables_mirroring():
    """@relation(JK-DOC-024, scope=function)"""
    margins = spec.Margins.parse({"left": 12, "right": 8})
    assert margins.for_side("right") == margins.for_side("left")


def test_decoration_anchor_mirrors():
    """@relation(JK-DOC-052, scope=function)"""
    page = Rect(0, 0, 105, 170)
    recto = Rect(25, 2.5, 75, 160)
    verso = Rect(5, 2.5, 75, 160)
    at = {"x": {"from": "inner", "offset": 5}, "y": 0, "width": 0, "height": "full"}
    assert close(resolve_placement(at, page, recto, "right").x, 20.0)
    assert close(resolve_placement(at, page, verso, "left").x, 85.0)


def test_back_page_is_mirrored():
    """The verso must be the recto's mirror image, whatever it contains.

    Every figure is derived from the document, so redesigning the notebook —
    its margins, its grid, its page size — cannot break this test. Only the
    mirroring actually failing can.

    @relation(JK-DOC-022, JK-DOC-023, JK-QA-004, scope=function)
    """
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    renderer = Renderer(document)
    _, front_content = renderer.content_rect(document.pages[0])
    _, back_content = renderer.content_rect(document.pages[1])
    pages = renderer.render_all()
    front, back = pages[0][1], pages[1][1]

    # Same text block, reflected: the recto's left margin is the verso's right.
    assert close(front_content.w, back_content.w)
    assert close(front_content.x, document.width - back_content.right)
    assert close(back_content.x, document.width - front_content.right)

    # Content block: gutter on the left of a recto, on the right of a verso.
    width = front_content.w
    front_rects = [r for r in _rects(front) if close(r[2], width)]
    back_rects = [r for r in _rects(back) if close(r[2], width)]
    assert front_rects and back_rects
    assert all(close(r[0], front_content.x) for r in front_rects), "recto starts at the gutter"
    assert all(close(r[0], back_content.x) for r in back_rects), "verso starts at the outer edge"

    # The binding rule mirrors with it, at equal distances from opposite edges.
    rule = re.compile(r'<line x1="([\d.]+)"')
    front_rule = float(rule.search(front).group(1))
    back_rule = float(rule.search(back).group(1))
    assert close(front_rule, document.width - back_rule)
    assert front_rule < front_content.x, "the rule sits in the binding margin"
