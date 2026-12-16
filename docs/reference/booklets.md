# Booklets and variables

A **booklet** is a YAML file in a project's `booklets/` directory that
collates pages from the project's documents into one PDF, in the order they
are printed and bound. **Variables** put values that depend on where a page
is printed (its page number, its place in a repeat) into its text. For a
worked example, see the [booklets guide](../guide/booklets.md).

## Booklet file

```yaml
booklet: journal                  # name and output file; default: the file stem
vars: {year: 2027}                # values for every page that declares them

pages:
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
| `pages` | list | the entries, in order; required and non-empty |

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
| `vars` | mapping | values for the pages this entry places |

The string `daily` is `{document: daily}`, and `daily/front` is
`{document: daily, template: front}`. A whole document is placed in its own
`pages` order, with its own repeats and page-entry overrides; a
`<document>/<template>` reference is the page the template alone defines.

Every page is drawn exactly as its document defines it: page size, margins,
grids, theme, decorations, side and orientation. A booklet changes only the
page's position and the values of variables the page declared.

### Warnings

Pages alternate in a bound book: odd positions are rectos, even positions
versos. Building a booklet warns, naming the booklet and the 1-based
position, when

* a page's `side` does not match its position (a `side: right` page at an
  even position, or `side: left` at an odd one);
* a page's size differs from the booklet's first page — the PDF then
  carries pages of different sizes, and how they print is up to the print
  dialog;
* a variable is set but no page in the booklet declares it.

Pages that warn are still placed. `--strict` makes any warning fatal.

### Errors

A reference to a document or template that does not exist, a `repeat` that
is not a positive integer, `each` with lists of different lengths or
combined with `repeat`, an unknown key, and a booklet named like a document
are errors naming the booklet and the offending value.

## Variables

### Using a variable

Any string in a module or decoration spec, at any depth, may contain
`${name}`. It is replaced before the page is laid out, so a module measures
the text it will actually draw.

| written | gives |
|---|---|
| `${page}` | the value |
| `${page:02d}`, `${weekday:>9}` | the value formatted with a [Python format specification](https://docs.python.org/3/library/string.html#formatspec) |
| `$${page}` | the literal text `${page}` |

A string that is exactly one reference with no format, such as
`count: ${n}`, takes the value's own type, so a number stays a number.
Whole-value theme references (`$theme.ink`) are unaffected.

### Built-in variables

| name | value |
|---|---|
| `page` | the page's 1-based position in the output being built |
| `pages` | the number of pages in that output |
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
3. the document's `pages` entry (`vars`, `as`, `each`);
4. the booklet's `vars`;
5. booklet entries and sequences, outermost to innermost (`vars`, then
   `as`/`each`).

Built-in variables cannot be overridden.

## Requirements

Booklets are specified as [JK-DOC-060 to JK-DOC-066](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-060) and variables as [JK-DOC-070 to JK-DOC-076](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/03-document.sdoc.html#JK-DOC-070); building them as [JK-CLI-016](https://harrislapiroff.github.io/journalkit/requirements/journalkit/requirements/02-cli.sdoc.html#JK-CLI-016).
