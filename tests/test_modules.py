"""Built-in module types: the habit tracker and the month grid."""

import re

import pytest

from journalkit import spec
from journalkit.geometry import Rect
from journalkit.modules import REGISTRY, build
from journalkit.render import Renderer
from journalkit.svg import Canvas
from support import EXAMPLE, close

_LINE = re.compile(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"')


def test_habit_grid_is_built_in():
    """The tracker needs no `modules:` key — it ships with JournalKit.

    @relation(JK-MOD-016, scope=function)
    """
    assert "habit_grid" in REGISTRY
    document = spec.load(EXAMPLE / "templates" / "weekly.yaml")
    # Render with <text> rather than outlines so the labels can be read back.
    document.theme = document.theme.derive({"font": {"outline": False}})
    pages = Renderer(document).render_all()
    assert len(pages) == 2

    # Whatever the template calls its habits, the grid draws the named ones.
    # Derived from the document, so renaming a habit is not a test failure.
    grids = [m for page in document.pages for m in page.content
             if isinstance(m, dict) and m.get("type") == "habit_grid"]
    assert grids, "weekly.yaml has no habit grid to check"
    named = [h for h in grids[0].get("habits", []) if h]
    assert named, "the habit grid has no named rows to check"
    for habit in named:
        assert habit in pages[0][1]


def test_month_grid_is_built_in():
    """@relation(JK-MOD-017, scope=function)"""
    assert "month_grid" in REGISTRY
    document = spec.load(EXAMPLE / "templates" / "monthly.yaml")
    document.theme = document.theme.derive({"font": {"outline": False}})
    renderer = Renderer(document)
    page_spec = next(p for p in document.pages if p.orientation == "landscape")
    canvas, ctx = renderer.render_page(page_spec)
    svg = canvas.to_svg()
    for day in ("MON", "SUN"):
        assert ">%s<" % day in svg

    # Weeks are divided by full-width rules; days by nothing but date slots.
    grid = build({"type": "month_grid", "weeks": 6, "number": "none"}, ctx)
    bare = Canvas(200, 200)
    grid.draw(bare, Rect(0, 0, 140, 80))
    lines = _LINE.findall(bare.to_svg())
    assert len(lines) == 5
    assert all(close(float(y1), float(y2)) and close(float(x2) - float(x1), 140)
               for x1, y1, x2, y2 in lines)


@pytest.mark.parametrize("bad", [{"number": "boxes"}, {"headers": "MTWTFSS"}])
def test_month_grid_rejects_bad_options(ctx, bad):
    """@relation(JK-MOD-018, scope=function)"""
    with pytest.raises(ValueError):
        build(dict(type="month_grid", **bad), ctx).draw(Canvas(200, 200), Rect(0, 0, 140, 80))


def test_month_grid_takes_units(ctx):
    """A date slot sized in inches is the same slot sized in millimetres.

    @relation(JK-MOD-018, scope=function)
    """
    def slot_svg(size):
        canvas = Canvas(200, 200)
        build({"type": "month_grid", "number_size": size}, ctx).draw(canvas, Rect(0, 0, 140, 80))
        return canvas.to_svg()
    assert slot_svg(["0.25in", "4mm"]) == slot_svg([6.35, 4])


def test_month_grid_slots_stay_in_their_cell_and_tick_clears_little(ctx):
    """@relation(JK-MOD-017, scope=function)"""
    # Fourteen columns 5mm wide: the default 6mm slot must shrink to fit.
    canvas = Canvas(200, 200)
    build({"type": "month_grid", "headers": ["X"] * 14, "number": "box"},
          ctx).draw(canvas, Rect(0, 0, 70, 60))
    for x1, _, x2, _ in _LINE.findall(canvas.to_svg()):
        if not close(float(x2) - float(x1), 70):        # not a week rule
            assert float(x2) - float(x1) <= 5 + 1e-6

    # A tick leaves far more dots than a full slot does.
    def dot_count(style):
        canvas = Canvas(200, 200)
        build({"type": "month_grid", "number": style, "dots": True},
              ctx).draw(canvas, Rect(25, 25, 140, 80))
        return canvas.to_svg().count("<circle")
    assert dot_count("tick") > dot_count("corner")


def test_month_grid_warns_when_a_day_name_overflows(ctx):
    """@relation(JK-MOD-018, scope=function)"""
    build({"type": "month_grid", "headers": ["WEDNESDAY"] * 7},
          ctx).draw(Canvas(200, 200), Rect(0, 0, 70, 60))
    assert any("WEDNESDAY" in w for w in ctx.warnings)
