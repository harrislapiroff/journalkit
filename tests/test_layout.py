"""Stack solving: fill, weights, snapping and overflow."""

from journalkit.geometry import Rect
from journalkit.layout import layout_stack
from journalkit.modules import build
from support import close


def test_fill_absorbs_leftover_exactly(ctx):
    """@relation(JK-LAY-011, scope=function)"""
    children = [
        build({"type": "box", "height": 10}, ctx),
        build({"type": "box", "height": "fill"}, ctx),
        build({"type": "box", "height": 20}, ctx),
    ]
    area = Rect(0, 0, 75, 100)
    placements = layout_stack(children, area, 2.5, 2.5, ctx)
    assert close(placements[1].rect.h, 100 - 10 - 20 - 2 * 2.5)
    assert close(placements[-1].rect.bottom, area.bottom), "stack must end on the container edge"
    assert not ctx.warnings


def test_fill_shares_by_weight_and_stays_on_grid(ctx):
    """@relation(JK-LAY-011, JK-LAY-012, scope=function)"""
    children = [
        build({"type": "box", "height": "fill"}, ctx),
        build({"type": "box", "height": "fill", "flex": 2}, ctx),
    ]
    placements = layout_stack(children, Rect(0, 0, 75, 100), 0, 2.5, ctx)
    assert close(placements[0].rect.h + placements[1].rect.h, 100)
    assert close(placements[0].rect.h % 2.5, 0)
    assert placements[1].rect.h > placements[0].rect.h


def test_off_grid_height_is_snapped_and_warned(ctx):
    """@relation(JK-LAY-013, scope=function)"""
    children = [build({"type": "box", "height": 11}, ctx)]
    placements = layout_stack(children, Rect(0, 0, 75, 100), 2.5, 2.5, ctx)
    assert close(placements[0].rect.h, 10.0)
    assert any("grid" in w for w in ctx.warnings)


def test_intrinsic_height_is_snapped_without_warning(make_context):
    """Only a size the author wrote is worth complaining about.

    A heading's intrinsic 7.5mm cannot sit on a 2mm grid, and no template can
    fix that — warning about it would put an unactionable line under every
    heading on a 2mm page.

    @relation(JK-LAY-014, scope=function)
    """
    ctx = make_context(grid=2.0)
    children = [build({"type": "heading", "text": "MORNING"}, ctx)]
    placements = layout_stack(children, Rect(0, 0, 84, 100), 2.0, 2.0, ctx)
    assert close(placements[0].rect.h, 8.0), "still snapped to the grid"
    assert not ctx.warnings, "but silently: the template did not choose 7.5"

    # An explicit height on the same grid still warns.
    ctx = make_context(grid=2.0)
    layout_stack([build({"type": "heading", "text": "M", "height": 7}, ctx)],
                 Rect(0, 0, 84, 100), 2.0, 2.0, ctx)
    assert any("grid" in w for w in ctx.warnings)


def test_overflow_warns(ctx):
    """@relation(JK-LAY-015, scope=function)"""
    children = [build({"type": "box", "height": 200}, ctx)]
    layout_stack(children, Rect(0, 0, 75, 100), 2.5, 2.5, ctx)
    assert any("overflow" in w for w in ctx.warnings)
