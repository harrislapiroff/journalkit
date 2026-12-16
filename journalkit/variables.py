"""Page variables: ``${name}`` in a page's text, filled in before layout.

A template declares the variables it uses, with defaults, under ``vars:``;
a document's ``pages`` list and a booklet supply values. Four variables are
built in and reserved — :data:`BUILTINS` — and describe where the page is
being printed: its position and the page count of the output being built,
and the document and booklet it belongs to.

Substitution walks a module or decoration spec and rewrites every string in
it, so modules never see a variable and need no knowledge of them. It runs
before layout, so a module measures the text it will actually draw.
"""

from __future__ import annotations

import re

#: Names every page has. Declaring or setting one is an error.
BUILTINS = ("page", "pages", "document", "booklet")

# ``$${`` is an escaped ``${``; ``${...}`` is a reference, closed or not.
_TOKEN = re.compile(r"\$\$\{|\$\{([^}]*)(\})?")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _parse(body: str, text: str) -> tuple[str, str]:
    """Split the inside of ``${...}`` into a name and a format spec."""
    name, _, spec = body.partition(":")
    name = name.strip()
    if not _NAME.match(name):
        raise ValueError("bad variable reference ${%s} in %r" % (body, text))
    return name, spec


def references(value) -> set[str]:
    """Every variable name referenced anywhere inside ``value``."""
    found: set[str] = set()
    if isinstance(value, str):
        for match in _TOKEN.finditer(value):
            if match.group(0) == "$${":
                continue
            if match.group(2) is None:
                raise ValueError("unclosed ${ in %r" % value)
            found.add(_parse(match.group(1), value)[0])
    elif isinstance(value, dict):
        for item in value.values():
            found |= references(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            found |= references(item)
    return found


def _format(name: str, spec: str, variables: dict, text: str) -> str:
    if name not in variables:
        raise ValueError("undeclared variable %r in %r" % (name, text))
    value = variables[name]
    try:
        return format(value, spec)
    except (ValueError, TypeError) as exc:
        raise ValueError("cannot format ${%s:%s} with %r: %s" % (name, spec, value, exc)) from None


def substitute(value, variables: dict):
    """A copy of ``value`` with every ``${name}`` replaced from ``variables``.

    A string that is exactly one reference with no format spec becomes the
    value itself, so ``count: ${n}`` stays a number.
    """
    if isinstance(value, str):
        if "${" not in value:
            return value
        whole = _TOKEN.fullmatch(value)
        if whole and whole.group(0) != "$${" and whole.group(2) is not None:
            name, spec = _parse(whole.group(1), value)
            if not spec:
                if name not in variables:
                    raise ValueError("undeclared variable %r in %r" % (name, value))
                return variables[name]

        def replace(match):
            if match.group(0) == "$${":
                return "${"
            if match.group(2) is None:
                raise ValueError("unclosed ${ in %r" % value)
            name, spec = _parse(match.group(1), value)
            return _format(name, spec, variables, value)

        return _TOKEN.sub(replace, value)
    if isinstance(value, dict):
        return {key: substitute(item, variables) for key, item in value.items()}
    if isinstance(value, list):
        return [substitute(item, variables) for item in value]
    if isinstance(value, tuple):
        return tuple(substitute(item, variables) for item in value)
    return value


def check_names(names, where: str) -> None:
    """Refuse a reserved or malformed name being declared or set."""
    for name in names:
        if not isinstance(name, str) or not _NAME.match(name):
            raise ValueError("%s: %r is not a valid variable name" % (where, name))
        if name in BUILTINS:
            raise ValueError("%s: %r is a built-in variable and cannot be set (built in: %s)"
                             % (where, name, ", ".join(BUILTINS)))


def _check_value(value, where: str, name: str) -> None:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError("%s: variable %r must be a string or a number, not %r"
                         % (where, name, value))


def declared(data, where: str) -> dict:
    """Read a ``vars:`` mapping of name to default value."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("%s: vars must be a mapping of name to value, not %r" % (where, data))
    check_names(data, where)
    for name, value in data.items():
        _check_value(value, where, name)
    return dict(data)


def iterations(entry: dict, where: str) -> list[dict]:
    """The loop values an entry's ``repeat``/``as`` or ``each`` produce.

    One dict per repetition: empty for a plain ``repeat: N``, ``{as: i}``
    with ``as``, and one value per name with ``each``. An entry with
    neither is placed once.
    """
    if "each" in entry and "repeat" in entry:
        raise ValueError("%s: give either each or repeat, not both" % where)
    if "each" in entry:
        if "as" in entry:
            raise ValueError("%s: as goes with repeat; each names its own variables" % where)
        each = entry["each"]
        if not isinstance(each, dict) or not each:
            raise ValueError("%s: each must map variable names to lists of values" % where)
        check_names(each, where)
        lengths = set()
        for name, values in each.items():
            if not isinstance(values, list) or not values:
                raise ValueError("%s: each.%s must be a non-empty list" % (where, name))
            for value in values:
                _check_value(value, where, name)
            lengths.add(len(values))
        if len(lengths) > 1:
            raise ValueError("%s: each lists differ in length (%s)"
                             % (where, ", ".join("%s: %d" % (n, len(v)) for n, v in each.items())))
        count = lengths.pop()
        return [{name: values[i] for name, values in each.items()} for i in range(count)]

    count = entry.get("repeat", 1)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("%s: repeat must be a positive integer, not %r" % (where, count))
    name = entry.get("as")
    if name is None:
        return [{} for _ in range(count)]
    check_names([name], where)
    return [{name: i + 1} for i in range(count)]
