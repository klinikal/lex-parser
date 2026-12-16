"""PS26/2 (Operational Incident and Third Party Reporting, March 2026): chapters 1-5."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.order_check import closing_hits
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS2_FIXTURE = fixture_pdf("fca-ps26-2")


@pytest.fixture(scope="session")
def ps2():
    """(body, data, doc) for fca-ps26-2."""
    return built("fca-ps26-2")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_table_1s_symbol_glyphs_are_served_as_poppler_reads_them(ps2):
    """Table 1 (p9) sets its ticks, circles and crosses in a symbol font; poppler (and so this extractor) reads them as
    "4", "O" and "7", which is also what the key line under the table prints. Served as read, not interpreted."""
    _, data, _ = ps2
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "4 aligned O aligned to respective objectives 7 not aligned; we explain why" in text


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(ps2):
    body, data, doc = ps2
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS2_FIXTURE))
    for page in range(4, 36):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 32 and all(body.furniture[p] == [str(p)] for p in range(4, 36))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "35", str(PS2_FIXTURE), "-"],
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
    # theirs - mine: the 5 "Chapter" labels the heading rule reads into the chapter number, and words poppler leaves
    # split at a line-end hyphen that are joined here; mine - theirs: those joined words, the cell joiners of the
    # row-read tables (pp 9, 21), and ONE declared difference: the source prints "Rating Agencies‘" with an opening
    # quote mark where a closing one is meant, wrapped at the line end, and the shared tidy rule (every "‘ " becomes
    # "‘") glues it to the next word: "Agencies‘will" (paragraph s-16.u3). All the words are present, in order.
    only_theirs, only_mine = theirs - mine, mine - theirs
    assert only_theirs["Chapter"] == 5 and only_mine["|"] == 25
    assert only_theirs["Agencies‘"] == 1 and only_theirs["will"] == 1 and only_mine["Agencies‘will"] == 1
    rest_t = collections.Counter({k: v for k, v in only_theirs.items() if k not in ("Chapter", "Agencies‘", "will")})
    rest_m = collections.Counter({k: v for k, v in only_mine.items() if k not in ("|", "Agencies‘will")})
    assert all("-" in k for k in rest_m)
    assert sorted(re.sub(r"[-\s]", "", "".join(rest_t.elements()))) == sorted(re.sub(r"[-\s]", "", "".join(rest_m.elements())))


def test_closing_paragraphs_after_a_list_are_their_own_units(ps2):
    _, data, doc = ps2
    assert data["extraction"]["excluded"]["closing_blocks"] == 11
    body, _, _ = ps2
    units = [re.sub(r"\s+", " ", p["text"]) for a in data["articles"] for p in a["paragraphs"]]
    hits = closing_hits(body, doc, PS2_FIXTURE)
    assert len(hits) == 2 and all(any(u.startswith(re.sub(r"\s+", " ", t)[:50]) for u in units) for _, t in hits)


