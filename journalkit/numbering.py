"""Page numbering: what ``${page}`` and ``${pages}`` print on each page.

``page`` counts the pages of whatever is being built, the document or the
booklet. A ``numbering:`` mapping changes how it counts, at three levels:

* properties of a page — ``style`` (how the number is written), ``skip``
  (the page is not counted and prints no number) and ``hidden`` (the page is
  counted but prints no number). They travel with the page: a document's,
  a template's and a ``pages`` entry's settle them for the page, and a
  booklet, its entries and sequences may override them for the pages they
  place, nearest the page winning — the same order as variables.
* ``start`` — the number the first page of a run gets. It belongs to the
  output being built: a document's top level and ``pages`` entries restart
  the document's own count, a booklet's top level, entries and sequences
  restart the booklet's. A template has no ``start``.

``pages`` is the number of pages that are counted, whatever their style.
"""

from __future__ import annotations

#: Ways to write a page number.
STYLES = ("arabic", "lower-roman", "upper-roman", "lower-alpha", "upper-alpha")
#: Keys that describe a page and travel with it.
PAGE_KEYS = ("style", "skip", "hidden")


class Blank(str):
    """What ``${page}`` is on a page that prints no number.

    It formats as an empty string under any format spec, so ``${page:02d}``
    on a cover prints nothing rather than failing.
    """

    def __format__(self, spec: str) -> str:
        return ""


BLANK = Blank("")


class Styled(str):
    """A roman or alphabetic page number: text that remembers its number.

    ``${page+1}`` on such a page moves the number, then writes it in the
    same style, so offsets work whatever the style.
    """

    def __new__(cls, number: int, style: str):
        text = super().__new__(cls, _styled(number, style))
        text.number, text.style = number, style
        return text

    def __getnewargs__(self):
        # copy and pickle rebuild from these; a module's theme: override is
        # deep-copied, and ``count: ${page}`` puts this object in the spec.
        return self.number, self.style


def shift(value, count: int):
    """``value`` moved by ``count`` pages, if it is a page number of this module's.

    ``None`` when it isn't one. A page that prints no number prints none
    under an offset either.
    """
    if isinstance(value, Blank):
        return value
    if isinstance(value, Styled):
        return Styled(value.number + count, value.style)
    return None


def parse(data, where: str, start: bool = True) -> dict:
    """Read a ``numbering:`` mapping; only the keys given are returned."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("%s: numbering must be a mapping, not %r" % (where, data))
    known = PAGE_KEYS + (("start",) if start else ())
    unknown = sorted(str(k) for k in set(data) - set(known))
    if unknown:
        hint = ("; start belongs to the document's or booklet's numbering, not a template's"
                if "start" in unknown and not start else "")
        raise ValueError("%s: unknown numbering key(s) %s (known: %s)%s"
                         % (where, ", ".join(unknown), ", ".join(known), hint))
    out = dict(data)
    if "style" in out and out["style"] not in STYLES:
        raise ValueError("%s: unknown numbering style %r (known: %s)"
                         % (where, out["style"], ", ".join(STYLES)))
    for key in ("skip", "hidden"):
        if key in out and not isinstance(out[key], bool):
            raise ValueError("%s: numbering %s must be true or false, not %r"
                             % (where, key, out[key]))
    if "start" in out:
        value = out["start"]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("%s: numbering start must be a whole number, 0 or more, not %r"
                             % (where, value))
    return out


def page_keys(numbering: dict) -> dict:
    """The keys of a parsed mapping that describe a page."""
    return {k: v for k, v in numbering.items() if k in PAGE_KEYS}


def _roman(number: int) -> str:
    out = []
    for value, digits in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"),
                          (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"),
                          (5, "v"), (4, "iv"), (1, "i")):
        count, number = divmod(number, value)
        out.append(digits * count)
    return "".join(out)


def _alpha(number: int) -> str:
    """1 → a, 26 → z, 27 → aa: bijective base 26, as spreadsheet columns."""
    out = ""
    while number:
        number, rest = divmod(number - 1, 26)
        out = chr(ord("a") + rest) + out
    return out


def write(number: int, style: str = "arabic"):
    """``number`` in ``style``: an int for arabic, so format specs still apply."""
    if style == "arabic":
        return number
    return Styled(number, style)


def _styled(number: int, style: str) -> str:
    if number < 1:
        raise ValueError("page number %d can't be written in %s" % (number, style))
    text = _roman(number) if style.endswith("roman") else _alpha(number)
    return text.upper() if style.startswith("upper") else text


def number(pages) -> tuple[list, int]:
    """Number a run of pages.

    ``pages`` holds ``(numbering, start)`` per page in reading order:
    ``numbering`` the page's merged properties, ``start`` a restart at that
    page or ``None``. Returns what ``${page}`` is on each page and what
    ``${pages}`` is.
    """
    counter = 1
    values = []
    counted = 0
    for numbering, start in pages:
        if start is not None:
            counter = start
        if numbering.get("skip"):
            values.append(BLANK)
            continue
        counted += 1
        values.append(BLANK if numbering.get("hidden")
                      else write(counter, numbering.get("style", "arabic")))
        counter += 1
    return values, counted
