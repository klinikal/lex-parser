"""The payments Approach Document (May 2026, version 8) through the adapter, against the committed PDF.

Real text only. Needs poppler's pdftotext and pdftohtml (CI installs them)."""

from common.licensed_fixtures import require
import collections

from common.invariants import check_guidance_document

PER_CHAPTER = {  # numbered paragraphs per chapter, read off the PDF
    "1": 37, "2": 55, "3": 209, "4": 67, "5": 37, "6": 51, "7": 4, "8": 388, "9": 58, "10": 72,
    "11": 54, "12": 26, "13": 17, "14": 22, "15": 7, "16": 40, "17": 187, "18": 17, "19": 21, "20": 83,
}


def _paras(data):
    return [p for a in data["articles"] for p in a["paragraphs"]]


def _para(data, number):
    return next(p for p in _paras(data) if p["number"] == number)


def test_the_gate_is_clean(parsed):
    body, data, doc = parsed
    assert check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs) == []


def test_every_numbered_paragraph_of_every_chapter_is_served(parsed):
    _, data, _ = parsed
    per = collections.Counter(p["number"].split(".")[0] for p in _paras(data) if p["number"])
    assert dict(per) == PER_CHAPTER
    assert sum(per.values()) == 1452
    # numbering restarts per chapter and runs unbroken inside it
    for chapter, count in PER_CHAPTER.items():
        assert [p["number"] for p in _paras(data) if p["number"].startswith(chapter + ".")] == [
            f"{chapter}.{n}" for n in range(1, count + 1)
        ]


def test_all_twenty_chapters_and_the_preface_are_headings_in_order(parsed):
    body, data, _ = parsed
    top = [body.lines[i] for i, level in sorted(body.heading_levels.items()) if level == 1]
    assert top[0] == "Preface"
    assert [t.split(" ", 1)[0] for t in top[1:]] == [str(n) for n in range(1, 21)]
    assert top[1] == "1 Introduction" and top[10] == "10 Safeguarding" and top[20] == "20 Authentication"
    # every printed heading is kept, verbatim, in extraction.headings
    assert all(t in data["extraction"]["headings"] for t in top)
    # An article is the lowest heading that has paragraphs; a chapter whose first
    # line is a sub-heading has no article of its own. Chapter 1 has (1.1, 1.2).
    chapter1 = next(a for a in data["articles"] if a["number"] == "1")
    assert (chapter1["type"], chapter1["label"], chapter1["title"]) == ("chapter", "Chapter 1", "Introduction")
    assert [p["number"] for p in chapter1["paragraphs"]] == ["1.1", "1.2"]
    assert data["articles"][0]["label"] == "Preface" and data["articles"][0]["number"] == ""


def test_labels_are_the_printed_citation(parsed):
    _, data, _ = parsed
    p = _para(data, "8.98")
    assert (p["id"], p["label"]) == ("p8.98", "paragraph 8.98")
    pt = next(x for x in _para(data, "5.32")["points"] if x["key"] == "b")
    assert pt["label"] == "paragraph 5.32(b)" and pt["id"] == "p5.32.b"
    assert [x["key"] for x in _para(data, "11.41")["points"]] == ["i", "ii"]


def test_a_sub_heading_is_not_glued_onto_the_paragraph_before_it(parsed):
    # "The Handbook" is a bold line at paragraph indent, between 1.3 and 1.4:
    # to a regex it is text. The font says it is a heading.
    _, data, _ = parsed
    assert _para(data, "1.3")["text"].endswith("with both the PSRs 2017 and the EMRs.")
    assert _para(data, "1.4")["text"].startswith("The Handbook – Relevant to both payment services")
    handbook = next(a for a in data["articles"] if a["title"] == "The Handbook")
    assert [p["number"] for p in handbook["paragraphs"]] == ["1.4"]


def test_a_paragraph_number_and_its_text_are_one_unit(parsed):
    # poppler prints "1.3", "1.4" together and then both texts; each number
    # must still own ITS text
    _, data, _ = parsed
    assert _para(data, "1.3")["text"].startswith("The regime is set out in the PSRs 2017 and EMRs.")
    assert _para(data, "1.2")["text"].startswith("We use a number of similar terms")


def test_bullets_stay_in_their_paragraph_and_keep_their_order(parsed):
    _, data, _ = parsed
    text = _para(data, "1.4")["text"]
    assert "• our Principles for Businesses, these set out in high-level terms" in text
    assert text.index("• our Principles") < text.index("• our ongoing fees") < text.index("• rules about communications")


def test_footnotes_are_removed_from_the_text_and_kept_apart(parsed):
    body, data, _ = parsed
    assert len(body.footnotes) == 36 and body.exclusions["footnote_markers"] == 36
    assert data["footnotes"]["17"] == (
        "Regulation 15 modifies the requirements set out in regulation 8 to reflect the conditions "
        "for authorisation applicable to small EMIs set out in regulation 13."
    )
    text = _para(data, "4.67")["text"]
    assert "(as applied by regulation 15 of the EMRs) it must, within 30 days" in text  # no stray "17"
    assert "Regulation 15 modifies" not in text


def test_the_source_s_own_typo_is_kept_not_corrected(parsed):
    # The PDF prints "CA-RTS" for "SCA-RTS" at the start of 17.174. Both engines read it so.
    _, data, _ = parsed
    assert _para(data, "17.174")["text"].startswith("CA-RTS Article 33(3) requires ASPSPs")


def test_a_table_cell_that_looks_like_a_marker_is_text(parsed):
    # chapter 9's capital-resources chart prints "(a) Capital instruments ..." at
    # table indent. It must not become point (a) of a paragraph.
    _, data, _ = parsed
    chart = next(p for p in _paras(data) if p["text"].startswith("CET1 (Common Equity Tier 1) Items"))
    assert "(a) Capital instruments (e.g. ordinary shares)" in chart["text"] and not chart["points"]


def test_the_document_block(parsed):
    _, data, _ = parsed
    d = data["document"]
    assert (d["issuer"], d["reference"], d["doc_type"], d["legal_weight"]) == (
        "FCA", "Payment Services and Electronic Money – Our Approach", "finalised_guidance", "non_binding_guidance")
    assert d["version"] == "May 2026 (version 8)" and d["lifecycle"]["supersedes"] == ["Approach Document version 7 (March 2026)"]
    assert d["licence"]["redistribution"] == "forbidden" and "responsible" in d["licence"]["storage_basis"]
    assert data["extraction"]["region"]["first_page"] == 3 and data["extraction"]["region"]["last_page"] == 277
    assert any("Figure 1" in x or "Annexes 1-5" in x for x in data["extraction"]["region"]["not_modelled"])


def test_the_running_head_is_removed_by_position_whatever_its_label_says(parsed):
    # p277 carries the head "... Annex 1": the label of the section that FOLLOWS the
    # region. A pattern for "Preface|Chapter N" missed it and left "Annex 1" at the end of 20.82.
    from sources.fca_guidance.extract import read_pages
    from sources.fca_guidance.tests.conftest import FIXTURE

    body, data, doc = parsed
    last = _para(data, "20.82")["text"]
    assert not last.endswith("Annex 1") and "Annex 1" not in last
    # and on EVERY page: no line in the band above the body survives into the text
    pages = read_pages(FIXTURE, doc.layout.first_page, doc.layout.last_page)
    by_page = {}
    for line, page in zip(body.lines, body.pages):
        by_page.setdefault(page, []).append(line)
    leaked = []
    for offset, (_, _, lines) in enumerate(pages):
        page = doc.layout.first_page + offset
        head = [ln.text for ln in lines if ln.y1 < doc.layout.header_band]
        assert len(head) == 2 and set(head) <= set(body.furniture[page]), (page, head)
        # (a page-3 body line "Preface" is the Preface's own heading, not the head's label)
        leaked += [(page, t) for t in head if t in by_page[page] and t != "Preface"]
    assert leaked == []


def test_a_page_whose_head_lacks_the_declared_title_fails_the_run():
    from dataclasses import replace

    import pytest

    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests.conftest import FIXTURE

    require(FIXTURE)
    doc = DOCUMENTS["fca-payments-approach"]
    wrong = replace(doc.layout, last_page=4, header_patterns=("Some Other Title",))
    with pytest.raises(ValueError, match="running head has no line matching"):
        extract_body(FIXTURE, wrong)
