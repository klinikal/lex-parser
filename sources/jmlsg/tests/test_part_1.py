"""JMLSG Part I through the real adapter, the gate, and readers that did not write it."""

import collections
import copy
import re
import unicodedata

import pypdf

from common.invariants import check_guidance_document
from sources.jmlsg.tests.conftest import FIXTURE

LAST_IN_CHAPTER = {"1": "1.65", "2": "2.24", "3": "3.49", "4": "4.82", "6": "6.99", "7": "7.45", "8": "8.34"}
# chapter 5 numbers three levels ("5.3.94"); the last of each section as the contents page prints them
LAST_IN_SECTION_5 = {"5.1": "5.1.15", "5.2": "5.2.13", "5.3": "5.3.293", "5.4": "5.4.10", "5.5": "5.5.36",
                     "5.6": "5.6.40", "5.7": "5.7.21"}


def _numbers(data):
    return [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]


def test_paragraph_numbers_end_where_the_contents_page_says(parsed):
    _, data, _ = parsed
    nums = _numbers(data)
    assert len(nums) == 873
    last = {}
    for n in nums:
        parts = n.split(".")
        if parts[0] == "5" and len(parts) == 3:
            last["5." + parts[1]] = n
        elif len(parts) == 2:
            last[parts[0]] = n
    assert {k: last[k] for k in LAST_IN_CHAPTER} == LAST_IN_CHAPTER
    assert {k: last[k] for k in LAST_IN_SECTION_5} == LAST_IN_SECTION_5
    # the Preface's paragraphs 1-30 are bare numbers
    assert [n for n in nums if "." not in n] == [str(i) for i in range(1, 31)]
    # 5.7.8A is an insertion paragraph: the next letter after 5.7.8
    assert "5.7.8A" in nums and nums.index("5.7.8A") == nums.index("5.7.8") + 1


def test_the_contents_page_is_stale_for_chapter_2(parsed):
    """The contents print "2.16-2.21" but the chapter runs to 2.24: the body wins."""
    assert "2.24" in _numbers(parsed[1])


def test_margin_column_is_served_beside_the_paragraph_not_in_it(parsed):
    _, data, _ = parsed
    assert data["margin_notes"]["1.2"] == ["Regulation 18"]
    assert data["margin_notes"]["1.6"] == ["Regulation 3(1)", "19(2)(b)"]
    text = {p["number"]: p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert not text["1.2"].startswith("Regulation 18")
    assert text["1.2"].startswith("The ML Regulations require firms")


def test_footnotes_are_counted_and_keep_their_printed_numbers(parsed):
    body, data, _ = parsed
    assert len(data["footnotes"]) == 30
    printed = [v["printed"] for v in data["footnote_numbers"].values()]
    assert "22A" in printed and printed.count("1") == 3  # Word restarts the numbering; 22A is printed so
    assert data["extraction"]["excluded"]["footnote_markers"] == 29  # 29 of 30: one note has no marker the layout shows


def test_lifecycle_records_the_pdfs_own_approval_notes_and_does_not_claim_approval(parsed):
    _, data, _ = parsed
    doc = data["document"]
    assert doc["legal_weight"] == "industry_guidance"  # never hmt_approved_guidance: the PDF does not say so
    life = doc["lifecycle"]
    assert life["hmt_approval"] == "not_stated"
    awaiting = life["awaiting_hmt_approval"]
    assert [(a["page"], a["note"][:40]) for a in awaiting] == [
        (185, "Note: This section has been updated and "), (33, "*Note: There are updates within paras 3.")]
    assert "paras 3.10 to 3.36" in awaiting[1]["note"]
    assert life["status"] == "in_force" and life["published"] == "2026-10-01" and life["published_precision"] == "month"
    assert doc["acquisition"].startswith("downloaded manually by the repo owner, 2026-11-22")
    assert doc["licence"]["redistribution"] == "forbidden" and "responsible" in doc["licence"]["storage_basis"]
    assert doc["sha256"] == "a441f58fec314ea0e44529b61b6c89c1e2cc4079bde2442c53f6c257990362ef"


# --- mutations: the gate must see a corrupted real provision -------------------------------------------------

def _mutated(parsed, fn):
    body, data, doc = parsed
    data = copy.deepcopy(data)
    fn(data)
    return check_guidance_document(body, data, doc.scheme, None, doc.numbered_paragraphs)


def _para(data, number):
    return next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == number)


# --- readers that did not write it ---------------------------------------------------------------------------

def _norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def _page_texts(body):
    mine = collections.defaultdict(str)
    for line, page in zip(body.lines, body.pages):
        mine[page] += _norm(line)
    extras = collections.defaultdict(collections.Counter)
    for page, _, text in body.margin_rows:
        extras[page].update(_norm(text))
    for n, text in body.footnotes.items():
        extras[body.footnote_pages[n]].update(_norm(text) + _norm(body.footnote_printed[n]))
    for page, notes in body.page_notes.items():
        for text in notes:
            extras[page].update(_norm(text))
    return mine, extras


def test_pypdf_has_every_letter_and_digit_the_body_has_and_the_rest_is_declared_extras(parsed):
    """Per page, in both directions. What only pypdf has is the margin column, the footnote texts and numbers,
    the page notes, the removed footnote markers, and ONE hidden run on p151."""
    body = parsed[0]
    mine, extras = _page_texts(body)
    reader = pypdf.PdfReader(str(FIXTURE))
    hidden = {151: collections.Counter(_norm("Full name of Customer"))}
    for page in range(7, 202):
        theirs = collections.Counter(_norm(reader.pages[page - 1].extract_text()))
        ours = collections.Counter(mine[page])
        assert not (ours - theirs), f"page {page}: letters in the body that pypdf does not have: {ours - theirs}"
        rest = (theirs - ours) - extras[page] - hidden.get(page, collections.Counter())
        # what is left is one footnote marker per marker removed on this page: digits (and the A of 22A)
        assert all(c.isdigit() or c == "a" for c in rest), f"page {page}: unexplained {dict(rest)}"


def test_page_47_the_heading_that_overprints_a_text_line_is_read_whole(parsed):
    body = parsed[0]
    lines = [ln for ln, pg in zip(body.lines, body.pages) if pg == 47]
    i = next(k for k, ln in enumerate(lines) if ln.endswith("considerable additional"))
    assert lines[i + 1] == "information that already exists in relation to the prospective customer."
    assert lines[i + 2] == "General principles – use of risk categories and factors"
    assert body.exclusions["heading_overprints"] == 1


def test_no_footnote_text_is_left_in_the_body(parsed):
    """A footnote whose first row starts a little above its number would otherwise stay in the page's last
    paragraph: the letter-level readers cannot see that, since the words are present either way."""
    body = parsed[0]
    for n, text in body.footnotes.items():
        head = " ".join(text.split()[:14])
        page_lines = " ".join(ln for ln, pg in zip(body.lines, body.pages) if pg == body.footnote_pages[n])
        assert head not in page_lines, f"footnote {n} (p{body.footnote_pages[n]}) is also in the body"
