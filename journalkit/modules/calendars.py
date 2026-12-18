"""Calendars: month grids, numbered by hand or dated.

By default a calendar is a template reused for every month, so
``month_grid`` prints the structure and leaves the numbers to the writer:
one page serves any month, whatever weekday it starts on, and a five-week
grid can run straight on from the previous month. Given ``month:`` — a date
or ``YYYY-MM``, usually a page variable — it starts the month on the right
weekday, takes as many weeks as the month spans and prints each date in its
slot.

Weeks are separated by full-width rules, but days within a week are not —
only a short divider at the top of each column, where the date slot is — so
an entry spanning several days can be written across them.

Seven columns are cramped across a portrait page; the module is meant for a
landscape one (``orientation: landscape``), but does not depend on it.
"""

import calendar

from .. import dates
from ..geometry import Rect
from ..units import mm
from .base import Module, register

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
NUMBER_STYLES = ("corner", "box", "tick", "none")
WEEK_STARTS = ("monday", "sunday")
WEEKDAY_NAMES = [name.upper() for name in dates.WEEKDAYS]


@register("month_grid")
class MonthGrid(Module):
    """A blank month calendar: day names over a frame of week rows."""

    params = {
        "weeks": "number of week rows (default 5)",
        "headers": "day names, left to right (default MON..SUN)",
        "header_height": "height of the day-name row above the frame (default 2 module grids)",
        "number": "date slot in each day: corner (default) | box | tick | none",
        "number_size": "[width, height] of the date slot (default [6, 4])",
        "dots": "dot grid inside the week rows, kept off the rules and date slots",
        "month": "a date or YYYY-MM: print that month's dates (default: none, undated)",
        "week_start": "monday (default) | sunday: the first column",
    }

    def month(self):
        """``(year, month)`` of a dated grid, or ``None`` for a blank one."""
        value = self.opt("month")
        if value is None or value == "":
            return None
        date = dates.parse(value, "month_grid: month")
        return date.year, date.month

    def draw(self, canvas, rect):
        stroke = dict(stroke=self.stroke, stroke_width=self.stroke_width)
        line = dict(stroke_linecap="square", **stroke)

        week_start = self.opt("week_start", "monday")
        if week_start not in WEEK_STARTS:
            raise ValueError("month_grid: unknown week_start %r (known: %s)"
                             % (week_start, ", ".join(WEEK_STARTS)))
        headers = self.opt("headers") or (DAYS if week_start == "monday"
                                          else DAYS[-1:] + DAYS[:-1])
        if not isinstance(headers, (list, tuple)):
            raise ValueError("month_grid: headers must be a list of day names, got %r"
                             % (headers,))
        columns = len(headers)
        month = self.month()
        numbers = {}            # (week, column) → day of the month
        if month is None:
            weeks = max(int(self.opt("weeks", 5)), 1)
        else:
            if columns != 7:
                raise ValueError("month_grid: a dated month needs seven headers, got %d"
                                 % columns)
            # The dates follow week_start; headers only label the columns. An
            # English day name over another weekday would put dates under it.
            # Anything else (letters, other languages) is taken on trust.
            order = DAYS if week_start == "monday" else DAYS[-1:] + DAYS[:-1]
            for column, (name, expected) in enumerate(zip(headers, order)):
                named = str(name).strip().upper()
                known = [day[:3] for day in WEEKDAY_NAMES
                         if len(named) >= 3 and day.startswith(named)]
                if len(known) == 1 and known[0] != expected:
                    raise ValueError(
                        "month_grid: column %d is headed %r, but with week_start: %s its "
                        "dates fall on %s; set week_start to match the headers"
                        % (column + 1, name, week_start, expected))
            first = calendar.Calendar(0 if week_start == "monday" else 6)
            rows = first.monthdayscalendar(*month)
            numbers = {(w, c): day for w, row in enumerate(rows)
                       for c, day in enumerate(row) if day}
            weeks = self.opt("weeks")
            if weeks is None:
                weeks = len(rows)
            elif int(weeks) < len(rows):
                raise ValueError("month_grid: %04d-%02d spans %d weeks, but weeks is %s"
                                 % (month[0], month[1], len(rows), weeks))
            weeks = int(weeks)
        header_h = self.length("header_height")
        if header_h is None:
            header_h = 2 * self.ctx.grid
        header_h = min(max(header_h, 0.0), rect.h)
        style = self.opt("number", "corner")
        if style not in NUMBER_STYLES:
            raise ValueError("month_grid: unknown number style %r (known: %s)"
                             % (style, ", ".join(NUMBER_STYLES)))
        size = self.opt("number_size", [6, 4])
        num_w, num_h = (mm(self.theme.resolve(n)) for n in size)
        col_w = rect.w / columns

        # Day names sit just above the frame, at each column's left edge. The
        # baseline is 1mm clear of the frame, scaled down for a header too
        # short to give it that, so descender-free caps never touch the rule.
        # A zero-height header row means no day names at all.
        if header_h > 0:
            label_dx = self.theme.mm("label.dx")
            label_size = self.theme.mm("label.size")
            baseline = rect.y + header_h - min(1.0, header_h / 4)
            for index, name in enumerate(headers):
                if label_dx + self.text_width(str(name), label_size) > col_w:
                    self.ctx.warn("month_grid: day name %r is wider than its %.1fmm column"
                                  % (name, col_w))
                self.text(canvas, rect.x + index * col_w + label_dx, baseline,
                          name, style="label")

        frame = Rect(rect.x, rect.y + header_h, rect.w, rect.h - header_h)
        row_h = frame.h / weeks
        # A slot never reaches past its own day: narrow columns or short
        # weeks shrink it rather than letting it cross into the next cell.
        num_w, num_h = min(num_w, col_w), min(num_h, row_h)
        canvas.rect(frame.x, frame.y, frame.w, frame.h, fill="none", **stroke)

        slots = []
        for week in range(weeks):
            y = frame.y + week * row_h
            if week:
                canvas.line(frame.x, y, frame.right, y, **line)
            for col in range(columns):
                right = frame.x + (col + 1) * col_w
                slot = Rect(right - num_w, y, num_w, num_h)
                slots.append(slot)
                if style == "none":
                    continue
                if col < columns - 1:   # the frame already draws the last one
                    canvas.line(right, y, right, slot.bottom, **line)
                if style in ("corner", "box"):
                    canvas.line(slot.x, slot.bottom, right, slot.bottom, **line)
                if style == "box":
                    canvas.line(slot.x, y, slot.x, slot.bottom, **line)

        # Each date is set right in its slot, its cap height centred on it.
        if numbers:
            size = self.theme.mm("label.size")
            pad = min(0.8, num_w / 4)
            cap = self.cap_height("label")
            widest = max(self.text_width(str(day), size) for day in numbers.values())
            if widest + 2 * pad > num_w + 1e-6:
                self.ctx.warn("month_grid: dates are wider than their %.1fmm slots; "
                              "widen number_size" % num_w)
            for (week, col), day in numbers.items():
                slot = slots[week * columns + col]
                self.text(canvas, slot.right - pad, slot.y + (slot.h + cap) / 2, day,
                          style="label", text_anchor="end")

        if self.spec.get("dots"):
            # One band per week, held clear of every rule and the frame, with
            # that week's date slots knocked out. Row heights are whatever the
            # page leaves, not lattice multiples, so a rule can fall anywhere
            # relative to the dots; 0.8mm is enough that no surviving dot reads
            # as a smudge on a line (cf. ``theme.dots.label_pad``).
            clear = 0.8
            for week in range(weeks):
                band = Rect(frame.x, frame.y + week * row_h, frame.w, row_h).inset(clear)
                week_slots = slots[week * columns:(week + 1) * columns]
                if numbers:     # a printed date needs its whole slot clear
                    exclude = [s.inset(-clear) for s in week_slots]
                elif style == "none":
                    exclude = []
                elif style == "tick":   # only the divider is drawn; clear just it
                    exclude = [Rect(s.right - clear, s.y, 2 * clear, s.h + clear)
                               for s in week_slots]
                else:
                    exclude = [s.inset(-clear) for s in week_slots]
                self.ctx.draw_dots(canvas, band, options=self.spec.get("dots"),
                                   exclude=exclude)
