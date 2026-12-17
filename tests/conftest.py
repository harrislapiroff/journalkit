"""Fixtures shared by the test modules.

The example journal in ``examples/journal`` doubles as the fixture project.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from journalkit import spec
from journalkit.render import RenderContext, Renderer
from support import EXAMPLE, SPREAD


@pytest.fixture
def make_context():
    """Build a context for testing the *engine*, on a lattice of its own.

    The theme and icon set come from daily.yaml because it is a convenient
    source of both, but the grid and dot lattice are pinned here rather than
    inherited. Tests assert specific lattice coordinates (27.5, 32.5, …) to
    check the dot machinery; if they rode on the template, every redesign of
    the notebook would break tests that have nothing to do with the notebook.
    """
    document = spec.load(EXAMPLE / "templates" / "daily.yaml")
    renderer = Renderer(document)
    page, content = renderer.content_rect(document.pages[0])

    def make(**overrides):
        defaults = dict(
            theme=document.theme, icons=renderer.icons, grid=2.5,
            default_gap=2.5, dots=spec.DotGrid(spacing=5.0, origin=(0.0, 2.5)),
            page=page, content=content, side="right",
        )
        defaults.update(overrides)
        return RenderContext(**defaults)

    return make


@pytest.fixture
def ctx(make_context):
    """The engine context with no overrides."""
    return make_context()


@pytest.fixture
def scaffold(tmp_path) -> Path:
    """A project written by ``journalkit init`` into a temporary directory."""
    from journalkit import cli

    target = tmp_path.resolve() / "journal"
    assert cli.cmd_init(argparse.Namespace(directory=str(target)), log=lambda _: None) == 0
    return target


@pytest.fixture
def booklet_project(tmp_path):
    """Make a project holding one booklet, ``booklets/book.yaml``.

    Called as ``booklet_project(booklet_yaml, **documents)``, where
    ``documents`` maps a document name to its page size (default: one a6
    ``daily``). Returns the booklet's path.
    """
    def make(booklet: str, **documents) -> Path:
        root = tmp_path / "project"
        (root / "templates").mkdir(parents=True)
        (root / "booklets").mkdir()
        for name, size in (documents or {"daily": "a6"}).items():
            (root / "templates" / ("%s.yaml" % name)).write_text(SPREAD % {"name": name, "size": size})
        path = root / "booklets" / "book.yaml"
        path.write_text(booklet)
        return path

    return make
