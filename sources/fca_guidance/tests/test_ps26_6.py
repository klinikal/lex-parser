"""PS26/6 (Senior Managers & Certification Regime Review, April 2026): chapters 1-3."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS6_FIXTURE = fixture_pdf("fca-ps26-6")


@pytest.fixture(scope="session")
def ps6():
    """(body, data, doc) for fca-ps26-6."""
    return built("fca-ps26-6")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def _all(ps6):
    return ps6[1]["articles"]


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(ps6):
    body, data, doc = ps6
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS6_FIXTURE))
    for page in range(4, 19):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 15 and all(body.furniture[p] == [str(p)] for p in range(4, 19))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "18", str(PS6_FIXTURE), "-"],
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
    # theirs - mine: the 3 "Chapter" labels the heading rule reads into the chapter number, and the two compounds poppler
    # leaves split at a line-end hyphen ("Dual-" "regulated", "break-" "even") that are joined here. Nothing else differs.
    only_theirs, only_mine = theirs - mine, mine - theirs
    assert only_theirs["Chapter"] == 3 and "|" not in only_mine
    assert collections.Counter({k: v for k, v in only_theirs.items() if k != "Chapter"}) == \
        collections.Counter({"Dual-": 1, "regulated": 1, "break-": 1, "even": 1})
    assert only_mine == collections.Counter({"Dual-regulated": 1, "break-even": 1})


