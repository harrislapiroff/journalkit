"""The ``journalkit`` command.

Every subcommand works on a *project directory* — a folder holding
``templates/*.yaml`` and optionally ``booklets/*.yaml``, ``modules/*.py`` and
``icons/*.svg`` (see :mod:`journalkit.project`). SOURCE arguments may be project directories or
single YAML files; with none, the working directory is the project.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__, spec
from .modules import REGISTRY
from .project import Project, sources_to_booklets, sources_to_documents
from .render import Renderer

SCAFFOLD = Path(__file__).resolve().parent / "scaffold"


# ---------------------------------------------------------------- export
def _tool(name: str) -> str | None:
    return shutil.which(name)


def _run(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("%s failed:\n%s%s" % (command[0], result.stdout, result.stderr))


def svg_to_pdf(svg_paths: list[Path], out_pdf: Path) -> None:
    """Convert with Inkscape (fonts embedded), then concatenate with Ghostscript."""
    inkscape = _tool("inkscape")
    if not inkscape:
        raise RuntimeError("inkscape not found on PATH; install it or drop --pdf")

    with tempfile.TemporaryDirectory() as tmp:
        # One Inkscape process for every page: starting it is most of the
        # cost of a page. Given several files and no --export-filename, it
        # writes each beside its input, so the inputs are copied in first.
        sources = []
        for index, svg in enumerate(svg_paths):
            source = Path(tmp) / ("%04d.svg" % index)
            shutil.copyfile(svg, source)
            sources.append(source)
        _run([inkscape, "--export-type=pdf", "--export-area-page"] + [str(s) for s in sources])
        parts = [source.with_suffix(".pdf") for source in sources]
        missing = [p.name for p in parts if not p.exists()]
        if missing:
            raise RuntimeError("inkscape wrote no PDF for %s" % ", ".join(missing))

        if len(parts) == 1:
            shutil.copyfile(parts[0], out_pdf)
            return
        gs = _tool("gs")
        if not gs:
            raise RuntimeError("ghostscript (gs) not found; needed to merge %d pages" % len(parts))
        _run([gs, "-dQUIET", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite",
              "-dPDFSETTINGS=/prepress", "-dAutoRotatePages=/None",
              "-sOutputFile=%s" % out_pdf] + [str(p) for p in parts])


def svg_to_png(svg_path: Path, out_png: Path, dpi: int) -> None:
    inkscape = _tool("inkscape")
    if not inkscape:
        raise RuntimeError("inkscape not found on PATH; needed for --png")
    _run([inkscape, "--export-type=png", "--export-area-page", "--export-dpi=%d" % dpi,
          "--export-filename=%s" % out_png, str(svg_path)])


# ---------------------------------------------------------------- build
def build_document(source: Path, out_dir: Path, project: Project | None = None, *,
                   pdf=False, png=False, dpi=300, debug=False, background=True,
                   log=print) -> list[str]:
    """Render one document into ``out_dir``. Returns its warnings."""
    document = spec.load(source, project)
    from .booklet import output_clash
    clash = output_clash(source, document.name)
    if clash:
        raise ValueError(clash)
    renderer = Renderer(document, debug=debug, background="#ffffff" if background else None)
    pages = renderer.render_all()
    if not pages:
        raise ValueError("no pages defined in %s" % source)

    out_dir.mkdir(parents=True, exist_ok=True)
    svg_paths = []
    for name, svg in pages:
        path = out_dir / ("%s-%s.svg" % (document.name, name))
        path.write_text(svg)
        svg_paths.append(path)
        log("wrote %s" % path)

    if png:
        for path in svg_paths:
            target = path.with_suffix(".png")
            svg_to_png(path, target, dpi)
            log("wrote %s" % target)

    if pdf:
        target = out_dir / ("%s.pdf" % document.name)
        svg_to_pdf(svg_paths, target)
        log("wrote %s" % target)

    return list(renderer.warnings)


def build_booklet(source: Path, out_dir: Path, project: Project | None = None, *,
                  debug=False, background=True, log=print) -> list[str]:
    """Collate one booklet into ``out_dir/<booklet>.pdf``. Returns its warnings.

    A booklet exists only as a PDF, so it needs Inkscape (and Ghostscript for
    more than one PDF page) whether or not ``--pdf`` was given. Its pages are
    rendered to a scratch directory; it writes no SVG or PNG of its own.
    Bound in signatures, the PDF holds imposed sheets, and the reading-order
    proof ``<booklet>-pages.pdf`` is written too when the booklet asks.
    """
    from . import booklet as jk_booklet
    from . import imposition

    booklet = jk_booklet.load(source, project)
    binding = booklet.binding
    signatures = binding.style == "signatures"
    needed = ["inkscape"] + (["gs"] if signatures or len(booklet.placements) > 1 else [])
    missing = [tool for tool in needed if not _tool(tool)]
    if missing:
        raise RuntimeError("booklet %s needs %s, not found on PATH — run `journalkit doctor`"
                           % (booklet.name, " and ".join(missing)))
    fill = "#ffffff" if background else None
    pages = jk_booklet.render(booklet, debug=debug, background=fill)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / ("%s.pdf" % booklet.name)
    with tempfile.TemporaryDirectory() as tmp:
        page_paths = []
        for name, svg in pages:
            path = Path(tmp) / ("%s.svg" % name)
            path.write_text(svg)
            page_paths.append(path)
        if not signatures:
            svg_to_pdf(page_paths, target)
            log("wrote %s (%d page(s))" % (target, len(pages)))
            return list(booklet.warnings)

        first = booklet.placements[0].document
        texts = [svg for _, svg in pages]
        plan = imposition.sheets(len(texts), binding.sheets_per_signature)
        side_paths = []
        for number, (front, back) in enumerate(plan, start=1):
            for face, side in (("front", front), ("back", back)):
                svg = imposition.sheet_side(
                    side, texts, first.width, first.height, background=fill,
                    turn=face == "back" and binding.flip == "long",
                    title="%s / sheet %d %s" % (booklet.name, number, face))
                path = Path(tmp) / ("sheet-%03d-%s.svg" % (number, face))
                path.write_text(svg)
                side_paths.append(path)
        svg_to_pdf(side_paths, target)
        blank = 4 * len(plan) - len(pages)
        log("wrote %s (%d sheet(s), %d page(s)%s)"
            % (target, len(plan), len(pages), " + %d blank" % blank if blank else ""))
        if binding.proof:
            proof = out_dir / ("%s.pdf" % jk_booklet.proof_name(booklet.name))
            svg_to_pdf(page_paths, proof)
            log("wrote %s (%d page(s))" % (proof, len(pages)))
    return list(booklet.warnings)


def _with_project(args, pairs):
    override = getattr(args, "project", None)
    if override:
        project = Project(Path(override).expanduser().resolve())
        pairs = [(project, path) for _, path in pairs]
    return pairs


def _booklets(args):
    """(project, booklet) pairs from the SOURCE arguments, honouring --project."""
    return _with_project(args, sources_to_booklets(args.source))


def _pairs(args):
    """(project, template) pairs from the SOURCE arguments, honouring --project."""
    return _with_project(args, sources_to_documents(args.source))


def _error(path: Path, exc: Exception) -> None:
    """Report a failed file, naming it once even if the message already does."""
    message = str(exc)
    if not message.startswith(path.name + ":"):
        message = "%s: %s" % (path.name, message)
    print("error: %s" % message, file=sys.stderr)


def cmd_build(args) -> int:
    pairs = _pairs(args)
    warned = failed = False
    for project, template in pairs:
        out_dir = Path(args.out) if args.out else project.out_dir
        try:
            warnings = build_document(template, out_dir, project, pdf=args.pdf,
                                      png=args.png, dpi=args.dpi, debug=args.debug,
                                      background=not args.no_background)
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            _error(template, exc)
            failed = True
            continue
        for message in warnings:
            print("warning: %s: %s" % (template.stem, message), file=sys.stderr)
        warned = warned or bool(warnings)
    # Booklets come after the documents, and whether or not --pdf was given:
    # build builds what the project contains, and a booklet is only a PDF.
    for project, booklet in _booklets(args):
        out_dir = Path(args.out) if args.out else project.out_dir
        try:
            warnings = build_booklet(booklet, out_dir, project, debug=args.debug,
                                     background=not args.no_background)
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            _error(booklet, exc)
            failed = True
            continue
        from .booklet import booklet_name

        for message in warnings:
            print("warning: %s: %s" % (booklet_name(booklet), message), file=sys.stderr)
        warned = warned or bool(warnings)
    if failed:
        return 1
    if warned and args.strict:
        return 2
    return 0


# ---------------------------------------------------------------- watch / preview
def cmd_watch(args) -> int:
    from .watch import watch

    override = getattr(args, "project", None)
    rescan = []
    for source in args.source or ["."]:
        path = Path(source).expanduser()
        if path.is_dir():
            found = Project.locate(path)
            rescan.append((found, Project(Path(override).expanduser().resolve())
                           if override else found))
    return watch(_pairs(args), Path(args.out) if args.out else None, booklets=_booklets(args),
                 rescan=rescan, pdf=args.pdf,
                 png=args.png, dpi=args.dpi, debug=args.debug, interval=args.interval)


def cmd_preview(args) -> int:
    from .watch import preview

    project = Project.locate(args.project)
    return preview(project, sys.stdin.read(), modules=args.modules, dpi=args.dpi,
                   debug=args.debug)


# ---------------------------------------------------------------- check
def cmd_check(args) -> int:
    from .checks import check_fonts, check_grid

    from . import booklet as jk_booklet

    pairs = _pairs(args)
    booklets, broken = [], 0
    for project, path in _booklets(args):
        try:
            booklets.append((project, jk_booklet.load(path, project)))
        except (ValueError, FileNotFoundError) as exc:
            _error(path, exc)
            broken += 1
    # A booklet given on its own is checked through the documents it uses.
    sources = [template for _, template in pairs]
    for _, booklet in booklets:
        sources += [d.source for d in booklet.documents() if d.source not in sources]
    print("== module grid ==")
    violations = check_grid(sources)

    print("\n== embedded fonts ==")
    fonts = []
    for project, template in pairs:
        document = spec.load(template, project)
        out_dir = Path(args.out) if args.out else project.out_dir
        fonts.append((out_dir / ("%s.pdf" % document.name), document.theme.get("font.family"),
                      bool(document.theme.get("font.outline", True))))
    for project, booklet in booklets:
        out_dir = Path(args.out) if args.out else project.out_dir
        documents = booklet.documents()
        families = {d.theme.get("font.family") for d in documents}
        outlined = all(bool(d.theme.get("font.outline", True)) for d in documents)
        names = [booklet.name]
        if booklet.binding.style == "signatures" and booklet.binding.proof:
            names.append(jk_booklet.proof_name(booklet.name))
        for name in names:
            fonts.append((out_dir / ("%s.pdf" % name), families, outlined))
    substituted = check_fonts(fonts)
    if broken:
        print("%d booklet(s) could not be loaded; see the errors above" % broken,
              file=sys.stderr)

    return 1 if violations or substituted or broken else 0


# ---------------------------------------------------------------- modules
def cmd_modules(args) -> int:
    project = Project.locate(args.source)
    project.load_modules()
    # Anything registered from the project's files is local; note where from.
    local = {}
    for name, cls in REGISTRY.items():
        module_file = sys.modules.get(cls.__module__)
        file = getattr(module_file, "__file__", None)
        if file and Path(file).resolve().parent == project.modules_dir.resolve():
            local[name] = Path(file).name

    for name in sorted(REGISTRY):
        cls = REGISTRY[name]
        doc = (cls.__doc__ or "").strip().splitlines()
        origin = "  [%s]" % local[name] if name in local else ""
        print("\n%s — %s%s" % (name, doc[0] if doc else "", origin))
        for line in doc[1:]:
            if line.strip():
                print("    %s" % line.strip())
        for key, description in getattr(cls, "params", {}).items():
            print("      %-14s %s" % (key, description))
    print("\nEvery module also accepts: height, width, gap, flex, valign, id, theme")
    if project.modules_dir.is_dir() and not local:
        print("(%s holds no module files)" % project.modules_dir)
    return 0


# ---------------------------------------------------------------- doctor
def _font_status(family: str) -> tuple[bool, str]:
    """(usable, description) for a font family the project's templates name."""
    from .fontmetrics import BUNDLED_FONTS, load

    metrics = load(family)
    if metrics is None:
        return False, ("%s NOT found — install it, or set theme.font.family to "
                       "Montserrat, which ships with JournalKit" % family)
    where = "bundled with JournalKit" if BUNDLED_FONTS in metrics.path.parents else str(metrics.path)
    if metrics.has_outlines:
        return True, "%s (%s)" % (family, where)
    return True, ("%s (%s) — no TrueType outlines, so text is set by Inkscape: "
                  "keep the font installed on the machine that builds the PDF" % (family, where))


def cmd_doctor(args) -> int:
    """Check the external things a build needs: tools and fonts."""
    project = Project.locate(args.source)
    problems = []

    def ok(msg):
        print("  ok   %s" % msg)

    def bad(msg):
        print("  FAIL %s" % msg)

    print("tools (only needed for --pdf, --png and booklets):")
    for tool, why, install in [
        ("inkscape", "SVG→PDF/PNG with font embedding", "brew install --cask inkscape"),
        ("gs", "merging per-page PDFs into one document", "brew install ghostscript"),
    ]:
        path = shutil.which(tool)
        if path:
            ok("%-9s %s" % (tool, path))
        else:
            bad("%-9s missing — %s (needed for %s)" % (tool, install, why))
            problems.append(tool)

    print("fonts:")
    for family in sorted(project.font_families()):
        usable, note = _font_status(family)
        if usable:
            ok(note)
        else:
            bad(note)
            problems.append("font:%s" % family)

    print("project:")
    if project.is_project():
        ok("%s (%d template(s), %d booklet(s), %d module file(s))"
           % (project.root, len(project.templates()), len(project.booklets()),
              len(project.module_files())))
    else:
        bad("%s has no templates/ — run `journalkit init` to start one" % project.root)
        problems.append("project")

    print("\n%s" % ("everything is in place" if not problems
                    else "MISSING: %s" % ", ".join(problems)))
    return 1 if problems else 0


# ---------------------------------------------------------------- init
def cmd_init(args, log=print) -> int:
    """Copy the starter project into DIR without overwriting anything."""
    target = Path(args.directory).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    written = []
    skipped = []
    files = sorted(p for p in SCAFFOLD.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts)
    for source in files:
        relative = source.relative_to(SCAFFOLD)
        dest = target / relative
        if dest.exists():
            skipped.append(relative)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        written.append(relative)
    for path in written:
        log("wrote %s" % (target / path))
    for path in skipped:
        log("kept  %s (already exists)" % (target / path))
    if written:
        where = "" if target == Path.cwd().resolve() else "cd %s && " % args.directory
        log("\nnext: %sjournalkit build --png    # then open out/" % where)
    return 0


# ---------------------------------------------------------------- main
def _add_sources(parser, help="a project directory or a YAML document (default: .)"):
    parser.add_argument("source", nargs="*", metavar="SOURCE", help=help)
    parser.add_argument("--project", metavar="DIR",
                        help="treat DIR as the project (modules/, icons/, out/) "
                             "instead of locating it from SOURCE")


def _add_render_options(parser, dpi_default):
    parser.add_argument("-o", "--out", metavar="DIR",
                        help="output directory (default: <project>/out)")
    parser.add_argument("--pdf", action="store_true", help="also write one multi-page PDF")
    parser.add_argument("--png", action="store_true", help="also write a PNG per page")
    parser.add_argument("--dpi", type=int, default=dpi_default,
                        help="PNG resolution (default %d)" % dpi_default)
    parser.add_argument("--debug", action="store_true",
                        help="overlay the module grid and margin box")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="journalkit",
        description="Render YAML page templates into print-ready SVG and PDF.")
    parser.add_argument("--version", action="version", version="journalkit %s" % __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("build", help="render templates to SVG (and PDF/PNG), booklets to PDF")
    _add_sources(p)
    _add_render_options(p, dpi_default=300)
    p.add_argument("--no-background", action="store_true", help="transparent page background")
    p.add_argument("--strict", action="store_true", help="exit non-zero if anything warned")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("watch", help="rebuild on every change until interrupted")
    _add_sources(p)
    _add_render_options(p, dpi_default=150)
    p.add_argument("--interval", type=float, default=0.4, help="poll seconds (default 0.4)")
    p.set_defaults(func=cmd_watch)

    p = sub.add_parser("preview", help="render ad-hoc module YAML from stdin to a PNG")
    p.add_argument("--project", metavar="DIR", default=None,
                   help="project whose modules/ and icons/ to use (default: .)")
    p.add_argument("--modules", action="append", default=[], metavar="FILE",
                   help="extra module file to load (repeatable)")
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--debug", action="store_true", help="overlay the module grid and margin box")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("check", help="assert placements are on the grid and PDFs embed no stray fonts")
    _add_sources(p)
    p.add_argument("-o", "--out", metavar="DIR", help="where the PDFs were built (default: <project>/out)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("modules", help="list module types and their parameters")
    p.add_argument("source", nargs="?", metavar="DIR", help="project directory (default: .)")
    p.set_defaults(func=cmd_modules)

    p = sub.add_parser("doctor", help="check tools and fonts")
    p.add_argument("source", nargs="?", metavar="DIR", help="project directory (default: .)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("init", help="start a project directory from the built-in scaffold")
    p.add_argument("directory", nargs="?", default=".", help="where to create it (default: .)")
    p.set_defaults(func=cmd_init)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
