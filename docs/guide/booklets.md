# Assembling a booklet

Each document in `templates/` is one kind of page: a month, a week, a day.
A bound journal is those pages in a particular order — a month, then each
week followed by its days — and a **booklet** is where that order lives. It
lists pages; it defines none of its own.

This guide builds the booklet in `examples/journal/booklets/journal.yaml`.
Every key is in the [booklets and variables reference](../reference/booklets.md).

## List the pages

Create `booklets/` beside `templates/` and add a file to it:

```yaml
# booklets/journal.yaml
pages:
  - monthly
  - weekly
  - daily
```

An entry names a document by its `document:` name. A bare name places every
page of that document in its own order; `daily/daily-front` places just the
page its `daily-front` template makes.

```sh
journalkit build
# … the documents' SVGs, then:
# wrote out/journal.pdf (6 page(s))
```

`build` always builds a project's booklets, after its documents, so a
booklet needs Inkscape and Ghostscript even without `--pdf`
([installing them](../tutorial/install.md)). It writes only the PDF.

## Repeat pages and runs of pages

`repeat` places an entry several times; `sequence` groups entries so a run
of pages repeats as a unit. Sequences nest:

```yaml
pages:
  - monthly
  - sequence:
      - weekly
      - sequence: [daily/daily-front, daily/daily-back]
        repeat: 7                 # a week of days
    repeat: 4                     # four weeks
```

That is 2 + 4 × (2 + 7 × 2) = 66 pages.

## Keep rectos on the right

A bound book alternates: odd pages are rectos, even pages versos. Each
template's `side` decides which margin is the binding, so a recto that lands
on an even page has its binding margin on the wrong edge. The build warns
when that happens:

```
warning: journal: page 4 (daily/daily-front) has side: right, but an even position is a verso (side: left)
```

Repeat spreads (a recto and its verso) rather than single pages, or add a
blank page to restore the alternation. A booklet whose pages differ in size
from its first page also warns.

## Number the pages

`${page}` in any text is the page's position in what is being built. Put a
folio in the document's decorations so every page gets one:

```yaml
# templates/daily.yaml
decorations:
  - type: text
    text: "${page}"
    size: 7pt
    align: center
    at:
      x: {from: content_center, offset: -5}
      y: {from: bottom, offset: 6}
      width: 10
      height: 4
```

Built on its own, `daily.pdf` numbers its pages 1 and 2; in the booklet the
same pages carry their position in `journal.pdf`. `${pages}` is the total,
for "3 / 66".

## Fill in values from the booklet

A template can leave a value for the booklet to supply. Declare it, with the
default a standalone build prints:

```yaml
# templates/daily.yaml
vars:
  weekday: ""

templates:
  daily-front:
    content:
      - {type: box, height: 6, label: "${weekday}"}
```

Then step through values in the booklet with `each`:

```yaml
pages:
  - monthly
  - sequence:
      - weekly
      - sequence: [daily/daily-front, daily/daily-back]
        each:
          weekday: [MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY]
    repeat: 2
```

`repeat: N` with `as: name` counts instead (`${name}` is 1 … N), and `vars:`
on the booklet or on any entry sets a fixed value. A page only receives
values for the variables it declares; a value that no page in the booklet
declares is reported as a warning, since it is most likely a typo. Using a
variable that the document does not declare is an error.

## Iterate

`journalkit watch` rebuilds a booklet when a document it uses changes, and
only the booklet when only the booklet changes. A booklet's PDF is
rebuilt page by page with Inkscape, so a long booklet takes a few seconds;
work on a single document's pages while designing, and on the booklet when
arranging them. `journalkit check` includes the booklet's PDF in its font
check.
