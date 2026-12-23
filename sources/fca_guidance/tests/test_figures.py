"""Diagrams a document does not reproduce (`FcaLayout.figures`): their text is left out and counted, the caption stays, the
paragraph holding it says so in a `figures` key, and our description of the diagram is never part of a `text`."""

import copy
from dataclasses import replace

import pytest

from common.invariants import check_guidance_document
from common.licensed_fixtures import require
from sources.fca_guidance.export import build
from sources.fca_guidance.extract import Figure, extract_body
from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every document that declares figures, and the pages it declares them on
FIGURE_DOCS = {
    "fca-ps19-22": [30], "fca-ps23-6": [12, 26, 39], "fca-fg21-1": [4, 12], "fca-fg26-10": [11, 11],
    "fca-cp26-37": [9, 14, 15], "fca-fg26-3": [10], "fca-fg26-4": [11, 14], "fca-ps26-12": [12], "fca-ps26-13": [72],
    "fca-fg17-6": [31, 164, 165, 166, 167], "fca-fg26-7": [9], "fca-ps21-3": [8], "fca-ps26-11": [65],
}


def _nodes(data):
    for a in data["articles"]:
        yield a
        for p in a["paragraphs"]:
            stack = [p]
            while stack:
                n = stack.pop()
                yield n
                stack += (n.get("points") or []) + (n.get("sub_points") or [])


@pytest.mark.documents
@pytest.mark.parametrize("slug", FIGURE_DOCS)
def test_the_gate_is_clean_and_the_declared_figures_are_the_only_ones_flagged(slug):
    body, data, doc = built(slug)
    assert check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs) == []
    entries = [e for n in _nodes(data) for e in n.get("figures") or []]
    assert sorted(e["pdf_page"] for e in entries) == sorted(FIGURE_DOCS[slug])
    assert sorted(e["description"] for e in entries) == sorted(f.description for f in doc.layout.figures)
    assert all(e["reproduced"] is False and e["note"].startswith("Diagram not reproduced") for e in entries)
    assert all(e["source_url"] == f"{doc.pdf_url}#page={e['pdf_page']}" for e in entries)
    assert body.exclusions.get("figure_lines", 0) == sum(f.lines for f in doc.layout.figures)


@pytest.mark.documents
@pytest.mark.parametrize("slug", FIGURE_DOCS)
def test_a_description_is_never_part_of_a_text(slug):
    """The description is our words: in a `text` the quote checker would pass it as the publisher's."""
    _, data, doc = built(slug)
    for n in _nodes(data):
        served = " ".join(str(n.get(k) or "") for k in ("text", "trailing_text", "title", "label"))
        for f in doc.layout.figures:
            assert " ".join(f.description.split()[:6]) not in served, n["id"]


@pytest.mark.documents
def test_the_flow_chart_text_leaves_the_text_and_the_caption_stays():
    body, data, doc = built("fca-ps19-22")
    p8 = next(p for a in data["articles"] for p in a["paragraphs"] if p["id"] == "appendix-1.p8")
    assert p8["text"].endswith("Figure 1: Do I need to be authorised by the FCA?")
    assert "Authorisation likely" not in p8["text"]
    # counted, and recorded as removed text, so the letters check against pypdf still adds up
    assert body.exclusions["figure_lines"] == 29 and "Authorisation likely" in body.figure_text[30] \
        and set(body.figure_text[30]) <= set(body.furniture[30])
    only = [n["id"] for n in _nodes(data) if n.get("figures")]
    assert only == ["appendix-1.p8"]


@pytest.mark.documents
def test_a_table_stays_a_table_and_only_its_arrow_label_is_left_out():
    body, data, _ = built("fca-ps23-6")
    p = next(p for a in data["articles"] for p in a["paragraphs"] if p["id"] == "p2.2")
    assert "Readily Realisable" in p["text"] and "No marketing restrictions" in p["text"]
    assert "More restrictions" not in p["text"] and "More restrictions" in " ".join(body.furniture[12])
    assert "More restrictions" in p["figures"][0]["description"]


@pytest.mark.documents
def test_a_diagram_with_no_text_layer_leaves_nothing_out_and_is_still_described():
    body, data, doc = built("fca-fg26-10")
    second = doc.layout.figures[1]
    assert second.area is None and sum(1 for f in doc.layout.figures if f.area) == 1
    holder = next(n for n in _nodes(data) if second.description in [e["description"] for e in n.get("figures") or []])
    assert holder["id"] == "p3.3" and holder["figures"][0]["caption"] is None


@pytest.mark.documents
def test_the_gate_rejects_a_declared_figure_whose_caption_is_not_found():
    body, data, doc = built("fca-ps19-22")
    f = doc.layout.figures[0]
    wrong = replace(f, caption="Figure 9: a caption the paper does not print")
    problems = check_guidance_document(body, data, doc.scheme, replace(doc.layout, figures=(wrong,)), doc.numbered_paragraphs)
    assert any("Figure 9" in x and "not found" in x for x in problems), problems


@pytest.mark.documents
def test_the_gate_rejects_a_description_in_a_text_a_misplaced_entry_and_an_undeclared_one():
    body, data, doc = built("fca-ps19-22")
    run = lambda d: check_guidance_document(body, d, doc.scheme, doc.layout, doc.numbered_paragraphs)  # noqa: E731
    # our description copied into a served text
    bad = copy.deepcopy(data)
    para = next(p for a in bad["articles"] for p in a["paragraphs"] if p["id"] == "appendix-1.p9")
    para["text"] += " " + doc.layout.figures[0].description
    assert any("description is served in a text" in x for x in run(bad)), run(bad)
    # the entry moved to another paragraph
    bad = copy.deepcopy(data)
    paras = {p["id"]: p for a in bad["articles"] for p in a["paragraphs"]}
    paras["appendix-1.p9"]["figures"] = paras["appendix-1.p8"].pop("figures")
    assert any("its entry is on appendix-1.p9" in x for x in run(bad)), run(bad)
    # an entry the layout does not declare
    bad = copy.deepcopy(data)
    paras = {p["id"]: p for a in bad["articles"] for p in a["paragraphs"]}
    paras["appendix-1.p9"]["figures"] = [dict(paras["appendix-1.p8"]["figures"][0], description="another")]
    assert any("does not declare" in x for x in run(bad)), run(bad)


@pytest.mark.documents
def test_the_count_of_lines_left_out_is_declared_and_gated_both_ways():
    body, data, doc = built("fca-ps19-22")
    f = doc.layout.figures[0]
    with pytest.raises(ValueError, match="holds 29 printed lines, the layout declares 28"):
        extract_body(require(fixture_pdf("fca-ps19-22")), replace(doc.layout, figures=(replace(f, lines=28),)))
    problems = check_guidance_document(body, data, doc.scheme, replace(doc.layout, figures=(replace(f, lines=28),)),
                                       doc.numbered_paragraphs)
    assert any("figure_lines: removed 29, the layout declares 28" in x for x in problems), problems


def test_a_figure_needs_a_caption_or_an_anchor_to_be_found_by():
    with pytest.raises(ValueError, match="caption or an anchor"):
        Figure(page=3, description="x")


@pytest.mark.documents
def test_only_the_declared_paragraphs_differ_from_a_build_without_the_figures():
    """Every other unit is identical, id, label and text, to the parse with no figure declared and the two flow-chart pages read
    whole (block order), as they were read before figures were declared."""
    _, data, doc = built("fca-ps23-6")
    plain, _ = build(require(fixture_pdf("fca-ps23-6")),
                     replace(doc, layout=replace(doc.layout, figures=(), block_order_pages=(26, 39))))
    flat = lambda d: {n["id"]: (n["label"], n.get("text", ""), n.get("trailing_text", "")) for n in _nodes(d)}  # noqa: E731
    a, b = flat(plain), flat(data)
    assert list(a) == list(b)
    assert sorted(k for k in a if a[k] != b[k]) == ["p2.2", "p3.23", "s-49.u18"]


@pytest.mark.documents
def test_the_gate_rejects_a_figure_on_a_page_the_layout_does_not_serve():
    body, data, doc = built("fca-ps19-22")
    f = replace(doc.layout.figures[0], page=2)
    problems = check_guidance_document(body, data, doc.scheme, replace(doc.layout, figures=(f,)), doc.numbered_paragraphs)
    assert any("figure on p2 is outside the pages the layout serves" in x for x in problems), problems


@pytest.mark.documents
def test_a_caption_set_as_a_heading_puts_the_entry_on_the_first_paragraph_under_it_or_on_the_heading():
    """FG17/6's captions are headings: Figures 2-4 have the diagram's words under them (the entry goes there), Figure 1 has no
    text at all (the entry goes on the heading's own unit)."""
    _, data, _ = built("fca-fg17-6")
    where = {e["pdf_page"]: n["id"] for n in _nodes(data) for e in n.get("figures") or []}
    assert where[164].startswith("h-")
    assert [where[pg] for pg in (165, 166, 167)] == ["s-271.u18", "s-272.u19", "s-273.u20"]
    assert where[31] == "p3.44"
