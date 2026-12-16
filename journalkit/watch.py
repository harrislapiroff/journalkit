"""Rebuild-on-change and stdin preview, behind ``journalkit watch``/``preview``.

Both shell out to ``python -m journalkit build`` in a fresh process rather
than calling the renderer in-process: a project's ``modules/*.py`` are
imported with ``@register`` decorators that refuse to run twice, so the only
way to pick up an edit to one is to start over.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from .booklet import _document_name, referenced_documents
from .project import Project

SETTLE = 0.3    # quiet period before building, so one save is one build

#: Where the library itself lives. Watched too, so an editable checkout
#: rebuilds when the renderer changes, not only when a template does.
PACKAGE_DIR = Path(__file__).resolve().parent


def build_command(template: Path, out_dir: Path, pdf=False, png=False, dpi=150,
                  debug=False, project: Project | None = None) -> list[str]:
    cmd = [sys.executable, "-m", "journalkit", "build", str(template), "-o", str(out_dir)]
    if project is not None:
        cmd += ["--project", str(project.root)]
    if pdf:
        cmd.append("--pdf")
    if png:
        cmd += ["--png", "--dpi", str(dpi)]
    if debug:
        cmd.append("--debug")
    return cmd


def run_build(template: Path, out_dir: Path, **options) -> subprocess.CompletedProcess:
    return subprocess.run(build_command(template, out_dir, **options),
                          capture_output=True, text=True)


def _say(text: str = "") -> None:
    # Flush every line: the watcher is long-lived and its stdout is often a
    # pipe, where print would otherwise block-buffer until exit.
    print(text, flush=True)


def _watched_files(projects: set[Project], templates: list[Path]) -> dict[Path, float]:
    """{path: mtime} for every input a build reads, re-globbed each time so
    new files appear."""
    paths: set[Path] = set(templates)
    for project in projects:
        for directory, pattern in ((project.templates_dir, "*.y*ml"),
                                   (project.booklets_dir, "*.y*ml"),
                                   (project.modules_dir, "*.py"),
                                   (project.icons_dir, "*.svg")):
            if directory.is_dir():
                paths.update(directory.glob(pattern))
    paths.update(PACKAGE_DIR.rglob("*.py"))
    paths.update(PACKAGE_DIR.glob("icons/*.svg"))
    found = {}
    for path in paths:
        try:
            found[path] = path.stat().st_mtime
        except OSError:
            pass  # deleted mid-scan; the next poll reports it as a change
    return found


def _affected_booklets(booklets, templates):
    """The booklets that refer to any of ``templates``' documents.

    A booklet that cannot be read is included: better a wasted rebuild than a
    stale PDF.
    """
    names = {_document_name(t) for t in templates}
    defined = {}  # per home project: the document names its templates define
    affected = []
    for pair in booklets:
        refs = referenced_documents(pair[1])
        if refs is None or refs & names:  # unreadable: rebuild to be safe
            affected.append(pair)
            continue
        # A renamed document leaves booklets pointing at its old name: rebuild
        # them, so their error replaces a stale PDF.
        home = Project.locate(pair[1])
        if home.root not in defined:
            defined[home.root] = {_document_name(t) for t in home.templates()}
        if refs - defined[home.root]:
            affected.append(pair)
    return affected


def select_rebuild(changed, pairs, booklets):
    """What to rebuild after ``changed`` files changed, documents first.

    Only templates and booklets changed: those templates, the booklets that
    changed, and the booklets that use a changed template. Anything else
    (a module, an icon, the library) can change every page: everything.
    """
    changed = set(changed)
    touched = [(p, t) for p, t in pairs if t in changed]
    touched_booklets = [(p, b) for p, b in booklets if b in changed]
    known = {t for _, t in touched} | {b for _, b in touched_booklets}
    # A template or booklet outside the set (a sibling of a file source, or
    # one just deleted) rebuilds nothing of its own — but a booklet in the
    # set may use the document it defines.
    others = changed - known
    if any(not (p.suffix in (".yaml", ".yml") and p.parent.name in ("templates", "booklets"))
           for p in others):
        return list(pairs) + list(booklets)
    stray = [p for p in others if p.parent.name == "templates"]
    if any(not p.exists() for p in stray):
        # Its `document:` name went with it, so any booklet may have used it.
        return touched + list(booklets)
    extra = _affected_booklets(booklets, [t for _, t in touched] + stray)
    return touched + [b for b in booklets if b in touched_booklets or b in extra]


def watch(pairs: list[tuple[Project, Path]], out_dir: Path | None, *, pdf: bool,
          png: bool, dpi: int, debug: bool, interval: float,
          booklets: list[tuple[Project, Path]] = (),
          rescan: list[tuple[Project, Project]] | None = None) -> int:
    """Rebuild whenever an input file changes, until interrupted.

    Polls mtimes rather than using an OS watch API: the file count is in the
    dozens, and polling keeps the tool on the standard library.

    Editing a template rebuilds only that template and the booklets that use
    it; editing a booklet rebuilds only that booklet; touching a module, an
    icon or the library rebuilds everything, because any of those can change
    every page.
    """
    booklets = list(booklets)
    projects = {project for project, _ in pairs} | {project for project, _ in booklets}
    # (where to look for new files, the project they build with): the
    # directory sources. Without it, every project is rescanned.
    scan = rescan if rescan is not None else [(p, p) for p in projects]
    # Directory sources are watched too: with --project they are not the
    # project the files build with, but new files appear there.
    watched = projects | {source for source, _ in scan}
    # A booklet resolves its documents from its own project, whatever
    # --project says, so that project's templates are watched too.
    watched |= {Project.locate(b) for _, b in booklets}
    templates = [template for _, template in pairs] + [b for _, b in booklets]
    what = "svg" + (" + pdf" if pdf else "") + (" + png" if png else "")
    if booklets:
        what += " + booklet pdf"

    roots = sorted({str(p.root) for p in watched})
    _say("watching %s for changes → %s" % (", ".join(roots), what))
    _say("ctrl-c to stop\n")

    def destination(project: Project) -> Path:
        return out_dir if out_dir is not None else project.out_dir

    def build(selected):
        for project, template in selected:
            started = time.monotonic()
            result = run_build(template, destination(project), pdf=pdf, png=png,
                               dpi=dpi, debug=debug, project=project)
            written = sum(line.startswith("wrote") for line in result.stdout.splitlines())
            _say("  %-18s %-7s %d file(s)  %4.1fs"
                 % (template.name, "ok" if result.returncode == 0 else "FAILED",
                    written, time.monotonic() - started))
            # Warnings (off-grid snapping, overflow) arrive on stderr with
            # exit code 0 — surfacing them is most of the point of watching.
            for line in result.stderr.splitlines():
                if line.strip():
                    _say("      %s" % line)

    seen = _watched_files(watched, templates)
    _say("[%s] initial build" % time.strftime("%H:%M:%S"))
    build(pairs + booklets)

    try:
        while True:
            time.sleep(interval)
            now = _watched_files(watched, templates)
            changed = sorted(p for p in set(seen) | set(now) if seen.get(p) != now.get(p))
            if not changed:
                continue

            # Let a burst of writes settle, so saving several files at once —
            # or an editor's write-temp-then-rename — is a single rebuild.
            while True:
                time.sleep(SETTLE)
                settled = _watched_files(watched, templates)
                if settled == now:
                    break
                changed = sorted(set(changed) | {p for p in set(now) | set(settled)
                                                 if now.get(p) != settled.get(p)})
                now = settled
            seen = now

            # Templates and booklets that appeared since we started join the
            # set — only for directory sources; a file source stays itself.
            def refresh(known, listing):
                current = [(project, path) for source, project in scan
                           for path in listing(source)]
                return current + [pair for pair in known
                                  if pair not in current and pair[1].exists()]

            pairs = refresh(pairs, Project.templates)
            booklets = refresh(booklets, Project.booklets)
            templates = [t for _, t in pairs] + [b for _, b in booklets]

            try:
                rebuild = select_rebuild(changed, pairs, booklets)
            except Exception:  # never let working out the scope stop the watcher
                rebuild = list(pairs) + list(booklets)

            _say("\n[%s] %s" % (time.strftime("%H:%M:%S"),
                                ", ".join(p.name for p in changed[:4])
                                + (" +%d more" % (len(changed) - 4) if len(changed) > 4 else "")))
            build(rebuild)
    except KeyboardInterrupt:
        _say("\nstopped")
        return 0


PREVIEW_DOC = """document: preview
page:
  size: [105, 170]
  margins: {top: 2.5, bottom: 7.5, inner: 25, outer: 5}
grid:
  module: 2.5
  dots: {spacing: 5, origin: [0, 2.5], radius: 0.125}
defaults: {gap: 2.5}
templates:
  preview:
    side: right
    content:
%s
pages: [{template: preview}]
"""


def preview(project: Project, snippet: str, *, modules: list[str], dpi: int,
            debug: bool, png: bool = True) -> int:
    """Render an ad-hoc ``content:`` list inside a throwaway document.

    The document is written into ``<project>/out/preview/`` and built with
    ``--project`` pointing back at the project, so its ``modules/`` and
    ``icons/`` are available to the snippet.
    """
    snippet = snippet.strip()
    if not snippet:
        print("nothing on stdin", file=sys.stderr)
        return 1
    indented = "\n".join("      " + line for line in snippet.splitlines())

    dest = project.out_dir / "preview"
    dest.mkdir(parents=True, exist_ok=True)
    doc = dest / "preview.yaml"
    header = ""
    if modules:
        paths = [Path(m).resolve() for m in modules]
        header = "modules:\n" + "".join("  - %s\n" % p for p in paths)
    doc.write_text(header + PREVIEW_DOC % indented)

    result = run_build(doc, dest, png=png, dpi=dpi, debug=debug, project=project)
    if result.stdout.strip():
        print(result.stdout.rstrip())
    # Always surface stderr: grid snapping and overflow are reported there on
    # a *successful* build, and those warnings are the point of previewing.
    if result.stderr.strip():
        print(result.stderr.rstrip(), file=sys.stderr)
    return 0 if result.returncode == 0 else 1
