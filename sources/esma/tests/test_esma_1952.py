"""ESMA35-36-1952 (Guidelines on certain aspects of the MiFID II compliance function requirements, 6 April 2021), committed fixture.

Same house style as the other MiFID II guidelines (3172, 3006): chapters "I." to "IV.", paragraphs 1-92 straight
through, twelve "Guideline N" headings under topic headings, the legislation each rests on in brackets (declared
prose, one entry per printed line), 12 footnotes, a legislative-references table. Chapter "VI." (the correlation
table to the 2012 guidelines, pages 24-25) is a cross-reference and is outside the body region.
"""

import copy
import dataclasses
import re
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative_pdf import extract_body
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA35-36-1952.pdf"
DOC = DOCUMENTS["esma35-36-1952"]
SEQUENCE = FIX / "ESMA35-36-1952.poppler-sequence.txt"
WORDS = FIX / "ESMA35-36-1952.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_twelve_guidelines_under_their_topic_headings(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert [t for t in titles if re.fullmatch(r"Guideline \d+", t)] == [f"Guideline {n}" for n in range(1, 13)]
    for topic in ("Guideline on the compliance risk assessment", "Guidelines on outsourcing of the compliance function"):
        assert topic in titles, topic


def test_the_correlation_table_is_outside_the_region(built):
    """Chapter VI starts after paragraph 92; its table is a cross-reference to the 2012 guidelines."""
    data, body = built
    assert DOC.layout.last_page == 23 and not any("Correlation" in a["title"] for a in data["articles"])
    assert not any("General Guideline" in p["text"] for a in data["articles"] for p in a["paragraphs"])


def test_lists_in_three_marker_shapes_and_nested_bullets(built):
    """"(i)" under 1, "(a)" under 22, 24, 28, 29, 35 and "a)" under 63; bullets nest under paragraph 28's (a)-(e)."""
    data, _ = built
    by = paragraphs(data)
    assert [q["key"] for q in by["p1"]["points"]] == ["i", "ii", "iii", "iv"]
    assert [q["key"] for q in by["p63"]["points"]][:3] == ["a", "b", "c"] and len(by["p63"]["points"]) == 10
    assert [len(q["sub_points"]) for q in by["p28"]["points"]] == [3, 3, 3, 3, 5]
    assert by["p28"]["points"][4]["sub_points"][0]["label"] == "paragraph 28(e) bullet 1"


def test_four_tables_over_pages_with_a_row_that_runs_over(built):
    _, body = built
    assert DOC.layout.table_row_counts == (6, 4, 1, 1) and DOC.layout.empty_first_column_continues
    assert body.table_problems == []


def test_a_wrong_table_count_fails():
    wrong = dataclasses.replace(DOC.layout, table_row_counts=(6, 4, 1, 2))
    assert any("declares (6, 4, 1, 2)" in p for p in extract_body(PDF, wrong).table_problems)


def test_the_authors_dashes_and_a_hyphen_at_a_line_end_are_declared_and_gated(built):
    """"monitor - where", "appropriate - whether" and "part - for" are the author's spaced dashes; "MiFID-" ends a line
    and "compliance" starts the next, served "MiFID-compliance" (`wrapped_compounds`)."""
    data, body = built
    assert len(DOC.scheme.keep_spaced_dashes) == 3 and DOC.scheme.wrapped_compounds == ("MiFID - compliance",)
    assert any("MiFID-compliance" in p["text"] for p in paragraphs(data).values())
    for scheme in (dataclasses.replace(DOC.scheme, keep_spaced_dashes=DOC.scheme.keep_spaced_dashes[:-1]),
                   dataclasses.replace(DOC.scheme, wrapped_compounds=("monitor - nothing",))):
        assert any("spaced dashes in the body differ" in p
                   for p in check_guidance_document(body, data, scheme, DOC.layout, DOC.numbered_paragraphs))
    more = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose + (DOC.scheme.emphasised_prose[0],))
    assert any("emphasised prose lines differ" in p for p in check_guidance_document(body, data, more, DOC.layout, DOC.numbered_paragraphs))


def test_a_number_alone_on_a_line_is_prose_not_a_paragraph(built):
    """"in accordance with Article" / "24." wraps so that the number opens a line: declared in prose_line_starts."""
    data, body = built
    assert DOC.scheme.prose_line_starts == ("24.",)
    assert any("with Article 24." in p["text"] for p in paragraphs(data).values())
    none = dataclasses.replace(DOC.scheme, prose_line_starts=())
    assert any("opens like a marker" in p for p in check_guidance_document(body, data, none, DOC.layout, DOC.numbered_paragraphs))


def test_paragraph_29c_closes_with_text_after_its_bullets_as_its_own_unit(built):
    """Paragraph 29(c) lists three bullets and then goes on "with the aim to assess whether ..." back at the paragraph
    indent: a closing paragraph, served as an unnumbered paragraph of its own, not as the end of the last bullet."""
    data, body = built
    assert DOC.layout.block_starts and DOC.layout.blank_line_blocks and DOC.scheme.closing_blocks
    assert DOC.layout.marker_hang == 12.0 and body.exclusions["closing_blocks"] == len(body.block_starts) == 1
    p29 = paragraphs(data)["p29"]
    assert [len(q["sub_points"]) for q in p29["points"]] == [0, 0, 3]
    assert "with the aim to assess" not in " ".join(x["text"] for q in p29["points"] for x in [q] + q["sub_points"])
    closing = [p for a in data["articles"] for p in a["paragraphs"] if p["text"].startswith("with the aim to assess")]
    assert len(closing) == 1 and closing[0]["label"].startswith("section 3 (unnumbered paragraph")
    labels = [p["label"] for a in data["articles"] for p in a["paragraphs"]]
    assert len(labels) == len(set(labels))


def test_the_closing_text_merged_back_fails_the_gate(fresh):
    data, body = fresh
    art = next(a for a in data["articles"] if any(p["text"].startswith("with the aim to assess") for a_ in [a] for p in a["paragraphs"]))
    idx = next(i for i, p in enumerate(art["paragraphs"]) if p["text"].startswith("with the aim to assess"))
    art["paragraphs"][idx - 1]["text"] += " " + art["paragraphs"][idx]["text"]
    del art["paragraphs"][idx]
    assert problems(data, body)


# --- the independent comparisons, no poppler needed --------------------------------------------

def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return out


def bracketed(data, body):
    """Served keys carry no brackets; the lists read by a "(a)" or "(i)" rule print them."""
    from common.narrative import split
    kinds = split(body, DOC.scheme).point_kinds
    bracket = {r.kind for r in DOC.scheme.points if r.pattern.startswith("\\(")}
    out = copy.deepcopy(data)

    def walk(node):
        if kinds.get(node.get("id")) in bracket:
            node["key"] = f"({node['key']})"
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)

    for art in out["articles"]:
        for p in art["paragraphs"]:
            walk(p)
    return out


def vs_reference(data, body):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(bracketed(data, body))), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


def test_the_moved_number_window_is_measured(built):
    data, body = built
    assert DOC.layout.moved_number_window == 120
    reference = SEQUENCE.read_text(encoding="utf-8").split()
    tokens = wrapped_joined(served_tokens(bracketed(data, body)))
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=100)


def test_the_declared_marker_hang_is_what_keeps_list_items_from_being_block_starts():
    """Without `marker_hang` the "(a)" items (18pt hang) are not list items to the detector and every one of them,
    and the lines after them, is read as a block start."""
    default = dataclasses.replace(DOC.layout, marker_hang=24.0)
    _, body = build(PDF, dataclasses.replace(DOC, layout=default))
    assert len(body.block_starts) > 10 and body.exclusions["closing_blocks"] > 10


def test_an_indented_page_reads_its_own_paragraph_indent(built):
    """Page 3 ("Who?") sets its paragraphs and lists further in than the rest: the wrapped lines of "(i)" ... "(iv)"
    are not block starts there."""
    data, body = built
    texts = [p["text"] for a in data["articles"] for p in a["paragraphs"]]
    assert not any(t.startswith("when selling or advising clients") for t in texts)
    assert [q["key"] for q in paragraphs(data)["p1"]["points"]] == ["i", "ii", "iii", "iv"]


def test_chapter_iv_keeps_its_whole_wrapped_title_and_no_stray_unit(built):
    """"IV. Guidelines on certain aspects of the MiFID II compliance" wraps onto "function requirements": the second line
    belongs to the title, it is not declared prose and not a unit of its own."""
    data, _ = built
    art = next(a for a in data["articles"] if a["number"] == "IV")
    assert art["title"] == "Guidelines on certain aspects of the MiFID II compliance function requirements"
    assert not any(p["text"] == "function requirements" for a in data["articles"] for p in a["paragraphs"])
    assert "function requirements" not in DOC.scheme.emphasised_prose


def test_a_heading_continuation_declared_as_prose_fails_the_gate(built):
    """The general guard: a declared prose line in lower case right under a heading is the heading's second line."""
    data, body = built
    wrong = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose + ("function requirements",))
    found = check_guidance_document(body, data, wrong, DOC.layout, DOC.numbered_paragraphs)
    assert any("right under a heading and opens in lower case" in p and "function requirements" in p for p in found), found[:3]


def test_the_one_defined_term_is_served_as_a_definition(built):
    data, _ = built
    assert [d["term"] for d in data["definitions"]] == ["firms"]
