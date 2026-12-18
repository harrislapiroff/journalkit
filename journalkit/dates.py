"""Dates as variable values: reading, stepping and formatting them.

A variable may hold a calendar date (``2027-01-04`` in YAML is read as one).
This module does the arithmetic and the formatting, so the rest of
JournalKit only passes dates around:

* :func:`parse` reads a date from YAML: a date, ``"2027-01-04"`` or
  ``"2027-01"`` (the first of the month);
* :func:`parse_step` reads a length of time — ``day``, ``2 weeks``,
  ``1 month`` — and :func:`shift` moves a date by it;
* :func:`series` is the run of dates an entry's ``dates:`` produces;
* :func:`format_date` writes a date with ``%`` directives.

Names of weekdays and months are English, whatever the machine's locale, so
a page prints the same everywhere; ``%`` directives are interpreted here
rather than by :func:`time.strftime` for the same reason.
"""

from __future__ import annotations

import calendar
import datetime as _dt
import re

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

#: Units a step or an offset may be counted in, by every name they take.
UNITS = {"d": "day", "day": "day", "days": "day",
         "w": "week", "week": "week", "weeks": "week",
         "m": "month", "month": "month", "months": "month"}

_ISO = re.compile(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?\Z")
_STEP = re.compile(r"(\d+)?\s*([a-z]+)?\Z")


def is_date(value) -> bool:
    """A calendar date, not a date and time."""
    return isinstance(value, _dt.date) and not isinstance(value, _dt.datetime)


def parse(value, where: str) -> _dt.date:
    """A date from YAML: a date, ``YYYY-MM-DD`` or ``YYYY-MM`` (its 1st)."""
    if is_date(value):
        return value
    if isinstance(value, str):
        match = _ISO.match(value.strip())
        if match:
            year, month, day = (int(g) if g else 1 for g in match.groups())
            try:
                return _dt.date(year, month, day)
            except ValueError as exc:
                raise ValueError("%s: %r is not a date: %s" % (where, value, exc)) from None
    raise ValueError("%s: %r is not a date; write it as YYYY-MM-DD, or YYYY-MM for "
                     "the first of a month" % (where, value))


def parse_step(value, where: str) -> tuple[int, str]:
    """``(count, unit)`` from ``1``, ``day``, ``2 weeks``, ``1 month``…

    A bare number counts days. The count must be positive.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        count, unit = value, "day"
    elif isinstance(value, str):
        match = _STEP.match(value.strip().lower())
        if not match or match.group(2) not in UNITS or not (match.group(1) or match.group(2)):
            raise ValueError("%s: %r is not a length of time; write e.g. day, 2 days, "
                             "week or 1 month" % (where, value))
        count = int(match.group(1)) if match.group(1) else 1
        unit = UNITS[match.group(2)]
    else:
        raise ValueError("%s: %r is not a length of time; write e.g. day, 2 days, "
                         "week or 1 month" % (where, value))
    if count < 1:
        raise ValueError("%s: %r must be at least one day" % (where, value))
    return count, unit


def shift(date: _dt.date, count: int, unit: str) -> _dt.date:
    """``date`` moved ``count`` days, weeks or months (negative goes back).

    A month later is the same day of the month, or the month's last day when
    it is shorter: 31 January + 1 month is 28 (or 29) February.
    """
    try:
        if unit == "day":
            return date + _dt.timedelta(days=count)
        if unit == "week":
            return date + _dt.timedelta(weeks=count)
        index = date.year * 12 + date.month - 1 + count
        year, month = divmod(index, 12)
        month += 1
        return _dt.date(year, month, min(date.day, calendar.monthrange(year, month)[1]))
    except (OverflowError, ValueError):
        raise ValueError("%s %+d %s(s) is outside the calendar (years 1 to 9999)"
                         % (date, count, unit)) from None


def series(spec, repeat, where: str, resolve=None) -> list[_dt.date]:
    """The dates an entry's ``dates:`` mapping produces.

    ``start`` is the first; ``step`` (default a day) the distance between
    them. How many there are is given by exactly one of the entry's
    ``repeat`` (passed in as ``repeat``), ``until`` (the last date, included
    if a step lands on it) or ``for`` (a length of time from ``start``,
    excluded at its end: ``for: 1 month`` from the 1st is the whole month).
    ``resolve`` turns a ``${name}`` in ``start`` or ``until`` into a value.
    Every date is counted from ``start``, so monthly steps don't drift.
    """
    if not isinstance(spec, dict):
        raise ValueError("%s: dates must be a mapping with start (and step, until or for), "
                         "not %r" % (where, spec))
    unknown = sorted(str(k) for k in set(spec) - {"start", "step", "until", "for"})
    if unknown:
        raise ValueError("%s: dates: unknown key(s) %s (known: start, step, until, for)"
                         % (where, ", ".join(unknown)))
    if "start" not in spec:
        raise ValueError("%s: dates needs a start date" % where)

    def date_of(key):
        value = spec[key]
        if resolve is not None and isinstance(value, str) and "${" in value:
            value = resolve(value)
        return parse(value, "%s: dates.%s" % (where, key))

    try:
        return _series(spec, repeat, where, date_of)
    except ValueError as exc:
        if str(exc).startswith(where):
            raise
        raise ValueError("%s: dates: %s" % (where, exc)) from None


def _series(spec, repeat, where, date_of):
    start = date_of("start")
    count, unit = parse_step(spec.get("step", "day"), "%s: dates.step" % where)
    ends = [k for k in ("until", "for") if k in spec] + (["repeat"] if repeat is not None else [])
    if len(ends) != 1:
        raise ValueError("%s: dates needs exactly one of repeat, dates.until or dates.for "
                         "to say how many dates (got %s)"
                         % (where, ", ".join(ends) or "none"))
    if repeat is not None:
        return [shift(start, i * count, unit) for i in range(repeat)]
    if "until" in spec:
        last = date_of("until")
        if last < start:
            raise ValueError("%s: dates.until %s is before dates.start %s" % (where, last, start))
        inside = lambda date: date <= last  # noqa: E731
    else:
        span = parse_step(spec["for"], "%s: dates.for" % where)
        end = shift(start, *span)
        inside = lambda date: date < end  # noqa: E731
    out = []
    while inside(date := shift(start, len(out) * count, unit)):
        out.append(date)
    if not out:
        raise ValueError("%s: dates produce no dates" % where)
    return out


def _iso_week(date):
    return date.isocalendar()[1]


#: ``%`` directive → (value, zero-padded width or 0 for a name).
_DIRECTIVES = {
    "a": lambda d: (WEEKDAYS[d.weekday()][:3], 0),
    "A": lambda d: (WEEKDAYS[d.weekday()], 0),
    "b": lambda d: (MONTHS[d.month - 1][:3], 0),
    "B": lambda d: (MONTHS[d.month - 1], 0),
    "d": lambda d: (d.day, 2),
    "e": lambda d: (d.day, -2),         # space-padded, as in C's strftime
    "m": lambda d: (d.month, 2),
    "y": lambda d: (d.year % 100, 2),
    "Y": lambda d: (d.year, 0),
    "j": lambda d: (d.timetuple().tm_yday, 3),
    "V": lambda d: (_iso_week(d), 2),
    "G": lambda d: (d.isocalendar()[0], 0),
    "u": lambda d: (d.isoweekday(), 0),
    "w": lambda d: (d.isoweekday() % 7, 0),
}
_DIRECTIVE = re.compile(r"%([-^]*)(.?)", re.DOTALL)
_KNOWN = re.compile("%[-^]*[" + "".join(_DIRECTIVES) + "]")


def has_directive(spec: str) -> bool:
    """Whether ``spec`` holds a date directive, rather than ``%`` as a fill.

    ``%>9`` pads with percent signs; ``%a`` is a weekday. A Python format
    specification can never put a letter straight after its fill, so the two
    can't be confused.
    """
    return bool(_KNOWN.search(spec))


def format_date(date: _dt.date, spec: str) -> str:
    """``date`` written with ``%`` directives; an empty spec is ISO 8601.

    ``%a %A %b %B`` are weekday and month names (abbreviated and full), ``%d
    %m %y %Y`` day, month and year, ``%e`` the day padded with a space, ``%j``
    the day of the year, ``%V``/``%G`` the ISO week and its year, ``%u``/``%w``
    the weekday as a number (1 = Monday / 0 = Sunday), and ``%%`` a percent
    sign. ``-`` drops a number's padding (``%-d``); ``^`` writes a name in
    capitals (``%^a`` → ``MON``). A spec with no directive is a format
    specification for the ISO text, as for a string: ``${date:>12}``, or
    ``${date:%>12}`` with ``%`` as the fill.
    """
    if not spec:
        return date.isoformat()
    if not has_directive(spec):
        try:
            return format(date.isoformat(), spec)
        except ValueError:
            if "%" not in spec:
                raise
            # Not a format specification either: report the directive.

    def replace(match):
        flags, code = match.groups()
        if not code:
            raise ValueError("a %% at the end of %r starts no directive; write %%%% for "
                             "a percent sign" % spec)
        if code == "%":
            return "%"
        if code not in _DIRECTIVES:
            raise ValueError("unknown date directive %%%s (known: %s)"
                             % (code, " ".join("%" + c for c in _DIRECTIVES)))
        value, width = _DIRECTIVES[code](date)
        if isinstance(value, str):
            return value.upper() if "^" in flags else value
        if "-" in flags or not width:
            return str(value)
        return str(value).rjust(abs(width), "0" if width > 0 else " ")

    return _DIRECTIVE.sub(replace, spec)
