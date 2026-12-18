"""Booklets: documents' pages collated into one bound PDF."""

import re
from pathlib import Path

from journalkit import booklet as jk_booklet
from journalkit import cli, spec
from journalkit.checks import check_fonts
from journalkit.project import Project, is_booklet, sources_to_booklets, sources_to_documents
from journalkit.render import Renderer
from support import EXAMPLE, SPREAD, raises, requires_pdf_tools


def _labels(book):
    return [p.label for p in book.placements]


# -------------------------------------------------------------------------- loading
def test_booklet_collates_document_pages(booklet_project):
    """@relation(JK-DOC-060, JK-DOC-061, JK-PRJ-019, JK-PRJ-011, scope=function)"""
    path = booklet_project("""
pages:
  - daily
  - daily/front
  - {document: daily, template: back}
  - {document: daily}
""")
    book = jk_booklet.load(path)
    assert book.name == "book", "the name defaults to the stem"
    assert _labels(book) == ["daily/front", "daily/back", "daily/front",
                             "daily/back", "daily/front", "daily/back"]
    assert not book.warnings, book.warnings
    root = path.parent.parent
    assert Project.locate(path).root == root, "a file in booklets/ climbs out of it"
    assert sources_to_booklets([str(root)]) == [(Project(root), path)]
    assert sources_to_documents([str(path)]) == [], "a booklet is not a document"

    path.write_text("booklet: daily\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "daily.yaml", "book.yaml")


def test_booklet_pages_are_drawn_as_their_document_draws_them(booklet_project):
    """@relation(JK-DOC-062, scope=function)"""
    path = booklet_project("pages: [daily]")
    book = jk_booklet.load(path)
    document = spec.load(path.parent.parent / "templates" / "daily.yaml")
    own = [svg for _, svg in Renderer(document).render_all()]
    collated = [svg for _, svg in jk_booklet.render(book)]
    untitled = [re.sub(r"<title>.*?</title>", "", s) for s in own + collated]
    assert untitled[:2] == untitled[2:], "same page, same drawing"


def test_booklet_reference_errors(booklet_project):
    """@relation(JK-DOC-063, scope=function)"""
    path = booklet_project("pages: [weekly]")
    raises(lambda: jk_booklet.load(path), "book", "weekly", "known: daily")
    path.write_text("pages: [daily/middle]")
    raises(lambda: jk_booklet.load(path), "middle", "templates: front, back")


def test_booklet_repeats_pages_and_sequences(booklet_project):
    """@relation(JK-DOC-064, JK-DOC-065, scope=function)"""
    path = booklet_project("""
pages:
  - {document: daily, repeat: 2}
  - sequence:
      - daily/front
      - sequence: [daily/back, daily/front]
        repeat: 2
      - daily/back
    repeat: 2
""")
    labels = [label.split("/")[1] for label in _labels(jk_booklet.load(path))]
    assert labels == ["front", "back"] * 2 + (["front"] + ["back", "front"] * 2 + ["back"]) * 2
    for bad in ("{document: daily, repeat: -1}", "{document: daily, repeat: two}"):
        path.write_text("pages: [%s]" % bad)
        raises(lambda: jk_booklet.load(path), "repeat")


def test_booklet_warns_about_sides_and_sizes(booklet_project):
    """@relation(JK-DOC-066, scope=function)"""
    path = booklet_project("pages: [daily/back, daily/front, wide]", daily="a6", wide="a5")
    book = jk_booklet.load(path)
    assert len(book.placements) == 4, "pages that warn are still placed"
    joined = "\n".join(book.warnings)
    assert "page 1 (daily/back)" in joined and "page 2 (daily/front)" in joined
    assert "page 3 (wide/front) is 148 × 210 mm" in joined
    assert "page 4 (wide/back) is 148" in joined


def test_booklet_supplies_values(booklet_project):
    """@relation(JK-DOC-074, JK-DOC-075, JK-DOC-076, JK-DOC-071, scope=function)"""
    path = booklet_project("""
vars: {day: OUTER, week: 9, colour: red}
pages:
  - daily
  - sequence:
      - {document: daily, template: front, each: {day: [MON, TUE]}}
    repeat: 2
    as: week
""")
    book = jk_booklet.load(path)
    values = [(p.values.get("day"), p.values.get("week")) for p in book.placements]
    assert values == [("OUTER", 9), ("OUTER", 9), ("MON", 1), ("TUE", 1), ("MON", 2), ("TUE", 2)]
    assert all("colour" not in p.values for p in book.placements), "only declared names"
    assert any("'colour'" in w for w in book.warnings), "a value no page declares warns"

    svgs = dict(jk_booklet.render(book))
    assert book.name == "book" and len(svgs) == 6
    renderer = Renderer(book.placements[4].document)
    variables = renderer.variables(book.placements[4].page, 5, 6, book.name,
                                   book.placements[4].values)
    assert variables["page"] == 5 and variables["pages"] == 6 and variables["booklet"] == "book"
    text = renderer.resolve(book.placements[4].page, variables).content[0]["text"]
    assert text == "daily MON 2 5"

    path.write_text("vars: {page: 3}\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "built-in")

    # A booklet value outranks the document's own pages entry.
    daily = path.parent.parent / "templates" / "daily.yaml"
    daily.write_text(daily.read_text().replace(
        "pages: [front, back]", "pages: [{template: front, vars: {day: DOC}}, back]"))
    path.write_text("pages: [daily, {document: daily, vars: {day: BOOK}}]")
    days = [p.values.get("day", p.page.vars["day"]) for p in jk_booklet.load(path).placements]
    assert days == ["DOC", "", "BOOK", "BOOK"]


def test_booklet_rejects_malformed_entries(booklet_project):
    """@relation(JK-DOC-060, JK-DOC-063, JK-DOC-072, scope=function)"""
    path = booklet_project("pages: [daily]")
    root = path.parent.parent
    (root / "templates" / "empty.yaml").write_text("templates: {t: {}}\npages: []\n")
    for bad, needle in (("pages: [empty]", "no pages"),
                        ("pages: [{document: daily, template: [x]}]", "template must be a name"),
                        ("pages: [daily/]", "no template ''"),
                        ("pages: [{document: daily, each: {day: [[1, 2]]}}]", "a number or a date"),
                        ("pages: [{document: daily, each: {day: [null]}}]", "a number or a date")):
        path.write_text(bad)
        raises(lambda: jk_booklet.load(path), needle)
    path.write_text("booklet: same\npages: [daily]")
    (root / "booklets" / "twin.yaml").write_text("booklet: same\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "same", "twin.yaml")
    for bad in ("booklet: a/b", "booklet: [a]", "booklet: .hidden"):
        path.write_text(bad + "\npages: [daily]")
        raises(lambda: jk_booklet.load(path), "plain name")


def test_booklet_sources_resolve_from_anywhere(booklet_project, tmp_path, monkeypatch):
    """@relation(JK-PRJ-011, JK-PRJ-012, JK-PRJ-019, scope=function)"""
    path = booklet_project("pages: [daily]")
    root = path.parent.parent
    (root / "booklets" / "a.yml").write_text("pages: [daily]")
    (root / "booklets" / ".hidden.yaml").write_text("pages: [daily]")
    found = [p.name for _, p in sources_to_booklets([str(root)])]
    assert found == ["a.yml", "book.yaml"], "sorted, .yml included, dot-files skipped"
    with monkeypatch.context() as patch:
        patch.chdir(root / "booklets")
        assert is_booklet(Path("book.yaml")), "a relative path is resolved first"
    # --project supplies modules/icons/out; references stay with the booklet's project.
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "templates").mkdir(parents=True)
    assert len(jk_booklet.load(path, Project(elsewhere)).placements) == 2


def test_booklet_outputs_never_collide(booklet_project):
    """@relation(JK-DOC-060, JK-DOC-088, scope=function)"""
    path = booklet_project("""
booklet: book
binding: {style: signatures, proof: true}
pages: [daily]
""")
    other = path.parent / "other.yaml"
    other.write_text("booklet: book-pages\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "book-pages", "other.yaml")
    raises(lambda: jk_booklet.load(other), "proof", "book.yaml")
    # A document named by a number works as a bare entry too.
    (path.parent.parent / "templates" / "2026.yaml").write_text(
        SPREAD % {"name": 2026, "size": "a6"})
    other.write_text("booklet: year\npages: [2026]")
    assert len(jk_booklet.load(other).placements) == 2
    # Case-insensitive file systems would merge Daily.pdf and daily.pdf.
    other.write_text("booklet: Daily\npages: [daily]")
    raises(lambda: jk_booklet.load(other), "Daily", "daily.yaml")
    other.write_text("booklet: BOOK-Pages\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "proof", "other.yaml")
    # A document built alone can't overwrite a booklet's PDF or proof either.
    other.unlink()
    root = path.parent.parent
    clashing = root / "templates" / "c.yaml"
    for clash in ("Book", "book-pages"):
        clashing.write_text(SPREAD % {"name": clash, "size": "a6"})
        raises(lambda: cli.build_document(clashing, root / "out", log=lambda *a: None),
               "book.yaml")
    clashing.unlink()
    # A numeric template name is a name like any other.
    (root / "templates" / "m.yaml").write_text(
        "document: m\ntemplates: {1: {content: []}}\npages: [{template: 1}]")
    for entry in ("m/1", "{document: m, template: 1}"):
        path.write_text("pages: [%s]" % entry)
        assert len(jk_booklet.load(path).placements) == 1, entry
    path.write_text("pages: [m/2]")
    raises(lambda: jk_booklet.load(path), "templates: 1")


def test_booklet_keys_and_errors_help(booklet_project):
    """@relation(JK-DOC-060, JK-DOC-063, scope=function)"""
    path = booklet_project("""
x-spread: &spread [daily/front, daily/back]
pages: [{sequence: *spread}]
""")
    assert len(jk_booklet.load(path).placements) == 2, "x- keys hold anchors"
    path.write_text("document: d\ntemplates: {}\npages: []")
    raises(lambda: jk_booklet.load(path), "Documents go in templates/")
    daily = path.parent.parent / "templates" / "daily.yaml"
    daily.write_text(daily.read_text().replace("vars: {day: \"\", week: 0}",
                                               "vars: {day: \"\", week: 0.5}")
                     .replace("${week}", "${week:02d}"))
    path.write_text("pages: [daily, daily]")
    book = jk_booklet.load(path)
    raises(lambda: jk_booklet.render(book), "page 1 (daily/front)", "week")


def test_example_booklet():
    """@relation(JK-QA-002, scope=function)"""
    book = jk_booklet.load(EXAMPLE / "booklets" / "journal.yaml")
    assert not book.warnings, book.warnings
    used = {d.name for d in book.documents()}
    assert used == {spec.load(t).name for t in Project(EXAMPLE).templates()}, \
        "the booklet draws on every document"
    # Each daily recto and the verso after it share the weekday the booklet set.
    for here, after in zip(book.placements, book.placements[1:]):
        if here.page.template == "daily-front":
            assert here.values.get("weekday"), "the booklet supplies the weekday"
            assert after.values.get("weekday") == here.values["weekday"]
    labels = [p.label for p in book.placements]
    assert len(labels) > len(set(labels)), "pages repeat"
    assert book.binding.style == "signatures" and book.binding.proof
    assert (book.binding.sheets_per_signature or 0) * 4 < len(book.placements), \
        "more than one signature"
    for template in Project(EXAMPLE).templates():
        document = spec.load(template)
        assert any("${page}" in str(d) for d in document.decorations), \
            "%s numbers its pages with a variable" % document.name


# -------------------------------------------------------------------------- build and check
def test_build_without_pdf_tools_fails_only_the_booklet(booklet_project, monkeypatch):
    """@relation(JK-CLI-016, JK-CLI-015, scope=function)"""
    path = booklet_project("pages: [daily, daily]")
    root = path.parent.parent
    monkeypatch.setattr(cli, "_tool", lambda name: None)
    assert cli.main(["build", str(root)]) == 1, "a missing tool fails the booklet"
    assert (root / "out" / "daily-01-front.svg").exists(), "documents still build"


@requires_pdf_tools
def test_build_writes_booklets(booklet_project):
    """@relation(JK-CLI-016, JK-PRJ-017, JK-CLI-015, scope=function)"""
    path = booklet_project("pages: [daily, daily]")
    root = path.parent.parent
    assert cli.main(["build", str(root)]) == 0, "booklets build without --pdf"
    pdf = root / "out" / "book.pdf"
    assert pdf.exists() and not (root / "out" / "daily.pdf").exists()
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes())) == 4
    assert not list((root / "out").glob("book*.svg")), "no SVG of its own"
    pdf.unlink()
    assert cli.main(["build", str(path)]) == 0, "a booklet file on its own"
    assert pdf.exists()


def test_build_reports_booklet_problems(booklet_project, monkeypatch, capsys):
    """@relation(JK-CLI-016, JK-CLI-015, JK-CLI-004, scope=function)"""
    path = booklet_project("booklet: named\npages: [daily/back]")
    root = path.parent.parent
    (root / "booklets" / "z.yaml").write_text("pages: [nowhere]")
    monkeypatch.setattr(cli, "_tool", lambda name: None)
    assert cli.main(["build", str(root)]) == 1
    text = capsys.readouterr().err
    assert "inkscape" in text and "journalkit doctor" in text, text
    assert "error: z.yaml: booklet z" in text and "nowhere" in text, "each booklet fails alone"
    assert "z.yaml: z.yaml" not in text, "the file is named once"


def test_font_check_covers_booklets(tmp_path):
    """@relation(JK-CLI-042, scope=function)"""
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"/BaseFont /ABCDEF+Montserrat-Medium /BaseFont /Inter-Bold")
    lines = []
    assert check_fonts([(pdf, {"Montserrat", "Inter"}, False)], out=lines.append) == 0
    assert check_fonts([(pdf, {"Montserrat"}, False)], out=lines.append) == 1
    assert check_fonts([(pdf, {"Montserrat"}, True)], out=lines.append) == 1


def test_check_covers_booklet_pdfs(booklet_project, capsys):
    """@relation(JK-CLI-042, scope=function)"""
    path = booklet_project("pages: [daily]")
    cli.main(["check", str(path.parent.parent)])
    assert "book.pdf" in capsys.readouterr().out, "the booklet's PDF is part of the font check"
    path.write_text("pages: [missing]")
    assert cli.main(["check", str(path.parent.parent)]) == 1, "an unloadable booklet fails"
