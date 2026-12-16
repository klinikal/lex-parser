"""JMLSG Part III (specialist guidance) through the real adapter, the gate, and readers that did not write it."""

import collections
import copy
import re
import subprocess

import pypdf

from common.invariants import check_guidance_document
from sources.jmlsg.order_check import page_texts
from sources.jmlsg.tests.conftest import FIXTURE_3

LAST = {"1": "1.39", "3": "3.4", "4": "4.117", "5": "5.52"}
FLAT = set(range(15, 17)) | set(range(21, 45)) | set(range(63, 72))


def _paragraphs(data):
    return [(a, p) for a in data["articles"] for p in a["paragraphs"]]


def _numbers(data):
    return [p["number"] for _, p in _paragraphs(data) if p["number"]]


def test_top_level_sections_are_the_contents_pages(parsed_3):
    """The PDF has no outline: the contents page (p2) is the independent list. It lists 1, [2 deleted], 3, 4, 5."""
    body, data, _ = parsed_3
    contents = [ln for ln, pg in zip(body.lines, body.pages) if pg == 2 and re.match(r"^[1-5]\.\*? ", ln)]
    assert [re.sub(r"^(\d)\.\*? ", r"\1 ", ln) for ln in contents if "DELETED" not in ln] == [
        "1 Transparency in electronic payments (Wire transfers)", "3 Equivalent markets",
        "4 Compliance with the UK financial sanctions regime", "5 Directions under the Counter-Terrorism Act 2008, Schedule 7"]
    assert any("DELETED" in ln and ln.startswith("2.") for ln in contents)  # section 2 is printed only as a deleted placeholder
    sections = [(a["number"], a["title"]) for a in data["articles"] if a["label"].startswith("Section ")]
    assert [n for n, _ in sections] == ["1", "3", "4", "5"]
    assert [f"{n} {t}" for n, t in sections] == [re.sub(r"^(\d)\.\*? ", r"\1 ", c) for c in contents if "DELETED" not in c]
    assert sections[1][1] == "Equivalent markets"
    assert [a["label"] for a in data["articles"] if a["type"] == "annex"] == [
        "Annex 1-I", "Annex 3-I", "Annex 3-II", "Annex 4-I", "Annex 4-II", "Annex 4-III", "Annex 4-IV"]
    ids = [a["id"] for a in data["articles"]]
    assert len(ids) == len(set(ids))


def test_paragraph_numbers_end_where_the_pdf_ends(parsed_3):
    _, data, _ = parsed_3
    nums = _numbers(data)
    assert len(nums) == 212 and len(nums) == len(set(nums))
    last = {}
    for n in nums:
        last[n.split(".")[0]] = n
    assert last == LAST
    # 3.1 to 3.4 are the numbered headings of section 3; their text follows each
    assert [n for n in nums if n.startswith("3.")] == ["3.1", "3.2", "3.3", "3.4"]


def test_every_number_a_row_starts_with_is_served_a_second_reader(parsed_3):
    _, data, _ = parsed_3
    served = set(_numbers(data))
    seen = set()
    row = re.compile(r"^\s{0,12}(\d\.\d{1,3})\.?(?:\s+\S|\s*$)")
    margin = re.compile(r"(?:^|\s)(5\.\d{1,3})\s+[A-Z“]")  # section 5 has a column of legal sources before the number
    for page in range(2, 80):
        if page in FLAT:
            continue
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(FIXTURE_3), "-"],
                              capture_output=True, text=True, check=True).stdout
        for line in text.splitlines():
            m = row.match(line) or (margin.search(line) if page >= 72 else None)
            if m:
                seen.add(m[1])
    assert seen == served


def test_a_number_printed_twice_is_one_paragraph(parsed_3):
    """The PDF prints "5.51." (An offence may be committed...) and then "5.51" again (No offence is committed...):
    the second stays in the text of the first, printed number and all."""
    _, data, _ = parsed_3
    text = {p["number"]: p["text"] for _, p in _paragraphs(data) if p["number"]}
    assert text["5.51"].startswith("An offence may be committed by a UK person")
    assert "5.51 No offence is committed if the person took all reasonable steps" in text["5.51"]
    assert text["5.52"] and "5.52" in text


def test_margin_column_footnotes_and_page_numbers(parsed_3):
    body, data, _ = parsed_3
    assert data["margin_notes"]["5.2"] == ["CTA Sch 7, para 9(4)"]
    assert {n.split(".")[0] for n in data["margin_notes"]} == {"5"} and not body.margin_orphans
    assert len(data["footnotes"]) == 7 and data["extraction"]["excluded"]["footnote_markers"] == 7
    assert data["extraction"]["excluded"]["page_number_lines"] == 78  # every page from 2 to 79
    assert sorted(v["page"] for v in data["footnote_numbers"].values()) == [13, 18, 47, 54, 54, 55, 69]


def test_lifecycle_in_force_under_review_and_the_pdfs_own_approval_words(parsed_3):
    _, data, _ = parsed_3
    doc = data["document"]
    life = doc["lifecycle"]
    assert doc["legal_weight"] == "industry_guidance"
    assert life["status"] == "in_force" and "under review" in life["under_review"] and "replace" in life["under_review"]
    assert life["published"] == "2020-06-01" and "updated" not in life
    # read from the PDF, not inferred: the Part's own page says section 3 lacks the approval the rest carries
    assert life["hmt_approval"] == "stated_with_exclusions" and life["hmt_approval_excludes"] == ["Section 3: Equivalent markets"]
    texts = [s["text"] for s in life["hmt_approval_statements"]]
    assert any(t.startswith("Section 3 of the the guidance in this Part therefore does not carry the same Ministerial approval "
                            "as the other guidance in this Part, and in Parts I and II.") for t in texts)
    assert any("Although it is not formal guidance that has been given Ministerial approval" in t for t in texts)
    assert {s["page"] for s in life["hmt_approval_statements"]} == {2, 17}
    assert doc["acquisition"].startswith("downloaded manually by the repo owner, 2026-11-22")
    assert doc["licence"]["redistribution"] == "forbidden" and "responsible" in doc["licence"]["storage_basis"]
    assert doc["sha256"] == "12d41b3a1ac4621ada8de144bb39cf34f3a8bce2674daf6864881d7bad06c5df"


# --- mutations ---------------------------------------------------------------------------------------------

def _mutated(parsed_3, fn):
    body, data, doc = parsed_3
    data = copy.deepcopy(data)
    fn(data)
    return check_guidance_document(body, data, doc.scheme, None, doc.numbered_paragraphs)


def _para(data, number):
    return next(p for _, p in _paragraphs(data) if p["number"] == number)


# --- readers that did not write it -------------------------------------------------------------------------

def test_pypdf_has_every_letter_and_digit_the_body_has_and_the_rest_is_declared_extras(parsed_3):
    mine, extras = page_texts(parsed_3[0])
    reader = pypdf.PdfReader(str(FIXTURE_3))
    for page in range(2, 80):
        theirs = collections.Counter(_norm(reader.pages[page - 1].extract_text()))
        ours = collections.Counter(mine[page])
        assert not (ours - theirs), f"page {page}: letters in the body that pypdf does not have: {ours - theirs}"
        rest = (theirs - ours) - extras[page]
        assert all(c.isdigit() for c in rest), f"page {page}: unexplained {dict(rest)}"


def _norm(text):
    from sources.jmlsg.order_check import norm
    return norm(text)


def test_no_footnote_text_is_left_in_the_body(parsed_3):
    body = parsed_3[0]
    for n, text in body.footnotes.items():
        page_lines = " ".join(ln for ln, pg in zip(body.lines, body.pages) if pg == body.footnote_pages[n])
        assert " ".join(text.split()) not in page_lines


def test_ingest_writes_after_the_gate_and_the_gateway_serves_it(tmp_path, monkeypatch):
    from dataclasses import replace
    from gateway.adapters import guidance
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.ingest import write_output

    out = tmp_path / "guidance" / "jmlsg"
    result = write_output(DOCUMENTS["jmlsg-part-3"], FIXTURE_3, out, "2026-11-22T00:00:00Z")
    assert result["status"] == "ok", result
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path / "guidance")
    assert guidance.resolve("JMLSG Part III, paragraph 4.117") == ("jmlsg-part-3", "paragraph 4.117")
    units = {u["label"]: u for u in guidance.provisions("jmlsg-part-3")}
    assert units["paragraph 5.2"]["issuer"] == "JMLSG" and "paragraph 1.39" in units and "Annex 3-II" in units
    bad = write_output(replace(DOCUMENTS["jmlsg-part-3"], numbered_paragraphs=211), FIXTURE_3, tmp_path / "x")
    assert bad["status"] == "incomplete" and not list((tmp_path / "x").glob("*.json"))


def test_sections_are_proved_against_the_contents_page_read_independently(parsed_3):
    """The PDF has no outline and its contents lines carry no page numbers, so the ingest check cannot read it
    (NOT PROVED). The list is DECLARED here, read straight from page 2 with pypdf (not the adapter's extraction),
    and the parse's numbered sections must equal it exactly, in order, titles included."""
    _, data, _ = parsed_3
    page2 = " ".join((pypdf.PdfReader(str(FIXTURE_3)).pages[1].extract_text() or "").split())
    contents = page2.split("CONTENTS", 1)[1].split("*This section does not carry", 1)[0]
    entries = re.findall(r"(\d)\.(\*?)\s+(.+?)(?=\s+\d\.\*?\s|$)", contents)
    declared = [(n, star == "*", t.strip()) for n, star, t in entries]
    assert [n for n, _, _ in declared] == ["1", "2", "3", "4", "5"]
    assert [n for n, star, _ in declared if star] == ["3"]  # section 3 is the one without HM Treasury approval
    assert "DELETED" in declared[1][2]  # section 2 is printed only as a deleted placeholder
    expected = [(n, t) for n, _, t in declared if n != "2"]
    parsed = [(a["number"], a["title"]) for a in data["articles"] if a["label"].startswith("Section ")]
    assert parsed == expected


def test_only_real_headings_are_top_level_sections(parsed_3):
    """Italic prose that runs over several rows ('... reflects their input.', 'advice.') is body text of the
    unit before it, never a section of its own."""
    _, data, _ = parsed_3
    titles = [a["title"] for a in data["articles"]]
    assert len(data["articles"]) == 96  # 91 with paragraphs + 5 level-2 headings served as title units (title_unit_levels)
    for t in titles:
        assert len(t.split()) <= 20, t
        assert not t[:1].islower(), t
    for fragment in ("regulated markets, to determine", "where such a presumption", "processes which firms have to adopt",
                     "advice.", "guide to financial sanctions"):
        assert not any(t.startswith(fragment) for t in titles), fragment
    # the words are not lost, they sit in the body of the unit before
    body_text = " ".join(" ".join(p["text"] for a in data["articles"] for p in a["paragraphs"]).split())
    for fragment in ("reflects their input.", "legal advice.", "guide to financial sanctions, available at:"):
        assert fragment in body_text, fragment
