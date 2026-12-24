"""PS26/11 (Crypto Regime: Regulated Cryptoasset Activities, June 2026): chapters 1-10."""

import collections
import re
import subprocess
import unicodedata
from dataclasses import replace

import pypdf
import pytest

from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import built, fixture_pdf


PS11_FIXTURE = fixture_pdf("fca-ps26-11")


@pytest.fixture(scope="session")
def ps11():
    """(body, data, doc) for fca-ps26-11."""
    return built("fca-ps26-11")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_heading_is_served_including_ones_followed_by_a_heading(ps11):
    _, data, doc = ps11
    assert doc.scheme.title_unit_levels == (1, 3, 4, 5)
    titles = [a["title"] for a in data["articles"]]
    # "Feedback" (p53) is followed straight by an italic sub-heading: a unit with no paragraph, not lost
    i = titles.index("Collateral and loan limits & levels")
    assert titles[i - 1] == "Feedback" and next(a for a in data["articles"] if a["title"] == "Feedback" and a["paragraphs"] == [])
    assert "Question 7 – guidance to check 3 price sources from UK‑authorised execution venues" in titles
    assert titles.count("Our response") == 40 and "Our response to feedback on the CBA" in titles


def test_our_response_is_its_own_unit_not_the_tail_of_the_last_feedback_paragraph(ps11):
    _, data, _ = ps11
    p = _paras(data)
    assert "Our response" not in p["2.11"]["text"] and "We have carefully considered the feedback" not in p["2.11"]["text"]
    art = next(a for a in data["articles"] if a["title"] == "Our response")
    assert art["paragraphs"][0]["number"] == ""
    assert not any(q["number"] for a in data["articles"] if a["title"].startswith("Our response") for q in a["paragraphs"])


def test_the_landscape_diagram_table_is_read_cell_by_cell_not_spliced_row_by_row(ps11):
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps11
    assert doc.layout.block_order_pages == (65,)
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    # scenario 8, whole, then its Application-of-CASS-17 cell
    assert ("Firm A can step in and take control from Firm B if needed and has contractual dominance over Firm B. "
            "Firm A can act independently. Firm A: all of CASS 17 Firm B: 17.1, 17.2, 17.4. 9 Client retains private key") in text
    # read by printed row instead, the same page splices another cell into the middle of that sentence
    spliced = extract_body(PS11_FIXTURE, replace(doc.layout, block_order_pages=()))
    assert "Firm B | all of CASS 17 has control" in " ".join(spliced.lines)
    assert "Firm B | all of CASS 17 has control" not in " ".join(body.lines)
    assert 65 not in body.table_pages and body.table_pages == [5, 17, 90, 97]


def test_a_landscape_page_has_its_page_number_and_a_stray_digit_is_declared_furniture(ps11):
    body, _, doc = ps11
    assert body.exclusions["page_number_lines"] == 94 == doc.layout.last_page - doc.layout.first_page + 1
    # p65 is A4 landscape: its number is at the foot of a page 595pt high; under it the text layer holds a lone
    # "1" that is not visible on the page. Both are dropped as furniture and recorded.
    assert body.furniture[65] == ["65", "1"]
    for page in range(4, 98):
        if page != 65:
            assert body.furniture[page] == [str(page)], page


def test_a_digit_inside_a_line_of_text_is_not_a_footnote_marker(ps11):
    """'CASS 17' in a 12px table and 'at least 3' are digit-only words whose boxes are shorter than a letter's.
    Only a digit that is a run of its own, set apart in smaller type, is a superscript."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests.conftest import FIXTURE

    body, data, doc = ps11
    assert doc.layout.footnote_count == 0 and body.footnotes == {}
    assert "at least 3 reliable price sources" in " ".join(p["text"] for p in _paras(data).values())
    # a real superscript still fails a no-footnote layout (the Approach Document p70 carries footnote 17)
    fg = DOCUMENTS["fca-payments-approach"]
    with pytest.raises(ValueError, match="footnote"):
        extract_body(FIXTURE, replace(fg.layout, first_page=70, last_page=70, footnote_first=1, footnote_count=0))


def test_every_page_has_pypdfs_letters_and_the_served_words_equal_poppler_token_for_token(ps11):
    body, data, doc = ps11
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS11_FIXTURE))
    for page in range(4, 98):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        # the one declared repair: "defi ned" is read as two words on p65 and rejoined
        if page == 65:
            assert (served - theirs) == collections.Counter() and (theirs - served) == collections.Counter()
        assert not ((served - theirs) + (theirs - served)), page
    # every token of the body against pdftotext -layout, as a multiset (the table pages are read in a different
    # order, so sequence is not compared): the only differences are the ten "Chapter" labels the heading rule
    # reads into the chapter number, and the lone "1" under the p65 page number
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "97", str(PS11_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        keep += [ln.strip() for ln in pg.split("\n") if ln.strip() and ln.strip() != str(4 + i)]
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    assert dict(theirs - mine) == {"Chapter": 10, "1": 1}
    assert dict(mine - theirs) == {"|": 84}  # the cell joiners of the tables, and nothing else


def test_the_one_split_word_is_repaired_and_the_others_are_reviewed(ps11):
    _, data, doc = ps11
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "defi ned" not in text and "Control by any means defined in Article 9N" in text
    assert doc.layout.word_repairs == frozenset({"defi ned"})
    # a candidate that is not reviewed fails the run
    body, d2, _ = ps11
    layout = replace(doc.layout, not_splits=doc.layout.not_splits - {"Firms B"})
    from sources.fca_guidance.extract import extract_body

    got = extract_body(PS11_FIXTURE, layout)
    problems = check_guidance_document(got, d2, doc.scheme, layout, doc.numbered_paragraphs)
    assert any("split-word candidates not reviewed" in x and "Firms B" in x for x in problems), problems


def test_new_layout_options_are_off_unless_declared(ps11):
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import FcaLayout

    assert FcaLayout.__dataclass_fields__["block_order_pages"].default == ()
    assert FcaLayout.__dataclass_fields__["y_order_pages"].default == ()
    # what is declared is read from each layout; the proof that a declared page needs it is test_reading_order.py (position
    # order: wrong without it; block order: the only pages that may differ from poppler's -layout order)
    for slug, other in DOCUMENTS.items():
        lo, hi = other.layout.first_page, other.layout.last_page
        for page in (*other.layout.y_order_pages, *other.layout.block_order_pages):
            assert lo <= page <= hi, (slug, page)


