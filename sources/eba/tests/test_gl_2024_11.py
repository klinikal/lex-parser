"""EBA/GL/2024/11 (Travel Rule Guidelines) against the real PDF.

New in this guideline: a two-line running header, section headings with a trailing dot ("4.2.1."),
unnumbered sub-headings ("Transfer of funds") that repeat inside every section, footnote markers
that share a digit with the text beside them, words wrapped at a hyphen (about a hundred), and
roman sub-points printed both "i)" and "i.". Every expectation was read off the PDF (and its
poppler reading, scripts/diff_guidance_vs_poppler.py), not off the parser's output.
"""

import copy
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative_pdf import _strip_footnote_markers, dehyphenate, extract_body
from sources.eba.documents import DOCUMENTS, resolve
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2024-11.pdf"
DOC = DOCUMENTS["eba-gl-2024-11"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


@pytest.fixture(scope="module")
def paras(built):
    return {p["number"]: p for a in built[0]["articles"] for p in a["paragraphs"] if p["number"]}


def gate(built, **changes):
    data, body = built
    return check_guidance_document(body, data, DOC.scheme, replace(DOC.layout, **changes),
                                   DOC.numbered_paragraphs)


def test_registry_provenance_and_the_repeal_of_the_joint_guidelines(built):
    assert resolve("EBA/GL/2024/11") is DOC
    d = built[0]["document"]
    assert (d["reference"], d["issuer"], d["legal_weight"]) == ("EBA/GL/2024/11", "EBA", "comply_or_explain")
    life = d["lifecycle"]
    assert (life["status"], life["published"], life["applies_from"]) == ("in_force", "2024-07-04", "2024-12-30")
    assert life["supersedes"] == ["JC/GL/2017/16"]  # paragraph 11: repealed with effect from 30 December 2024
    assert d["sha256"] == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def test_the_two_line_header_is_asserted_per_page(built):
    assert built[1].exclusions["header_lines"] == 46 and built[1].exclusions["page_number_lines"] == 23
    assert any(p.startswith("header_lines: removed 46") for p in gate(built, header_lines_per_page=1))
    assert any(p.startswith("header_lines: removed 46") and "expected 69" in p for p in gate(built, header_lines_per_page=3))


def test_the_nine_footnotes_and_their_digit_clashes(built):
    data, body = built
    assert sorted(body.footnotes) == list(range(1, 10))
    assert body.footnotes[4] == "JC/GL/2017/16." and body.footnotes[9] == "EBA/GL/2022/15."
    text = json.dumps(data["articles"], ensure_ascii=False)
    # footnote 3 is the word after "2015/849" on a page that also says "Article 3,"; 4 and 9 are glued
    # to a closing quote and to a digit. None of the three markers may survive in the served text.
    assert "2015/849 3 specifying" not in text and "information’4" not in text and "2015/8499" not in text
    assert "Directive (EU) 2015/849 specifying" in text and "Article 3, point (5)" in text
    # without the reviewed hints each of them fails the run, loudly
    for n in (3, 4, 9):
        hints = tuple(h for h in DOC.layout.footnote_hints if h[0] != n)
        with pytest.raises(ValueError, match=f"footnote {n} marker found"):
            extract_body(FIXTURE, replace(DOC.layout, footnote_hints=hints))


def test_a_marker_that_is_its_own_word_is_removed_only_where_the_hint_says():
    lines = ["of Directive (EU) 2015/849 3 specifying", "Article 3, point (5), 3 times"]
    out, removed = _strip_footnote_markers(lines, 3, "2015/849 3")
    assert removed == 1 and out == ["of Directive (EU) 2015/849 specifying", lines[1]]
    assert _strip_footnote_markers(lines, 3, "2015/849 4")[1] == 0  # the hint must end in the marker
    assert _strip_footnote_markers(lines + [lines[0]], 3, "2015/849 3")[1] == 2  # and be found once


def test_sub_headings_are_text_not_sections_and_every_unit_id_is_unique(built):
    data, _ = built
    ids = [a["id"] for a in data["articles"]]
    assert len(ids) == len(set(ids))
    # a section is a numbered heading; "Transfer of funds" (printed under every one) is served as the text it is
    assert not any("transfer-of-funds" in i for i in ids)
    arts = {a["id"]: a for a in data["articles"]}
    assert arts["s4.2"]["title"] == "Exclusion from the scope of Regulation (EU) 2023/1113 and derogations"
    assert arts["s4.3.1"]["title"] == "Messaging or payment and settlement systems"
    assert arts["s4.4"]["title"].startswith("Information to be transmitted with the transfer")
    assert "Transfer of crypto-assets" in json.dumps(arts["s4.6.3"])  # its words are still served


def test_the_printed_4_5_twice_and_the_missing_4_6_1_are_kept_as_printed(built):
    data, _ = built
    headings = data["extraction"]["headings"]
    firsts = [h.split()[0] for h in headings if h[0] == "4" and h[1] == "."]
    assert firsts.count("4.5.") == 2  # "4.5. Detecting missing information" and "4.5. Obligations ... direct debit"
    assert "4.6.1." not in firsts and "4.6.2." in firsts
    arts = {a["id"]: a for a in data["articles"]}
    # the misprinted section is its own section (not a second s4.5, not folded into 4.5)
    dd = next(a for a in data["articles"] if a["title"].startswith("4.5. Obligations on the payer"))
    assert dd["id"] != "s4.5" and "direct debit" in dd["title"]
    assert [p["number"] for p in dd["paragraphs"] if p["number"]] == ["91", "92", "93", "94"]
    assert arts["s4.5"]["title"].startswith("Detecting missing information")
    # "4.6." runs on into the heading of its first sub-section on one line, whose number the PDF does not print: cut
    # between them (layout.line_splits), the sub-section is its own unnumbered unit and holds paragraphs 52-53
    assert arts["s4.6"]["title"].endswith("of Regulation (EU) 2023/1113") and not arts["s4.6"]["paragraphs"]
    sub = next(a for a in data["articles"] if a["title"].startswith("Risk-based procedures for determining"))
    assert sub["number"] == "" and [p["number"] for p in sub["paragraphs"] if p["number"]] == ["52", "53"]


def _poppler_words(path):
    import re
    import subprocess

    text = subprocess.run(["pdftotext", "-f", "11", "-l", "33", str(path), "-"], capture_output=True, text=True,
                          check=True).stdout
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return re.sub(r"\s+", " ", text)


def test_declared_sections_are_the_pdfs_printed_headings_read_by_poppler():
    import re
    import shutil

    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext not installed")
    text = re.sub(r"[\s-]+", "", _poppler_words(FIXTURE))  # spacing and hyphen placement at wraps are poppler's; the letters are not
    assert len(DOC.declared_sections) == 44
    for h in DOC.declared_sections:
        assert re.sub(r"[\s-]+", "", h) in text, h


def test_the_sections_check_compares_the_declared_headings_and_proves_something(built):
    from common.sections import check_document_sections

    res = check_document_sections(FIXTURE, built[1], DOC.scheme, DOC.layout.first_page, DOC.layout.last_page,
                                  declared=DOC.declared_sections)
    assert res.source == "declared sections" and res.problems == [] and res.compared == 44
    # a heading the declaration has and the parse lacks is reported
    res = check_document_sections(FIXTURE, built[1], DOC.scheme, DOC.layout.first_page, DOC.layout.last_page,
                                  declared=DOC.declared_sections[:20] + ("4.4.9. An invented section",) + DOC.declared_sections[20:])
    assert any("invented section" in p for p in res.problems)


def test_a_sections_check_that_compared_nothing_is_not_proved_and_exits_non_zero():
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    import ingest_guidance as ig
    from common.sections import Sections

    orig = ig.check_document_sections
    ig.check_document_sections = lambda *a, **k: Sections(source="contents", compared=0)
    try:
        c = ig._sections("eba", DOC, FIXTURE, None)
    finally:
        ig.check_document_sections = orig
    assert c.status == ig.NOT_PROVED


def test_wrapped_headings_are_whole_and_kerned_capital_splits_are_repaired(built):
    data, _ = built
    h47 = next(h for h in data["extraction"]["headings"] if h.startswith("4.7. "))
    assert h47 == ("4.7. Repeatedly failing PSPs, CASPs, IPSPs or ICASPs in accordance with Articles 8 (2), "
                   "12 (2), 17 (2) and 21 (2) of Regulation (EU) 2023/1113")
    assert "CA SPs" not in json.dumps(data["articles"]) and "CA SPs" not in " ".join(data["extraction"]["headings"])
    assert any(h.startswith("4.8.4. Transfers above EUR 1 000 and proof of ownership or controllership of a "
                            "self-hosted address") for h in data["extraction"]["headings"])


def test_roman_points_are_nested_in_both_printed_shapes(paras):
    c = next(q for q in paras["47"]["points"] if q["key"] == "c")
    assert [q["key"] for q in c["sub_points"]] == ["i", "ii"] and c["sub_points"][0]["id"] == "p47.c.i"
    # "i)" after "h)" is the next LETTER, not a roman numeral
    assert [q["key"] for q in paras["47"]["points"]][-3:] == ["h", "i", "j"]
    assert [q["key"] for q in next(q for q in paras["75"]["points"] if q["key"] == "c")["sub_points"]] == ["i", "ii", "iii"]


def test_a_word_wrapped_before_a_paragraph_number_does_not_leave_the_number_opening_a_line(paras):
    # "para-" / "graph 37. Without prejudice ...": the number must not open a body line, where it
    # would read as paragraph 37 again
    assert paras["38"]["text"].startswith("The payer’s PSP and originator’s CASP should provide the postal "
                                          "address as specified in paragraph 37. Without prejudice to paragraph 25(a)")
    out, unresolved, applied, auto = dehyphenate(["specified in para-", "graph 37. Without prejudice"], frozenset())
    assert out == ["specified in", "paragraph 37. Without prejudice"] or unresolved


def test_the_definitions_are_served_as_the_end_of_paragraph_9_in_print_order(paras):
    text = paras["9"]["text"]
    assert text.index("Risk Means the impact and likelihood of ML/TF taking place.") < text.index("Risk factors Means variables")
    assert text.endswith("from the payer or originator to the payee or beneficiary.")


def test_every_auto_decided_hyphen_join_is_recorded(built):
    joins = built[0]["extraction"]["wrapped_hyphens"]
    assert ["Reg- ulation", "Regulation", "dropped"] in joins
    mutated = copy.deepcopy(built[0])
    mutated["extraction"]["wrapped_hyphens"] = joins[1:]
    problems = check_guidance_document(built[1], mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any("wrapped-hyphen" in p for p in problems)
