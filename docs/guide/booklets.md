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
# wrote /…/my-journal/out/journal.pdf (6 page(s))
```

`build` always builds a project's booklets, after its documents, so a
booklet needs Inkscape and Ghostscript even without `--pdf`
([installing them](../tutorial/install.md)). It writes only the PDF: by
default the pages one after another, or imposed for folding and sewing
([below](#bind-it-in-signatures)).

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

To leave a cover out of the count, mark its template; to number front
matter in roman numerals and start the journal proper at 1, say so on the
booklet's entries:

```yaml
# templates/covers.yaml
templates:
  front: {numbering: {skip: true}}       # never counted, wherever it is placed
```

```yaml
# booklets/journal.yaml
pages:
  - covers/front
  - {document: intro, numbering: {style: lower-roman}}   # i, ii, iii …
  - {document: monthly, numbering: {start: 1}}           # 1, 2, 3 …
```

`hidden: true` counts a page without printing its number. A `start`
restarts the count once, at the first page its entry places, even when the
entry repeats; to restart for each section, give each its own entry.
See [page numbering](../reference/booklets.md#page-numbering) for the rest.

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

## Date the pages

For a dated planner, make the value a date. Declare it with a date as its
default, so the document still builds on its own, and format it where it is
printed:

```yaml
# templates/daily.yaml
vars:
  date: 2027-01-04                 # a YAML date; what a standalone build prints

templates:
  daily-front:
    content:
      - {type: box, height: 6, label: "${date:%^A %-d %B}"}   # MONDAY 4 JANUARY
```

`%a`/`%A` are the weekday, `%b`/`%B` the month, `%-d` the day without a
leading zero, `%V` the ISO week; `^` writes a name in capitals. The full list
is in the [reference](../reference/booklets.md#dates).

Then step through dates with `dates:`, naming the variable with `as:`.
A `start` and a `step` (a day unless you say otherwise) describe them, and
one of `repeat`, `until` or `for` says how many:

```yaml
pages:
  - sequence:
      - weekly
      - sequence: [daily/daily-front, daily/daily-back]
        repeat: 7
        as: date
        dates: {start: "${week}"}            # the week's own Monday onwards
    as: week
    dates: {start: 2027-01-04, step: week, until: 2027-12-27}
```

The inner sequence starts from the outer one's date, so each week's days
follow on from its Monday; a weekly page can show its range with an offset,
`"${week:%-d %b} – ${week+6:%-d %b}"`. `for: 1 month` from the first of a
month places a page for every day of it, however long the month is:

```yaml
  - {document: daily, as: date, dates: {start: 2027-02, for: 1 month}}
```

A `month_grid` given `month: ${month}` prints that month's dates in their
slots, starting on the right weekday; with an empty default for `month` the
same template still builds as a blank, undated grid. Weekday and month names
are English.

## Bind it in signatures

To print the book yourself and sew it, have JournalKit impose the pages on
folded sheets:

```yaml
booklet: journal
binding:
  style: signatures
  sheets_per_signature: 4      # four sheets per fold: 16 pages
  proof: true                  # also journal-pages.pdf, in reading order
pages: [...]
```

```
wrote /…/my-journal/out/journal.pdf (9 sheet(s), 34 page(s) + 2 blank)
wrote /…/my-journal/out/journal-pages.pdf (34 page(s))
```

Each page of `journal.pdf` is one side of a sheet twice the page width,
with a page either side of the fold. A sheet carries four pages:

![A sheet lying flat with pages 4 and 1 either side of the fold; the same sheet folded in half with 2 and 3 facing inside; and closed into a booklet with page 1 as its cover.](../assets/diagrams/sheet.svg){ .diagram }

1. Print it double-sided on paper at least that size, choosing "flip on
   short edge". If your printer can only flip on the long edge, set
   `flip: long` and print that way.
2. Keep the sheets in the order they come out. Every
   `sheets_per_signature` sheets make one signature.
3. Fold each signature in half with the first sheet outermost, and nest it.
   It now reads in order.
4. Stack the signatures in order and sew them through the folds.

Within a signature the pages are spread over the sheets so that, once they
are nested, they read in order: the outermost sheet carries the first two
pages and the last two.

![Three printed sheets of a 12-page signature stacked fronts up (12 | 1, 10 | 3, 8 | 5); beside them the same sheets folded and dropped one inside the next, with spreads 2 | 11, 4 | 9 and 6 | 7 inside.](../assets/diagrams/signature.svg){ .diagram }

The example journal's 34 pages, at four sheets a signature, come out as nine
sheets in three signatures, the last padded with two blank pages:

![The nine printed sheets of the example journal in piles of four, four and one; beside them the three signatures folded, stacked into a book block and sewn with one thread running through their folds.](../assets/diagrams/assembly.svg){ .diagram }

Pages are counted in reading order, so `${page}` is unchanged; the last
signature is padded with blank pages to fill its sheets. Every page must be
the same size. Pick `sheets_per_signature` for your paper: four or five
sheets of ordinary paper fold cleanly; heavier paper wants fewer. Proofread
in `journal-pages.pdf`, and print from `journal.pdf`. All the options are in
the [binding reference](../reference/booklets.md#binding).

## Iterate

`journalkit watch` rebuilds a booklet when a document it uses changes, and
only the booklet when only the booklet changes. A booklet's PDF is
rebuilt whole by Inkscape, so a long booklet takes a few seconds; work on a
single document's pages while designing, and on the booklet when arranging
them. `journalkit check` includes the booklet's PDF in its font
check.
