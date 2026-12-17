---
name: run-journalkit
description: Build, run, and drive JournalKit — the journal page-template renderer that turns YAML into printable SVG/PDF. Use when asked to run JournalKit or the notebook generator, render or preview a template, screenshot a page, add or test a module type, check the module grid, or verify PDF output.
---

JournalKit renders YAML page definitions into print-ready SVG and PDF. It has
no GUI and no server — the "running app" is a set of print artifacts — so
driving it means rendering, *looking* at the result, and asserting the
invariants that make it correct.

Two entry points, and the split matters:

- **`.venv/bin/journalkit`** — the product (`journalkit/cli.py`). Runs on a
  *project directory*; in this repo that is `examples/journal`.
- **`.venv/bin/python tools/dev.py`** — repo-only tasks: tests, smoke, and
  geometry measurement. Never installed for users.

All paths below are relative to the project root (the directory holding
`pyproject.toml`).

## Prerequisites

Two external tools. SVG output needs neither; PDF and PNG need both, and so
does any project with a `booklets/` directory, since `build` and `watch`
always build booklets as PDF.

```bash
brew install --cask inkscape      # SVG -> PDF/PNG, embeds fonts
brew install ghostscript          # merges pages into one multi-page PDF
```

No font needs installing: Montserrat is bundled and text is drawn as
outlines.

`tools/dev.py doctor` is stdlib-only up to the venv check, so it runs with
**system python3** on a clean checkout and tells you what to do next:

```bash
python3 tools/dev.py doctor
```

## Setup

There is no Makefile — the entry point lives in `pyproject.toml`.

```bash
poetry install
```

Or without Poetry:

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest
```

Either installs PyYAML, pytest and the `journalkit` console script into `.venv/bin/`.
The editable install is what makes it cwd-independent.

## Run (agent path)

### Start here

```bash
.venv/bin/python tools/dev.py smoke
```

```
==============================================
doctor   ok
build    ok
tests    ok
check    ok
pages    ok
booklet  ok
proof    ok

SMOKE PASSED
```

### The product CLI

| command | what it does |
|---|---|
| `journalkit build [SRC…] [-o DIR] [--pdf] [--png] [--dpi N] [--debug] [--strict]` | render; a directory builds every `templates/*.yaml` and, always as PDF, every `booklets/*.yaml`; default is `.` |
| `journalkit watch [SRC…] [--pdf] [--png] [--debug]` | rebuild on every change; runs until interrupted |
| `journalkit preview [--project DIR] [--modules F] [--debug]` | render ad-hoc module YAML **from stdin** to a PNG |
| `journalkit check [SRC…]` | assert every placement is on the document's grid, and PDFs embed no substituted fonts |
| `journalkit modules [DIR]` | module types + parameters, project-local ones marked with their file |
| `journalkit doctor [DIR]` | inkscape, ghostscript, and whether each font the templates name was found |
| `journalkit init [DIR]` | scaffold a new project (templates/daily.yaml, modules/stamp.py, README) |

Output lands in `<project>/out/` — `examples/journal/out/` for the example —
unless `-o` says otherwise. `--project DIR` overrides where `modules/` and
`icons/` are looked up, which is how `preview` gives a snippet the project's
custom types.

### The repo harness

| command | what it does |
|---|---|
| `tools/dev.py doctor` | venv + console script, then `journalkit doctor` on the example |
| `tools/dev.py test [pytest args]` | the test suite (pytest) |
| `tools/dev.py smoke` | **everything end to end** on `examples/journal` |
| `tools/dev.py clean` | delete `examples/journal/out` and `dist/` |
| `tools/dev.py reqs [--untested] [--diff REV]` | validate + export `requirements/` with StrictDoc; coverage by tests; with `--diff`, what changed since `REV` |
| `tools/dev.py geom <svg> [--min-size N]` | rendered ink geometry in mm, via Inkscape |
| `tools/dev.py ink [svg…] [--grid N]` | sub-grid geometry drawn *inside* modules (informational) |
| `tools/dev.py pages <pdf> [--expect N]` | page count + MediaBox in mm; `--expect` fails on any other count |

### Booklets

`examples/journal/booklets/journal.yaml` collates the three documents into
`out/journal.pdf`, bound in signatures: 34 pages on 9 double-sided sheets
(18 PDF pages, 190 × 172 mm, 2 blank pages), plus `out/journal-pages.pdf`,
the 34 pages in reading order as a proof. Check both by count:

```bash
.venv/bin/python tools/dev.py pages examples/journal/out/journal.pdf --expect 18
.venv/bin/python tools/dev.py pages examples/journal/out/journal-pages.pdf --expect 34
```

A booklet takes 4–6 s (one Inkscape run for all its pages, then
Ghostscript). Variables (`${page}`, `${weekday}`) are substituted before
layout; render the proof to PNG with Ghostscript to see them.

### Look at a page

`build --png` prints the PNG paths; open them with `Read()`.

```bash
.venv/bin/journalkit build examples/journal/templates/daily.yaml --png --dpi 130
# → .../examples/journal/out/daily-01-daily-front.png
```

Add `--debug` to overlay the module grid and the margin box — the fastest way to
see *why* something sits where it does.

### Iterate on a module (the main dev loop)

`preview` takes just the `content:` entries on stdin and wraps them in a
throwaway 2.5 mm-grid document, so you never write a template file to try
something:

```bash
cat <<'YAML' | .venv/bin/journalkit preview --project examples/journal
- {type: heading, text: PREVIEW, icon: sunrise}
- {type: fields, columns: [ALPHA, BETA, GAMMA]}
- {type: rating, label: SCALE, icon: mood, count: 5}
- {type: checklist, rows: 3}
- {type: habit_grid, headers: [M,T,W,T,F,S,S], habits: [MOVE, READ]}
- {type: box, label: DOTS, height: fill, dots: true}
YAML
# → .../examples/journal/out/preview/preview-01-preview.png
```

Every `.py` in the project's `modules/` is loaded automatically; `--modules
FILE` adds one from elsewhere.

### Keep the artifacts fresh while editing

`watch` is the one long-running command. Run it **in the background** and read
its output; never in the foreground, where it will block the session forever.

```bash
.venv/bin/journalkit watch examples/journal            # SVG only while iterating
.venv/bin/journalkit watch examples/journal --pdf      # the real document
```

```
watching /…/examples/journal for changes → svg
ctrl-c to stop

[18:17:35] initial build
  daily.yaml         ok      2 file(s)   0.1s
  monthly.yaml       ok      2 file(s)   0.1s
  weekly.yaml        ok      2 file(s)   0.1s
  journal.yaml       ok      2 file(s)   6.3s

[18:17:41] daily.yaml
  daily.yaml         ok      2 file(s)   0.1s
      warning: daily: daily-front: box: height 25.000mm is off the 2.000mm grid, snapped to 26.000mm
```

It watches the project's `templates/`, `booklets/`, `modules/`, `icons/`
**and** the installed `journalkit/` package (so a library edit in this
checkout rebuilds too). A template edit rebuilds that template and the
booklets that use it; a booklet edit rebuilds only that booklet; a module,
icon or library edit rebuilds everything. Booklets always build as PDF, so
the example's watch always costs a few seconds per template edit. Warnings appear indented under the file that caused them, and a build
failure (bad YAML, say) is printed without stopping the watcher.

For a one-shot check prefer `build` — `watch` is for a human editing YAML.

### Verify a layout change numerically

Don't eyeball layout regressions. `check` proves the core invariant by
driving the layout engine directly:

```bash
.venv/bin/journalkit check examples/journal
```

```
== module grid ==
daily / daily-front             2.0mm  11 placements, 0 off-grid
daily / daily-back              2.0mm   2 placements, 0 off-grid
    note: content rect is off the lattice by x+1.00mm — placements
          checked relative to it, not to the page
monthly / month                 2.0mm   2 placements, 0 off-grid
monthly / month-review          2.0mm   1 placements, 0 off-grid
    note: …
weekly / week-plan              2.0mm   6 placements, 0 off-grid
weekly / week-notes             2.0mm   3 placements, 0 off-grid
    note: …

33 placements checked; all on the 2.0mm grid; 3 page(s) on an off-lattice content rect

== embedded fonts ==
daily.pdf                    text outlined, no fonts embedded
monthly.pdf                  text outlined, no fonts embedded
weekly.pdf                   text outlined, no fonts embedded
journal.pdf                  text outlined, no fonts embedded
journal-pages.pdf            text outlined, no fonts embedded

fonts ok
```

The grid comes from each document's `grid.module`, not from a constant. The
`note:` lines are expected: a 95 mm page cannot put both mirrored margins on a
2 mm grid, so every verso is 1 mm off the lattice by design. Placements are
then checked against that offset, so a module that really drifts still fails.

`geom` gives rendered *ink* positions in millimetres:

```bash
.venv/bin/python tools/dev.py geom examples/journal/out/daily-01-daily-front.svg --min-size 5
```

Bounds include the 0.0882 mm stroke, so a box at x=16 reports 15.96.

### Prove the pipx deliverable

The checkout working is not the same as the wheel working — package data
(icons, scaffold) only shows up in the latter.

```bash
.venv/bin/python -m build --wheel
pipx install --force dist/journalkit-*.whl
cd "$(mktemp -d)" && journalkit init && journalkit build --png --dpi 110 && journalkit check
```

Read the PNG: the `sunrise` icon proves package data shipped; the dashed
`stamp` frame proves `modules/` auto-loading works from an installed wheel.

## Docs

```bash
.venv/bin/pip install zensical                 # or: poetry install --with docs
.venv/bin/zensical build --strict --clean      # must report "No issues found"
.venv/bin/zensical serve                       # http://localhost:8000, live reload
```

`docs/` follows Diátaxis: `tutorial/`, `guide/`, `reference/`,
`explanation/`. The reference pages mirror the code — `reference/modules.md`
must agree with `journalkit modules`, `reference/theme.md` with
`journalkit/theme.py`, `reference/cli.md` with `journalkit --help`.

## Test

```bash
.venv/bin/python tools/dev.py test              # pytest -q over tests/
.venv/bin/python tools/dev.py test -k landscape  # extra arguments go to pytest
# → 77 passed in ~1.5s; PDF/booklet tests skip without inkscape + gs
```

The suite renders in memory; the only files it writes go to pytest's
`tmp_path`. One file per area (`tests/test_*.py`); fixtures in
`tests/conftest.py`, helpers in `tests/support.py`. It pins no template coordinates: every geometric
assertion derives its figures from the document, so redesigning the example
does not break the tests.

## Gotchas

- **Text is outlines, not `<text>`.** Grepping an SVG for a label's words
  finds nothing; the words are `<path>` data. To read labels back in a test,
  derive a theme with `{"font": {"outline": False}}` first (see
  `test_habit_grid_is_built_in`). `journalkit check` asserts the PDF embeds
  *no* fonts; one appearing means a `<text>` slipped through.

- **`check` deliberately ignores geometry drawn inside a module.** The
  invariant is that the *layout engine* snaps placements — a module may draw
  whatever it likes inside its own box (`habit_grid` divides its width into
  seven columns). Use `tools/dev.py ink` to see the sub-grid detail.

- **Warnings arrive on stderr with exit code 0.** Off-grid snapping and
  content overflow are warnings, not errors. Pass `--strict` to make them
  fatal.

- **`--pdf` shells out to Inkscape once per document or booklet** (all its
  pages in one run), and `--png` once per page; a few seconds either way.
  SVG-only builds are instant, but a project with booklets always pays for
  their PDFs.

- **Project modules register into a process-global registry.** A project
  file may not redefine a built-in name (`box`) — that raises. Two projects
  both defining `stamp` is fine; the later replaces the earlier.

## Troubleshooting

- **`error: unknown module type 'X' (known: …)`**: typo, or the module file is
  not in the project's `modules/`. Check `journalkit modules DIR` lists it;
  pass `--project DIR` to `preview`, or list the file under `modules:` in the
  document.

- **`… has no templates/*.yaml — run journalkit init`**: the SOURCE resolved
  to a directory without a `templates/` folder. Pass the project directory,
  not its parent.

- **`warning: …: content overflows its container by 240.00mm`**: fixed heights
  in the stack exceed the content area. Give one module `height: fill`.

- **`inkscape not found on PATH`**: PDF/PNG export needs Inkscape. SVG
  rendering still works without it.

- **Blank or near-blank PNG**: check the template actually has `pages:`. A
  document with `templates:` but no `pages:` renders one page per template; a
  document with neither exits 1 with `no pages defined in <file>`.
