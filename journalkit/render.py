"""Turning a :class:`~journalkit.spec.Document` into SVG pages."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from .geometry import Rect
from .icons import IconSet
from .layout import layout_stack
from .numbering import number
from .modules import build
from .svg import Canvas
from .units import fmt, mm, snap
from .variables import substitute


@dataclass(frozen=True)
class Frame:
    """Maps the coordinates modules draw in onto the physical sheet.

    A portrait page draws straight onto the sheet. A landscape page is drawn
    in a turned coordinate system — ``u`` across, ``v`` down, as the reader
    sees it with the binding at the bottom — and placed on the sheet with one
    rotation. ``turn`` is how far that drawing is rotated on the sheet: 90
    (clockwise) for a recto, whose binding is on the left; -90 for a verso.

    Margins, decorations and the dot lattice belong to the sheet, so they
    are worked out in sheet coordinates and converted with this.
    """

    width: float          # the sheet, in mm
    height: float
    turn: int = 0

    @classmethod
    def for_page(cls, width: float, height: float, side: str, orientation: str) -> "Frame":
        if orientation == "landscape":
            return cls(width, height, -90 if side == "left" else 90)
        return cls(width, height, 0)

    @property
    def size(self) -> tuple[float, float]:
        """Width and height as the modules see them."""
        return (self.height, self.width) if self.turn else (self.width, self.height)

    @property
    def transform(self) -> str | None:
        """The SVG transform taking local coordinates onto the sheet.

        The matrices are :meth:`to_page` written as SVG's
        ``matrix(a, b, c, d, e, f)``, i.e. ``x = a·u + c·v + e`` and
        ``y = b·u + d·v + f``. Keep the two in step.
        """
        if self.turn == 90:
            return "matrix(0,1,-1,0,%s,0)" % fmt(self.width)
        if self.turn == -90:
            return "matrix(0,-1,1,0,0,%s)" % fmt(self.height)
        return None

    def to_page(self, u: float, v: float) -> tuple[float, float]:
        """Local ``(u, v)`` to sheet ``(x, y)``.

        Turned 90: local ``u`` runs down the sheet and local ``v`` runs from
        the outer edge in towards the binding, so local top is the outer
        edge and local bottom the binding. Turned -90 is the mirror image.
        """
        if self.turn == 90:
            return self.width - v, u
        if self.turn == -90:
            return v, self.height - u
        return u, v

    def to_local(self, x: float, y: float) -> tuple[float, float]:
        """Sheet ``(x, y)`` to local ``(u, v)``; the inverse of :meth:`to_page`."""
        if self.turn == 90:
            return y, self.width - x
        if self.turn == -90:
            return self.height - y, x
        return x, y

    def _rect(self, rect: Rect, convert) -> Rect:
        x1, y1 = convert(rect.x, rect.y)
        x2, y2 = convert(rect.right, rect.bottom)
        return Rect(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))

    def rect_to_page(self, rect: Rect) -> Rect:
        return self._rect(rect, self.to_page)

    def rect_to_local(self, rect: Rect) -> Rect:
        return self._rect(rect, self.to_local)


@dataclass
class RenderContext:
    """Everything a module can see beyond its own spec."""

    theme: object
    icons: IconSet
    grid: float
    default_gap: float
    dots: object
    page: Rect
    content: Rect
    side: str
    debug: bool = False
    warnings: list = field(default_factory=list)
    #: How ``page``/``content`` (and everything modules draw) map onto the
    #: sheet. The renderer always sets one; ``frame.turn == 0`` is portrait.
    #: ``None`` (a context built by hand, as in tests) is treated as portrait.
    frame: Frame | None = None

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    # -- the page-wide dot lattice ----------------------------------------
    def dot_points(self, rect: Rect, spacing=None, origin=None, inset=0.0, exclude=()):
        """Lattice points strictly inside ``rect`` and outside every ``exclude``.

        The lattice is anchored to the *page*, not to the module, which is what
        keeps dots lined up across every module on the page.  ``exclude`` drops
        individual points without shifting the rest, so knocking a hole out for
        a label leaves the surviving dots on the same lattice.

        On a landscape page ``rect`` and ``exclude`` are in the turned
        coordinates modules draw in, and so is an ``origin`` override; the
        lattice is still the sheet's, so the dots line up with the facing page.
        """
        frame = self.frame
        if frame is not None and frame.turn:
            if origin is not None:
                origin = frame.to_page(*origin)
            rect = frame.rect_to_page(rect)
            exclude = [frame.rect_to_page(r) for r in exclude]
            for x, y in self._lattice(rect, spacing, origin, inset, exclude):
                yield frame.to_local(x, y)
            return
        yield from self._lattice(rect, spacing, origin, inset, exclude)

    def _lattice(self, rect, spacing, origin, inset, exclude):
        spacing = spacing or self.dots.spacing
        ox, oy = origin or self.dots.origin
        area = rect.inset(inset) if inset else rect
        first_i = math.ceil((area.x - ox) / spacing - 1e-9)
        last_i = math.floor((area.right - ox) / spacing + 1e-9)
        first_j = math.ceil((area.y - oy) / spacing - 1e-9)
        last_j = math.floor((area.bottom - oy) / spacing + 1e-9)
        for j in range(first_j, last_j + 1):
            y = oy + j * spacing
            if not (area.y < y < area.bottom):
                continue
            for i in range(first_i, last_i + 1):
                x = ox + i * spacing
                if not (area.x < x < area.right):
                    continue
                if any(r.contains_point(x, y, strict=False) for r in exclude):
                    continue
                yield x, y

    def draw_dots(self, canvas: Canvas, rect: Rect, options=None, exclude=()) -> None:
        config = options if isinstance(options, dict) else {}
        spacing = mm(config["spacing"]) if "spacing" in config else None
        radius = mm(config.get("radius", self.dots.radius))
        colour = config.get("colour", config.get("color", self.dots.colour))
        opacity = float(config.get("opacity", self.dots.opacity))
        inset = mm(config.get("inset", self.dots.inset))
        origin = config.get("origin")
        if origin is not None:
            origin = (mm(origin[0]), mm(origin[1]))

        points = list(self.dot_points(rect, spacing, origin, inset, exclude))
        if not points:
            return
        canvas.open_group(fill=colour, fill_opacity=None if opacity >= 1 else opacity)
        for x, y in points:
            canvas.circle(x, y, radius)
        canvas.close_group()


def _anchor_x(name, offset, page: Rect, content: Rect, side: str) -> float:
    """Resolve a horizontal anchor.

    For ``inner``/``outer`` a positive offset moves *away from the text block
    towards the nearer page edge*, so a decoration mirrors correctly between a
    recto and a verso without changing its spec.
    """
    binding_left = side != "left"
    table = {
        "left": page.x + offset,
        "right": page.right - offset,
        "center": page.cx + offset,
        "content_left": content.x + offset,
        "content_right": content.right - offset,
        "content_center": content.cx + offset,
        "inner": (content.x - offset) if binding_left else (content.right + offset),
        "outer": (content.right + offset) if binding_left else (content.x - offset),
    }
    if name not in table:
        raise ValueError("unknown x anchor %r (known: %s)" % (name, ", ".join(sorted(table))))
    return table[name]


def _anchor_y(name, offset, page: Rect, content: Rect) -> float:
    table = {
        "top": page.y + offset,
        "bottom": page.bottom - offset,
        "middle": page.cy + offset,
        "content_top": content.y + offset,
        "content_bottom": content.bottom - offset,
        "content_middle": content.cy + offset,
    }
    if name not in table:
        raise ValueError("unknown y anchor %r (known: %s)" % (name, ", ".join(sorted(table))))
    return table[name]


def _coord(value, axis, page, content, side, default):
    if value is None:
        return default
    if isinstance(value, dict):
        anchor = value.get("from", "left" if axis == "x" else "top")
        offset = mm(value.get("offset", 0))
        if axis == "x":
            return _anchor_x(anchor, offset, page, content, side)
        return _anchor_y(anchor, offset, page, content)
    if isinstance(value, str):
        if axis == "x":
            return _anchor_x(value, 0.0, page, content, side)
        return _anchor_y(value, 0.0, page, content)
    return mm(value)


def _extent(value, page_extent, content_extent, default):
    if value is None:
        return default
    if value == "full":
        return page_extent
    if value == "content":
        return content_extent
    return mm(value)


def resolve_placement(at: dict | None, page: Rect, content: Rect, side: str) -> Rect:
    """Turn a decoration's ``at:`` mapping into a page-space rect."""
    at = at or {}
    x = _coord(at.get("x"), "x", page, content, side, content.x)
    y = _coord(at.get("y"), "y", page, content, side, content.y)
    w = _extent(at.get("width"), page.w, content.w, content.right - x)
    h = _extent(at.get("height"), page.h, content.h, content.bottom - y)
    return Rect(x, y, w, h)


class Renderer:
    def __init__(self, document, debug: bool = False, background: str | None = "#ffffff"):
        self.doc = document
        self.debug = debug
        self.background = background
        self.icons = IconSet(document.icon_dirs)
        self.warnings: list[str] = []
        self._numbers = None

    def frame(self, page_spec) -> Frame:
        return Frame.for_page(self.doc.width, self.doc.height, page_spec.side,
                              page_spec.orientation)

    def sheet_rect(self, page_spec) -> tuple[Rect, Rect]:
        """The page and text block on the physical sheet, margins applied."""
        page = Rect(0.0, 0.0, self.doc.width, self.doc.height)
        margins = page_spec.margins or self.doc.margins
        top, right, bottom, left = margins.for_side(page_spec.side)
        content = Rect(left, top, self.doc.width - left - right, self.doc.height - top - bottom)
        return page, content

    def content_rect(self, page_spec) -> tuple[Rect, Rect]:
        """The page and text block as the page's modules see them.

        The same as :meth:`sheet_rect` for a portrait page; turned for a
        landscape one, so its content is laid out across the long side.
        """
        page, content = self.sheet_rect(page_spec)
        frame = self.frame(page_spec)
        return frame.rect_to_local(page), frame.rect_to_local(content)

    def _context(self, page_spec, theme, page, content, frame, warnings=None) -> RenderContext:
        return RenderContext(
            theme=theme,
            icons=self.icons,
            grid=self.doc.grid,
            default_gap=page_spec.gap if page_spec.gap is not None else self.doc.default_gap,
            dots=self.doc.dots,
            page=page,
            content=content,
            side=page_spec.side,
            debug=self.debug,
            frame=frame,
            warnings=[] if warnings is None else warnings,
        )

    def variables(self, page_spec, page=None, pages: int | None = None,
                  booklet: str = "", values: dict | None = None) -> dict:
        """Every variable a page can use, built-ins included.

        ``page`` and ``pages`` count within the output being built: the
        document when omitted, numbered as its pages ask
        (:mod:`journalkit.numbering`), or the booklet the caller is
        assembling, which passes what its own count gives.
        ``values`` are a booklet's, already narrowed to what the page declares.
        """
        if page is None or pages is None:
            numbers, counted = self.numbers()
            if page is None:
                index = next((i for i, p in enumerate(self.doc.pages) if p is page_spec), None)
                page = (numbers[index] if index is not None
                        else number([(page_spec.numbering, None)])[0][0])
            if pages is None:
                pages = counted
        return {**page_spec.vars, **(values or {}), "page": page, "pages": pages,
                "document": self.doc.name, "booklet": booklet}

    def numbers(self) -> tuple[list, int]:
        """``${page}`` for each of the document's pages, and ``${pages}``."""
        if self._numbers is None:
            try:
                self._numbers = number([(p.numbering, p.start) for p in self.doc.pages])
            except ValueError as exc:
                raise ValueError("%s: %s" % (self.doc.name, exc)) from None
        return self._numbers

    def resolve(self, page_spec, variables: dict):
        """The page with every ``${name}`` in its content and decorations filled in."""
        try:
            return replace(page_spec,
                           content=substitute(page_spec.content, variables),
                           decorations=substitute(page_spec.decorations, variables))
        except ValueError as exc:
            raise ValueError("%s / %s: %s" % (self.doc.name, page_spec.name, exc)) from None

    def render_page(self, page_spec, variables: dict | None = None) -> tuple[Canvas, RenderContext]:
        """Render one page; returns the canvas and the context its content saw.

        ``variables`` default to the page's place in its own document.
        """
        if variables is None:
            variables = self.variables(page_spec)
        page_spec = self.resolve(page_spec, variables)
        try:
            shared = substitute(self.doc.decorations, variables)
        except ValueError as exc:
            raise ValueError("%s / %s: %s" % (self.doc.name, page_spec.name, exc)) from None
        theme = self.doc.theme.derive(page_spec.theme)
        frame = self.frame(page_spec)
        sheet_page, sheet_content = self.sheet_rect(page_spec)
        page, content = self.content_rect(page_spec)
        ctx = self._context(page_spec, theme, page, content, frame)
        # Decorations are furniture of the physical sheet (a rule beside the
        # binding stays beside the binding), so they never turn with the page.
        # Callers read warnings off the context this returns, so a warning
        # raised while drawing decorations has to land in the same list.
        sheet = ctx if not frame.turn else self._context(
            page_spec, theme, sheet_page, sheet_content,
            Frame(self.doc.width, self.doc.height), warnings=ctx.warnings)

        canvas = Canvas(self.doc.width, self.doc.height, self.background)
        # The module grid is anchored to the sheet, so the overlay is too.
        if self.debug:
            self._draw_debug(canvas, sheet, sheet_page, sheet_content)
        decorations = list(shared) + list(page_spec.decorations)
        self._draw_decorations(canvas, sheet, decorations, sheet_page, sheet_content, above=False)

        if frame.turn:
            canvas.comment("landscape: drawn turned %+d degrees" % frame.turn)
            canvas.open_group(transform=frame.transform)
        if page_spec.content:
            canvas.comment("content")
            children = [build(spec, ctx) for spec in page_spec.content]
            for placement in layout_stack(children, content, ctx.default_gap, ctx.grid, ctx):
                placement.module.draw(canvas, placement.rect)
        if frame.turn:
            canvas.close_group()

        self._draw_decorations(canvas, sheet, decorations, sheet_page, sheet_content, above=True)

        for message in ctx.warnings:
            self.warnings.append("%s: %s" % (page_spec.name, message))
        return canvas, ctx

    def _draw_decorations(self, canvas, ctx, decorations, page, content, above) -> None:
        selected = [d for d in decorations if bool(d.get("above", False)) == above]
        if not selected:
            return
        canvas.comment("decorations (%s content)" % ("above" if above else "below"))
        for spec in selected:
            spec = dict(spec)
            at = spec.pop("at", None)
            if "edge" in spec:  # shorthand: a full-length rule beside an edge
                edge = spec.pop("edge")
                offset = spec.pop("offset", 0)
                if edge in ("inner", "outer", "left", "right", "center"):
                    at = {"x": {"from": edge, "offset": offset}, "y": 0, "width": 0, "height": "full"}
                    spec.setdefault("orientation", "vertical")
                else:
                    at = {"y": {"from": edge, "offset": offset}, "x": 0, "height": 0, "width": "full"}
            spec.pop("above", None)
            rect = resolve_placement(at, page, content, ctx.side)
            build(spec, ctx).draw(canvas, rect)

    def _draw_debug(self, canvas, ctx, page, content) -> None:
        canvas.comment("debug overlay")
        canvas.open_group(stroke="#7fb2ff", stroke_width=0.05, fill="none")
        step = self.doc.grid
        x = snap(page.x, step, "ceil")
        while x <= page.right + 1e-9:
            canvas.line(x, 0, x, page.h)
            x += step
        y = snap(page.y, step, "ceil")
        while y <= page.bottom + 1e-9:
            canvas.line(0, y, page.w, y)
            y += step
        canvas.close_group()
        canvas.rect(content.x, content.y, content.w, content.h,
                    fill="none", stroke="#ff5f9e", stroke_width=0.15, stroke_dasharray="1 1")

    def render_all(self) -> list[tuple[str, str]]:
        """Render every page; returns ``[(page_name, svg_text), ...]``."""
        out = []
        for index, page_spec in enumerate(self.doc.pages, start=1):
            canvas, _ = self.render_page(page_spec)
            title = "%s / %s" % (self.doc.name, page_spec.name)
            out.append(("%02d-%s" % (index, page_spec.name), canvas.to_svg(title)))
        return out
