"""Tests.  Run with ``.venv/bin/python tests/test_journalkit.py`` or pytest.

The example journal in ``examples/journal`` doubles as the fixture project.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "journal"
sys.path.insert(0, str(ROOT))

from journalkit import spec  # noqa: E402
from journalkit.geometry import Rect  # noqa: E402
from journalkit.layout import layout_stack  # noqa: E402
from journalkit.modules import build  # noqa: E402
from journalkit.render import Frame, RenderContext, Renderer, resolve_placement  # noqa: E402
from journalkit.project import Project  # noqa: E402
from journalkit.units import mm, snap  # noqa: E402


def close(a, b, tol=0.01):
    return abs(a - b) < tol


# --------------------------------------------------------------------------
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


# --------------------------------------------------------------------------
def _context(**overrides):
    """A context for testing the *engine*, on a lattice of its own.

    The theme and icon set come from daily.yaml because it is a convenient
    source of both, but the grid and dot lattice are pinned here rather than
    inherited. The tests below assert specific lattice coordinates (27.5,
    32.5, …) to check the dot machinery; if they rode on the template, every
    redesign of the notebook would break tests that have nothing to do with
    the notebook.
    """
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    renderer = Renderer(document)
    page, content = renderer.content_rect(document.pages[0])
    defaults = dict(
        theme=document.theme, icons=renderer.icons, grid=2.5,
        default_gap=2.5, dots=spec.DotGrid(spacing=5.0, origin=(0.0, 2.5)),
        page=page, content=content, side="right",
    )
    defaults.update(overrides)
    return RenderContext(**defaults)


def test_fill_absorbs_leftover_exactly():
    """@relation(JK-LAY-011, scope=function)"""
    ctx = _context()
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


def test_fill_shares_by_weight_and_stays_on_grid():
    """@relation(JK-LAY-011, JK-LAY-012, scope=function)"""
    ctx = _context()
    children = [
        build({"type": "box", "height": "fill"}, ctx),
        build({"type": "box", "height": "fill", "flex": 2}, ctx),
    ]
    placements = layout_stack(children, Rect(0, 0, 75, 100), 0, 2.5, ctx)
    assert close(placements[0].rect.h + placements[1].rect.h, 100)
    assert close(placements[0].rect.h % 2.5, 0)
    assert placements[1].rect.h > placements[0].rect.h


def test_off_grid_height_is_snapped_and_warned():
    """@relation(JK-LAY-013, scope=function)"""
    ctx = _context()
    children = [build({"type": "box", "height": 11}, ctx)]
    placements = layout_stack(children, Rect(0, 0, 75, 100), 2.5, 2.5, ctx)
    assert close(placements[0].rect.h, 10.0)
    assert any("grid" in w for w in ctx.warnings)


def test_intrinsic_height_is_snapped_without_warning():
    """Only a size the author wrote is worth complaining about.

    A heading's intrinsic 7.5mm cannot sit on a 2mm grid, and no template can
    fix that — warning about it would put an unactionable line under every
    heading on a 2mm page.

    @relation(JK-LAY-014, scope=function)
    """
    ctx = _context(grid=2.0)
    children = [build({"type": "heading", "text": "MORNING"}, ctx)]
    placements = layout_stack(children, Rect(0, 0, 84, 100), 2.0, 2.0, ctx)
    assert close(placements[0].rect.h, 8.0), "still snapped to the grid"
    assert not ctx.warnings, "but silently: the template did not choose 7.5"

    # An explicit height on the same grid still warns.
    ctx = _context(grid=2.0)
    layout_stack([build({"type": "heading", "text": "M", "height": 7}, ctx)],
                 Rect(0, 0, 84, 100), 2.0, 2.0, ctx)
    assert any("grid" in w for w in ctx.warnings)


def test_overflow_warns():
    """@relation(JK-LAY-015, scope=function)"""
    ctx = _context()
    children = [build({"type": "box", "height": 200}, ctx)]
    layout_stack(children, Rect(0, 0, 75, 100), 2.5, 2.5, ctx)
    assert any("overflow" in w for w in ctx.warnings)


# --------------------------------------------------------------------------
def test_dots_are_page_anchored_and_strictly_inside():
    """@relation(JK-DOC-032, JK-REN-010, scope=function)"""
    ctx = _context()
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


def test_dots_keep_clear_of_a_label():
    """A dot must never land in the ink of the label above it.

    @relation(JK-REN-012, scope=function)
    """
    ctx = _context()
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


def test_label_clearance_does_not_over_reach():
    """A label that already clears the first dot row must cost no dots.

    @relation(JK-REN-012, scope=function)
    """
    ctx = _context()
    module = build({"type": "box", "label": "GRATITUDE", "dots": True,
                    "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    rect = Rect(25, 142.5, 75, 20)
    band = module.label_band(rect)
    rows = {round(y, 2) for _, y in ctx.dot_points(rect)}
    kept = {round(y, 2) for _, y in ctx.dot_points(rect, exclude=[band])}
    assert rows == kept == {147.5, 152.5, 157.5}


def test_unlabelled_module_reserves_nothing():
    """@relation(JK-REN-012, scope=function)"""
    ctx = _context()
    module = build({"type": "box", "dots": True,
                    "theme": {"dots": {"reserve_label": "band"}}}, ctx)
    assert module.label_band(Rect(25, 25, 75, 22.5)) is None


def test_label_clearance_modes():
    """@relation(JK-REN-012, scope=function)"""
    ctx = _context()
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


def test_bundled_font_is_found_first():
    """The default family resolves to the copy inside the package, wherever
    the build runs and whatever else is installed.

    @relation(JK-REN-022, scope=function)
    """
    from journalkit import fontmetrics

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

    from journalkit import fontmetrics
    metrics = fontmetrics.load("Montserrat", 500)
    size = mm("8pt")
    d = metrics.outline("MOOD", size)
    assert d.startswith("M") and "Q" in d and d.count("Z") >= 4, "four closed glyph contours at least"
    # Anchors shift the whole run: an end-anchored path ends at the origin.
    xs = [float(v) for v in re.findall(r"[ML](-?[\d.]+) ", metrics.outline("MOOD", size, anchor="end"))]
    assert max(xs) <= 0.05 and min(xs) < -8
    # Advance width is unchanged by outlining.
    assert close(metrics.text_width("MOOD", size), 9.5, 0.3)


def test_outline_can_be_switched_off():
    """@relation(JK-REN-021, scope=function)"""
    ctx = _context()
    module = build({"type": "text", "text": "HELLO", "theme": {"font": {"outline": False}}}, ctx)
    from journalkit.svg import Canvas
    canvas = Canvas(100, 100)
    module.draw(canvas, Rect(0, 0, 50, 5))
    svg = canvas.to_svg()
    assert "<text" in svg and "Montserrat" in svg


def test_font_metrics_are_read_from_the_font():
    """@relation(JK-REN-023, scope=function)"""
    from journalkit import fontmetrics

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


def test_unknown_font_falls_back_without_raising():
    """@relation(JK-REN-024, scope=function)"""
    from journalkit import fontmetrics

    assert fontmetrics.load("NoSuchFamilyXYZ", 400) is None

    ctx = _context()
    module = build({"type": "box", "label": "MOOD", "dots": True,
                    "theme": {"font": {"family": "NoSuchFamilyXYZ"},
                              "dots": {"reserve_label": "text"}}}, ctx)
    band = module.label_band(Rect(25, 25, 75, 22.5))
    assert band is not None and band.w > 0, "must still reserve something"
    assert close(module.cap_ratio("label"), 0.7), "falls back to the default ratio"


def test_dot_spacing_override_per_module():
    """@relation(JK-REN-011, scope=function)"""
    ctx = _context()
    fine = list(ctx.dot_points(Rect(25, 25, 10, 10), spacing=2.5))
    coarse = list(ctx.dot_points(Rect(25, 25, 10, 10)))
    assert len(fine) > len(coarse)


# --------------------------------------------------------------------------
def test_ink_recolours_every_role():
    """One `ink` value stands behind stroke, text, dots and rules.

    @relation(JK-THM-010, JK-THM-011, scope=function)
    """
    from journalkit.theme import Theme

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
    from journalkit.theme import Theme

    theme = Theme({"accent": "#c00", "heading": {"colour": "$theme.accent"}})
    assert theme.get("heading.colour") == "#c00"

    # A chain resolves all the way down.
    chained = Theme({"a": "#123", "b": "$theme.a", "stroke": "$theme.b"})
    assert chained.get("stroke") == "#123"

    looped = Theme({"stroke": "$theme.ink", "ink": "$theme.stroke"})
    try:
        looped.get("stroke")
    except ValueError as exc:
        assert "circular" in str(exc)
    else:
        raise AssertionError("a circular reference must raise, not hang")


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


# --------------------------------------------------------------------------
def _rects(svg: str):
    out = []
    for tag in re.findall(r"<rect [^>]*/>", svg):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        out.append(tuple(round(float(attrs[k]), 2) for k in ("x", "y", "width", "height")))
    return out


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


def test_habit_grid_is_built_in():
    """The tracker needs no `modules:` key — it ships with JournalKit.

    @relation(JK-MOD-016, scope=function)
    """
    from journalkit.modules import REGISTRY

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


# --------------------------------------------------------------------------
def test_project_locate():
    """@relation(JK-PRJ-011, scope=function)"""
    daily = EXAMPLE / "templates" / "daily.yaml"
    assert Project.locate(EXAMPLE).root == EXAMPLE, "a directory is itself"
    assert Project.locate(daily).root == EXAMPLE, "a file in templates/ climbs out of it"
    assert Project.locate(ROOT / "pyproject.toml").root == ROOT, "a bare file: its directory"
    assert Project.locate(EXAMPLE).templates() == sorted((EXAMPLE / "templates").glob("*.yaml"))


def _scaffold(tmp: Path) -> Path:
    from journalkit import cli

    target = tmp.resolve() / "journal"
    assert cli.cmd_init(argparse.Namespace(directory=str(target)), log=lambda _: None) == 0
    return target


def test_init_scaffolds_and_never_overwrites():
    """@relation(JK-PRJ-020, JK-PRJ-021, scope=function)"""
    import tempfile
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        target = _scaffold(Path(tmp))
        assert (target / "templates" / "daily.yaml").is_file()
        assert (target / "modules" / "stamp.py").is_file()
        (target / "templates" / "daily.yaml").write_text("document: mine\n")
        assert cli.cmd_init(argparse.Namespace(directory=str(target)), log=lambda _: None) == 0
        assert (target / "templates" / "daily.yaml").read_text() == "document: mine\n"


def test_project_modules_autoload():
    """modules/*.py register their types with no `modules:` key in the YAML.

    @relation(JK-PRJ-014, JK-MOD-030, JK-MOD-032, scope=function)
    """
    import tempfile
    from journalkit.modules import REGISTRY

    with tempfile.TemporaryDirectory() as tmp:
        target = _scaffold(Path(tmp))
        loaded = Project(target).load_modules()
        assert [p.name for p in loaded] == ["stamp.py"]
        assert "stamp" in REGISTRY
        # Loading again — a second document in the same process — must not
        # trip the registry's duplicate check.
        Project(target).load_modules()

        document = spec.load(target / "templates" / "daily.yaml")
        assert document.project.root == target
        pages = Renderer(document).render_all()
        assert any('stroke-dasharray' in svg for _, svg in pages), "the stamp drew its dashes"


def test_packaged_icons_resolve_without_project_icons_dir():
    """The example has no icons/; `icon: sunrise` must come from the package.

    @relation(JK-PRJ-016, JK-REN-033, scope=function)
    """
    assert not (EXAMPLE / "icons").exists()
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    assert document.icon_dirs[-1] == spec.BUILTIN_ICONS
    renderer = Renderer(document)
    assert "sunrise" in renderer.icons.names()
    icon = renderer.icons.get("sunrise")
    assert icon.vw > 0 and icon.vh > 0


def test_build_writes_into_project_out():
    """@relation(JK-PRJ-017, JK-CLI-010, scope=function)"""
    import tempfile
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        target = _scaffold(Path(tmp))
        assert cli.main(["build", str(target)]) == 0
        written = sorted(p.name for p in (target / "out").glob("*.svg"))
        assert written == ["daily-01-front.svg", "daily-02-back.svg"]
        # -o redirects, and a single file works as a source too.
        elsewhere = Path(tmp) / "elsewhere"
        assert cli.main(["build", str(target / "templates" / "daily.yaml"), "-o", str(elsewhere)]) == 0
        assert sorted(p.name for p in elsewhere.glob("*.svg")) == written


def test_grid_check_passes_on_the_example():
    """@relation(JK-CLI-040, JK-QA-002, scope=function)"""
    from journalkit.checks import check_grid

    lines = []
    violations = check_grid(Project(EXAMPLE).templates(), out=lines.append)
    assert violations == 0, "\n".join(lines)
    assert any("placements checked" in line for line in lines)


def test_repeat_expands_pages(tmp_path=None):
    """@relation(JK-DOC-012, scope=function)"""
    import tempfile

    source = """
document: rep
page: {size: a6, margins: {all: 10}}
templates:
  plain: {content: [{type: box, height: fill}]}
pages:
  - {template: plain, repeat: 3}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as handle:
        handle.write(source)
        path = handle.name
    document = spec.load(path)
    assert len(document.pages) == 3
    assert document.pages[0].name == "plain-01"


# --------------------------------------------------------------------------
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


def _load_source(source):
    """Load a document from YAML text, leaving no file behind."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "doc.yaml"
        path.write_text(source)
        return spec.load(path)


def _landscape_document(side="right"):
    return _load_source("""
document: land
page: {size: [105, 170], margins: {top: 2, bottom: 8, inner: 16, outer: 5}}
grid: {module: 2, dots: {spacing: 4, origin: [0, 2]}}
decorations: [{type: rule, edge: inner, offset: 4}]
templates:
  cal:
    side: %s
    orientation: landscape
    content: [{type: box, height: fill, dots: true}]
""" % side)


def test_landscape_turns_the_content_but_not_the_sheet():
    """@relation(JK-DOC-041, JK-DOC-042, scope=function)"""
    for side in ("right", "left"):
        document = _landscape_document(side)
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


def test_landscape_dots_stay_on_the_sheet_lattice():
    """@relation(JK-DOC-042, scope=function)"""
    document = _landscape_document("right")
    renderer = Renderer(document)
    _, ctx = renderer.render_page(document.pages[0])
    frame = ctx.frame
    points = list(ctx.dot_points(ctx.content))
    assert points
    for u, v in points:
        assert ctx.content.contains_point(u, v)
        x, y = frame.to_page(u, v)
        assert close(x % 4, 0) or close(x % 4, 4)
        assert close((y - 2) % 4, 0) or close((y - 2) % 4, 4)


def test_unknown_orientation_is_an_error():
    """@relation(JK-DOC-040, scope=function)"""
    try:
        _load_source("templates: {p: {orientation: sideways, content: []}}")
    except ValueError as exc:
        assert "sideways" in str(exc)
    else:
        raise AssertionError("an unknown orientation should not load")


def test_grid_check_measures_landscape_against_the_sheet():
    """@relation(JK-CLI-041, scope=function)"""
    from journalkit.checks import check_grid
    import tempfile

    # The recto's margins (16 and 5 on a 105mm sheet) put its text block on
    # the 2mm lattice at x=16; turned coordinates count from the far edge,
    # where it is 5mm in. Only the verso, whose left margin is 5, is askew.
    with tempfile.TemporaryDirectory() as tmp:
        notes = {}
        for side in ("right", "left"):
            path = Path(tmp) / ("%s.yaml" % side)
            path.write_text("""
page: {size: [105, 170], margins: {top: 2, bottom: 8, inner: 16, outer: 5}}
grid: {module: 2}
templates: {cal: {side: %s, orientation: landscape, content: [{type: box, height: fill}]}}
""" % side)
            lines = []
            assert check_grid([path], out=lines.append) == 0
            notes[side] = [line for line in lines if "off the lattice" in line]
        assert not notes["right"], notes["right"]
        assert notes["left"] and "x+1.00" in notes["left"][0]


def test_month_grid_is_built_in():
    """@relation(JK-MOD-017, scope=function)"""
    from journalkit.modules import REGISTRY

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
    from journalkit.svg import Canvas

    bare = Canvas(200, 200)
    grid.draw(bare, Rect(0, 0, 140, 80))
    lines = re.findall(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"',
                       bare.to_svg())
    assert len(lines) == 5
    assert all(close(float(y1), float(y2)) and close(float(x2) - float(x1), 140)
               for x1, y1, x2, y2 in lines)


def test_month_grid_rejects_bad_options_and_takes_units():
    """@relation(JK-MOD-018, scope=function)"""
    from journalkit.svg import Canvas

    ctx = _context()
    for bad in ({"number": "boxes"}, {"headers": "MTWTFSS"}):
        try:
            build(dict(type="month_grid", **bad), ctx).draw(Canvas(200, 200), Rect(0, 0, 140, 80))
        except ValueError:
            pass
        else:
            raise AssertionError("month_grid accepted %r" % (bad,))

    # A date slot sized in inches is the same slot sized in millimetres.
    def slot_svg(size):
        canvas = Canvas(200, 200)
        build({"type": "month_grid", "number_size": size}, ctx).draw(canvas, Rect(0, 0, 140, 80))
        return canvas.to_svg()
    assert slot_svg(["0.25in", "4mm"]) == slot_svg([6.35, 4])


def test_landscape_dot_origin_override_is_in_turned_coordinates():
    """@relation(JK-DOC-043, scope=function)"""
    document = _landscape_document("right")
    _, ctx = Renderer(document).render_page(document.pages[0])
    # An origin given by a module on its side is a point as the module sees
    # it: the lattice passes through u ≡ 0, v ≡ 1 in turned coordinates.
    points = list(ctx.dot_points(ctx.content, origin=(0, 1)))
    assert points
    for u, v in points:
        assert close(u % 4, 0) or close(u % 4, 4)
        assert close((v - 1) % 4, 0) or close((v - 1) % 4, 4)


def test_landscape_debug_overlay_is_drawn_on_the_sheet():
    """@relation(JK-CLI-013, JK-DOC-042, scope=function)"""
    document = _landscape_document("right")
    renderer = Renderer(document, debug=True)
    canvas, ctx = renderer.render_page(document.pages[0])
    svg = canvas.to_svg()
    overlay = svg.split("debug overlay")[1].split("</g>")[0]
    xs = [float(x) for x in re.findall(r'<line x1="([\d.]+)" y1="0"', overlay)]
    assert xs and all(close(x % document.grid, 0) or close(x % document.grid, document.grid)
                      for x in xs), "debug grid lines sit on the sheet's module grid"
    # Drawn on the sheet, before (outside) the turned content group.
    assert svg.index("debug overlay") < svg.index('transform="matrix(')


def test_month_grid_slots_stay_in_their_cell_and_tick_clears_little():
    """@relation(JK-MOD-017, scope=function)"""
    from journalkit.svg import Canvas

    ctx = _context()
    # Fourteen columns 5mm wide: the default 6mm slot must shrink to fit.
    canvas = Canvas(200, 200)
    build({"type": "month_grid", "headers": ["X"] * 14, "number": "box"},
          ctx).draw(canvas, Rect(0, 0, 70, 60))
    for x1, _, x2, _ in re.findall(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"',
                                   canvas.to_svg()):
        if not close(float(x2) - float(x1), 70):        # not a week rule
            assert float(x2) - float(x1) <= 5 + 1e-6

    # A tick leaves far more dots than a full slot does.
    def dot_count(style):
        canvas = Canvas(200, 200)
        build({"type": "month_grid", "number": style, "dots": True},
              ctx).draw(canvas, Rect(25, 25, 140, 80))
        return canvas.to_svg().count("<circle")
    assert dot_count("tick") > dot_count("corner")


def test_month_grid_warns_when_a_day_name_overflows():
    """@relation(JK-MOD-018, scope=function)"""
    from journalkit.svg import Canvas

    ctx = _context()
    build({"type": "month_grid", "headers": ["WEDNESDAY"] * 7},
          ctx).draw(Canvas(200, 200), Rect(0, 0, 70, 60))
    assert any("WEDNESDAY" in w for w in ctx.warnings)


# -------------------------------------------------------------------------- variables
def _document(text: str, tmp: Path, name="doc.yaml") -> Path:
    path = tmp / name
    path.write_text(text)
    return path


def _raises(function, *needles):
    try:
        function()
    except ValueError as exc:
        message = str(exc)
        for needle in needles:
            assert needle in message, "%r not in %r" % (needle, message)
        return message
    raise AssertionError("no error raised")


VAR_DOC = """
document: vardoc
page: {size: a6, margins: {all: 10}}
vars: {title: DOC, extra: x}
decorations:
  - {type: text, text: "${page}/${pages}", at: {x: 0, y: 0, width: 20, height: 5}}
templates:
  front:
    side: right
    vars: {title: TEMPLATE}
    content:
      - {type: text, text: "${title} ${document}[${booklet}] ${page:02d} $${literal}"}
pages:
  - front
  - {template: front, vars: {title: ENTRY}}
"""


def test_variable_substitution():
    """@relation(JK-DOC-070, scope=function)"""
    from journalkit.variables import references, substitute

    values = {"page": 3, "name": "MON"}
    assert substitute("p. ${page}", values) == "p. 3"
    assert substitute("${page:03d}", values) == "003"
    assert substitute("$${page}", values) == "${page}", "$${ escapes a reference"
    assert substitute("${page}", values) == 3, "a whole reference keeps its type"
    assert substitute({"a": ["${name}", {"b": "x ${name}"}]}, values) == \
        {"a": ["MON", {"b": "x MON"}]}, "every string, at any depth"
    assert substitute("$theme.ink", values) == "$theme.ink"
    assert references(["${a} ${b:>3}", {"c": "$${d}"}]) == {"a", "b"}
    _raises(lambda: substitute("${page", values), "unclosed")
    _raises(lambda: substitute("${name:d}", values), "name")
    _raises(lambda: substitute("${missing}", values), "missing")


def test_builtin_variables_and_declared_defaults():
    """@relation(JK-DOC-071, JK-DOC-072, scope=function)"""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        document = spec.load(_document(VAR_DOC, Path(tmp)))
        assert document.pages[0].vars == {"title": "TEMPLATE", "extra": "x"}
        assert document.pages[1].vars["title"] == "ENTRY", "a pages entry overrides both"
        renderer = Renderer(document)
        variables = renderer.variables(document.pages[1])
        assert (variables["page"], variables["pages"]) == (2, 2)
        assert (variables["document"], variables["booklet"]) == ("vardoc", "")
        resolved = renderer.resolve(document.pages[1], variables)
        assert resolved.content[0]["text"] == "ENTRY vardoc[] 02 ${literal}"
        svgs = [svg for _, svg in renderer.render_all()]
        assert all("<path" in svg for svg in svgs)

        for bad in ("vars: {page: 1}", "templates: {t: {vars: {booklet: x}}}"):
            path = _document("page: {size: a6}\ntemplates: {x: {}}\n" + bad, Path(tmp), "bad.yaml")
            _raises(lambda: spec.load(path), "built-in")


def test_undeclared_variables_are_errors():
    """@relation(JK-DOC-073, scope=function)"""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        used = _document("""
templates:
  t: {content: [{type: text, text: "${weekday}"}]}
""", tmp, "used.yaml")
        _raises(lambda: spec.load(used), "weekday", "used.yaml", "page t")
        typo = _document("""
templates:
  t: {vars: {weekday: ""}, content: [{type: text, text: "${weekday}"}]}
pages: [{template: t, vars: {wekday: MON}}]
""", tmp, "typo.yaml")
        _raises(lambda: spec.load(typo), "wekday")


def test_loop_and_value_variables_in_a_document():
    """@relation(JK-DOC-075, JK-DOC-076, scope=function)"""
    import tempfile

    head = """
templates:
  t: {vars: {n: 0, day: "", short: ""}, content: [{type: text, text: "${n}${day}"}]}
"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        document = spec.load(_document(head + "pages: [{template: t, repeat: 3, as: n}]", tmp))
        assert [p.vars["n"] for p in document.pages] == [1, 2, 3]
        assert [p.name for p in document.pages] == ["t-01", "t-02", "t-03"]
        document = spec.load(_document(
            head + "pages: [{template: t, each: {day: [MON, TUE], short: [M, T]}}]", tmp))
        assert [(p.vars["day"], p.vars["short"]) for p in document.pages] == [("MON", "M"), ("TUE", "T")]
        assert [p.name for p in document.pages] == ["t-01", "t-02"]
        for bad, needle in (("{template: t, each: {day: [A, B], short: [C]}}", "length"),
                            ("{template: t, each: {day: [A]}, repeat: 2}", "not both"),
                            ("{template: t, repeat: 0}", "positive"),
                            ("{template: t, repeat: 2, as: other}", "other")):
            path = _document(head + "pages: [%s]" % bad, tmp, "bad.yaml")
            _raises(lambda: spec.load(path), needle)


# -------------------------------------------------------------------------- booklets
SPREAD = """
document: %(name)s
page: {size: %(size)s, margins: {all: 10}}
vars: {day: "", week: 0}
templates:
  front: {side: right, content: [{type: text, text: "%(name)s ${day} ${week} ${page}"}]}
  back: {side: left, content: [{type: box, height: fill}]}
pages: [front, back]
"""


def _booklet_project(tmp: Path, booklet: str, **documents) -> Path:
    """A project with spreads named in ``documents`` (name → page size)."""
    root = tmp / "project"
    (root / "templates").mkdir(parents=True)
    (root / "booklets").mkdir()
    for name, size in (documents or {"daily": "a6"}).items():
        (root / "templates" / ("%s.yaml" % name)).write_text(SPREAD % {"name": name, "size": size})
    path = root / "booklets" / "book.yaml"
    path.write_text(booklet)
    return path


def _labels(booklet):
    return [p.label for p in booklet.placements]


def test_booklet_collates_document_pages():
    """@relation(JK-DOC-060, JK-DOC-061, JK-PRJ-019, JK-PRJ-011, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet
    from journalkit.project import sources_to_booklets, sources_to_documents

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
pages:
  - daily
  - daily/front
  - {document: daily, template: back}
  - {document: daily}
""")
        book = jk_booklet.load(path)
        assert book.name == "book", "the name defaults to the stem"
        assert _labels(book) == ["daily/front", "daily/back", "daily/front",
                                 "daily/back", "daily/front", "daily/back"]
        assert not book.warnings, book.warnings
        root = path.parent.parent
        assert Project.locate(path).root == root, "a file in booklets/ climbs out of it"
        assert sources_to_booklets([str(root)]) == [(Project(root), path)]
        assert sources_to_documents([str(path)]) == [], "a booklet is not a document"

        path.write_text("booklet: daily\npages: [daily]")
        _raises(lambda: jk_booklet.load(path), "daily.yaml", "book.yaml")


def test_booklet_pages_are_drawn_as_their_document_draws_them():
    """@relation(JK-DOC-062, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]")
        book = jk_booklet.load(path)
        document = spec.load(path.parent.parent / "templates" / "daily.yaml")
        own = [svg for _, svg in Renderer(document).render_all()]
        collated = [svg for _, svg in jk_booklet.render(book)]
        untitled = [re.sub(r"<title>.*?</title>", "", s) for s in own + collated]
        assert untitled[:2] == untitled[2:], "same page, same drawing"


def test_booklet_reference_errors():
    """@relation(JK-DOC-063, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [weekly]")
        _raises(lambda: jk_booklet.load(path), "book", "weekly", "known: daily")
        path.write_text("pages: [daily/middle]")
        _raises(lambda: jk_booklet.load(path), "middle", "templates: front, back")


def test_booklet_repeats_pages_and_sequences():
    """@relation(JK-DOC-064, JK-DOC-065, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
pages:
  - {document: daily, repeat: 2}
  - sequence:
      - daily/front
      - sequence: [daily/back, daily/front]
        repeat: 2
      - daily/back
    repeat: 2
""")
        labels = [label.split("/")[1] for label in _labels(jk_booklet.load(path))]
        assert labels == ["front", "back"] * 2 + (["front"] + ["back", "front"] * 2 + ["back"]) * 2
        for bad in ("{document: daily, repeat: -1}", "{document: daily, repeat: two}"):
            path.write_text("pages: [%s]" % bad)
            _raises(lambda: jk_booklet.load(path), "repeat")


def test_booklet_warns_about_sides_and_sizes():
    """@relation(JK-DOC-066, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily/back, daily/front, wide]",
                                daily="a6", wide="a5")
        book = jk_booklet.load(path)
        assert len(book.placements) == 4, "pages that warn are still placed"
        joined = "\n".join(book.warnings)
        assert "page 1 (daily/back)" in joined and "page 2 (daily/front)" in joined
        assert "page 3 (wide/front) is 148 × 210 mm" in joined
        assert "page 4 (wide/back) is 148" in joined


def test_booklet_supplies_values():
    """@relation(JK-DOC-074, JK-DOC-075, JK-DOC-076, JK-DOC-071, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
vars: {day: OUTER, week: 9, colour: red}
pages:
  - daily
  - sequence:
      - {document: daily, template: front, each: {day: [MON, TUE]}}
    repeat: 2
    as: week
""")
        book = jk_booklet.load(path)
        values = [(p.values.get("day"), p.values.get("week")) for p in book.placements]
        assert values == [("OUTER", 9), ("OUTER", 9), ("MON", 1), ("TUE", 1), ("MON", 2), ("TUE", 2)]
        assert all("colour" not in p.values for p in book.placements), "only declared names"
        assert any("'colour'" in w for w in book.warnings), "a value no page declares warns"

        svgs = dict(jk_booklet.render(book))
        assert book.name == "book" and len(svgs) == 6
        renderer = Renderer(book.placements[4].document)
        variables = renderer.variables(book.placements[4].page, 5, 6, book.name,
                                       book.placements[4].values)
        assert variables["page"] == 5 and variables["pages"] == 6 and variables["booklet"] == "book"
        text = renderer.resolve(book.placements[4].page, variables).content[0]["text"]
        assert text == "daily MON 2 5"

        path.write_text("vars: {page: 3}\npages: [daily]")
        _raises(lambda: jk_booklet.load(path), "built-in")

        # A booklet value outranks the document's own pages entry.
        daily = path.parent.parent / "templates" / "daily.yaml"
        daily.write_text(daily.read_text().replace(
            "pages: [front, back]", "pages: [{template: front, vars: {day: DOC}}, back]"))
        path.write_text("pages: [daily, {document: daily, vars: {day: BOOK}}]")
        days = [p.values.get("day", p.page.vars["day"]) for p in jk_booklet.load(path).placements]
        assert days == ["DOC", "", "BOOK", "BOOK"]


def test_build_writes_booklets():
    """@relation(JK-CLI-016, JK-PRJ-017, JK-CLI-015, scope=function)"""
    import shutil
    import tempfile
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily, daily]")
        root = path.parent.parent
        real = cli._tool
        try:
            cli._tool = lambda name: None
            assert cli.main(["build", str(root)]) == 1, "a missing tool fails the booklet"
            assert (root / "out" / "daily-01-front.svg").exists(), "documents still build"
        finally:
            cli._tool = real
        if not (shutil.which("inkscape") and shutil.which("gs")):
            print("     (skipped the PDF half: inkscape and gs are not installed)")
            return
        assert cli.main(["build", str(root)]) == 0, "booklets build without --pdf"
        pdf = root / "out" / "book.pdf"
        assert pdf.exists() and not (root / "out" / "daily.pdf").exists()
        assert len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes())) == 4
        assert not list((root / "out").glob("book*.svg")), "no SVG of its own"
        pdf.unlink()
        assert cli.main(["build", str(path)]) == 0, "a booklet file on its own"
        assert pdf.exists()


def test_watch_rebuilds_booklets_that_use_a_template():
    """@relation(JK-CLI-021, JK-CLI-022, scope=function)"""
    import tempfile
    from journalkit.watch import _affected_booklets, _watched_files

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [{sequence: [daily/front]}]",
                                daily="a6", weekly="a6")
        root = path.parent.parent
        project = Project(root)
        other = root / "booklets" / "other.yaml"
        other.write_text("pages: [weekly]")
        booklets = [(project, path), (project, other)]
        daily = root / "templates" / "daily.yaml"
        assert _affected_booklets(booklets, [daily]) == [(project, path)]
        assert path in _watched_files({project}, [])


def test_font_check_covers_booklets():
    """@relation(JK-CLI-042, scope=function)"""
    import tempfile
    from journalkit.checks import check_fonts

    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "book.pdf"
        pdf.write_bytes(b"/BaseFont /ABCDEF+Montserrat-Medium /BaseFont /Inter-Bold")
        lines = []
        assert check_fonts([(pdf, {"Montserrat", "Inter"}, False)], out=lines.append) == 0
        assert check_fonts([(pdf, {"Montserrat"}, False)], out=lines.append) == 1
        assert check_fonts([(pdf, {"Montserrat"}, True)], out=lines.append) == 1


def test_booklet_rejects_malformed_entries():
    """@relation(JK-DOC-060, JK-DOC-063, JK-DOC-072, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]")
        root = path.parent.parent
        (root / "templates" / "empty.yaml").write_text("templates: {t: {}}\npages: []\n")
        for bad, needle in (("pages: [empty]", "no pages"),
                            ("pages: [{document: daily, template: [x]}]", "template must be a name"),
                            ("pages: [daily/]", "no template ''"),
                            ("pages: [{document: daily, each: {day: [[1, 2]]}}]", "string or a number"),
                            ("pages: [{document: daily, each: {day: [null]}}]", "string or a number")):
            path.write_text(bad)
            _raises(lambda: jk_booklet.load(path), needle)
        path.write_text("booklet: same\npages: [daily]")
        (root / "booklets" / "twin.yaml").write_text("booklet: same\npages: [daily]")
        _raises(lambda: jk_booklet.load(path), "same", "twin.yaml")
        for bad in ("booklet: a/b", "booklet: [a]", "booklet: .hidden"):
            path.write_text(bad + "\npages: [daily]")
            _raises(lambda: jk_booklet.load(path), "plain name")


def test_booklet_sources_resolve_from_anywhere():
    """@relation(JK-PRJ-011, JK-PRJ-012, JK-PRJ-019, scope=function)"""
    import os
    import tempfile
    from journalkit import booklet as jk_booklet
    from journalkit.project import is_booklet, sources_to_booklets

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]")
        root = path.parent.parent
        (root / "booklets" / "a.yml").write_text("pages: [daily]")
        (root / "booklets" / ".hidden.yaml").write_text("pages: [daily]")
        found = [p.name for _, p in sources_to_booklets([str(root)])]
        assert found == ["a.yml", "book.yaml"], "sorted, .yml included, dot-files skipped"
        cwd = os.getcwd()
        try:
            os.chdir(root / "booklets")
            assert is_booklet(Path("book.yaml")), "a relative path is resolved first"
        finally:
            os.chdir(cwd)
        # --project supplies modules/icons/out; references stay with the booklet's project.
        elsewhere = Path(tmp) / "elsewhere"
        (elsewhere / "templates").mkdir(parents=True)
        assert len(jk_booklet.load(path, Project(elsewhere)).placements) == 2


def test_build_reports_booklet_problems():
    """@relation(JK-CLI-016, JK-CLI-015, JK-CLI-004, scope=function)"""
    import contextlib
    import io
    import tempfile
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "booklet: named\npages: [daily/back]")
        root = path.parent.parent
        (root / "booklets" / "z.yaml").write_text("pages: [nowhere]")
        real = cli._tool
        err = io.StringIO()
        try:
            cli._tool = lambda name: None
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                assert cli.main(["build", str(root)]) == 1
        finally:
            cli._tool = real
        text = err.getvalue()
        assert "inkscape" in text and "journalkit doctor" in text, text
        assert "error: z.yaml: booklet z" in text and "nowhere" in text, "each booklet fails alone"
        assert "z.yaml: z.yaml" not in text, "the file is named once"


def test_check_covers_booklet_pdfs():
    """@relation(JK-CLI-042, scope=function)"""
    import contextlib
    import io
    import tempfile
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["check", str(path.parent.parent)])
        assert "book.pdf" in out.getvalue(), "the booklet's PDF is part of the font check"
        path.write_text("pages: [missing]")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert cli.main(["check", str(path.parent.parent)]) == 1, "an unloadable booklet fails"


def test_watch_selects_what_to_rebuild():
    """@relation(JK-CLI-022, scope=function)"""
    import tempfile
    from journalkit.watch import referenced_documents, select_rebuild

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]", daily="a6", weekly="a6")
        root = path.parent.parent
        project = Project(root)
        other = root / "booklets" / "other.yaml"
        other.write_text("pages: [weekly]")
        daily, weekly = root / "templates" / "daily.yaml", root / "templates" / "weekly.yaml"
        pairs = [(project, daily), (project, weekly)]
        booklets = [(project, path), (project, other)]
        assert select_rebuild([path], pairs, booklets) == [(project, path)]
        assert select_rebuild([weekly], pairs, booklets) == [(project, weekly), (project, other)]
        icon = root / "icons" / "x.svg"
        assert select_rebuild([icon], pairs, booklets) == pairs + booklets
        # Watching one file: a sibling template rebuilds only the booklets using it.
        assert select_rebuild([weekly], [(project, daily)], booklets) == [(project, other)]
        assert select_rebuild([root / "booklets" / "new.yaml"], [(project, daily)], []) == []
        for broken in ("pages: 5", "pages: [{sequence: 5}]", "pages: [[1]]"):
            other.write_text(broken)
            assert referenced_documents(other) is None, broken
            assert (project, other) in select_rebuild([daily], pairs, booklets), \
                "an unreadable booklet is rebuilt rather than crashing the watcher"
        other.write_text("pages: [weekly]")
        # A template that won't decode is read by its stem, not fatal.
        weekly.write_bytes(b"document: weekly\n# caf\xe9\n")
        assert (project, other) in select_rebuild([weekly], pairs, booklets)
        # A deleted template took its document name with it: every booklet rebuilds.
        gone = root / "templates" / "gone.yaml"
        assert select_rebuild([gone], pairs, booklets) == booklets
        # Renaming a document rebuilds the booklets left using its old name.
        weekly.write_text(SPREAD % {"name": "wk", "size": "a6"})
        assert (project, other) in select_rebuild([weekly], pairs, booklets)


# -------------------------------------------------------------------------- binding
def _read_folded(plan):
    """Reading order of signatures folded from ``plan``'s sheets.

    Nested sheets read: down through the sheets, front right then back left;
    then back up, back right then front left.
    """
    order = []
    for front, back in plan:
        order += [front.right, back.left]
    for front, back in reversed(plan):
        order += [back.right, front.left]
    return order


def _signatures(plan, sheets_per_signature):
    """Split a plan into its signatures (the last one may be shorter)."""
    size = sheets_per_signature or len(plan)
    return [plan[i:i + size] for i in range(0, len(plan), size)]


def test_signature_arrangement_reads_in_order_when_folded():
    """@relation(JK-DOC-082, JK-DOC-083, JK-DOC-084, JK-DOC-085, scope=function)"""
    from journalkit.imposition import blanks, sheets

    for count in range(1, 42):
        for per in (None, 1, 2, 4):
            plan = sheets(count, per)
            order = []
            for signature in _signatures(plan, per):
                order += _read_folded(signature)
            pages = [i for i in order if i is not None]
            assert pages == list(range(count)), (count, per, order)
            assert all(i is None for i in order[count:]), "blanks only at the end"
            assert blanks(count, per) == len(order) - count < 4
            if per:
                full = [s for s in _signatures(plan, per)][:-1]
                assert all(len(s) == per for s in full), "every signature but the last is full"
    first_front, first_back = sheets(8)[0]
    assert (first_front.left, first_front.right) == (7, 0), "the outer sheet carries the covers"
    assert sheets(0) == []


def test_binding_options_are_validated():
    """@relation(JK-DOC-080, JK-DOC-084, JK-DOC-086, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet
    from journalkit.imposition import Binding

    assert Binding.parse(None, "b") == Binding(style="sequential", flip="short")
    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "pages: [daily]")
        for bad, needle in (("{style: perfect}", "perfect"),
                            ("{style: signatures, sheets_per_signature: 0}", "positive"),
                            ("{flip: sideways}", "sideways"),
                            ("{proof: yes please}", "proof"),
                            ("{colour: red}", "colour"),
                            ("{proof: true}", "only apply to style: signatures"),
                            ("{style: sequential, flip: long}", "flip")):
            path.write_text("binding: %s\npages: [daily]" % bad)
            _raises(lambda: jk_booklet.load(path), needle)


def test_signature_sheets_are_two_pages_wide():
    """@relation(JK-DOC-082, JK-DOC-086, scope=function)"""
    from journalkit.imposition import Side, sheet_side

    page = '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="95mm" ' \
           'height="172mm" viewBox="0 0 95 172"><rect/></svg>'
    svg = sheet_side(Side(1, None), [page, page], 95, 172)
    assert 'width="190mm" height="172mm"' in svg
    nested = re.findall(r"<svg [^>]*>", svg)[1]
    assert 'x="0"' in nested and 'width="95"' in nested and "mm" not in nested, \
        "a page is placed in the sheet's own units"
    assert svg.count("<rect/>") == 1, "a blank half draws nothing"
    assert "rotate(180" not in svg
    assert "rotate(180 95 86)" in sheet_side(Side(0, 1), [page, page], 95, 172, turn=True)

    # Two pages defining the same id stay apart on one sheet.
    shared = page.replace("<rect/>", '<defs><linearGradient id="g"/></defs>'
                          '<rect fill="url(#g)"/><use href="#g"/>')
    svg = sheet_side(Side(0, 1), [shared, shared], 95, 172)
    ids = re.findall(r'id="([^"]+)"', svg)
    assert len(ids) == 2 and len(set(ids)) == 2, ids
    for name in ids:
        assert "url(#%s)" % name in svg and 'href="#%s"' % name in svg


def test_signatures_need_one_page_size():
    """@relation(JK-DOC-087, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), "binding: {style: signatures}\npages: [daily, wide]",
                                daily="a6", wide="a5")
        _raises(lambda: jk_booklet.load(path), "page 3 (wide/front)", "signatures")
        path.write_text("pages: [daily, wide]")
        assert any("148" in w for w in jk_booklet.load(path).warnings), "sequential only warns"


def test_build_binds_signatures_with_a_proof():
    """@relation(JK-DOC-081, JK-DOC-082, JK-DOC-085, JK-DOC-088, JK-CLI-016, JK-PRJ-017, scope=function)"""
    import contextlib
    import io
    import shutil
    import tempfile
    from journalkit import booklet as jk_booklet
    from journalkit import cli

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
booklet: bound
binding: {style: signatures, sheets_per_signature: 1, proof: true}
pages: [daily, daily, daily]
""")
        root = path.parent.parent
        (root / "templates" / "bound-pages.yaml").write_text(
            "document: bound-pages\ntemplates: {t: {}}\n")
        _raises(lambda: jk_booklet.load(path), "bound-pages", "proof")
        (root / "templates" / "bound-pages.yaml").unlink()
        if not (shutil.which("inkscape") and shutil.which("gs")):
            print("     (skipped: inkscape and gs are not installed)")
            return
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            assert cli.main(["build", str(root)]) == 0
        assert "+ 2 blank" in log.getvalue(), "the padding is reported"
        document = spec.load(root / "templates" / "daily.yaml")

        def pdf_pages(name):
            data = (root / "out" / name).read_bytes()
            boxes = {tuple(round(float(v) * 25.4 / 72, 1) for v in m.split()[2:])
                     for m in re.findall(rb"/MediaBox\s*\[([^\]]*)\]", data)}
            return len(re.findall(rb"/Type\s*/Page[^s]", data)), boxes

        count, boxes = pdf_pages("bound.pdf")
        assert count == 2 * 2, "6 pages in 1-sheet signatures: 2 sheets, 2 sides each"
        assert boxes == {(round(2 * document.width, 1), round(document.height, 1))}
        count, boxes = pdf_pages("bound-pages.pdf")
        assert count == 6 and boxes == {(round(document.width, 1), round(document.height, 1))}


def test_zero_is_a_value_not_an_absence():
    """@relation(JK-DOC-070, scope=function)"""
    import tempfile

    page = """
vars: {n: 0}
templates:
  t:
    content:
      - {type: box, height: 10, label: "%s"}
      - {type: habit_grid, habits: ["%s"]}
      - {type: fields, columns: ["%s"]}
      - {type: checklist, rows: 1, labels: ["%s"]}
"""
    with tempfile.TemporaryDirectory() as tmp:
        counts = []
        for text in ("${n}", "0"):
            document = spec.load(_document(page % ((text,) * 4), Path(tmp)))
            svg = Renderer(document).render_all()[0][1]
            counts.append(svg.count("<path"))
        assert counts[0] == counts[1], "a variable holding 0 draws as the text 0"


def test_a_template_must_be_a_mapping():
    """@relation(JK-DOC-011, scope=function)"""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = _document("templates: {a: {}, b: notadict}\npages: [a]", Path(tmp))
        _raises(lambda: spec.load(path), "template b", "mapping")
        path = _document("vars: {m: 5}\ntemplates: {a: {margins: {top: '${m}'}}}", Path(tmp))
        _raises(lambda: spec.load(path), "page a", "margins")


def test_variables_are_refused_in_a_theme():
    """@relation(JK-DOC-070, JK-DOC-073, scope=function)"""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        for source in ("templates: {t: {theme: {ink: '${x}'}}}",
                       "theme: {ink: '${x}'}\ntemplates: {t: {}}"):
            path = _document(source, Path(tmp))
            _raises(lambda: spec.load(path), "theme")


def test_booklet_outputs_never_collide():
    """@relation(JK-DOC-060, JK-DOC-088, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
booklet: book
binding: {style: signatures, proof: true}
pages: [daily]
""")
        other = path.parent / "other.yaml"
        other.write_text("booklet: book-pages\npages: [daily]")
        _raises(lambda: jk_booklet.load(path), "book-pages", "other.yaml")
        _raises(lambda: jk_booklet.load(other), "proof", "book.yaml")
        # A document named by a number works as a bare entry too.
        (path.parent.parent / "templates" / "2026.yaml").write_text(
            SPREAD % {"name": 2026, "size": "a6"})
        other.write_text("booklet: year\npages: [2026]")
        assert len(jk_booklet.load(other).placements) == 2
        # Case-insensitive file systems would merge Daily.pdf and daily.pdf.
        other.write_text("booklet: Daily\npages: [daily]")
        _raises(lambda: jk_booklet.load(other), "Daily", "daily.yaml")
        other.write_text("booklet: BOOK-Pages\npages: [daily]")
        _raises(lambda: jk_booklet.load(path), "proof", "other.yaml")
        # A document built alone can't overwrite a booklet's PDF or proof either.
        from journalkit.cli import build_document
        other.unlink()
        root = path.parent.parent
        for clash in ("Book", "book-pages"):
            clashing = root / "templates" / "c.yaml"
            clashing.write_text(SPREAD % {"name": clash, "size": "a6"})
            _raises(lambda: build_document(clashing, root / "out", log=lambda *a: None),
                    "book.yaml")
        clashing.unlink()
        # A numeric template name is a name like any other.
        (root / "templates" / "m.yaml").write_text(
            "document: m\ntemplates: {1: {content: []}}\npages: [{template: 1}]")
        for entry in ("m/1", "{document: m, template: 1}"):
            path.write_text("pages: [%s]" % entry)
            assert len(jk_booklet.load(path).placements) == 1, entry
        path.write_text("pages: [m/2]")
        _raises(lambda: jk_booklet.load(path), "templates: 1")


def test_booklet_keys_and_errors_help():
    """@relation(JK-DOC-060, JK-DOC-063, scope=function)"""
    import tempfile
    from journalkit import booklet as jk_booklet

    with tempfile.TemporaryDirectory() as tmp:
        path = _booklet_project(Path(tmp), """
x-spread: &spread [daily/front, daily/back]
pages: [{sequence: *spread}]
""")
        assert len(jk_booklet.load(path).placements) == 2, "x- keys hold anchors"
        path.write_text("document: d\ntemplates: {}\npages: []")
        _raises(lambda: jk_booklet.load(path), "Documents go in templates/")
        daily = path.parent.parent / "templates" / "daily.yaml"
        daily.write_text(daily.read_text().replace("vars: {day: \"\", week: 0}",
                                                   "vars: {day: \"\", week: 0.5}")
                         .replace("${week}", "${week:02d}"))
        path.write_text("pages: [daily, daily]")
        book = jk_booklet.load(path)
        _raises(lambda: jk_booklet.render(book), "page 1 (daily/front)", "week")


def test_example_booklet():
    """@relation(JK-QA-002, scope=function)"""
    from journalkit import booklet as jk_booklet

    book = jk_booklet.load(EXAMPLE / "booklets" / "journal.yaml")
    assert not book.warnings, book.warnings
    used = {d.name for d in book.documents()}
    assert used == {spec.load(t).name for t in Project(EXAMPLE).templates()}, \
        "the booklet draws on every document"
    # Each daily recto and the verso after it share the weekday the booklet set.
    for here, after in zip(book.placements, book.placements[1:]):
        if here.page.template == "daily-front":
            assert here.values.get("weekday"), "the booklet supplies the weekday"
            assert after.values.get("weekday") == here.values["weekday"]
    labels = [p.label for p in book.placements]
    assert len(labels) > len(set(labels)), "pages repeat"
    assert book.binding.style == "signatures" and book.binding.proof
    assert (book.binding.sheets_per_signature or 0) * 4 < len(book.placements), \
        "more than one signature"
    for template in Project(EXAMPLE).templates():
        document = spec.load(template)
        assert any("${page}" in str(d) for d in document.decorations), \
            "%s numbers its pages with a variable" % document.name


# --------------------------------------------------------------------------
if __name__ == "__main__":
    failures = 0
    for name, function in sorted(globals().items()):
        if not name.startswith("test_") or not callable(function):
            continue
        try:
            function()
            print("ok   %s" % name)
        except AssertionError as exc:
            failures += 1
            print("FAIL %s: %s" % (name, exc))
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print("ERR  %s: %s: %s" % (name, type(exc).__name__, exc))
    print("\n%s" % ("all tests passed" if not failures else "%d failure(s)" % failures))
    raise SystemExit(1 if failures else 0)
