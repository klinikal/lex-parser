"""CP26/37 (Senior Managers & Certification Regime Review: Phase 2, October 2026): chapters 1-7."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.order_check import order_problems
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


CP37_FIXTURE = fixture_pdf("fca-cp26-37")


@pytest.fixture(scope="session")
def cp37():
    """(body, data, doc) for fca-cp26-37."""
    return built("fca-cp26-37")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_served_words_equal_poppler_and_every_page_has_pypdfs_letters(cp37):
    body, data, doc = cp37
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(CP37_FIXTURE))
    for page in range(3, 41):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 38 and all(
        body.furniture[p] == [str(p)] for p in range(3, 41) if p not in (9, 14, 15))
    # the three figures' words are left out and counted: the page number, then those words
    assert all(body.furniture[p] == [str(p)] + body.figure_text[p] for p in (9, 14, 15))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "40", str(CP37_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        keep += [ln.strip() for ln in pg.split("\n") if ln.strip() and ln.strip() != str(3 + i)]
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    served += [line for lines in body.figure_text.values() for line in lines]  # declared figure text, left out and counted
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    # theirs - mine: the 7 "Chapter" labels the heading rule reads into the chapter number, words poppler -layout leaves
    # split at a line-end hyphen that are joined here, and 7 tokens where -layout itself glues two words in a table
    # ("ofits", "introducedin", "andFCA", "theand", "PRAthe", "onthrough", "\x07Government": this extractor reads them
    # word by word); mine - theirs: the same words, correctly separated, and the " | " cell joiners of the row-read tables.
    only_theirs, only_mine = theirs - mine, mine - theirs
    assert only_theirs["Chapter"] == 7 and only_mine["|"] == 31
    rest_t = collections.Counter({k: v for k, v in only_theirs.items() if k != "Chapter"})
    rest_m = collections.Counter({k: v for k, v in only_mine.items() if k != "|"})
    assert sorted(re.sub(r"[-\s\x07]", "", "".join(rest_t.elements()))) == sorted(re.sub(r"[-\s]", "", "".join(rest_m.elements())))
    assert sum(rest_t.values()) == 13 and sum(rest_m.values()) == 16


def test_no_page_reads_in_a_different_order_from_poppler(cp37):
    """Page 4 (Table 1: a left label cell, "Senior Managers" / "Regime", beside a tall bullet cell) is declared a
    block-order page: the check against poppler's -layout order skips declared pages, so it is asserted here that the
    page still differs only by that label's second line, and that every other page matches poppler exactly."""
    body, data, doc = cp37
    assert doc.layout.block_order_pages == (4,)
    assert order_problems(body, doc, CP37_FIXTURE) == {4: ["Regime"]}
    # pp 9, 14 and 15 held the three figures and were read as tables; their text is left out now
    assert body.table_pages == [5, 7, 19, 37]


def test_the_closing_paragraphs_after_a_list_are_their_own_units(cp37):
    _, data, _ = cp37
    assert data["extraction"]["excluded"]["closing_blocks"] == 1
    units = {p["id"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert units["s7.u2"].startswith("We are asking for comments on this Consultation Paper (CP) by 22 January 2027")


