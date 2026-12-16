"""PS26/10 (Crypto Regime: Stablecoin issuance, June 2026): the Summary and chapters 1-11."""

import collections
import re
import subprocess
import unicodedata
from dataclasses import replace

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf


PS10_FIXTURE = fixture_pdf("fca-ps26-10")


@pytest.fixture(scope="session")
def ps10():
    """(body, data, doc) for fca-ps26-10."""
    return built("fca-ps26-10")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_unnumbered_summary_is_served_as_a_unit(ps10):
    _, data, _ = ps10
    first = data["articles"][0]
    assert (first["type"], first["number"], first["title"]) == ("section", "", "Summary")
    assert len(first["paragraphs"]) == 1 and first["paragraphs"][0]["number"] == ""
    text = first["paragraphs"][0]["text"]
    assert text.startswith("In this policy statement, we set out our final rules for non‑systemic UK‑issued qualifying")
    assert text.endswith("Strengthening obligations to make prospective holders aware of their withdrawal rights.")
    assert text.count("•") == 9  # the nine bullets stay inside the one unit


def test_three_response_boxes_are_labelled_our_response_with_a_capital_r(ps10):
    _, data, doc = ps10
    titles = [a["title"] for a in data["articles"]]
    assert titles.count("Our response") == 19 and titles.count("Our Response") == 3
    assert doc.layout.heading_colour_text == {"#ffffff": r"Our [Rr]esponse"}
    from sources.fca_guidance.extract import extract_body

    narrow = extract_body(PS10_FIXTURE, replace(doc.layout, heading_colour_text={"#ffffff": r"Our response"}))
    assert len(narrow.heading_levels) == len(ps10[0].heading_levels) - 3


def test_footnotes_are_counted_removed_from_the_text_and_served_in_the_footnote_block(ps10):
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps10
    assert doc.layout.footnote_count == 3 and sorted(data["footnotes"]) == ["1", "2", "3"]
    assert data["footnotes"]["1"] == data["footnotes"]["3"] == (
        "The Financial Services and Markets Act 2000 (Cryptoassets) Regulations 2026 (SI 2026/102).")
    assert data["footnotes"]["2"].startswith("In CP25/14 we stated that the following instruments")
    assert body.footnote_pages == {1: 5, 2: 8, 3: 44}
    text = " ".join(p["text"] for p in _paras(data).values())
    assert "Regulations.1" not in text and "assets2" not in text and "Regulations3." not in text
    # the declared count is asserted: the wrong one stops the run
    with pytest.raises(ValueError, match="3 footnotes found, the layout declares 4"):
        extract_body(PS10_FIXTURE, replace(doc.layout, footnote_count=4))


def test_every_page_has_pypdfs_letters_and_the_served_words_equal_poppler_token_for_token(ps10):
    body, data, doc = ps10
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS10_FIXTURE))
    notes = collections.defaultdict(str)
    for n, page in body.footnote_pages.items():
        notes[page] += " " + body.footnotes[n] + f" {n}"  # the text at the foot, and its number printed beside it
    for page in range(4, 58):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])) + notes[page])
        theirs = count(reader.pages[page - 1].extract_text())
        # a footnote marker sits in the body too: its digit is in pypdf's text and not in the served line
        extra = collections.Counter({str(n): 1 for n, p in body.footnote_pages.items() if p == page})
        assert not ((served - theirs) + (theirs - served - extra)), page
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "57", str(PS10_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        # poppler prints a control character (BEL) before three list labels ("i. Whether"): not text
        keep += [ln.strip().replace("\x07", "") for ln in pg.split("\n") if ln.strip() and ln.strip() != str(4 + i)]
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    mine = collections.Counter(t for t in " ".join(served + list(data["footnotes"].values())).split() if t != "•")
    # every difference accounted for: the eleven "Chapter" labels, the three footnote numbers and their markers
    # (glued to a word in poppler's text), two words wrapped at a hyphen, and the table cell joiners
    assert dict(theirs - mine) == {"Chapter": 11, "1": 1, "2": 1, "3": 1, "Regulations.1": 1, "assets2": 1,
                                   "Regulations3.": 1, "on-": 1, "chain": 1, "fiat-": 1, "referenced": 1}
    assert dict(mine - theirs) == {"Regulations.": 2, "assets": 1, "on-chain": 1, "fiat-referenced": 1, "|": 75}


