"""ESMA35-1872330276-2031 (suitability and periodic statement under MiCA), committed fixture.

New shapes: tables set line after line (rows cannot be counted by the space between them),
section numbers with no space before the title ("5.10Costs"), an italic "Relevant legislation"
line under every guideline heading that is prose and not a heading, two unnumbered sub-headings
inside a guideline, and "(i)" points that also occur inline in running text.
"""

import copy
import dataclasses
import re
from pathlib import Path

import pytest
from common.invariants import check_guidance_document
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA35-1872330276-2031.pdf"
DOC = DOCUMENTS["esma35-1872330276-2031"]
SEQUENCE = FIX / "ESMA35-1872330276-2031.poppler-sequence.txt"
WORDS = FIX / "ESMA35-1872330276-2031.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def fires(found, *needles):
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_section_numbers_with_no_space_before_the_title(built):
    data, _ = built
    h = data["extraction"]["headings"]
    assert "5.10 Costs and benefits of switching investments (Guideline 10)" in h
    assert "5.11 Qualifications of staff (Guideline 11)" in h
    assert len(h) == 30


def test_relevant_legislation_is_prose_under_its_heading_not_part_of_the_title(built):
    data, _ = built
    art = next(a for a in data["articles"] if a["number"] == "5.2")
    assert art["title"] == "Arrangements necessary to understand clients (Guideline 2)"
    assert not any("Relevant legislation" in a["title"] for a in data["articles"])
    lead = art["paragraphs"][0]
    assert lead["number"] == "" and lead["text"] == "Relevant legislation: Article 81(1), (8) and (10) of MiCA."
    assert sum(p["text"].startswith("Relevant legislation:") for a in data["articles"] for p in a["paragraphs"]) == 14


def test_two_roman_points_that_also_occur_inline(built):
    data, _ = built
    p2 = paragraphs(data)["p2"]
    assert [(x["key"], x["label"]) for x in p2["points"]] == [("i", "paragraph 2(i)"), ("ii", "paragraph 2(ii)")]
    # "(i) ... (ii)" inside running text elsewhere is text, not a boundary
    assert any(re.search(r"\(i\) .*\(ii\)", p["text"]) for p in paragraphs(data).values() if p["number"])


def test_unnumbered_sub_headings_inside_a_guideline(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert "Inviting the group of two or more natural persons to designate a representative" in titles
    assert ("Collecting information about each individual client and assessing the suitability for each "
            "individual client") in titles


def test_the_authors_spaced_dashes_are_kept(built):
    data, _ = built
    text = paragraphs(data)["p70"]["text"] + " ".join(p["text"] for p in paragraphs(data).values())
    assert "The clients - part of the group - should be clearly informed" in text


def test_rows_of_the_gapless_tables(built):
    data, body = built
    rows = [p["text"].split(" | ")[0] for a in data["articles"] for p in a["paragraphs"] if ".r" in p["id"]]
    assert rows == ["ESMA Regulation", "MiCA", "ESFS", "ESMA", "EU", "Suitability assessment", "Robo-advice"]
    assert [d["term"] for d in data["definitions"]] == ["Suitability assessment", "Robo-advice"]
    assert DOC.layout.table_rows_gapless and body.table_problems == []


def test_rows_of_gapless_tables_are_counted_by_the_declaration_not_by_position(built):
    """Rows set line after line cannot be counted by the space between them, so the layout declares
    how many each table has; a tree that merged or split a row would change a count."""
    from common.narrative_pdf import extract_body

    _, body = built
    assert DOC.layout.table_rows_gapless and DOC.layout.table_row_counts == (2, 3, 2)
    assert body.table_problems == []
    wrong = dataclasses.replace(DOC.layout, table_row_counts=(2, 2, 2))  # as if EU were merged into ESMA
    out = extract_body(PDF, wrong).table_problems
    assert any("rows per table are (2, 3, 2), the layout declares (2, 2, 2)" in p for p in out), out


def _with_tree(monkeypatch, change):
    """Extract with the structure tree changed the way a bad export would change it."""
    from common import narrative_pdf
    from common.pdf_tags import Cell, Row

    real = narrative_pdf.tagged_tables

    def tables(reader):
        out = real(reader)
        change([t for t in out if 5 <= t.pages[0] + 1 <= 35], Row, Cell)  # the tables inside the body region
        return out

    monkeypatch.setattr(narrative_pdf, "tagged_tables", tables)
    return narrative_pdf.extract_body(PDF, DOC.layout)


def test_a_tree_that_merges_two_rows_of_a_gapless_table_fails_the_declared_count(monkeypatch):
    def merge(tables, Row, Cell):
        rows = tables[1].rows  # the abbreviations
        for mine, theirs in zip(rows[0].cells, rows[1].cells):
            mine.refs += theirs.refs
        del rows[1]

    body = _with_tree(monkeypatch, merge)
    assert any("rows per table are (2, 2, 2), the layout declares (2, 3, 2)" in p for p in body.table_problems), \
        body.table_problems


def test_a_tree_that_splits_a_row_of_a_gapless_table_fails_the_declared_count(monkeypatch):
    def split(tables, Row, Cell):
        row = tables[1].rows[0]
        first = Row([row.cells[0], Cell(row.cells[1].kind, [])])  # the term alone
        second = Row([Cell(row.cells[0].kind, []), row.cells[1]])  # then its description alone
        tables[1].rows[0:1] = [first, second]

    # the term and its description now sit in two rows: the extraction stops (a row whose cells are
    # not all there) rather than serving a half row
    with pytest.raises(ValueError, match="table 1 row 0"):
        _with_tree(monkeypatch, split)


def test_a_row_missing_from_the_tree_is_still_caught_after_empty_rows_are_ignored(monkeypatch):
    """The geometry check ignores a tree row that has no text on a page (it has no place on it). A whole
    row that is simply not in the tree must still fail: its text is then body text, the table has one
    row fewer than declared, and `table_row_counts` says so."""
    def drop(tables, Row, Cell):
        del tables[1].rows[1]  # one abbreviation row, gone from the tree

    body = _with_tree(monkeypatch, drop)
    assert any("rows per table are (2, 2, 2), the layout declares (2, 3, 2)" in p for p in body.table_problems), \
        body.table_problems


def test_a_tree_row_with_no_text_at_all_stops_the_extraction(monkeypatch):
    def empty(tables, Row, Cell):
        tables[1].rows.append(Row([Cell(c.kind, []) for c in tables[1].rows[0].cells]))

    with pytest.raises(ValueError, match="no text on the declared pages"):
        _with_tree(monkeypatch, empty)


def test_gapless_is_declared_per_table_and_needs_declared_counts():
    from common.narrative_pdf import extract_body

    assert DOC.layout.table_rows_gapless == (0, 1, 2)
    only_abbreviations = dataclasses.replace(DOC.layout, table_rows_gapless=(1,))
    out = extract_body(PDF, only_abbreviations).table_problems
    assert any("table 0: the structure tree has 2 rows here but text positions give 1" in p for p in out), out
    assert any("table 2:" in p for p in out), out
    no_counts = dataclasses.replace(DOC.layout, table_row_counts=())
    assert any("must declare table_row_counts" in p for p in extract_body(PDF, no_counts).table_problems)


def test_a_point_merged_into_the_one_before_fails_by_position(fresh):
    """The "(ii)" rule is line-start only because the same token runs inline elsewhere; so the gate
    judges position: a unit whose own lines include a line that OPENS with "(ii)" has swallowed it."""
    data, body = fresh
    p2 = paragraphs(data)["p2"]
    p2["points"][0]["text"] += " (ii) " + p2["points"][1]["text"]
    del p2["points"][1]
    fires(problems(data, body), "starts with the marker '(ii)' inside this unit's text")


# --- the in-order comparison against a committed poppler reading (no poppler needed), and a vocabulary check ---

def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


def vs_reference(data):
    tokens = [f"({t})" if t in ("i", "ii") else t for t in served_tokens(data)]
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(tokens), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


def test_the_moved_number_window_is_measured_not_generous(built):
    """poppler prints three paragraph numbers up to 291 words from where they sit (beside long
    lists). The declared window is the document's own, just above that: a smaller one fails, so the
    leniency cannot grow unnoticed, and the default (100) is not enough here."""
    data, _ = built
    assert DOC.layout.moved_number_window == 300
    tokens = wrapped_joined([f"({t})" if t in ("i", "ii") else t for t in served_tokens(data)])
    reference = SEQUENCE.read_text(encoding="utf-8").split()
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=300) == []
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=280)
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=100)


def test_emphasised_prose_is_counted_by_occurrence(built):
    """The 14 printed occurrences of the 10 distinct "Relevant legislation" lines are declared, once
    each; one more or one fewer is a gate problem, and an undeclared bold line is still a heading."""
    data, body = built
    assert len(DOC.scheme.emphasised_prose) == 14
    fewer = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose[:-1])
    out = check_guidance_document(body, data, fewer, DOC.layout, DOC.numbered_paragraphs)
    assert any("emphasised prose lines differ" in p and "found more often than declared" in p for p in out), out
    more = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose + (DOC.scheme.emphasised_prose[0],))
    out = check_guidance_document(body, data, more, DOC.layout, DOC.numbered_paragraphs)
    assert any("declared but not found" in p for p in out), out
    none = dataclasses.replace(DOC.scheme, emphasised_prose=())
    assert check_guidance_document(body, data, none, DOC.layout, DOC.numbered_paragraphs)  # bold lines read as headings


def test_the_authors_spaced_dashes_are_a_gated_list(built):
    data, body = built
    assert DOC.scheme.keep_spaced_dashes == ("assess - in", "clients - part", "group - should", "guidelines - the")
    for kept, message in [
        (DOC.scheme.keep_spaced_dashes[:-1], "undeclared {'guidelines - the': 1}"),
        (DOC.scheme.keep_spaced_dashes + ("or - to",), "declared but absent {'or - to': 1}"),
    ]:
        scheme = dataclasses.replace(DOC.scheme, keep_spaced_dashes=kept)
        out = check_guidance_document(body, data, scheme, DOC.layout, DOC.numbered_paragraphs)
        assert any("spaced dashes in the body differ" in p and message in p for p in out), out


