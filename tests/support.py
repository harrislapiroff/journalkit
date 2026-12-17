"""Constants and plain helpers shared by the test modules.

Fixtures live in ``conftest.py``; this module holds what is simply imported
(``from support import EXAMPLE, close``). pytest puts ``tests/`` on the path
(``pythonpath`` in ``pyproject.toml``).
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "journal"

# PDF output, and so booklets, shell out to these.
requires_pdf_tools = pytest.mark.skipif(
    not (shutil.which("inkscape") and shutil.which("gs")),
    reason="inkscape and gs are not installed",
)


def close(a, b, tol=0.01):
    return abs(a - b) < tol


def raises(function, *needles) -> str:
    """Call ``function``, expect a ValueError naming every one of ``needles``."""
    with pytest.raises(ValueError) as error:
        function()
    message = str(error.value)
    for needle in needles:
        assert needle in message, "%r not in %r" % (needle, message)
    return message


def write_document(text: str, directory: Path, name="doc.yaml") -> Path:
    path = directory / name
    path.write_text(text)
    return path


# A two-page spread; ``booklet_project`` writes one per document it is given.
SPREAD = """
document: %(name)s
page: {size: %(size)s, margins: {all: 10}}
vars: {day: "", week: 0}
templates:
  front: {side: right, content: [{type: text, text: "%(name)s ${day} ${week} ${page}"}]}
  back: {side: left, content: [{type: box, height: fill}]}
pages: [front, back]
"""
