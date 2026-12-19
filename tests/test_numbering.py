"""Page numbering: ``numbering:`` and what ``${page}`` and ``${pages}`` print."""

from journalkit import booklet as jk_booklet
from journalkit import spec
from journalkit.numbering import BLANK, write
from journalkit.render import Renderer
from journalkit.variables import substitute
from support import raises, write_document

NUMBERED_DOC = """
document: numbered
page: {size: a6, margins: {all: 10}}
numbering: {start: 3}
templates:
  cover: {numbering: {skip: true}, content: [{type: text, text: "[${page:02d}/${pages}]"}]}
  blank: {numbering: {hidden: true}, content: [{type: text, text: "[${page}]"}]}
  body: {content: [{type: text, text: "[${page}/${pages}]"}]}
pages:
  - cover
  - {template: body, numbering: {style: lower-roman}, repeat: 2}
  - blank
  - {template: body, numbering: {start: 1}}
  - {template: body, numbering: {style: upper-alpha, start: 27}, repeat: 2}
"""


def test_page_number_styles():
    """@relation(JK-DOC-102, scope=function)"""
    assert write(4) == 4, "arabic stays a number, so ${page:02d} still works"
    assert [write(n, "lower-roman") for n in (1, 4, 9, 14, 40, 1994)] == \
        ["i", "iv", "ix", "xiv", "xl", "mcmxciv"]
    assert write(14, "upper-roman") == "XIV"
    assert [write(n, "lower-alpha") for n in (1, 26, 27, 52, 703)] == ["a", "z", "aa", "az", "aaa"]
    assert write(28, "upper-alpha") == "AB"
    raises(lambda: write(0, "lower-roman"), "0", "lower-roman")
    assert format(BLANK, "02d") == "" and format(BLANK, ">4") == ""


def test_document_page_numbering(tmp_path):
    """@relation(JK-DOC-100, JK-DOC-101, JK-DOC-103, JK-DOC-104, JK-DOC-071, scope=function)"""
    document = spec.load(write_document(NUMBERED_DOC, tmp_path))
    renderer = Renderer(document)
    texts = [renderer.resolve(p, renderer.variables(p)).content[0]["text"]
             for p in document.pages]
    # The cover is skipped: not counted, no number, and the document's
    # start (3) goes to the first page that is. The blank page counts,
    # and a repeated entry restarts once, then counts on.
    assert texts == ["[/6]", "[iii/6]", "[iv/6]", "[]", "[1/6]", "[AA/6]", "[AB/6]"]
    assert len(renderer.render_all()) == 7

    for bad, needle in (
            ("templates: {t: {numbering: {start: 2}}}", "start belongs"),
            ("templates: {t: {numbering: {style: greek}}}", "greek"),
            ("templates: {t: {numbering: {skip: yes please}}}", "true or false"),
            ("numbering: {start: -1}\ntemplates: {t: {}}", "0 or more"),
            ("numbering: {begin: 2}\ntemplates: {t: {}}", "begin"),
            ("numbering: [1]\ntemplates: {t: {}}", "mapping")):
        path = write_document("page: {size: a6}\n" + bad, tmp_path, "bad.yaml")
        raises(lambda: spec.load(path), needle)
    zero = write_document("""
page: {size: a6}
numbering: {start: 0, style: upper-roman}
templates: {t: {content: [{type: text, text: "${page}"}]}}
""", tmp_path, "zero.yaml")
    raises(lambda: Renderer(spec.load(zero)).render_all(), "0", "upper-roman")


def test_page_number_offsets(tmp_path):
    """@relation(JK-DOC-101, JK-DOC-102, scope=function)"""
    document = spec.load(write_document("""
page: {size: a6}
templates:
  cover: {numbering: {skip: true}, content: [{type: text, text: "[${page+1:02d}]"}]}
  front: {numbering: {style: lower-roman}, content: [{type: text, text: "[${page+1:>4}]"}]}
  body: {content: [{type: text, text: "[${page+1}]"}]}
pages: [cover, front, front, body]
""", tmp_path))
    renderer = Renderer(document)
    texts = [renderer.resolve(p, renderer.variables(p)).content[0]["text"]
             for p in document.pages]
    # An offset moves the number, then writes it in the page's style; a page
    # that prints no number prints none under an offset either.
    assert texts == ["[]", "[  ii]", "[ iii]", "[4]"]

    roman = write(2, "upper-roman")
    assert substitute("${page-1}", {"page": roman}) == "I"
    raises(lambda: substitute("${page-2}", {"page": roman}), "0", "upper-roman")
    raises(lambda: substitute("${page+1w}", {"page": roman}), "page")

    import copy
    import pickle
    for clone in (copy.deepcopy(roman), pickle.loads(pickle.dumps(roman))):
        assert clone == "II" and substitute("${page+1}", {"page": clone}) == "III"
    themed = spec.load(write_document("""
page: {size: a6}
numbering: {style: lower-roman}
templates:
  t: {content: [{type: box, label: x, height: 10, theme: {x-note: "${page}"}}]}
""", tmp_path, "themed.yaml"))
    assert len(Renderer(themed).render_all()) == 1, "a styled number survives a deep copy"


def test_numeric_template_name_keeps_its_numbering(tmp_path):
    """@relation(JK-DOC-100, JK-DOC-101, scope=function)"""
    document = spec.load(write_document("""
page: {size: a6}
templates:
  0: {numbering: {skip: true}}
  1: {}
""", tmp_path))
    assert document.templates["0"].numbering == {"skip": True}
    path = write_document("page: {size: a6}\ntemplates: {0: {numbering: {start: 2}}}",
                          tmp_path, "bad.yaml")
    raises(lambda: spec.load(path), "start belongs")


def test_booklet_page_numbering(booklet_project):
    """@relation(JK-DOC-100, JK-DOC-101, JK-DOC-102, JK-DOC-103, JK-DOC-104, JK-DOC-105, scope=function)"""
    path = booklet_project("""
numbering: {start: 5}
pages:
  - {document: daily, template: front, numbering: {skip: true}}
  - sequence:
      - {document: daily, numbering: {start: 1}}
      - daily/back
    numbering: {start: 9, style: lower-roman}
    repeat: 2
  - {document: daily, numbering: {hidden: true}}
""")
    daily = path.parent.parent / "templates" / "daily.yaml"
    # The document's own restart is its own: the booklet keeps counting.
    daily.write_text(daily.read_text().replace(
        "pages: [front, back]", "numbering: {start: 40}\npages: [front, back]"))
    book = jk_booklet.load(path)
    numbers, total = book.numbers()
    # The inner entry's restart wins over the sequence's, at the same page,
    # and neither restarts again when the sequence repeats.
    assert numbers == ["", "i", "ii", "iii", "iv", "v", "vi", "", ""]
    assert total == 8, "skipped pages are not counted; hidden ones are"
    texts = dict(jk_booklet.render(book))
    assert len(texts) == 9 and "002-daily-front" in texts, "positions ignore numbering"
    assert any(w.startswith("page 2 (daily/front)") for w in book.warnings), \
        "sides follow positions, not page numbers"

    path.write_text("pages: [{document: daily, numbering: {start: x}}]")
    raises(lambda: jk_booklet.load(path), "start")
    path.write_text("numbering: {style: roman}\npages: [daily]")
    raises(lambda: jk_booklet.load(path), "roman", "lower-roman")
