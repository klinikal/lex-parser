"""PS26/18 (Cryptoasset Perimeter Guidance, September 2026): chapters 1-7."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.order_check import order_problems
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS18_FIXTURE = fixture_pdf("fca-ps26-18")


@pytest.fixture(scope="session")
def ps18():
    """(body, data, doc) for fca-ps26-18."""
    return built("fca-ps26-18")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(ps18):
    body, data, doc = ps18
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS18_FIXTURE))
    for page in range(4, 32):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 28 and all(body.furniture[p] == [str(p)] for p in range(4, 32))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "31", str(PS18_FIXTURE), "-"],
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
    # theirs - mine: the 4 "Chapter" labels the heading rule reads into the chapter number, and the words poppler
    # leaves split at a line-end hyphen ("on-" "chain") that are joined here; mine - theirs: those joined words and the
    # cell joiners of the row-read tables. Nothing else differs.
    only_theirs, only_mine = theirs - mine, mine - theirs
    assert only_theirs["Chapter"] == 7 and "|" not in only_mine
    rest_t = collections.Counter({k: v for k, v in only_theirs.items() if k != "Chapter"})
    rest_m = collections.Counter({k: v for k, v in only_mine.items() if k != "|"})
    assert all("-" in k for k in rest_m)
    # the line-end hyphen words, both ways, are the same letters: only the join differs
    assert sorted(re.sub(r"[-\s]", "", "".join(rest_t.elements()))) == sorted(re.sub(r"[-\s]", "", "".join(rest_m.elements())))


def test_no_page_reads_in_a_different_order_from_poppler(ps18):
    """The gate cannot see a unit's words served under the wrong number. Every page reads in poppler's order; p6 does
    only because it is declared position-ordered (without it the 1.19 lead-in is read after its bullets)."""
    from dataclasses import replace

    from sources.fca_guidance.extract import extract_body

    body, _, doc = ps18
    assert order_problems(body, doc, PS18_FIXTURE) == {} and doc.layout.y_order_pages == (6,)
    plain = replace(doc.layout, y_order_pages=())
    assert 6 in order_problems(extract_body(PS18_FIXTURE, plain), replace(doc, layout=plain), PS18_FIXTURE)
    assert _paras(ps18[1])["1.19"]["text"].startswith("This may include:")


def test_the_closing_paragraph_after_a_list_is_its_own_unit(ps18):
    _, data, doc = ps18
    assert data["extraction"]["excluded"]["closing_blocks"] == 1
    units = {p["id"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert units["s-46.u10"].startswith("We will consult on this as part of further PERG amendments")


