"""``${name}`` variables: substitution, declarations, loops and values."""

from journalkit import spec
from journalkit.render import Renderer
from journalkit.variables import references, substitute
from support import raises, write_document

VAR_DOC = """
document: vardoc
page: {size: a6, margins: {all: 10}}
vars: {title: DOC, extra: x}
decorations:
  - {type: text, text: "${page}/${pages}", at: {x: 0, y: 0, width: 20, height: 5}}
templates:
  front:
    side: right
    vars: {title: TEMPLATE}
    content:
      - {type: text, text: "${title} ${document}[${booklet}] ${page:02d} $${literal}"}
pages:
  - front
  - {template: front, vars: {title: ENTRY}}
"""


def test_variable_substitution():
    """@relation(JK-DOC-070, scope=function)"""
    values = {"page": 3, "name": "MON"}
    assert substitute("p. ${page}", values) == "p. 3"
    assert substitute("${page:03d}", values) == "003"
    assert substitute("$${page}", values) == "${page}", "$${ escapes a reference"
    assert substitute("${page}", values) == 3, "a whole reference keeps its type"
    assert substitute({"a": ["${name}", {"b": "x ${name}"}]}, values) == \
        {"a": ["MON", {"b": "x MON"}]}, "every string, at any depth"
    assert substitute("$theme.ink", values) == "$theme.ink"
    assert references(["${a} ${b:>3}", {"c": "$${d}"}]) == {"a", "b"}
    raises(lambda: substitute("${page", values), "unclosed")
    raises(lambda: substitute("${name:d}", values), "name")
    raises(lambda: substitute("${missing}", values), "missing")


def test_builtin_variables_and_declared_defaults(tmp_path):
    """@relation(JK-DOC-071, JK-DOC-072, scope=function)"""
    document = spec.load(write_document(VAR_DOC, tmp_path))
    assert document.pages[0].vars == {"title": "TEMPLATE", "extra": "x"}
    assert document.pages[1].vars["title"] == "ENTRY", "a pages entry overrides both"
    renderer = Renderer(document)
    variables = renderer.variables(document.pages[1])
    assert (variables["page"], variables["pages"]) == (2, 2)
    assert (variables["document"], variables["booklet"]) == ("vardoc", "")
    resolved = renderer.resolve(document.pages[1], variables)
    assert resolved.content[0]["text"] == "ENTRY vardoc[] 02 ${literal}"
    svgs = [svg for _, svg in renderer.render_all()]
    assert all("<path" in svg for svg in svgs)

    for bad in ("vars: {page: 1}", "templates: {t: {vars: {booklet: x}}}"):
        path = write_document("page: {size: a6}\ntemplates: {x: {}}\n" + bad, tmp_path, "bad.yaml")
        raises(lambda: spec.load(path), "built-in")


def test_undeclared_variables_are_errors(tmp_path):
    """@relation(JK-DOC-073, scope=function)"""
    used = write_document("""
templates:
  t: {content: [{type: text, text: "${weekday}"}]}
""", tmp_path, "used.yaml")
    raises(lambda: spec.load(used), "weekday", "used.yaml", "page t")
    typo = write_document("""
templates:
  t: {vars: {weekday: ""}, content: [{type: text, text: "${weekday}"}]}
pages: [{template: t, vars: {wekday: MON}}]
""", tmp_path, "typo.yaml")
    raises(lambda: spec.load(typo), "wekday")


def test_loop_and_value_variables_in_a_document(tmp_path):
    """@relation(JK-DOC-075, JK-DOC-076, scope=function)"""
    head = """
templates:
  t: {vars: {n: 0, day: "", short: ""}, content: [{type: text, text: "${n}${day}"}]}
"""
    document = spec.load(write_document(head + "pages: [{template: t, repeat: 3, as: n}]", tmp_path))
    assert [p.vars["n"] for p in document.pages] == [1, 2, 3]
    assert [p.name for p in document.pages] == ["t-01", "t-02", "t-03"]
    document = spec.load(write_document(
        head + "pages: [{template: t, each: {day: [MON, TUE], short: [M, T]}}]", tmp_path))
    assert [(p.vars["day"], p.vars["short"]) for p in document.pages] == [("MON", "M"), ("TUE", "T")]
    assert [p.name for p in document.pages] == ["t-01", "t-02"]
    for bad, needle in (("{template: t, each: {day: [A, B], short: [C]}}", "length"),
                        ("{template: t, each: {day: [A]}, repeat: 2}", "not both"),
                        ("{template: t, repeat: 0}", "positive"),
                        ("{template: t, repeat: 2, as: other}", "other")):
        path = write_document(head + "pages: [%s]" % bad, tmp_path, "bad.yaml")
        raises(lambda: spec.load(path), needle)


def test_zero_is_a_value_not_an_absence(tmp_path):
    """@relation(JK-DOC-070, scope=function)"""
    page = """
vars: {n: 0}
templates:
  t:
    content:
      - {type: box, height: 10, label: "%s"}
      - {type: habit_grid, habits: ["%s"]}
      - {type: fields, columns: ["%s"]}
      - {type: checklist, rows: 1, labels: ["%s"]}
"""
    counts = []
    for text in ("${n}", "0"):
        document = spec.load(write_document(page % ((text,) * 4), tmp_path))
        svg = Renderer(document).render_all()[0][1]
        counts.append(svg.count("<path"))
    assert counts[0] == counts[1], "a variable holding 0 draws as the text 0"


def test_variables_are_refused_in_a_theme(tmp_path):
    """@relation(JK-DOC-070, JK-DOC-073, scope=function)"""
    for source in ("templates: {t: {theme: {ink: '${x}'}}}",
                   "theme: {ink: '${x}'}\ntemplates: {t: {}}"):
        path = write_document(source, tmp_path)
        raises(lambda: spec.load(path), "theme")
