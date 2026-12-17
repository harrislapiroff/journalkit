"""The document format: templates and the `pages` list."""

from journalkit import spec
from support import raises, write_document


def test_repeat_expands_pages(tmp_path):
    """@relation(JK-DOC-012, scope=function)"""
    path = write_document("""
document: rep
page: {size: a6, margins: {all: 10}}
templates:
  plain: {content: [{type: box, height: fill}]}
pages:
  - {template: plain, repeat: 3}
""", tmp_path)
    document = spec.load(path)
    assert len(document.pages) == 3
    assert document.pages[0].name == "plain-01"


def test_a_template_must_be_a_mapping(tmp_path):
    """@relation(JK-DOC-011, scope=function)"""
    path = write_document("templates: {a: {}, b: notadict}\npages: [a]", tmp_path)
    raises(lambda: spec.load(path), "template b", "mapping")
    path = write_document("vars: {m: 5}\ntemplates: {a: {margins: {top: '${m}'}}}", tmp_path)
    raises(lambda: spec.load(path), "page a", "margins")
