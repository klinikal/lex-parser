"""JMLSG Part II (sectoral guidance) through the real adapter, the gate, and readers that did not write it."""

import collections
import copy
import re
import subprocess

import pypdf

from common.invariants import check_guidance_document
from sources.jmlsg.tests.conftest import FIXTURE_2
from sources.jmlsg.tests.test_part_1 import _norm, _page_texts

SECTORS = ["1", "1A", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "10", "11", "11A", "12", "13", "14", "15", "16",
           "17", "18", "19", "20", "21", "22"]
# the last paragraph of each sector, read off the PDF (the contents page lists sectors only, no paragraph ranges)
LAST = {"1": "1.50", "1A": "1A.45", "2": "2.36", "3": "3.75", "4": "4.49", "5": "5.26", "6": "6.29", "7": "7.57",
        "7A": "7A.23", "8": "8.40", "9": "9.40", "10": "10.13", "11": "11.19", "11A": "11A.31", "12": "12.15",
        "13": "13.84", "14": "14.41", "15": "15.68", "16": "16.42", "17": "17.33", "18": "18.112", "19": "19.12",
        "20": "20.66", "21": "21.35", "22": "22.74"}
# numbers the PDF does not print at all (7.39 is followed by 7.41, ...)
NOT_PRINTED = {"7.40", "7.50", "7A.16", "17.32"}
# table and figure pages where poppler's own reading orders cells differently from a row-by-row reading
CELL_ORDER_PAGES = {73, 95, 96, 166, 280}


def _paragraphs(data):
    return [(a, p) for a in data["articles"] for p in a["paragraphs"]]


def _numbers(data):
    return [p["number"] for _, p in _paragraphs(data) if p["number"]]


def test_paragraph_numbers_end_where_the_pdf_ends(parsed_2):
    _, data, _ = parsed_2
    nums = _numbers(data)
    assert len(nums) == 1112
    last = {}
    for n in nums:
        last[n.split(".")[0]] = n
    assert last == LAST
    assert not NOT_PRINTED & set(nums)
    assert len(nums) == len(set(nums))  # the repeated 15.66-15.68 block is text, not a second set of paragraphs


def test_every_number_a_row_starts_with_is_served_a_second_reader(parsed_2):
    """pdftotext -layout, a different reader: every paragraph number it sees at the start of a row (or alone on
    one) is served, and everything served is seen there. The only differences are declared."""
    _, data, _ = parsed_2
    served = set(_numbers(data))
    flat = {p for p in range(11, 17)} | {26} | set(range(81, 89)) | set(range(116, 128)) | set(range(174, 192)) | set(range(255, 259)) | set(range(278, 285))
    seen = set()
    row = re.compile(r"^\s{0,8}(\d{1,2}A?\.\s?\d{1,3}[A-Z]?)\.?(?:\s+\S|\s*$)")
    msb = re.compile(r"(?:^|\s)(1A\.\d{1,3})\s+[A-Z]")  # sector 1A: a margin column of legal sources sits before the number
    for page in range(3, 285):
        if page in flat:
            continue
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(FIXTURE_2), "-"],
                              capture_output=True, text=True, check=True).stdout
        for line in text.splitlines():
            m = row.match(line) or (msb.search(line) if 17 <= page <= 25 else None)
            if m:
                seen.add(m[1].replace(" ", ""))
    # 6.47: "6.47 in Part I of the JMLSG guidance" opens a wrapped line of a cross-reference, not a paragraph
    assert seen - served == {"6.47"}
    assert served - seen == set()


def test_numbers_the_pdf_prints_twice_or_not_at_all(parsed_2):
    _, data, _ = parsed_2
    text = {p["number"]: p["text"] for _, p in _paragraphs(data) if p["number"]}
    # the PDF numbers the last three paragraphs of sector 15 "15.66" to "15.68" a second time: served as text
    # of the heading they sit under, with their printed numbers in the words, and the first set stands
    assert text["15.66"].startswith("Alerts generated from these automatic systems")
    second = [p for _, p in _paragraphs(data) if p["number"] == "" and "15.66 The firm must train staff" in p["text"]]
    assert len(second) == 1 and "15.68 The red flag risk factors set out in Annex 15-IV" in second[0]["text"]
    # sector 16 prints "16. 25" .. "16. 39" with a space inside the number: joined, and recorded
    assert "16.25" in text and "16.39" in text
    repairs = {tuple(r) for r in data["extraction"]["word_repairs"]}
    assert ("16. 25", "16.25") in repairs and ("3 rd", "3rd") in repairs and ("26 th", "26th") in repairs
    assert "26th November 2008" in text["7A.20"]


def test_margin_column_is_sector_1A_only_and_served_beside_the_paragraph(parsed_2):
    body, data, _ = parsed_2
    assert data["margin_notes"]["1A.4"] == ["Regs 54, 56, 58"]
    assert data["margin_notes"]["1A.5"] == ["Reg 3(3)(a)", "Sch 1", "Sch 2(1)(e)"]
    text = {p["number"]: p["text"] for _, p in _paragraphs(data) if p["number"]}
    assert text["1A.4"].startswith("Under the ML Regulations, MSBs are required to register with HMRC")
    assert {n.split(".")[0] for n in data["margin_notes"]} == {"1A"}
    assert not body.margin_orphans


def test_footnotes_and_page_numbers_are_counted_and_not_body_text(parsed_2):
    body, data, _ = parsed_2
    assert len(data["footnotes"]) == 69
    assert data["extraction"]["excluded"]["footnote_markers"] == 69  # every note has its marker in the body
    assert data["extraction"]["excluded"]["page_number_lines"] == 73  # pages 3-57 and 93-110 print one; the rest none
    assert sorted(data["notes"]) == ["110", "85"]  # the two "*" notes
    printed = [v["printed"] for v in data["footnote_numbers"].values()]
    assert printed.count("1") == 5  # the sectors are separate Word documents: their numbering restarts


def test_lifecycle_records_what_the_pdf_says_and_does_not_claim_approval(parsed_2):
    _, data, _ = parsed_2
    doc = data["document"]
    assert doc["legal_weight"] == "industry_guidance"
    life = doc["lifecycle"]
    assert life["hmt_approval"] == "not_stated" and life["awaiting_hmt_approval"] == []
    assert life["status"] == "in_force" and life["published"] == "2023-06-01" and life["updated"] == "2025-12-01"
    assert doc["acquisition"].startswith("downloaded manually by the repo owner, 2026-11-22")
    assert doc["licence"]["redistribution"] == "forbidden" and "responsible" in doc["licence"]["storage_basis"]
    assert doc["sha256"] == "e0e3a338fd184d81aec467c3b559bad04ef209f94a22fad8755d30c6160a7519"


# --- mutations: the gate must see a corrupted real provision -------------------------------------------------

def _mutated(parsed_2, fn):
    body, data, doc = parsed_2
    data = copy.deepcopy(data)
    fn(data)
    return check_guidance_document(body, data, doc.scheme, None, doc.numbered_paragraphs)


def _para(data, number):
    return next(p for _, p in _paragraphs(data) if p["number"] == number)


# --- readers that did not write it ---------------------------------------------------------------------------

def test_pypdf_has_every_letter_and_digit_the_body_has_and_the_rest_is_declared_extras(parsed_2):
    """Per page, in both directions. What only pypdf has is the margin column, the footnote texts and numbers, the
    page notes, and digits (the printed page numbers and the removed footnote markers)."""
    mine, extras = _page_texts(parsed_2[0])
    reader = pypdf.PdfReader(str(FIXTURE_2))
    for page in range(3, 285):
        theirs = collections.Counter(_norm(reader.pages[page - 1].extract_text()))
        ours = collections.Counter(mine[page])
        assert not (ours - theirs), f"page {page}: letters in the body that pypdf does not have: {ours - theirs}"
        rest = (theirs - ours) - extras[page]
        assert all(c.isdigit() for c in rest), f"page {page}: unexplained {dict(rest)}"


def test_no_footnote_text_is_left_in_the_body(parsed_2):
    body = parsed_2[0]
    for n, text in body.footnotes.items():
        # the whole note, not its opening words: note 66 opens with a phrase the body also uses
        page_lines = " ".join(ln for ln, pg in zip(body.lines, body.pages) if pg == body.footnote_pages[n])
        assert " ".join(text.split()) not in page_lines, f"footnote {n} (p{body.footnote_pages[n]}) is also in the body"


def test_ingest_writes_after_the_gate_and_the_gateway_serves_sector_paragraphs(tmp_path, monkeypatch):
    from gateway.adapters import guidance
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.ingest import write_output

    out = tmp_path / "guidance" / "jmlsg"
    result = write_output(DOCUMENTS["jmlsg-part-2"], FIXTURE_2, out, "2026-11-22T00:00:00Z")
    assert result["status"] == "ok", result
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path / "guidance")
    assert guidance.documents() == ["jmlsg-part-2"]
    units = {u["label"]: u for u in guidance.provisions("jmlsg-part-2")}
    assert units["paragraph 1A.4"]["text"].startswith("Under the ML Regulations, MSBs")
    assert units["paragraph 7A.13"]["issuer"] == "JMLSG" and units["paragraph 7A.13"]["legal_weight"] == "industry_guidance"
    assert "paragraph 22.74" in units and "Annex 15-II" in units and "paragraph 7.40" not in units


def test_a_failed_gate_writes_nothing(tmp_path):
    from dataclasses import replace
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.ingest import write_output

    out = tmp_path / "jmlsg"
    result = write_output(replace(DOCUMENTS["jmlsg-part-2"], numbered_paragraphs=1111), FIXTURE_2, out)
    assert result["status"] == "incomplete" and not list(out.glob("*.json"))
