"""CP26/38 (Financial Crime Guide updates, October 2026): chapters 1-3."""

import collections
import re
import subprocess

import pypdf

from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import CP_FIXTURE


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_a_document_with_no_running_head_declares_it(cp):
    body, data, doc = cp
    assert doc.layout.has_running_head is False and body.exclusions["header_lines"] == 0
    assert body.exclusions["page_number_lines"] == 12  # one per page, pp 3-14
    from dataclasses import replace

    wrong = replace(doc.layout, has_running_head=True)
    problems = check_guidance_document(body, data, doc.scheme, wrong, doc.numbered_paragraphs)
    assert any("header_lines: removed 0, expected one per page (12)" in x for x in problems), problems


def test_citation_labels_and_text(cp):
    _, data, _ = cp
    p = _paras(data)["1.16"]
    assert (p["id"], p["label"]) == ("p1.16", "paragraph 1.16")
    assert "by 24 December 2026." in p["text"] and "specific questions for feedback are in Annex 1." in p["text"]


def test_the_questions_are_kept_as_text_in_their_chapter(cp):
    # "Question N" is not a node (see the README); its words are served in the paragraph it follows
    _, data, _ = cp
    q1 = _paras(data)["2.6"]["text"]
    assert "Question 1:" in q1 and "investment fraud was increasing" in q1
    assert any("Question 2:" in p["text"] and "Do you agree with the suggested drafting" in p["text"] for p in _paras(data).values())


def test_headings_and_paragraph_numbers_match_the_pdf_itself(cp):
    body, data, doc = cp
    reader = pypdf.PdfReader(str(CP_FIXTURE))
    pg = {p.indirect_reference.idnum: i + 1 for i, p in enumerate(reader.pages)}
    tags = collections.Counter()

    def walk(node, page=None):
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid, page)
            return
        if not isinstance(node, pypdf.generic.DictionaryObject):
            return
        if "/Pg" in node:
            page = pg.get(getattr(node.raw_get("/Pg"), "idnum", None), page)
        name = str(node.get("/S", ""))
        if 3 <= (page or 0) <= 14 and "Heading" in name:
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"], page)

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    levels = collections.Counter(body.heading_levels.values())
    assert (levels[1], levels[3], levels[4]) == (3, 12, 3)
    assert tags["/FCA_Heading_1__chapter_title_"] == 3 and tags["/FCA_Heading_2"] == 12 and tags["/FCA_Heading_3"] == 3
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "14", str(CP_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    printed = {m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s+\S", ln))}
    assert printed == set(_paras(data))


def test_no_footnotes_is_declared_and_a_stray_superscript_fails_the_run(cp):
    from dataclasses import replace

    import pytest

    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests.conftest import FIXTURE

    body, data, doc = cp
    assert doc.layout.footnote_count == 0 and body.footnotes == {}
    # the Approach Document p70 has footnote 17: read as a no-footnote document the run fails
    fg = DOCUMENTS["fca-payments-approach"]
    with pytest.raises(ValueError, match="footnote"):
        extract_body(FIXTURE, replace(fg.layout, first_page=70, last_page=70, footnote_first=1, footnote_count=0))
    # and the gate fails a document whose layout says none but whose extraction found some
    forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                        footnotes={1: "a note"}, heading_levels=body.heading_levels, no_marker_lines=body.no_marker_lines)
    problems = check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("declares no footnotes but the extraction found some" in x for x in problems), problems


def test_a_head_like_line_on_a_page_fails_a_headless_layout(cp, monkeypatch):
    """has_running_head=False is asserted, not just assumed: inject a head-like line into the band above the
    body of one page and the extraction refuses; and a body that recorded such furniture fails the gate."""
    import pytest

    from sources.fca_guidance import extract as E

    body, data, doc = cp
    real = E.read_pages

    def with_head(pdf, first, last):
        pages = real(pdf, first, last)
        width, height, lines = pages[2]
        lines.append(E.Line([E.Word(135.0, 29.0, 478.0, 44.0, "CP26/38"), E.Word(480.0, 29.0, 520.0, 44.0, "Chapter")]))
        return pages

    monkeypatch.setattr(E, "read_pages", with_head)
    with pytest.raises(ValueError, match=r"page 5: a line in the header band .* declares no running head"):
        E.extract_body(CP_FIXTURE, doc.layout)
    monkeypatch.undo()

    forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                        footnotes=body.footnotes, heading_levels=body.heading_levels,
                        no_marker_lines=body.no_marker_lines, furniture={**body.furniture, 5: ["CP26/38 Chapter", "5"]})
    problems = check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("page 5: furniture ['CP26/38 Chapter'] is not a page number" in x for x in problems), problems


def test_a_consultation_paper_is_a_proposal_and_never_guidance_in_force(cp, tmp_path, monkeypatch):
    import json

    from gateway import verbs
    from gateway.adapters import guidance
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build
    from sources.fca_guidance.tests.conftest import FIXTURE

    _, data, doc = cp
    d = data["document"]
    assert d["legal_weight"] == "proposal" and d["doc_type"] == "consultation_paper"
    assert d["lifecycle"]["status"] == "consultation_open" and d["lifecycle"]["responses_close"] == "2026-12-24"
    # the landing page, not the PDF, gives the day: "First published: 23/10/2026"
    assert d["lifecycle"]["published"] == "2026-10-23" and d["lifecycle"]["published_precision"] == "day"
    assert d["lifecycle"]["published_source"] == d["landing_url"]
    # legal weight follows the document type: guidance stays guidance, and carries no closing date
    fg, _ = build(FIXTURE, DOCUMENTS["fca-payments-approach"])
    assert fg["document"]["legal_weight"] == "non_binding_guidance" and "responses_close" not in fg["document"]["lifecycle"]
    assert fg["document"]["lifecycle"]["published_precision"] == "month" and "published_source" not in fg["document"]["lifecycle"]
    # the gateway passes all of it through, on get and on search
    out = tmp_path / "fca"
    out.mkdir()
    (out / "fca-cp26-38.json").write_text(json.dumps(data), encoding="utf-8")
    (out / "fca-payments-approach.json").write_text(json.dumps(fg), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    cp_unit = verbs.get("CP26/38, paragraph 2.6")["provisions"][0]
    assert (cp_unit["legal_weight"], cp_unit["lifecycle_status"], cp_unit["responses_close"]) == (
        "proposal", "consultation_open", "2026-12-24")
    fg_unit = verbs.get("fca-payments-approach, paragraph 8.12")["provisions"][0]
    assert (fg_unit["legal_weight"], fg_unit["lifecycle_status"], fg_unit["responses_close"]) == (
        "non_binding_guidance", "in_force", None)
    hits = verbs.search(["Firm Checker"], source="guidance")["provisions"]
    assert hits and all(h["legal_weight"] == "proposal" and h["lifecycle_status"] == "consultation_open"
                        and h["responses_close"] == "2026-12-24" for h in hits if h["document_id"] == "fca-cp26-38")
    # a consultation never reports as guidance in force anywhere it is served
    every = verbs.get("CP26/38", limit=0)["provisions"]
    assert every and {(p["legal_weight"], p["lifecycle_status"]) for p in every} == {("proposal", "consultation_open")}


def test_a_chapter_with_no_body_before_its_first_sub_heading_is_still_served(cp, tmp_path, monkeypatch):
    """"Chapter 2 Proposed changes" is followed at once by "Fraud": it holds no paragraph. It was dropped
    from everything but the headings list, the gate clean. It is now a title unit, as chapters 1 and 3 are."""
    import copy
    import json

    from gateway import verbs
    from gateway.adapters import guidance

    body, data, doc = cp
    assert doc.scheme.title_unit_levels == (1,)
    chapters = {a["number"]: a for a in data["articles"] if a["type"] == "chapter"}
    assert set(chapters) == {"1", "2", "3"}
    two = chapters["2"]
    assert (two["id"], two["label"], two["title"], two["paragraphs"]) == ("s2", "Chapter 2", "Proposed changes", [])
    # the gateway serves it as a unit with its words
    out = tmp_path / "fca"
    out.mkdir()
    (out / "fca-cp26-38.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    units = verbs.get("CP26/38", limit=0)["provisions"]
    title = next(u for u in units if u["id"] == "s2-title")
    assert (title["label"], title["text"]) == ("Chapter 2", "Proposed changes")
    # and the gate fails the output if that article is removed again, or its words altered
    gone = copy.deepcopy(data)
    gone["articles"] = [a for a in gone["articles"] if a["id"] != "s2"]
    problems = check_guidance_document(body, gone, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("s2" in x and "missing" in x for x in problems), problems
    changed = copy.deepcopy(data)
    next(a for a in changed["articles"] if a["id"] == "s2")["title"] = "Proposed change"
    assert any("is not the printed heading" in x for x in check_guidance_document(body, changed, doc.scheme, doc.layout, 48))


def test_every_heading_of_every_declared_level_is_served_whatever_the_document():
    """The rule is the scheme's, not CP26/38's: declare a level and a heading of it with no body still
    opens an article; leave it undeclared and the old behaviour stands."""
    from dataclasses import replace

    from common.narrative import HeadingRule, NumberingScheme, split
    from common.narrative_pdf import NarrativeBody

    scheme = NumberingScheme(noun="paragraph",
                             headings=(HeadingRule(1, r"Part (?P<number>\d+) (?P<title>.+)", noun="Part"),),
                             literal_headings={"Sub": 2}, paragraph=r"(?P<number>(?P<n>\d+))\.")
    lines = ["Part 1 One", "Sub", "1. text", "Part 2 Two", "Sub", "2. more", "Part 3 Three"]
    body = NarrativeBody(lines=lines, exclusions={}, word_repairs=[])
    plain = split(body, scheme)
    assert [a.label for a in plain.articles] == ["Sub", "Sub"]  # parts 1-3 are served nowhere
    served = split(body, replace(scheme, title_unit_levels=(1,)))
    assert [a.label for a in served.articles] == ["Part 1", "Sub", "Part 2", "Sub", "Part 3"]
    assert served.heading_levels == [1, 2, 1, 2, 1]
