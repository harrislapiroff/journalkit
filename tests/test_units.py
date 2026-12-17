"""Lengths, grid snapping and rectangles."""

from journalkit.geometry import Rect
from journalkit.units import mm, snap
from support import close


def test_units():
    """@relation(JK-DOC-002, JK-DOC-003, scope=function)"""
    assert close(mm(5), 5.0)
    assert close(mm("5mm"), 5.0)
    assert close(mm("0.25pt"), 0.0882)
    assert close(mm("1in"), 25.4)
    assert close(mm("1cm"), 10.0)
    assert close(snap(3.1, 2.5), 2.5)
    assert close(snap(3.9, 2.5), 5.0)
    assert close(snap(3.9, 2.5, "floor"), 2.5)
    assert close(snap(2.6, 2.5, "ceil"), 5.0)


def test_geometry():
    """@relation(JK-DOC-001, scope=function)"""
    r = Rect(10, 20, 30, 40)
    assert (r.right, r.bottom, r.cx, r.cy) == (40, 60, 25, 40)
    assert r.inset(5) == Rect(15, 25, 20, 30)
    assert r.inset(1, 2) == Rect(12, 21, 26, 38)
    assert r.contains_point(11, 21) and not r.contains_point(10, 20)
