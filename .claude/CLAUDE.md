# JournalKit

YAML page definitions → print-ready SVG/PDF for a hand-bound journal, as a
pipx-installable tool that runs on a *project directory* (`templates/`,
optional `booklets/`, `modules/` and `icons/`). Pure Python + PyYAML; Inkscape and
Ghostscript are only needed for PDF/PNG and for booklets, which are always
built as PDF.

@../README.md

## Working here

Setup and the entry point live in `pyproject.toml` — **there is no Makefile.**

```sh
poetry install                  # or: python3 -m venv .venv && .venv/bin/pip install -e . pytest
.venv/bin/python tools/dev.py smoke     # build the example + tests + check + pdf size
.venv/bin/python tools/dev.py test -k booklet   # pytest; extra arguments pass through
```

Tests are pytest, one file per area under `tests/` (`test_layout.py`,
`test_booklets.py`, …). Shared fixtures (`ctx`, `make_context`, `scaffold`,
`booklet_project`) are in `tests/conftest.py`; constants and plain helpers
(`EXAMPLE`, `close`, `raises`, `requires_pdf_tools`) in `tests/support.py`.
Use `tmp_path`, `monkeypatch` and `capsys` rather than hand-rolled
equivalents. Tests that need Inkscape and Ghostscript are marked
`@requires_pdf_tools` and skip without them; the `tests` workflow installs
both, so they run in CI.

`poetry.toml` pins the virtualenv to `./.venv`. Don't remove it — the run
skill's documented paths and the permission allowlist assume `.venv/bin/`.

Two layers, deliberately:

- **`journalkit`** (`journalkit/cli.py`) is the product. `build`, `watch`,
  `preview`, `check`, `modules`, `doctor`, `init`. It never assumes a
  checkout: built-in icons come from `journalkit/icons/` as package data,
  the `init` scaffold from `journalkit/scaffold/`, and everything else from
  the user's project (`journalkit/project.py`).
- **`tools/dev.py`** is for working on the repo: `test`, `smoke`, `clean`, `reqs`,
  and the measurement tools `geom`, `ink`, `pages`. pipx never installs it.

`examples/journal/` is a real three-document project that the tests and smoke
run exercise (both grids, mirroring, the habit tracker, a landscape page and
the month grid, packaged icons, a `${page}` folio and the `journal` booklet,
whose page count smoke verifies). Its
templates are the test fixtures — keep them building.

To drive, screenshot, or verify the renderer, use the `run-journalkit` skill
(`.claude/skills/run-journalkit/SKILL.md`).

## Requirements

`requirements/*.sdoc` are the product's requirements, kept with
[StrictDoc](https://strictdoc.readthedocs.io) and configured by
`strictdoc_config.py`. UIDs are `JK-<AREA>-<NNN>` (`PRJ`, `CLI`, `DOC`,
`LAY`, `REN`, `MOD`, `THM`, `QA`); never renumber or reuse one — retire it
with `STATUS: Retired`.

```sh
poetry install --with reqs              # StrictDoc is an optional group
.venv/bin/python tools/dev.py reqs --untested   # validate, export, coverage
```

A test names what it verifies in its docstring:
`@relation(JK-LAY-011, scope=function)`. It must be the docstring, not a
comment — StrictDoc only links docstring markers back to the requirement.
An unknown UID fails the export, and the `requirements` workflow runs it.

The export is published with the docs site at `/requirements/`, and each
`docs/reference/` page ends with a link to its requirements. StrictDoc puts
the checkout's directory name in its paths, so those links read
`…/requirements/journalkit/requirements/<file>.sdoc.html` (`#<UID>` for one
requirement); `reqs` fails on a link the export did not write, which also
means it must run from a checkout named `journalkit`. On a pull request the
workflow runs `reqs --diff <base>`, which lists added, removed and changed
UIDs in the job summary and adds `diff.html`/`changelog.html` to the
uploaded export.

## Releasing

`.github/workflows/publish.yml` publishes to PyPI on a `v*` tag, via trusted
publishing (no token in the repo). The version lives only in
`pyproject.toml` (`journalkit.__version__` reads it back from the installed
metadata), and the workflow refuses a tag that doesn't match it.

```sh
# bump `version` in pyproject.toml, commit, then:
git tag v0.3.0 && git push origin v0.3.0
```

## Invariants worth not breaking

- **Module placements snap to the module grid** — 2 mm in the example, and
  read per document, never assumed. What a module draws *inside* its own rect
  need not. `journalkit check` asserts the former by driving the layout
  engine; `tools/dev.py ink` reports the latter, informationally.
- **A page can only hold a grid it is commensurate with.** Both grids are
  page-anchored, and mirroring means `inner`, `outer` and the page dimension
  must all be multiples of it. 105 mm is 42 × 2.5 but not a multiple of 2, so
  on the 2 mm grid the example's verso is knowingly 1 mm off the lattice.
  `journalkit check` prints that as a per-page note and then checks placements
  *relative to* the page's offset — a module drifting off the grid still fails.
  Don't "fix" the note by loosening the check.
- **The dot lattice is anchored to the page**, not to the module — that is what
  makes dots line up across modules and across pages. Never phase it per module.
  Dots that would collide with a label are *dropped*, never shifted, so the
  survivors stay on the lattice (`theme.dots.reserve_label`).
- **Mirroring is resolved once**, when the content rect is computed from
  `inner`/`outer` margins. No module should ever branch on `side`.
- **Landscape turns the content, never the sheet.** `orientation: landscape`
  lays content out in turned coordinates (`render.Frame`) inside one rotated
  group; margins, decorations and the dot lattice stay in sheet coordinates.
  `RenderContext.dot_points` converts both ways so landscape dots sit on the
  sheet's lattice. Modules draw upright and never branch on orientation.
- **Text is drawn as outlines from the font file.** `Module.text` emits a
  `<path>` built by `fontmetrics.FontMetrics.outline`; the SVG and PDF carry
  no fonts. Montserrat Regular/Medium/Bold are bundled in `journalkit/fonts/`
  (OFL, keep `OFL.txt` alongside) and found before system fonts, so output
  is identical everywhere. `<text>` is only emitted for CFF fonts or
  `theme.font.outline: false`; `journalkit check` asserts the PDF embeds no
  fonts in the default case. Kerning is not applied — a known trade-off.
- **Nothing pins the example's exact geometry.** `test_back_page_is_mirrored`
  and `journalkit check` derive every figure from the document, so a redesign
  changes the output without breaking them. Keep it that way: assert
  properties, not coordinates.
- **Colour flows from one value.** `theme.ink` stands behind stroke, label,
  heading, dots and lines via `$theme.ink`; a new colour role should point at
  it rather than hard-code a hex. White knockouts are not themed on purpose.
- **Variables are substituted before layout, never seen by modules.**
  `Renderer.resolve` rewrites `${name}` in a page's content and decorations;
  a module draws plain values. Every variable a page uses is declared with a
  default in its document or template, so every document builds on its own;
  a booklet only supplies values, and only to pages that declared them.
- **A booklet never redefines a page.** It places pages exactly as their
  document draws them; only position, `${page}` (by position and
  `numbering:`, `journalkit/numbering.py`) and declared values change.
  Numbering never moves a page: sides, imposition and file names follow
  position. Side and size mismatches warn rather than fail — except a size
  mismatch in a booklet bound in signatures, which is an error, since
  differently sized pages cannot share a sheet.
- **The registry protects built-ins.** A project module may not redefine
  `box`; two *project* files registering the same name replace one another,
  because two projects are routinely built in one process
  (`journalkit/modules/base.py:register`).

## Conventions

- All internal lengths are floats in **millimetres**; one SVG user unit = 1 mm.
- YAML lengths may carry units (`0.25pt`, `1in`, `12px`); parse via
  `journalkit.units.mm`.
- New built-in module types: one class + `@register("name")` in
  `journalkit/modules/`, imported from its `__init__.py`. Project-local types
  go in the project's `modules/*.py` and are auto-loaded; a document can also
  list one-off files under `modules:`. `journalkit/scaffold/modules/stamp.py`
  is the worked example users get.
- Warnings (off-grid snapping, overflow) go to stderr with exit code 0; `--strict`
  makes them fatal. Only sizes written in a template warn — a module's intrinsic
  height is snapped silently, since no template could act on it.
- Anything a user needs to know goes in `docs/` (Zensical, configured in
  `zensical.toml`; Diátaxis layout: tutorial / guide / reference /
  explanation), with `README.md` as the short version; anything only the
  checkout needs goes here or in the skill. `.venv/bin/zensical build
  --strict` must pass; the Pages workflow runs it on push. When a module, CLI flag or theme key changes, the matching
  reference page and requirement change in the same commit.
