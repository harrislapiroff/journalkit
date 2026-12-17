"""`journalkit watch`: choosing what to rebuild when a file changes."""

from journalkit.project import Project
from journalkit.watch import _affected_booklets, _watched_files, referenced_documents, select_rebuild
from support import SPREAD


def test_watch_rebuilds_booklets_that_use_a_template(booklet_project):
    """@relation(JK-CLI-021, JK-CLI-022, scope=function)"""
    path = booklet_project("pages: [{sequence: [daily/front]}]", daily="a6", weekly="a6")
    root = path.parent.parent
    project = Project(root)
    other = root / "booklets" / "other.yaml"
    other.write_text("pages: [weekly]")
    booklets = [(project, path), (project, other)]
    daily = root / "templates" / "daily.yaml"
    assert _affected_booklets(booklets, [daily]) == [(project, path)]
    assert path in _watched_files({project}, [])


def test_watch_selects_what_to_rebuild(booklet_project):
    """@relation(JK-CLI-022, scope=function)"""
    path = booklet_project("pages: [daily]", daily="a6", weekly="a6")
    root = path.parent.parent
    project = Project(root)
    other = root / "booklets" / "other.yaml"
    other.write_text("pages: [weekly]")
    daily, weekly = root / "templates" / "daily.yaml", root / "templates" / "weekly.yaml"
    pairs = [(project, daily), (project, weekly)]
    booklets = [(project, path), (project, other)]
    assert select_rebuild([path], pairs, booklets) == [(project, path)]
    assert select_rebuild([weekly], pairs, booklets) == [(project, weekly), (project, other)]
    icon = root / "icons" / "x.svg"
    assert select_rebuild([icon], pairs, booklets) == pairs + booklets
    # Watching one file: a sibling template rebuilds only the booklets using it.
    assert select_rebuild([weekly], [(project, daily)], booklets) == [(project, other)]
    assert select_rebuild([root / "booklets" / "new.yaml"], [(project, daily)], []) == []
    for broken in ("pages: 5", "pages: [{sequence: 5}]", "pages: [[1]]"):
        other.write_text(broken)
        assert referenced_documents(other) is None, broken
        assert (project, other) in select_rebuild([daily], pairs, booklets), \
            "an unreadable booklet is rebuilt rather than crashing the watcher"
    other.write_text("pages: [weekly]")
    # A template that won't decode is read by its stem, not fatal.
    weekly.write_bytes(b"document: weekly\n# caf\xe9\n")
    assert (project, other) in select_rebuild([weekly], pairs, booklets)
    # A deleted template took its document name with it: every booklet rebuilds.
    gone = root / "templates" / "gone.yaml"
    assert select_rebuild([gone], pairs, booklets) == booklets
    # Renaming a document rebuilds the booklets left using its old name.
    weekly.write_text(SPREAD % {"name": "wk", "size": "a6"})
    assert (project, other) in select_rebuild([weekly], pairs, booklets)
