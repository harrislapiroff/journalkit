"""Theme defaults, the single ink colour and ``$theme.`` indirection."""

import pytest

from journalkit.theme import Theme


def test_ink_recolours_every_role():
    """One `ink` value stands behind stroke, text, dots and rules.

    @relation(JK-THM-010, JK-THM-011, scope=function)
    """
    roles = ["stroke", "label.colour", "heading.colour", "dots.colour", "lines.colour"]

    default = Theme()
    assert all(default.get(r) == "#231F20" for r in roles), "defaults unchanged"

    black = Theme({"ink": "#000"})
    assert all(black.get(r) == "#000" for r in roles)

    # An individual role can still be pinned without disturbing the others.
    mixed = Theme({"ink": "#000", "dots": {"colour": "#999"}})
    assert mixed.get("dots.colour") == "#999"
    assert mixed.get("stroke") == "#000"
    assert mixed.get("label.colour") == "#000"


def test_theme_indirection_is_general_and_guards_cycles():
    """@relation(JK-THM-003, scope=function)"""
    theme = Theme({"accent": "#c00", "heading": {"colour": "$theme.accent"}})
    assert theme.get("heading.colour") == "#c00"

    # A chain resolves all the way down.
    chained = Theme({"a": "#123", "b": "$theme.a", "stroke": "$theme.b"})
    assert chained.get("stroke") == "#123"

    # A circular reference must raise, not hang.
    looped = Theme({"stroke": "$theme.ink", "ink": "$theme.stroke"})
    with pytest.raises(ValueError, match="circular"):
        looped.get("stroke")
