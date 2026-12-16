"""The real PDF, deliberately corrupted three ways each: the extractor must refuse or report, not serve.

A checker that reports nothing is indistinguishable from one that does nothing, so every net
in the extraction is shown to fire on the committed fixture with one thing wrong in it.
"""

import re

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from common.invariants import check_guidance_document
from common.narrative_pdf import extract_body
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from sources.esma.tests.conftest import FIXTURE

DOC = DOCUMENTS["esma35-43-3448"]


def corrupted(tmp_path, edit_page=None, edit_tree=None, occurrence=None):
    """A copy of the fixture with one content stream or the structure tree edited."""
    writer = PdfWriter(clone_from=str(FIXTURE))
    if edit_page:
        number, old, new = edit_page
        page = writer.pages[number - 1]
        data = page.get_contents().get_data()
        assert occurrence is not None or data.count(old) == 1, (number, old, data.count(old))
        from pypdf.generic import DecodedStreamObject
        stream = DecodedStreamObject()
        stream.set_data(data.replace(old, new, 1))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if edit_tree:
        edit_tree(writer)
    out = tmp_path / "corrupt.pdf"
    with open(out, "wb") as handle:
        writer.write(handle)
    return out


def test_a_footnote_marker_whose_number_matches_no_footnote_is_refused(tmp_path):
    """Page 5's body marker for footnote 8 re-numbered 9: footnote 8 now has no body marker,
    and 9 has no footnote text."""
    data = PdfReader(str(FIXTURE)).pages[4].get_contents().get_data()
    marker = re.compile(rb"(\d\.\d+ -?0 0 \d\.\d+ [\d.]+ [\d.]+ Tm\n)\(8\)Tj")
    hits = marker.findall(data)
    assert len(hits) == 2, "footnote 8 appears as a body marker and a footer number on page 5"
    first = marker.search(data)
    pdf = corrupted(tmp_path, edit_page=(5, first.group(0), first.group(1) + b"(9)Tj"), occurrence=0)
    with pytest.raises(ValueError, match="footnote (8|9) has"):
        extract_body(pdf, DOC.layout)


def test_a_wrong_page_number_is_refused(tmp_path):
    data = PdfReader(str(FIXTURE)).pages[3].get_contents().get_data()
    footer = re.search(rb"/Subtype /Footer /Type /Pagination >>BDC \n[^(]*\(4\)Tj", data)
    assert footer, "page 4's page-number artifact not found"
    pdf = corrupted(tmp_path, edit_page=(4, footer.group(0), footer.group(0).replace(b"(4)Tj", b"(5)Tj")))
    with pytest.raises(ValueError, match="page-number artifact '4'"):
        extract_body(pdf, DOC.layout)


def test_a_pdf_stripped_of_its_structure_tree_cannot_have_tagged_tables(tmp_path):
    def strip(writer):
        del writer._root_object["/StructTreeRoot"]

    with pytest.raises(ValueError, match="no structure tree"):
        extract_body(corrupted(tmp_path, edit_tree=strip), DOC.layout)


def test_a_table_row_merged_in_the_structure_tree_is_reported_by_the_text_positions(tmp_path):
    """The tree says three rows; the text is laid out as four. Nothing is silently merged."""

    def merge_first_two_rows(writer):
        tables = []

        def walk(node):
            node = node.get_object()
            if str(node.get("/S", "")) == "/Table" and len(node["/K"]) >= 4:
                tables.append(node)
            kids = node.get("/K")
            for kid in (kids if isinstance(kids, list) else [kids]):
                kid = kid.get_object() if hasattr(kid, "get_object") else kid
                if hasattr(kid, "get") and not isinstance(kid, int):
                    walk(kid)

        walk(writer._root_object["/StructTreeRoot"])
        table = tables[0]
        rows = table["/K"]
        first, second = rows[0].get_object(), rows[1].get_object()
        first["/K"].extend(second["/K"])
        del rows[1]

    pdf = corrupted(tmp_path, edit_tree=merge_first_two_rows)
    body = extract_body(pdf, DOC.layout)
    assert body.table_problems and "text positions give" in body.table_problems[0]
    data, gate_body = build(pdf, DOC)
    out = check_guidance_document(gate_body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any(p.startswith("table:") for p in out)


def _first_big_table(writer):
    tables = []

    def walk(node):
        node = node.get_object()
        if str(node.get("/S", "")) == "/Table" and len(node["/K"]) >= 4:
            tables.append(node)
        kids = node.get("/K")
        for kid in (kids if isinstance(kids, list) else [kids]):
            kid = kid.get_object() if hasattr(kid, "get_object") else kid
            if hasattr(kid, "get") and not isinstance(kid, int):
                walk(kid)

    walk(writer._root_object["/StructTreeRoot"])
    return tables[0]


def test_two_cells_swapped_in_the_structure_tree_are_reported(tmp_path):
    """Row 1's term and definition swap places in the tree: the cells would be served definition | term."""

    def swap_cells(writer):
        cells = _first_big_table(writer)["/K"][1].get_object()["/K"]
        cells[0], cells[1] = cells[1], cells[0]

    pdf = corrupted(tmp_path, edit_tree=swap_cells)
    body = extract_body(pdf, DOC.layout)
    assert any("cells swapped" in p for p in body.table_problems), body.table_problems
    data, gate_body = build(pdf, DOC)
    out = check_guidance_document(gate_body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any(p.startswith("table:") and "cells swapped" in p for p in out)


def test_two_rows_swapped_in_the_structure_tree_are_reported(tmp_path):
    def swap_rows(writer):
        rows = _first_big_table(writer)["/K"]
        rows[1], rows[2] = rows[2], rows[1]

    pdf = corrupted(tmp_path, edit_tree=swap_rows)
    body = extract_body(pdf, DOC.layout)
    assert any("rows swapped" in p for p in body.table_problems), body.table_problems
    data, gate_body = build(pdf, DOC)
    out = check_guidance_document(gate_body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any(p.startswith("table:") and "rows swapped" in p for p in out)


def test_the_last_row_of_one_page_swapped_with_the_first_of_the_next_is_reported(tmp_path):
    """Section 2.2: EEA is the last row on page 4 and ESFS the first on page 5. Swapping them in the
    tree is invisible to a comparison inside one page; the order across the break catches it."""

    def swap_across_the_break(writer):
        tables = []

        def walk(node):
            node = node.get_object()
            if str(node.get("/S", "")) == "/Table" and len(node["/K"]) >= 9:
                tables.append(node)
            kids = node.get("/K")
            for kid in (kids if isinstance(kids, list) else [kids]):
                kid = kid.get_object() if hasattr(kid, "get_object") else kid
                if hasattr(kid, "get") and not isinstance(kid, int):
                    walk(kid)

        walk(writer._root_object["/StructTreeRoot"])
        rows = tables[0]["/K"]
        assert len(rows) == 9
        rows[4], rows[5] = rows[5], rows[4]  # EEA (row 5) and ESFS (row 6)

    pdf = corrupted(tmp_path, edit_tree=swap_across_the_break)
    body = extract_body(pdf, DOC.layout)
    assert any("swapped across a page break" in p for p in body.table_problems), body.table_problems
    data, gate_body = build(pdf, DOC)
    out = check_guidance_document(gate_body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any(p.startswith("table:") and "across a page break" in p for p in out)
    assert not any("swapped across" in p for p in extract_body(FIXTURE, DOC.layout).table_problems)
