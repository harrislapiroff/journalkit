"""Dates as variable values: formatting, offsets, sequences and month_grid."""

import datetime
import locale
import re

from journalkit import booklet as jk_booklet
from journalkit import spec
from journalkit.geometry import Rect
from journalkit.modules import build
from journalkit.modules.calendars import DAYS
from journalkit.render import Renderer
from journalkit.svg import Canvas
from journalkit.variables import references, substitute
from support import close, raises, write_document


def test_date_values(tmp_path):
    """@relation(JK-DOC-090, scope=function)"""
    day = datetime.date(2027, 1, 4)
    assert substitute("on ${d}", {"d": day}) == "on 2027-01-04"
    assert substitute("${d}", {"d": day}) == day, "a whole reference keeps the date"
    document = spec.load(write_document("""
vars: {d: 2027-01-04}
templates: {t: {content: [{type: text, text: "${d:%a}"}]}}
pages: [{template: t, each: {d: [2027-02-01, 2027-03-01]}}]
""", tmp_path))
    assert [p.vars["d"] for p in document.pages] == [datetime.date(2027, 2, 1),
                                                      datetime.date(2027, 3, 1)]
    renderer = Renderer(document)
    texts = [renderer.resolve(p, renderer.variables(p)).content[0]["text"]
             for p in document.pages]
    assert texts == ["Mon", "Mon"]
    path = write_document("vars: {d: 2027-01-04 10:00:00}\ntemplates: {t: {}}", tmp_path,
                          "bad.yaml")
    raises(lambda: spec.load(path), "'d'", "2027-01-04")


def test_date_formatting():
    """@relation(JK-DOC-091, scope=function)"""
    values = {"d": datetime.date(2027, 1, 3), "s": "MON", "n": 3}
    cases = {
        "${d:%a %A %b %B}": "Sun Sunday Jan January",
        "${d:%d.%m.%y %Y}": "03.01.27 2027",
        "${d:%-d/%-m [%e]}": "3/1 [ 3]",
        "${d:%j %V %G %u %w %%}": "003 53 2026 7 0 %",
        "${d:%^a %^B}": "SUN JANUARY",
        "${d:>12}": "  2027-01-03",
    }
    for written, expected in cases.items():
        assert substitute(written, values) == expected, (written, substitute(written, values))
    assert substitute("${d:%>12}", values) == "%%2027-01-03", "% as a fill"
    assert substitute("${s:%>5}", values) == "%%MON"
    raises(lambda: substitute("${d:%Q}", values), "%Q")
    for lone in ("${d:100%}", "${d:Week 1%}", "${d:%Y%}"):
        raises(lambda: substitute(lone, values), "at the end")
    assert substitute("${d:%Y%%}", values) == "2027%"
    raises(lambda: substitute("${s:%a}", values), "'s'", "date")


def test_date_names_ignore_the_locale():
    """@relation(JK-DOC-091, scope=function)"""
    try:
        before = locale.setlocale(locale.LC_TIME)
        locale.setlocale(locale.LC_TIME, "C")
    except locale.Error:
        return
    try:
        assert substitute("${d:%A}", {"d": datetime.date(2027, 1, 3)}) == "Sunday"
    finally:
        locale.setlocale(locale.LC_TIME, before)


def test_date_and_number_offsets():
    """@relation(JK-DOC-092, scope=function)"""
    values = {"d": datetime.date(2027, 1, 31), "n": 3, "s": "x"}
    assert substitute("${d+1}", values) == datetime.date(2027, 2, 1)
    assert substitute("${d - 1w:%-d %b}", values) == "24 Jan"
    assert substitute("${d+1m}", values) == datetime.date(2027, 2, 28), "a shorter month"
    assert substitute("${d-2 months:%B}", values) == "November"
    assert substitute("${n+2}", values) == 5
    assert substitute("p${n-1:02d}", values) == "p02"
    assert references("${d+6:%d}") == {"d"}
    raises(lambda: substitute("${s+1}", values), "'s'")
    raises(lambda: substitute("${n+1w}", values), "'n'")
    raises(lambda: substitute("${d+1y}", values), "bad variable reference")
    raises(lambda: substitute("${d+3000000}", values), "outside the calendar")
    raises(lambda: substitute("${d+120000m}", values), "outside the calendar")


DATED = """
vars: {d: 2027-01-01, n: 0}
templates: {t: {content: [{type: text, text: "${d:%-d}"}]}}
"""


def test_date_sequences_in_a_document(tmp_path):
    """@relation(JK-DOC-093, scope=function)"""
    def dates(entry):
        document = spec.load(write_document(DATED + "pages: [%s]" % entry, tmp_path))
        return [p.vars["d"] for p in document.pages]

    assert dates("{template: t, as: d, repeat: 3, dates: {start: 2027-01-30}}") == [
        datetime.date(2027, 1, 30), datetime.date(2027, 1, 31), datetime.date(2027, 2, 1)]
    assert len(dates("{template: t, as: d, dates: {start: 2028-02, for: 1 month}}")) == 29
    assert dates("{template: t, as: d, dates: {start: 2027-01-31, step: month, "
                 "until: 2027-04-30}}") == [datetime.date(2027, 1, 31),
                                            datetime.date(2027, 2, 28),
                                            datetime.date(2027, 3, 31),
                                            datetime.date(2027, 4, 30)], \
        "counted from start, so months don't drift"
    assert dates("{template: t, as: d, dates: {start: 2027-01-01, step: 2 weeks, "
                 "until: 2027-01-28}}")[-1] == datetime.date(2027, 1, 15)
    assert dates("{template: t, as: d, repeat: 2, dates: {start: '${d+1w}'}}")[0] == \
        datetime.date(2027, 1, 8), "start may refer to a value around the entry"


def test_date_sequence_errors(tmp_path):
    """@relation(JK-DOC-093, scope=function)"""
    for bad, needle in (
            ("{template: t, dates: {start: 2027-01-01, for: week}}", "as"),
            ("{template: t, as: d, dates: {start: 2027-01-01}}", "exactly one"),
            ("{template: t, as: d, repeat: 2, dates: {start: 2027-01-01, for: week}}",
             "exactly one"),
            ("{template: t, as: d, each: {n: [1]}, dates: {start: 2027-01-01}}", "each"),
            ("{template: t, as: d, repeat: 2, dates: {start: 2027-01-01, by: day}}", "by"),
            ("{template: t, as: d, repeat: 2, dates: {start: 2027-01-01, step: fortnight}}",
             "fortnight"),
            ("{template: t, as: d, repeat: 2, dates: {start: soon}}", "soon"),
            ("{template: t, as: d, dates: {start: 2027-02-01, until: 2027-01-01}}", "before"),
            ("{template: t, as: d, dates: {start: 9999-12-01, step: week, "
             "until: 9999-12-31}}", "outside the calendar"),
            ("{template: t, as: x, repeat: 2, dates: {start: 2027-01-01}}", "'x'")):
        path = write_document(DATED + "pages: [%s]" % bad, tmp_path, "bad.yaml")
        raises(lambda: spec.load(path), needle)


def _dated_project(tmp_path):
    root = tmp_path / "project"
    (root / "templates").mkdir(parents=True)
    (root / "booklets").mkdir()
    (root / "templates" / "day.yaml").write_text("""
page: {size: a6, margins: {all: 10}}
vars: {week: 2027-01-04, date: 2027-01-04}
templates:
  week: {side: right, content: [{type: text, text: "${week:%-d %b}-${week+6:%-d %b}"}]}
  day: {side: left, content: [{type: text, text: "${date:%^a %-d}"}]}
pages: [week, day]
""")
    return root


def test_date_sequences_in_a_booklet(tmp_path):
    """@relation(JK-DOC-093, JK-DOC-074, scope=function)"""
    root = _dated_project(tmp_path)
    path = root / "booklets" / "book.yaml"
    path.write_text("""
pages:
  - sequence:
      - day/week
      - {sequence: [day/day], repeat: 7, as: date, dates: {start: "${week}"}}
    as: week
    dates: {start: 2027-02-01, step: week, for: 1 month}
""")
    book = jk_booklet.load(path)
    assert len(book.placements) == 4 * 8
    days = [p.values["date"] for p in book.placements if p.page.name == "day"]
    assert days[0] == datetime.date(2027, 2, 1) and days[-1] == datetime.date(2027, 2, 28)
    assert all(b - a == datetime.timedelta(days=1) for a, b in zip(days, days[1:])), \
        "each week's days start from that week's date"
    assert len(jk_booklet.render(book)) == 32
    path.write_text("""
pages:
  - sequence:
      - {sequence: [day/day], as: date, dates: {start: "${month}", for: 1 month}}
    as: month
    repeat: 2
    dates: {start: 2027-01, step: month}
""")
    book = jk_booklet.load(path)
    assert len(book.placements) == 59
    assert not [w for w in book.warnings if "variable" in w], \
        "month is used by the days' dates, though no page declares it"


def test_booklet_cannot_change_what_a_documents_dates_read(tmp_path):
    """@relation(JK-DOC-093, scope=function)"""
    root = _dated_project(tmp_path)
    # A document's own dates: are fixed when it loads, so a booklet may not
    # change a value they were worked out from.
    (root / "templates" / "run.yaml").write_text("""
page: {size: a6, margins: {all: 10}}
vars: {first: 2027-01-04, date: 2027-01-04}
templates: {t: {content: [{type: text, text: "${date}"}]}}
pages: [{template: t, as: date, repeat: 2, dates: {start: "${first}"}}]
""")
    path = root / "booklets" / "book.yaml"
    path.write_text("vars: {first: 2027-03-01}\npages: [run]")
    raises(lambda: jk_booklet.load(path), "first", "run")
    path.write_text("vars: {date: 2027-03-01}\npages: [run]")
    raises(lambda: jk_booklet.load(path), "date", "run")
    path.write_text("vars: {date: 2027-03-01}\npages: [run/t]")
    jk_booklet.load(path)   # one template's page, not the document's dated run

    # The same when the document's pages entry sets the value itself: a
    # booklet value outranks it, so the dates would still disagree.
    (root / "templates" / "run.yaml").write_text("""
page: {size: a6, margins: {all: 10}}
vars: {first: 2027-01-04, date: 2027-01-04}
templates: {t: {content: [{type: text, text: "${date}"}]}}
pages: [{template: t, as: date, repeat: 2, vars: {first: 2027-03-01},
         dates: {start: "${first}"}}]
""")
    path.write_text("vars: {first: 2027-06-01}\npages: [run]")
    raises(lambda: jk_booklet.load(path), "first", "run")


def test_month_grid_prints_a_real_month(ctx):
    """@relation(JK-MOD-024, scope=function)"""
    ctx.theme = ctx.theme.derive({"font": {"outline": False}})

    def draw(**options):
        canvas = Canvas(200, 200)
        build(dict(type="month_grid", **options), ctx).draw(canvas, Rect(0, 0, 140, 84))
        return canvas.to_svg()

    def rules(svg):
        return [line for line in re.findall(
            r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', svg)
            if close(float(line[2]) - float(line[0]), 140)]

    def days(svg):
        return [(float(x), int(n)) for x, n in
                re.findall(r'<text x="([\d.]+)"[^>]*>(\d+)</text>', svg)]

    # February 2027 starts on a Monday and fills exactly four weeks.
    february = draw(month="2027-02", number="none")
    assert len(rules(february)) == 3, "four weeks, three rules between them"
    numbers = days(february)
    assert [n for _, n in numbers] == list(range(1, 29))
    assert numbers[0][0] < numbers[6][0] and close(numbers[0][0], numbers[7][0]), \
        "the 1st is in the Monday column, the 8th under it"
    # A date and a week start: May 2027 starts on a Saturday.
    may = draw(month=datetime.date(2027, 5, 20), week_start="sunday")
    assert ">SUN<" in may and ">SAT<" in may
    assert len(rules(may)) == 5, "six Sunday-first weeks"
    numbers = days(may)
    assert numbers[0][0] > numbers[1][0], "the 1st is in the last column, the 2nd in the first"
    assert len(rules(draw(month="2027-05", weeks=7))) == 6, "more weeks than needed is fine"
    assert days(draw(month="")) == [], "an empty month is a blank grid"
    assert days(draw(month="2027-05", headers=list("MTWTFSS"))), "letters are not checked"
    for other in (["PON", "UTO", "SRI", "ČET", "PET", "SUB", "NED"],
                  ["PZT", "SAL", "ÇAR", "PER", "CUM", "CMT", "PAZ"]):
        assert days(draw(month="2027-05", headers=other)), "nor other languages"
    raises(lambda: draw(month="2027-05", headers=["Sunday", "Mon", "Tues", "Wed", "Thurs",
                                                  "Fri", "Sat"]), "week_start")
    assert days(draw(month="2027-05", week_start="sunday",
                     headers=["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY",
                              "FRIDAY", "SATURDAY"]))

    for bad, needle in (({"month": "2027-05", "weeks": 4}, "6 weeks"),
                        ({"month": "2027-05", "headers": ["A"] * 5}, "seven"),
                        ({"week_start": "friday"}, "friday"),
                        ({"month": "2027-05", "headers": DAYS[-1:] + DAYS[:-1]}, "week_start"),
                        ({"month": "2027-05", "week_start": "sunday", "headers": DAYS},
                         "week_start"),
                        ({"month": "May"}, "May")):
        raises(lambda: draw(**bad), needle)


def test_month_grid_keeps_dots_off_dates(ctx):
    """@relation(JK-MOD-024, scope=function)"""
    def dots(**options):
        canvas = Canvas(200, 200)
        build(dict(type="month_grid", dots=True, number="none", **options),
              ctx).draw(canvas, Rect(25, 25, 140, 84))
        return canvas.to_svg().count("<circle")
    assert dots(month="2027-02", weeks=5) < dots(weeks=5)
