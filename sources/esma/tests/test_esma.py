"""ESMA35-43-3448 against the committed fixture PDF: extraction, structure, tables, gate.

Every expectation about the document was read off the PDF page by page (poppler's
`pdftotext -layout` beside the pypdf extraction); the independent word-for-word
comparison is the live poppler check in common/tests/test_guidance_documents.py.
"""

import hashlib
import json

import pytest

from common.invariants import check_guidance_document
from sources.esma import ingest as ingest_module
from sources.esma.documents import DOCUMENTS, UnresolvableReference, resolve
from sources.esma.export import build
from sources.esma.tests.conftest import FIXTURE

DOC = DOCUMENTS["esma35-43-3448"]


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def problems(doc, data, body):
    return check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs)


# --- registry ---------------------------------------------------------------

def test_reference_spellings_resolve_and_unknown_is_refused():
    for ref in ("ESMA35-43-3448", "esma35-43-3448", "ESMA35 43 3448", " esma35/43/3448 "):
        assert resolve(ref) is DOC
    for ref in ("ESMA35-43-9999", "EBA/GL/2022/15", "", "COBS 4.12A.1"):
        with pytest.raises(UnresolvableReference):
            resolve(ref)


def test_document_block_carries_provenance_and_the_licence_disclaimer(built):
    _, data, _ = built
    d = data["document"]
    assert (d["issuer"], d["reference"], d["doc_type"], d["legal_weight"]) == (
        "ESMA", "ESMA35-43-3448", "guideline", "comply_or_explain")
    assert d["lifecycle"]["supersedes"] == ["ESMA35-43-620"] and d["lifecycle"]["published"] == "2023-08-03"
    # the two dates are not stated by ESMA, and the output says so
    assert d["lifecycle"]["dates_basis"].startswith("inferred:") and d["lifecycle"]["applies_from"] == "2023-10-03"
    assert d["sha256"] == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert d["retrieved_at"] is None  # a hand-placed PDF never gets a made-up fetch time
    lic = d["licence"]
    assert lic["holder"] == "European Securities and Markets Authority"
    assert lic["terms_url"] == "https://www.esma.europa.eu/about-esma/legal-notice-and-data-protection"
    assert lic["disclaimer"] == (
        "This document has been drafted using material downloaded from ESMA’s website. ESMA does not endorse "
        "this publication and in no way is liable for copyright or other intellectual property rights "
        "infringements nor for any damages caused to third parties through this publication.")


def test_the_gate_is_clean_and_the_build_is_deterministic(built):
    doc, data, body = built
    assert problems(doc, data, body) == []
    again, _ = build(FIXTURE, doc)
    assert json.dumps(again, sort_keys=True) == json.dumps(data, sort_keys=True)


# --- footnotes and page furniture ---------------------------------------------

def test_footnotes_one_to_thirty_seven_are_matched_by_position(built):
    _, _, body = built
    assert [n for n, _, _ in body.positional_markers] == list(range(1, 38))
    assert sorted(body.footnotes) == list(range(1, 38))
    on = {n: p for n, p, _ in body.positional_markers}
    # p4's own page number is not footnote 4; footnote 8 is on p5, 11 on p10, 15 on p12
    assert (on[4], on[8], on[11], on[15]) == (4, 5, 10, 12)
    assert body.exclusions == {"header_lines": 0, "page_number_lines": 27, "footnote_lines": 92,
                               "footnote_markers": 37, "word_repairs": body.exclusions["word_repairs"]}


def test_footnote_15_is_not_glued_to_the_regulation_number(built):
    _, data, body = built
    p20a = paragraphs(data)["p20"]["points"][0]
    assert "Regulation (EU) 2020/852;" in p20a["text"] and "2020/85215" not in p20a["text"]
    assert body.footnotes[15].startswith("Regulation (EU) 2020/852 of the European Parliament")


def test_a_footnote_that_runs_over_a_page_is_one_footnote(built):
    _, _, body = built
    assert body.footnotes[27].startswith("In particular, the second bullet point of paragraph 38")
    assert body.footnotes[27].endswith("investment profile of the client”.")
    assert "less detailed than the level that the client should have" in body.footnotes[27]


def test_no_paragraph_number_was_taken_for_a_footnote(built):
    _, data, _ = built
    numbered = [p for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert [p["number"] for p in numbered] == [str(n) for n in range(1, 97)]
    assert paragraphs(data)["p15"]["text"].startswith("Manufacturers should use the list of categories")
    assert paragraphs(data)["p37"]["text"].startswith("Firms should especially focus")


# --- structure ---------------------------------------------------------------

def test_headings_chapters_sections_and_topics(built):
    _, data, _ = built
    h = data["extraction"]["headings"]
    assert h[:3] == ["1. Scope", "Who?", "What?"]
    assert "5. Guidelines on the application of Articles 16(3) and (6) and 24(2) of MIFID II" in h
    assert ("Identification of the potential target market by the manufacturer: categories to be considered"
            in h)  # a heading wrapped over two lines is one heading
    assert "Professional clients as end-clients" in h and len(h) == 34  # 5 chapters, 9 sections, Who/What/When, 17 topics


def test_lists_roman_alpha_and_bullets_are_points(built):
    _, data, _ = built
    p = paragraphs(data)
    assert [(x["key"], x["label"]) for x in p["p2"]["points"]] == [
        ("i", "paragraph 2(i)"), ("ii", "paragraph 2(ii)"), ("iii", "paragraph 2(iii)"), ("iv", "paragraph 2(iv)")]
    assert [x["key"] for x in p["p19"]["points"]] == list("abcde")
    assert [x["key"] for x in p["p20"]["points"]] == list("abcd")
    for number, count in (("1", 2), ("59", 2), ("75", 2)):
        bullets = p[f"p{number}"]["points"]
        assert [b["key"] for b in bullets] == [str(i + 1) for i in range(count)]
        assert [b["label"] for b in bullets] == [f"paragraph {number} bullet {i + 1}" for i in range(count)]
    assert p["p1"]["points"][0]["text"] == "Firms."
    assert p["p75"]["points"][0]["text"].startswith("Target market definition:")


# --- tables --------------------------------------------------------------------

def rows_of(data, section):
    art = next(a for a in data["articles"] if a["number"] == section)
    return [p for p in art["paragraphs"] if p["id"].startswith(f"s{section}.r")]


def test_row_counts_per_section_match_the_pdf(built):
    """Read off pages 4-6: 2.1 has four rows, 2.2 nine, 2.3 four (the last on the next page)."""
    _, data, body = built
    assert [len(rows_of(data, s)) for s in ("2.1", "2.2", "2.3")] == [4, 9, 4]
    assert len(body.table_rows) == 17 and body.table_problems == []
    assert [r.pages for r in body.table_rows if r.table == 3] == [[6]]  # 'distributor' is a row of its own


def test_a_row_is_one_unit_cells_joined_in_print_order(built):
    _, data, _ = built
    refs = rows_of(data, "2.1")
    assert refs[2]["text"] == (
        "MiFID II Delegated regulation | Commission Delegated Regulation (EU) 2017/565 of 25 April 2016 "
        "supplementing Directive 2014/65/EU of the European Parliament and of the Council as regards "
        "organisational requirements and operating conditions for investment firms and defined terms for "
        "the purposes of that Directive")
    assert refs[3]["text"].startswith("Commission Delegated Regulation (EU) 2021/1253 | Commission Delegated")
    abbreviations = rows_of(data, "2.2")
    assert [r["text"] for r in abbreviations][:2] == ["ACP | Advisory Committee on Proportionality",
                                                       "CP | Consultation Paper"]
    assert abbreviations[-1]["text"] == "SMSG | Securities and Markets Stakeholder Group"
    assert abbreviations[5]["label"] == "section 2.2, row 6"  # ESFS: first row after the page break


def test_definition_rows_make_the_glossary_and_only_definition_rows_do(built):
    _, data, _ = built
    assert [d["term"] for d in data["definitions"]] == ["firms", "products", "manufacturer", "distributor"]
    assert data["definitions"][3] == {
        "term": "distributor", "text": "a firm that offers, recommends or sells a product and service to a client.",
        "citation_id": "s2.3.r4"}
    assert data["definitions"][0]["text"].startswith("investment firms (as defined in Article 4(1)(1) of MiFID II)")
    assert "Directive )" not in data["definitions"][0]["text"]  # footnote marker 7 removed, no stray space


def test_every_table_is_two_columns(built):
    _, _, body = built
    assert {len(r.cells) for r in body.table_rows} == {2}


# --- the gate catches what containment cannot see ----------------------------------

def fires(found, *needles):
    """Every needle is in some message: a mutation is pinned to the check that should catch it."""
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def table_2_2(data):
    return next(a for a in data["articles"] if a["number"] == "2.2")


def test_a_merged_row_fails(fresh):
    doc, data, body = fresh
    art = table_2_2(data)
    rows = [p for p in art["paragraphs"] if ".r" in p["id"]]
    rows[0]["text"] += " | " + rows[1]["text"]
    art["paragraphs"].remove(rows[1])
    fires(problems(doc, data, body), "table row s2.2.r1: served text is not its cells joined by ' | '",
          "table row s2.2.r2 is in the body but not served (merged into another unit?)")


def test_a_split_row_fails(fresh):
    doc, data, body = fresh
    art = table_2_2(data)
    row = next(p for p in art["paragraphs"] if p["id"] == "s2.2.r1")
    head, _, tail = row["text"].partition(" | ")
    row["text"] = head
    art["paragraphs"].insert(art["paragraphs"].index(row) + 1, {**row, "id": "s2.2.r1b", "text": tail})
    fires(problems(doc, data, body), "table row s2.2.r1: served text is not its cells joined by ' | '",
          "served markers differ from the source's")


def test_a_dropped_row_fails(fresh):
    doc, data, body = fresh
    del table_2_2(data)["paragraphs"][3]
    fires(problems(doc, data, body), "table row s2.2.r4 is in the body but not served",
          "served markers differ from the source's")


def test_an_altered_cell_and_swapped_cells_fail(fresh):
    doc, data, body = fresh
    row = table_2_2(data)["paragraphs"][3]
    original = row["text"]
    row["text"] = original.replace("European", "Europe")
    fires(problems(doc, data, body), "table row s2.2.r4: served text is not its cells joined by ' | '",
          "text not found in the body")
    row["text"] = " | ".join(reversed(original.split(" | ")))
    fires(problems(doc, data, body), "table row s2.2.r4: served text is not its cells joined by ' | '")


def test_a_changed_or_missing_glossary_entry_fails(fresh):
    doc, data, body = fresh
    data["definitions"][1]["text"] = "something else"
    fires(problems(doc, data, body), "served definitions differ from the definition-table rows in the body")
    data["definitions"].pop()
    fires(problems(doc, data, body), "served definitions differ from the definition-table rows in the body")


def test_a_merged_bullet_pair_fails(fresh):
    doc, data, body = fresh
    para = paragraphs(data)["p59"]
    para["points"][0]["text"] += " " + para["points"][1]["text"]
    del para["points"][1]
    fires(problems(doc, data, body), "served markers differ from the source's", "missing ['p59.2']")


def test_a_heading_the_scheme_does_not_know_fails(built):
    """The heading stays in the PDF in bold; without it in the scheme it would be glued onto paragraph 33."""
    import dataclasses

    doc, data, body = built
    known = dict(doc.scheme.literal_headings)
    known.pop("Distribution strategy of the distributor")
    scheme = dataclasses.replace(doc.scheme, literal_headings=known)
    out = check_guidance_document(body, data, scheme, doc.layout, doc.numbered_paragraphs)
    fires(out, "the PDF's bold/italic lines are not the headings the scheme recognises")


def test_a_title_is_excused_only_where_the_title_is(built):
    """"Guidelines" is the document title on the first body line. The same word on a later line
    is body text, and unserved body text is a finding."""
    import copy

    doc, data, body = built
    moved = copy.copy(body)
    moved.lines = body.lines[:10] + ["Guidelines"] + body.lines[10:]
    moved.table_rows = [r.__class__(**{**r.__dict__, "line": r.line + 1}) for r in body.table_rows]
    fires(problems(doc, data, moved), "body text not served")
    assert body.lines[0] == "Guidelines" and problems(doc, data, body) == []


def test_the_furniture_count_is_compared_with_the_layouts_declaration(built):
    import dataclasses

    doc, data, body = built
    layout = dataclasses.replace(doc.layout, furniture_lines=2)
    out = check_guidance_document(body, data, doc.scheme, layout, doc.numbered_paragraphs)
    fires(out, "header_lines: removed 0 lines of tagged furniture, the layout declares 2")


def test_a_structure_tree_that_disagrees_with_the_text_positions_is_reported(built):
    """If the tree said one row where the positions show two, the extraction records it and the gate fails."""
    doc, data, body = built
    import copy
    broken = copy.copy(body)
    broken.table_problems = ["page 5 table 1: the structure tree has 4 rows here but text positions give 5"]
    fires(problems(doc, data, broken), "table: page 5 table 1: the structure tree has 4 rows")


# --- ingest --------------------------------------------------------------------------

def test_ingest_writes_nothing_unless_the_gate_is_clean(tmp_path):
    ok = ingest_module.write_output(DOC, FIXTURE, tmp_path)
    assert ok["status"] == "ok" and (tmp_path / "esma35-43-3448.json").exists()
    import dataclasses
    broken = dataclasses.replace(DOC, numbered_paragraphs=95)
    bad = ingest_module.write_output(broken, FIXTURE, tmp_path)
    assert bad["status"] == "incomplete" and "pins 95" in bad["error"]
    assert (tmp_path / "esma35-43-3448.json").exists() and bad["kept_existing"] is True  # the previous output is kept


def test_unknown_reference_is_a_result_not_an_exception():
    assert ingest_module.ingest("ESMA35-43-9999")["status"] == "error"
