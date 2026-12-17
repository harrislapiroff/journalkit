"""Binding booklets in folded signatures: imposition, sheets and the proof."""

import re

from journalkit import booklet as jk_booklet
from journalkit import cli, spec
from journalkit.imposition import Binding, Side, blanks, sheet_side, sheets
from support import raises, requires_pdf_tools


def _read_folded(plan):
    """Reading order of signatures folded from ``plan``'s sheets.

    Nested sheets read: down through the sheets, front right then back left;
    then back up, back right then front left.
    """
    order = []
    for front, back in plan:
        order += [front.right, back.left]
    for front, back in reversed(plan):
        order += [back.right, front.left]
    return order


def _signatures(plan, sheets_per_signature):
    """Split a plan into its signatures (the last one may be shorter)."""
    size = sheets_per_signature or len(plan)
    return [plan[i:i + size] for i in range(0, len(plan), size)]


def test_signature_arrangement_reads_in_order_when_folded():
    """@relation(JK-DOC-082, JK-DOC-083, JK-DOC-084, JK-DOC-085, scope=function)"""
    for count in range(1, 42):
        for per in (None, 1, 2, 4):
            plan = sheets(count, per)
            order = []
            for signature in _signatures(plan, per):
                order += _read_folded(signature)
            pages = [i for i in order if i is not None]
            assert pages == list(range(count)), (count, per, order)
            assert all(i is None for i in order[count:]), "blanks only at the end"
            assert blanks(count, per) == len(order) - count < 4
            if per:
                full = _signatures(plan, per)[:-1]
                assert all(len(s) == per for s in full), "every signature but the last is full"
    first_front, first_back = sheets(8)[0]
    assert (first_front.left, first_front.right) == (7, 0), "the outer sheet carries the covers"
    assert sheets(0) == []


def test_binding_options_are_validated(booklet_project):
    """@relation(JK-DOC-080, JK-DOC-084, JK-DOC-086, scope=function)"""
    assert Binding.parse(None, "b") == Binding(style="sequential", flip="short")
    path = booklet_project("pages: [daily]")
    for bad, needle in (("{style: perfect}", "perfect"),
                        ("{style: signatures, sheets_per_signature: 0}", "positive"),
                        ("{flip: sideways}", "sideways"),
                        ("{proof: yes please}", "proof"),
                        ("{colour: red}", "colour"),
                        ("{proof: true}", "only apply to style: signatures"),
                        ("{style: sequential, flip: long}", "flip")):
        path.write_text("binding: %s\npages: [daily]" % bad)
        raises(lambda: jk_booklet.load(path), needle)


def test_signature_sheets_are_two_pages_wide():
    """@relation(JK-DOC-082, JK-DOC-086, scope=function)"""
    page = '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="95mm" ' \
           'height="172mm" viewBox="0 0 95 172"><rect/></svg>'
    svg = sheet_side(Side(1, None), [page, page], 95, 172)
    assert 'width="190mm" height="172mm"' in svg
    nested = re.findall(r"<svg [^>]*>", svg)[1]
    assert 'x="0"' in nested and 'width="95"' in nested and "mm" not in nested, \
        "a page is placed in the sheet's own units"
    assert svg.count("<rect/>") == 1, "a blank half draws nothing"
    assert "rotate(180" not in svg
    assert "rotate(180 95 86)" in sheet_side(Side(0, 1), [page, page], 95, 172, turn=True)

    # Two pages defining the same id stay apart on one sheet.
    shared = page.replace("<rect/>", '<defs><linearGradient id="g"/></defs>'
                          '<rect fill="url(#g)"/><use href="#g"/>')
    svg = sheet_side(Side(0, 1), [shared, shared], 95, 172)
    ids = re.findall(r'id="([^"]+)"', svg)
    assert len(ids) == 2 and len(set(ids)) == 2, ids
    for name in ids:
        assert "url(#%s)" % name in svg and 'href="#%s"' % name in svg


def test_signatures_need_one_page_size(booklet_project):
    """@relation(JK-DOC-087, scope=function)"""
    path = booklet_project("binding: {style: signatures}\npages: [daily, wide]",
                           daily="a6", wide="a5")
    raises(lambda: jk_booklet.load(path), "page 3 (wide/front)", "signatures")
    path.write_text("pages: [daily, wide]")
    assert any("148" in w for w in jk_booklet.load(path).warnings), "sequential only warns"


BOUND = """
booklet: bound
binding: {style: signatures, sheets_per_signature: 1, proof: true}
pages: [daily, daily, daily]
"""


def test_proof_name_is_reserved(booklet_project):
    """A document may not take the name the booklet's proof is written under.

    @relation(JK-DOC-088, scope=function)
    """
    path = booklet_project(BOUND)
    (path.parent.parent / "templates" / "bound-pages.yaml").write_text(
        "document: bound-pages\ntemplates: {t: {}}\n")
    raises(lambda: jk_booklet.load(path), "bound-pages", "proof")


@requires_pdf_tools
def test_build_binds_signatures_with_a_proof(booklet_project, capsys):
    """@relation(JK-DOC-081, JK-DOC-082, JK-DOC-085, JK-DOC-088, JK-CLI-016, JK-PRJ-017, scope=function)"""
    path = booklet_project(BOUND)
    root = path.parent.parent
    assert cli.main(["build", str(root)]) == 0
    assert "+ 2 blank" in capsys.readouterr().out, "the padding is reported"
    document = spec.load(root / "templates" / "daily.yaml")

    def pdf_pages(name):
        data = (root / "out" / name).read_bytes()
        boxes = {tuple(round(float(v) * 25.4 / 72, 1) for v in m.split()[2:])
                 for m in re.findall(rb"/MediaBox\s*\[([^\]]*)\]", data)}
        return len(re.findall(rb"/Type\s*/Page[^s]", data)), boxes

    count, boxes = pdf_pages("bound.pdf")
    assert count == 2 * 2, "6 pages in 1-sheet signatures: 2 sheets, 2 sides each"
    assert boxes == {(round(2 * document.width, 1), round(document.height, 1))}
    count, boxes = pdf_pages("bound-pages.pdf")
    assert count == 6 and boxes == {(round(document.width, 1), round(document.height, 1))}
