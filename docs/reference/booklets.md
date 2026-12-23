# Booklets and variables

A **booklet** is a YAML file in a project's `booklets/` directory that
collates pages from the project's documents into one PDF, in the order they
are bound: page after page, or imposed on folded, double-sided sheets. **Variables** put values that depend on where a page
is printed (its page number, its place in a repeat, its date) into its text. For a
worked example, see the [booklets guide](../guide/booklets.md).

## Booklet file

```yaml
booklet: journal                  # name and output file; default: the file stem
vars: {year: 2027}                # values for every page that declares them
numbering: {start: 1}             # how ${page} counts; see Page numbering below
binding:                          # see Binding below; default: sequential
  style: signatures
  sheets_per_signature: 4
  flip: short
  proof: true

pages:
  - {document: covers, template: front, numbering: {skip: true}}  # not counted
  - monthly                       # every page of a document, in its own order
  - weekly/week-plan              # the one page a template makes
  - {document: daily, template: daily-front}   # the same, as a mapping
  - {document: daily}                          # = "daily"
  - {document: notes, template: blank, repeat: 4}
  - sequence:                     # a run of entries, placed as a unit
      - daily/daily-front
      - daily/daily-back
    each: {weekday: [MON, TUE, WED, THU, FRI, SAT, SUN]}
  - sequence: [weekly, {sequence: [daily], repeat: 7, as: day}]
    repeat: 4
    as: week
    vars: {quarter: Q1}
```

| key | | |
|---|---|---|
| `booklet` | string | the booklet's name; its PDF is `<booklet>.pdf`. Default: the file stem. It may not equal another document's or booklet's name in the same project. |
| `vars` | mapping | values for declared variables, for every page |
| `numbering` | mapping | how `${page}` counts; see [page numbering](#page-numbering) |
| `binding` | mapping | how pages are laid out in the PDF; see [binding](#binding) |
| `pages` | list | the entries, in order; required and non-empty |
| `x-…` | anything | ignored, so YAML anchors can live there: `x-week: &week [weekly, daily]` |

### Entries

An entry is a string or a mapping with exactly one of `document` or
`sequence`.

| key | | |
|---|---|---|
| `document` | string | a document's `document:` name (not its file name) |
| `template` | string | with `document`: one page made from that template alone |
| `sequence` | list | entries placed in order; they may be sequences too |
| `repeat` | positive integer | place the entry `N` times in succession; default 1 |
| `as` | name | with `repeat`: set that variable to `1` … `N` |
| `each` | mapping | instead of `repeat`: `{name: [values…]}`, once per value; several names step together and their lists must be the same length |
| `dates` | mapping | with `as`: once per date, the variable set to each; see [dates](#dates) |
| `vars` | mapping | values for the pages this entry places |
| `numbering` | mapping | numbering for the pages this entry places; a `start` restarts once, at its first page, however often it repeats |

The string `daily` is `{document: daily}`, and `daily/front` is
`{document: daily, template: front}`. A whole document is placed in its own
`pages` order, with its own repeats and page-entry overrides; a
`<document>/<template>` reference is the page the template alone defines.

Every page is drawn exactly as its document defines it: page size, margins,
grids, theme, decorations, side and orientation. A booklet changes only the
page's position, its [numbering](#page-numbering), and the values of
variables the page declared.

### Warnings

Pages alternate in a bound book: odd positions are rectos, even positions
versos. Building a booklet warns, naming the booklet and the 1-based
position, when

* a page's `side` does not match its position (a `side: right` page at an
  even position, or `side: left` at an odd one);
* a page's size differs from the booklet's first page — the PDF then
  carries pages of different sizes, and how they print is up to the print
  dialog (bound in signatures, this is an error instead);
* a variable is set but no page in the booklet declares it, and no
  `dates:` in the booklet reads it.

Pages that warn are still placed. `--strict` makes any warning fatal.

### Errors

A reference to a document or template that does not exist, a `repeat` that
is not a positive integer, `each` with lists of different lengths or
combined with `repeat`, a malformed `dates`, an unknown key, a PDF or proof that would overwrite
another's (a document's, a booklet's or a proof's), and an invalid `binding`
are errors naming the booklet and
the offending value. Names are compared without case, as macOS and Windows
file systems ignore it. The same clash, seen from the document's side, fails
the document's build too, so a document can't overwrite a booklet's PDF.

## Binding

`binding` decides how the booklet's pages are laid out in its PDF. Pages
are always counted in reading order, by positions and by `${page}`.

| key | | default | |
|---|---|---|---|
| `style` | `sequential` \| `signatures` | `sequential` | |
| `sheets_per_signature` | positive integer | all pages in one signature | sheets folded together |
| `flip` | `short` \| `long` | `short` | the edge your printer turns the sheet over |
| `proof` | boolean | `false` | with `signatures`, also write the reading-order `<booklet>-pages.pdf` |

`sheets_per_signature`, `flip` and `proof` apply only to `signatures`;
giving one with `sequential` is an error.

### Sequential

One PDF page per booklet page, in reading order, each at its own size: the
pages as a reader turns them. Use it to read or proof on screen, or to
print single pages and bind them another way.

### Signatures

Each PDF page is one side of a sheet twice the page width, with two pages
side by side; the PDF runs front, back, front, back. Printed double-sided,
stacked as they come out, and folded in half in runs of
`sheets_per_signature`, each signature reads in order, ready to sew through
the fold. A thin book is one signature (a single folded booklet); a thicker
one is several, sewn together.

In a signature of `n` pages, counting its sheets from the outside and its
pages from 1:

| sheet `k` | left | right |
|---|---|---|
| front | `n − 2k + 2` | `2k − 1` |
| back | `2k` | `n − 2k + 1` |

So a 16-page signature's outer sheet carries 16 | 1 on its front and 2 | 15
on its back, and every recto lands to the right of the fold.

![Three printed sheets of a 12-page signature stacked fronts up (12 | 1, 10 | 3, 8 | 5); beside them the same sheets folded and dropped one inside the next, with spreads 2 | 11, 4 | 9 and 6 | 7 inside.](../assets/diagrams/signature.svg){ .diagram }

Signatures split the pages into runs of `4 × sheets_per_signature`; the last
takes only as many sheets as it needs. If the page count is not a multiple
of four, blank pages are added at the end of the last signature, and the
build reports how many:

```
wrote /…/my-journal/out/journal.pdf (9 sheet(s), 34 page(s) + 2 blank)
```

Blank pages carry only the page background and do not count in `${page}` or
`${pages}`. Every page must be the size of the booklet's first, since two
pages share each sheet.

**Flip.** With `flip: short` (the default) every side is drawn upright,
which is right for printing double-sided with "flip on short edge", the
usual setting for booklets. If your printer only turns pages over the long
edge, `flip: long` turns the back of every sheet 180° so it comes out the
right way up.

![flip: short turns the sheet over its short edge and the PDF draws the back upright; flip: long turns it over its long edge and the PDF draws the back upside down, so both print the right way up.](../assets/diagrams/flip.svg){ .diagram }

**Proof.** Imposed sheets are hard to proofread. `proof: true` also writes
`<booklet>-pages.pdf`, the same pages in reading order.

## Variables

### Using a variable

Any string in a module or decoration spec, at any depth, may contain
`${name}`. It is replaced before the page is laid out, so a module measures
the text it will actually draw.

| written | gives |
|---|---|
| `${page}` | the value |
| `${page:02d}`, `${weekday:>9}` | the value formatted with a [Python format specification](https://docs.python.org/3/library/string.html#formatspec) |
| `${date:%a %-d}` | a date, [formatted](#formatting) |
| `${date+6}`, `${page-1:02d}` | the value [offset](#offsets) first |
| `$${page}` | the literal text `${page}` |

A string that is exactly one reference with no format, such as
`count: ${n}`, takes the value's own type, so a number stays a number.
Whole-value theme references (`$theme.ink`) are unaffected. Variables can't
be used in a document's or page's `theme:`; that is an error.

### Built-in variables

| name | value |
|---|---|
| `page` | the page's number in the output being built: its 1-based position among the pages counted, unless [numbering](#page-numbering) says otherwise |
| `pages` | the number of pages that output counts |
| `document` | the page's document name |
| `booklet` | the booklet's name; an empty string outside a booklet |

The output is the booklet when the page is built as part of one, and its
document otherwise, so the same page can be page 2 of `daily.pdf` and page
37 of `journal.pdf`. These names are reserved.

### Declaring variables

A page may only use built-in variables and the ones its document or
template declares, each with a default:

```yaml
vars: {weekday: ""}                # document: every template
templates:
  front:
    vars: {weekday: MONDAY}        # template: overrides the document's default
pages:
  - {template: front, vars: {weekday: TUESDAY}}
  - {template: front, repeat: 3, as: weekday}
  - {template: front, each: {weekday: [WED, THU]}}
```

A reference to, or a value for, an undeclared variable is an error naming
the variable, the page and the file. Declaring with a default is what keeps
every document buildable on its own — by `build`, `watch` and `preview` —
and turns a misspelt name into an error rather than a blank on the page.

In a document's `pages` list, `repeat` with `as`, and `each`, work as they
do in a booklet; the pages they produce are named `<name>-01` … `<name>-NN`.

### Which value wins

A booklet only supplies values; a value reaches a page only if the page
declares that variable. From lowest to highest precedence:

1. the document's `vars`;
2. the template's `vars`;
3. the document's `pages` entry (`vars`, `as`, `each`, `dates`);
4. the booklet's `vars`;
5. booklet entries and sequences, outermost to innermost (`vars`, then
   `as`/`each`/`dates`).

Built-in variables cannot be overridden.

## Dates

A variable's value may be a date, written as a YAML date: `2027-01-04`.
Declare a date variable with a date as its default, so the page still builds
on its own; `${date}` alone prints `2027-01-04`, and a string that is
exactly `${date}` passes the date itself (to [`month_grid`](modules.md#month_grid)'s
`month`, for instance). A date and time is an error.

### Formatting

`${name:spec}` with a `%` in `spec` writes a date:

| directive | gives, for Sunday 3 January 2027 |
|---|---|
| `%a`, `%A` | `Sun`, `Sunday` |
| `%b`, `%B` | `Jan`, `January` |
| `%d`, `%-d`, `%e` | `03`, `3`, ` 3` |
| `%m`, `%-m` | `01`, `1` |
| `%y`, `%Y` | `27`, `2027` |
| `%j` | `003` (day of the year) |
| `%V`, `%G` | `53`, `2026` (ISO 8601 week and its year) |
| `%u`, `%w` | `7`, `0` (weekday, Monday = 1 / Sunday = 0) |
| `%%` | `%` |

`-` drops a number's padding; `^` writes a name in capitals (`%^a` →
`SUN`). Any other text is kept as it is: `${date:%a %-d}` is `Sun 3`. A spec
with no directive formats the `YYYY-MM-DD` text like any string
(`${date:>12}`; `${date:%>12}` pads with `%`).

Weekday and month names are **English only**, whatever the locale of the
machine that builds, so a page prints the same everywhere. For other
languages, supply the names with `each`. An unknown directive, a `%` with
no directive after it (write `%%` for a percent sign), or a directive on a
value that is not a date, is an error.

### Offsets

`${name+N}` and `${name-N}` move a value before it is formatted. On a date
`N` counts days, or weeks or months with a unit: `${week+6:%-d %b}`,
`${date-1w}`, `${month+1 month:%B}` (`d`, `w`, `m`, or the words, singular or
plural). A month later is the same day of the month, or the last day of a
shorter month. On a whole number `N` is simply added: `${n+1}`, and on a
page number in another [style](#page-numbering) the result keeps that
style: `${page+1}` on page `iv` is `v`. One offset per reference.

### Stepping through dates

An entry — in a booklet, or in a document's `pages` list — with `dates:`
and `as: <name>` is placed once per date, with `<name>` set to each:

| key | | |
|---|---|---|
| `start` | date, `YYYY-MM` or `${…}` | the first date; `YYYY-MM` is the 1st of the month. Required |
| `step` | length of time | between dates: `day` (default), `week`, `month`, `2 days`, `3 months`, or a number of days |
| `until` | date or `${…}` | the last date, included if a step lands on it |
| `for` | length of time | how long from `start`, excluded at its end: `for: 1 month` from the 1st is every day of the month |

Exactly one of the entry's `repeat`, `until` and `for` says how many dates
there are. Every date is counted from `start`, so monthly steps from the
31st land on each month's last day rather than drifting. `start` and `until`
may refer to a value set around the entry — an enclosing sequence's date,
or a booklet `vars:` value — so a run of days can start from its week.
In a document's `pages` list they see the document's own values, and the
dates are fixed when the document loads, so a booklet that sets the
entry's date variable, or a variable its dates read, for those pages is an
error; step through the dates in the booklet instead.
A run of days starting from its week:

```yaml
pages:
  - sequence:
      - weekly
      - {sequence: [daily], repeat: 7, as: day, dates: {start: "${week}"}}
    as: week
    dates: {start: 2027-01-04, step: week, for: 12 months}
```

`dates` without `as`, with `each`, with none or several of `repeat`,
`until` and `for`, with `until` before `start`, or with an unknown key is
an error. In a document, the pages are named as for `repeat`.

## Page numbering

`${page}` counts the pages of the output being built, from 1. A
`numbering:` mapping changes that:

| key | | |
|---|---|---|
| `style` | `arabic` (default), `lower-roman`, `upper-roman`, `lower-alpha`, `upper-alpha` | how the number is written: `4`, `iv`, `IV`, `d`, `D`; after `z` comes `aa` |
| `skip` | boolean | the page is not counted and prints no number: a cover, an endpaper |
| `hidden` | boolean | the page is counted but prints no number: a blank page, a chapter opener |
| `start` | whole number, 0 or more | the number of the next counted page, from here |

`numbering:` goes at a document's or booklet's top level, on a template, on
an entry in a document's `pages` list, and on a booklet's entries and
sequences.

```yaml
# booklets/journal.yaml
numbering: {start: 1}                       # the whole booklet; the default
pages:
  - {document: covers, template: front, numbering: {skip: true}}
  - {document: intro, numbering: {style: lower-roman}}    # i, ii, iii …
  - {document: daily, numbering: {start: 1}}               # back to 1
  - {document: appendix, numbering: {style: upper-alpha, start: 1}}  # A, B, C …
```

**What travels with a page.** `style`, `skip` and `hidden` describe a
page, so a cover template that says `skip: true` is skipped wherever it is
placed. The value nearest the page wins, in the same order as
[variables](#which-value-wins): the document's `numbering`, the template's,
the document's `pages` entry, the booklet's, then booklet entries and
sequences from outermost to innermost.

**What doesn't.** `start` restarts the count of the output being built, so
it isn't accepted on a template. A document's `start`s number the document
built on its own; in a booklet only the booklet's own apply. A restart
happens once, at the first page its entry places, however often the entry
or a sequence around it repeats: `{document: daily, repeat: 7, numbering: {start: 1}}` starts at 1
and counts on through all seven copies. To restart for each section, give each section
its own entry. When several restarts land on one page, the one nearest the
page wins.

**Empty numbers.** On a skipped or hidden page `${page}` is empty under any
format or offset, so `${page:02d}` and `${page+1}` print nothing rather
than failing. An arabic number is a number, so `${page:02d}` works; roman
and alphabetic numbers are text, so give them text formats such as
`${page:>4}`. An offset works in any style: `${page+1}` on page `iv` is
`v`. A roman or alphabetic number below 1 is an error.

**`${pages}`** is the number of pages counted: every page but the skipped
ones, whatever their style and however often the count restarts.

Numbering changes only what `${page}` and `${pages}` print. Positions —
which side a page is expected on, where it lands on a sheet, the names of
the files written — always count every page in reading order.

## Requirements

Booklets are specified as [JK-DOC-060 to JK-DOC-066](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-060), binding as [JK-DOC-080 to JK-DOC-088](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-080), variables as [JK-DOC-070 to JK-DOC-076](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-070), dates as [JK-DOC-090 to JK-DOC-093](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-090), and page numbering as [JK-DOC-100 to JK-DOC-105](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-100); building them as [JK-CLI-016](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/02-cli.sdoc.html#JK-CLI-016).
