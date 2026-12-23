"""Booklets: pages from a project's documents, collated into one PDF.

A booklet lives in a project's ``booklets/`` directory and only lists pages;
it defines none of its own. Each entry refers to a document by its
``document:`` name — ``daily`` for every page of it, ``daily/front`` for the
page its ``front`` template makes — or groups entries in a ``sequence``.
Any entry can be repeated (``repeat: N``, optionally ``as: name``),
stepped over a list of values (``each: {name: [...]}``) or over dates
(``dates: {start: 2027-01-04, step: day}`` with ``as: name``), and can supply
values for the variables its pages declare (``vars:``)::

    booklet: journal
    vars: {year: 2027}
    pages:
      - monthly
      - sequence: [daily/front, daily/back]
        each: {weekday: [MON, TUE, WED, THU, FRI, SAT, SUN]}

Every page is drawn exactly as its document defines it; the booklet changes
only its position, its ``page`` number (``numbering:``, see
:mod:`journalkit.numbering`) and the values of variables the page declared.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import numbering as jk_numbering
from . import spec
from .imposition import Binding
from .project import Project
from .render import Renderer
from .variables import declared, iterations, references

ENTRY_KEYS = ("document", "template", "sequence", "repeat", "as", "each", "dates", "vars",
              "numbering")
BOOKLET_KEYS = ("booklet", "pages", "vars", "binding", "numbering")


@dataclass
class Placement:
    """One page of a booklet: which document page, and the values it gets."""

    document: spec.Document
    page: spec.PageSpec
    values: dict
    #: The page's numbering with the booklet's overrides applied.
    numbering: dict = field(default_factory=dict)
    #: Where the booklet's count restarts at this page, if it does.
    start: int | None = None

    @property
    def label(self) -> str:
        return "%s/%s" % (self.document.name, self.page.name)


@dataclass
class Booklet:
    name: str
    source: Path
    project: Project
    placements: list[Placement]
    warnings: list[str] = field(default_factory=list)
    binding: Binding = field(default_factory=Binding)

    def numbers(self) -> tuple[list, int]:
        """``${page}`` for each placement, and ``${pages}`` for the booklet."""
        try:
            return jk_numbering.number([(p.numbering, p.start) for p in self.placements])
        except ValueError as exc:
            raise ValueError("booklet %s: %s" % (self.name, exc)) from None

    def documents(self) -> list[spec.Document]:
        """Each document the booklet draws pages from, once, in first-use order."""
        seen: dict[str, spec.Document] = {}
        for placement in self.placements:
            seen.setdefault(placement.document.name, placement.document)
        return list(seen.values())


def _read(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:
        raise ValueError("%s: %s" % (path.name, exc)) from None
    if not isinstance(data, dict):
        raise ValueError("%s: a booklet must be a mapping with a pages: list" % path.name)
    return data


def booklet_name(path: Path) -> str:
    """A booklet's name without loading it: its ``booklet:`` key or stem."""
    try:
        data = yaml.safe_load(Path(path).read_text()) or {}
    except (yaml.YAMLError, OSError, ValueError):
        return Path(path).stem
    name = data.get("booklet") if isinstance(data, dict) else None
    return str(name) if name else Path(path).stem


def _wants_proof(path: Path) -> bool:
    try:
        data = yaml.safe_load(Path(path).read_text()) or {}
    except (yaml.YAMLError, OSError, ValueError):
        return False
    binding = data.get("binding") if isinstance(data, dict) else None
    return (isinstance(binding, dict) and binding.get("proof") is True
            and binding.get("style") == "signatures")


def output_clash(source: Path, name: str) -> str | None:
    """Why document ``name`` from ``source`` can't write ``<name>.pdf``, if so.

    A booklet's own load refuses a clash, but a document built alone (or
    renamed under watch) would otherwise overwrite the booklet's PDF.
    """
    source = Path(source).absolute()
    if source.parent.name != "templates":
        return None
    for other in Project(source.parent.parent.resolve()).booklets():
        other_name = booklet_name(other)
        if other_name.casefold() == name.casefold():
            return ("document %s has the same name as the booklet in %s; their PDFs "
                    "would overwrite each other" % (name, other.name))
        if (proof_name(other_name).casefold() == name.casefold()
                and _wants_proof(other)):
            return ("document %s would overwrite the proof of the booklet in %s"
                    % (name, other.name))
    return None


def _document_name(path: Path) -> str:
    """A document's name without loading it: its ``document:`` key or stem."""
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError, ValueError):
        return path.stem
    name = data.get("document") if isinstance(data, dict) else None
    if isinstance(name, dict):
        name = name.get("name")
    return str(name) if name else path.stem


def _split(entry) -> dict:
    """``"daily"`` / ``"daily/front"`` → the mapping form."""
    if isinstance(entry, int) and not isinstance(entry, bool):
        entry = str(entry)
    if isinstance(entry, str):
        document, slash, template = entry.partition("/")
        return {"document": document, **({"template": template} if slash else {})}
    return entry


def load(path: str | Path, project: Project | None = None) -> Booklet:
    """Read a booklet and resolve every page it places.

    References resolve against the documents in the booklet's own project
    (the directory holding its ``booklets/``); ``project``, when given, only
    supplies the ``modules/`` and ``icons/`` those documents load with, as
    ``--project`` does for a document.
    """
    # A booklet belongs to the project whose booklets/ it sits in, even as a
    # symlink to a file elsewhere — as project.is_booklet classifies it.
    placed = Path(path).absolute()
    path = placed.resolve()
    home = (Project(placed.parent.parent.resolve()) if placed.parent.name == "booklets"
            else Project.locate(path))
    if project is None:
        project = home
    data = _read(path)
    # Keys starting with "x-" are free for YAML anchors to live under.
    unknown = sorted(str(k) for k in set(data) - set(BOOKLET_KEYS)
                     if not str(k).startswith("x-"))
    if unknown:
        hint = ""
        if {"templates", "page", "document"} & set(unknown):
            hint = "; is this a document? Documents go in templates/"
        raise ValueError("%s: unknown key(s) %s (known: %s, and x-… for anchors)%s"
                         % (path.name, ", ".join(unknown), ", ".join(BOOKLET_KEYS), hint))
    name = data.get("booklet") or path.stem
    if (isinstance(name, bool) or not isinstance(name, (str, int))
            or any(c in str(name) for c in "/\\") or str(name).startswith(".")):
        raise ValueError("%s: booklet must be a plain name, usable as a file name, not %r"
                         % (path.name, name))
    name = str(name)
    where = "booklet %s" % name
    binding = Binding.parse(data.get("binding"), where)

    # Documents are loaded lazily, by name, so a broken document only fails
    # the booklets that use it.
    files = {}
    for template in home.templates():
        files.setdefault(_document_name(template), template)
    # Output names are compared without case: macOS and Windows file systems
    # ignore it, so Journal.pdf and journal.pdf are one file there.
    outputs = {n.casefold(): f for n, f in files.items()}
    if name.casefold() in outputs:
        raise ValueError("%s: %s has the same name as the document in %s; "
                         "their PDFs would overwrite each other"
                         % (path.name, where, outputs[name.casefold()].name))
    for other in home.booklets():
        if other == path:
            continue
        other_name = booklet_name(other).casefold()
        if binding.proof and other_name == proof_name(name).casefold():
            raise ValueError("%s: %s's proof %s.pdf would overwrite the booklet in %s"
                             % (path.name, where, proof_name(name), other.name))
        if name.casefold() == proof_name(other_name) and _wants_proof(other):
            raise ValueError("%s: %s would overwrite the proof of the booklet in %s"
                             % (path.name, where, other.name))
        if other_name == name.casefold():
            raise ValueError("%s: %s has the same name as the booklet in %s; "
                             "their PDFs would overwrite each other"
                             % (path.name, where, other.name))
    if binding.proof and proof_name(name).casefold() in outputs:
        raise ValueError("%s: %s's proof %s.pdf would overwrite the PDF of the document in %s"
                         % (path.name, where, proof_name(name),
                            outputs[proof_name(name).casefold()].name))
    documents: dict[str, spec.Document] = {}

    def document(ref: str, label: str) -> spec.Document:
        if ref not in documents:
            if ref not in files:
                raise ValueError("%s: unknown document %r (known: %s)"
                                 % (label, ref, ", ".join(sorted(files)) or "none"))
            documents[ref] = spec.load(files[ref], project)
        return documents[ref]

    entries = data.get("pages")
    if not isinstance(entries, list) or not entries:
        raise ValueError("%s: pages must be a non-empty list" % where)

    placements: list[Placement] = []
    set_names: set[str] = set()
    read_names: set[str] = set()    # what dates: in the booklet itself use
    # Entries (by their place in the file) whose restart has been applied:
    # one inside a repeated sequence is placed again, but restarts once.
    restarted: set[str] = set()

    def expand(entry, scope: dict, numbered: dict, label: str) -> None:
        entry = _split(entry)
        if not isinstance(entry, dict):
            raise ValueError("%s: an entry must be a name or a mapping, not %r" % (label, entry))
        extra = sorted(set(entry) - set(ENTRY_KEYS))
        if extra:
            raise ValueError("%s: unknown key(s) %s (known: %s)"
                             % (label, ", ".join(extra), ", ".join(ENTRY_KEYS)))
        if ("document" in entry) == ("sequence" in entry):
            raise ValueError("%s: give either document or sequence" % label)
        if "sequence" in entry and "template" in entry:
            raise ValueError("%s: template goes with document, not sequence" % label)

        values = declared(entry.get("vars"), label + ": vars")
        numbering = jk_numbering.parse(entry.get("numbering"), label)
        loops = iterations(entry, label, {**scope, **values})
        read_names.update(references(entry.get("dates")))
        set_names.update(values, loops[0])

        if "sequence" in entry:
            children = entry["sequence"]
            if not isinstance(children, list) or not children:
                raise ValueError("%s: sequence must be a non-empty list" % label)
        else:
            if not isinstance(entry["document"], (str, int)) or isinstance(entry["document"], bool):
                raise ValueError("%s: document must be a name, not %r" % (label, entry["document"]))
            doc = document(str(entry["document"]), label)
            template = entry.get("template")
            if template is not None and (isinstance(template, bool)
                                         or not isinstance(template, (str, int))):
                raise ValueError("%s: template must be a name, not %r" % (label, template))
            if template is not None:
                template = str(template)
            if template is None:
                pages = doc.pages
                if not pages:
                    raise ValueError("%s: document %r has no pages (templates: %s)"
                                     % (label, doc.name, ", ".join(map(str, doc.templates)) or "none"))
            elif template in doc.templates:
                pages = [doc.templates[template]]
            else:
                raise ValueError("%s: document %r has no template %r (templates: %s)"
                                 % (label, doc.name, template,
                                    ", ".join(map(str, doc.templates)) or "none"))

        overrides = {**numbered, **jk_numbering.page_keys(numbering)}
        first = len(placements)
        for loop in loops:
            inner = {**scope, **values, **loop}
            if "sequence" in entry:
                for index, child in enumerate(children, start=1):
                    expand(child, inner, overrides, "%s > sequence[%d]" % (label, index))
            else:
                for page in pages:
                    fixed = sorted(set(inner) & page.dates_from)
                    if fixed:
                        raise ValueError(
                            "%s: sets %s, but document %s's dates: for page %s fix "
                            "it, or were worked out from it; step through the dates in "
                            "the booklet instead" % (label, ", ".join(fixed), doc.name,
                                                     page.name))
                    placements.append(Placement(
                        doc, page, {k: v for k, v in inner.items() if k in page.vars},
                        {**page.numbering, **overrides}))
        # The count restarts once, at the entry's first page, however often
        # it or a sequence around it repeats; an entry nearer that page has
        # already set its own restart, and that one wins.
        if "start" in numbering and label not in restarted:
            restarted.add(label)
            if placements[first].start is None:
                placements[first].start = numbering["start"]

    top = declared(data.get("vars"), where + ": vars")
    top_numbering = jk_numbering.parse(data.get("numbering"), where + ": numbering")
    set_names.update(top)
    for index, entry in enumerate(entries, start=1):
        expand(entry, top, jk_numbering.page_keys(top_numbering),
               "%s: pages[%d]" % (where, index))
    if placements and "start" in top_numbering and placements[0].start is None:
        placements[0].start = top_numbering["start"]

    if not placements:
        raise ValueError("%s: places no pages" % where)
    booklet = Booklet(name=name, source=path, project=project, placements=placements,
                      binding=binding)
    booklet.warnings.extend(_consistency(placements, set_names - read_names, binding, where))
    return booklet


def proof_name(name: str) -> str:
    """The file stem of a booklet's reading-order proof."""
    return "%s-pages" % name


def _consistency(placements: list[Placement], set_names: set[str],
                 binding: Binding = Binding(), where: str = "booklet") -> list[str]:
    """Warnings for likely mistakes that can still be deliberate.

    A page of another size can be deliberate in a sequential PDF, but not on
    a folded sheet it shares with another page: there it is an error.
    """
    warnings = []
    declared_anywhere = set().union(*(p.page.vars for p in placements))
    for name in sorted(set_names - declared_anywhere):
        warnings.append("variable %r is set but no page in the booklet declares it" % name)

    first = placements[0].document
    for position, placement in enumerate(placements, start=1):
        expected = "right" if position % 2 else "left"
        side = placement.page.side
        if side != expected:
            warnings.append("page %d (%s) has side: %s, but an %s position is a %s"
                            % (position, placement.label, side,
                               "odd" if position % 2 else "even",
                               "recto (side: right)" if position % 2 else "verso (side: left)"))
        doc = placement.document
        if abs(doc.width - first.width) > 1e-6 or abs(doc.height - first.height) > 1e-6:
            if binding.style == "signatures":
                raise ValueError("%s: page %d (%s) is %g × %g mm, but signatures need every "
                                 "page the size of the first, %g × %g mm"
                                 % (where, position, placement.label, doc.width, doc.height,
                                    first.width, first.height))
            warnings.append("page %d (%s) is %g × %g mm; the booklet's first page is %g × %g mm"
                            % (position, placement.label, doc.width, doc.height,
                               first.width, first.height))
    return warnings


def render(booklet: Booklet, *, debug: bool = False,
           background: str | None = "#ffffff") -> list[tuple[str, str]]:
    """Render every page; returns ``[(name, svg_text), ...]`` in booklet order.

    Warnings from drawing (a height snapped, an overflow) are added to
    ``booklet.warnings`` once each, however many times the page repeats.
    """
    renderers: dict[str, Renderer] = {}
    numbers, total = booklet.numbers()
    out = []
    for position, placement in enumerate(booklet.placements, start=1):
        doc = placement.document
        renderer = renderers.get(doc.name)
        if renderer is None:
            renderer = renderers[doc.name] = Renderer(doc, debug=debug, background=background)
        variables = renderer.variables(placement.page, numbers[position - 1], total, booklet.name,
                                       placement.values)
        try:
            canvas, _ = renderer.render_page(placement.page, variables)
        except ValueError as exc:
            raise ValueError("booklet %s: page %d (%s): %s"
                             % (booklet.name, position, placement.label, exc)) from None
        title = "%s / %s / %s" % (booklet.name, doc.name, placement.page.name)
        out.append(("%03d-%s-%s" % (position, doc.name, placement.page.name),
                    canvas.to_svg(title)))

    seen = set(booklet.warnings)
    for name, renderer in renderers.items():
        for message in renderer.warnings:
            message = "%s/%s" % (name, message)
            if message not in seen:
                seen.add(message)
                booklet.warnings.append(message)
    return out


def referenced_documents(path: Path) -> set[str] | None:
    """The document names a booklet refers to, read without loading anything.

    ``None`` when the file cannot be read, so a caller can play safe.
    """
    try:
        data = _read(Path(path))
    except (ValueError, OSError):
        return None
    names: set[str] = set()

    def walk(entries) -> bool:
        if not isinstance(entries, list):
            return False
        for entry in entries:
            entry = _split(entry)
            if not isinstance(entry, dict):
                return False
            if "document" in entry:
                names.add(str(entry["document"]))
            if "sequence" in entry and not walk(entry["sequence"]):
                return False
        return True

    return names if walk(data.get("pages")) else None
