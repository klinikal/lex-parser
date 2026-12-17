"""EBA/GL/2024/14 and EBA/GL/2024/15 (restrictive measures): two guidelines in one Final Report.

New here: two guidelines read from ONE PDF (each with its own page range), a chapter whose paragraph
numbers restart at 1 and holds numbered sections ("4.1", "4.1.1", "4.1.3.1"), a list printed in the
same marker style as the list it sits in (paragraph 17(a) of 2024/15), "(i)" and "i)" and "i." roman
lists, the "▪" bullet that pypdf keeps, and a footnote marker whose digit is also a section number
("Regulation (EU) 2022/25544." beside "Section 4.2.2"). Expectations were read off the PDF and its
poppler reading, not off the parser's output.
"""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative_pdf import extract_body
from sources.eba.documents import DOCUMENTS, resolve
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2024-14-15.pdf"
D14, D15 = DOCUMENTS["eba-gl-2024-14"], DOCUMENTS["eba-gl-2024-15"]


@pytest.fixture(scope="module")
def b14():
    return build(FIXTURE, D14)


@pytest.fixture(scope="module")
def b15():
    return build(FIXTURE, D15)


def paras(built):
    return {(a["id"], p["number"] or p["id"]): p for a in built[0]["articles"] for p in a["paragraphs"]}


def chapter4(built):
    return {p["number"]: p for a in built[0]["articles"] for p in a["paragraphs"]
            if p["id"].startswith("chapter-4.") and p["number"]}


def nodes(node):
    for q in (node.get("points") or []) + (node.get("sub_points") or []):
        yield q
        yield from nodes(q)


def test_one_pdf_two_documents_each_with_its_own_provenance(b14, b15):
    assert resolve("EBA/GL/2024/14") is D14 and resolve("EBA/GL/2024/15") is D15
    sha = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    for built, ref in ((b14, "EBA/GL/2024/14"), (b15, "EBA/GL/2024/15")):
        d = built[0]["document"]
        assert (d["reference"], d["issuer"], d["sha256"]) == (ref, "EBA", sha)
        assert (d["lifecycle"]["status"], d["lifecycle"]["applies_from"]) == ("in_force", "2025-12-30")
    assert (D14.layout.first_page, D14.layout.last_page) == (10, 21)
    assert (D15.layout.first_page, D15.layout.last_page) == (28, 42)
    # each guideline's own notification reference is in ITS body and not the other's
    t14, t15 = (json.dumps(b[0]["articles"], ensure_ascii=False) for b in (b14, b15))
    assert "‘EBA/GL/2024/14’" in t14 and "‘EBA/GL/2024/15’" not in t14
    assert "‘EBA/GL/2024/15’" in t15 and "‘EBA/GL/2024/14’" not in t15


def test_chapter_4_restarts_at_1_and_chapters_1_to_3_run_1_to_8(b14, b15):
    for built, last in ((b14, 33), (b15, 57)):
        nums = [p["number"] for a in built[0]["articles"] for p in a["paragraphs"] if p["number"]]
        assert nums[:8] == [str(i) for i in range(1, 9)]
        assert nums[8:] == [str(i) for i in range(1, last + 1)]
        ids = [p["id"] for a in built[0]["articles"] for p in a["paragraphs"]]
        assert len(ids) == len(set(ids))
    assert chapter4(b14)["3"]["label"] == "Chapter 4, paragraph 3"
    assert chapter4(b14)["3"]["text"].startswith("Financial institutions should put in place a governance framework")


def test_numbered_sections_nest_four_deep_and_sit_under_chapter_4(b14, b15):
    arts = {a["id"]: a for a in b14[0]["articles"]}
    assert arts["s4.1.3.1"]["title"] == "Appointing the senior staff member"
    assert [p["number"] for p in arts["s4.1.3.1"]["paragraphs"]][:3] == ["13", "14", "15"]
    assert arts["s4.1.3.2"]["title"] == "The role of the senior staff member"
    assert "4.1.3.1" not in " ".join(h for h in b14[0]["extraction"]["headings"] if h.startswith("4.1.3 "))
    arts15 = {a["id"]: a for a in b15[0]["articles"]}
    assert [p["number"] for p in arts15["s4.2.2"]["paragraphs"]][:2] == ["33", "34"]
    assert arts15["s4.3.4"]["title"] == "Procedures for exemptions or when restrictive measures are lifted"


def test_bullets_and_three_levels_of_list_are_points(b14, b15):
    p23 = chapter4(b14)["23"]
    e = next(q for q in p23["points"] if q["key"] == "e")
    assert [q["key"] for q in e["sub_points"]] == ["a", "b", "c", "d"]  # "a)" to "d)" under "e."
    assert [q["key"] for q in e["sub_points"][1]["sub_points"]] == ["i", "ii", "iii"]
    # paragraph 19(c): "i) ... v)" roman points, the third of which carries five "▪" bullets
    c = next(q for q in chapter4(b14)["19"]["points"] if q["key"] == "c")
    assert [q["key"] for q in c["sub_points"]][:5] == ["i", "ii", "iii", "iv", "v"]
    bullets = c["sub_points"][2]["sub_points"]
    assert [q["label"][-8:] for q in bullets] == [f"bullet {i}" for i in range(1, 6)] and all(q["text"] for q in bullets)


def test_a_list_nested_in_a_list_of_the_same_style_is_attributed_to_the_right_item(b15):
    p17 = chapter4(b15)["17"]
    a, b, c = p17["points"]
    assert (a["key"], b["key"], c["key"]) == ("a", "b", "c")
    assert [q["key"] for q in a["sub_points"]] == ["a", "b"]
    assert a["sub_points"][0]["text"].startswith("the first name and surname")
    assert a["sub_points"][1]["text"] == "date of birth."
    assert b["text"].startswith("in the case of a legal person") and not b["sub_points"]
    assert a["sub_points"][1]["id"] == "chapter-4.p17.a.b"


def test_a_footnote_digit_that_is_also_a_section_number_is_removed_only_where_hinted(b15):
    data, body = b15
    text = json.dumps(data["articles"], ensure_ascii=False)
    assert "Section 4.2.2 of these guidelines" in text  # not "Section.2.2"
    assert "Regulation (EU) 2022/2554." in text and "2022/25544" not in text
    assert sorted(body.footnotes) == list(range(1, 11))
    # without the hint nothing fails: the first shape that matches ONCE removes the digit of "4.2.2"
    # instead. Only the second engine sees it (the shared committed-sequence check in common/tests), which is why the hint exists.
    unhinted = extract_body(FIXTURE, replace(D15.layout, footnote_hints=()))
    assert "Section 4.2.2 of these guidelines" not in " ".join(unhinted.lines)


def test_a_word_wrapped_inside_brackets_is_joined(b15):
    text = json.dumps(b15[0]["articles"], ensure_ascii=False)
    assert "(whitelisting)" in text and "whitelist-" not in text


def test_the_two_line_header_is_asserted_for_both(b14, b15):
    for built, doc in ((b14, D14), (b15, D15)):
        problems = check_guidance_document(built[1], built[0], doc.scheme,
                                           replace(doc.layout, header_lines_per_page=1), doc.numbered_paragraphs)
        assert any(p.startswith("header_lines: removed") for p in problems)


def test_without_the_nested_rule_the_inner_list_is_a_gate_failure(b15):
    """The nested list is declared, not guessed: drop the declaration and the gate refuses the document."""
    data, body = b15
    flat = replace(D15.scheme, points=tuple(r for r in D15.scheme.points if r.kind != "alpha_dot_nested"))
    problems = check_guidance_document(body, data, flat, D15.layout, D15.numbered_paragraphs)
    assert problems  # the served tree no longer matches what the body yields under that scheme


@pytest.mark.parametrize("slug", ["eba-gl-2024-14", "eba-gl-2024-15"])
def test_declared_sections_are_the_pdfs_printed_headings_read_by_poppler(slug):
    """The report's contents page lists only its chapters, so each document declares its printed headings; poppler,
    a second engine, must find every one in the pages of that document's body."""
    import re
    import shutil
    import subprocess

    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext not installed")
    doc = DOCUMENTS[slug]
    pdf = FIXTURE
    text = subprocess.run(["pdftotext", "-f", str(doc.layout.first_page), "-l", str(doc.layout.last_page), str(pdf), "-"],
                          capture_output=True, text=True, check=True).stdout
    text = re.sub(r"[\s-]+", "", text)  # spacing and hyphen placement at wraps are poppler's; the letters are not
    assert doc.declared_sections
    for h in doc.declared_sections:
        assert re.sub(r"[\s-]+", "", h) in text, h
