"""PS26/9 (Crypto Regime: Admissions & Disclosures and Market Abuse Regime for Cryptoassets, June 2026): chapters 1-4."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.order_check import order_problems
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS9_FIXTURE = fixture_pdf("fca-ps26-9")


@pytest.fixture(scope="session")
def ps9():
    """(body, data, doc) for fca-ps26-9."""
    return built("fca-ps26-9")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_heading_is_the_pdfs_own_tag_tree(ps9):
    """The headings read by font equal the tagged PDF's own heading tags: chapters and the two section levels
    exactly, and the sub-section headings plus the 'Our response' boxes in total."""
    body, _, _ = ps9
    reader = pypdf.PdfReader(str(PS9_FIXTURE))
    pg = {p.indirect_reference.idnum: i + 1 for i, p in enumerate(reader.pages)}
    tags = collections.Counter()

    def walk(node, page=None):
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid, page)
            return
        if not isinstance(node, pypdf.generic.DictionaryObject):
            return
        if "/Pg" in node:
            page = pg.get(getattr(node.raw_get("/Pg"), "idnum", None), page)
        name = str(node.get("/S", ""))
        if 6 <= (page or 0) <= 70 and name.startswith(("/FCA_Heading_", "/Consultation_Response_Heading")):
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"], page)

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    levels = collections.Counter(body.heading_levels.values())
    assert (levels[1], levels[3]) == (tags["/FCA_Heading_1__chapter_title_"], tags["/FCA_Heading_2"]) == (4, 21)
    assert levels[4] + levels[5] == tags["/FCA_Heading_3"] + tags["/FCA_Heading_4"] + tags[
        "/Consultation_Response_Heading"] == 79


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(ps9):
    body, data, doc = ps9
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS9_FIXTURE))
    for page in range(6, 71):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 65 and all(body.furniture[p] == [str(p)] for p in range(6, 71))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "6", "-l", "70", str(PS9_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        keep += [ln.strip() for ln in pg.split("\n") if ln.strip() and ln.strip() != str(6 + i)]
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
    assert only_theirs["Chapter"] == 4 and only_mine["|"] == 58
    rest_t = collections.Counter({k: v for k, v in only_theirs.items() if k != "Chapter"})
    rest_m = collections.Counter({k: v for k, v in only_mine.items() if k != "|"})
    assert all("-" in k for k in rest_m)
    # the line-end hyphen words, both ways, are the same letters: only the join differs
    assert sorted(re.sub(r"[-\s]", "", "".join(rest_t.elements()))) == sorted(re.sub(r"[-\s]", "", "".join(rest_m.elements())))


def test_a_spaced_hyphen_dash_is_kept_not_joined_as_a_wrapped_word(ps9):
    _, data, doc = ps9
    text = _paras(data)["3.68"]["text"]
    assert "trading platforms - the group most directly affected by these proposals - was more varied" in text
    assert doc.scheme.keep_spaced_dashes == ("platforms - the", "proposals - was")


def test_no_page_reads_in_a_different_order_from_poppler(ps9):
    """The gate cannot see a unit's words served under the wrong number. Every page reads in poppler's order; p19 does
    only because it is declared position-ordered (without it the 2.44 lead-in is read after its bullets)."""
    from dataclasses import replace

    from sources.fca_guidance.extract import extract_body

    body, _, doc = ps9
    assert order_problems(body, doc, PS9_FIXTURE) == {} and doc.layout.y_order_pages == (19,)
    plain = replace(doc.layout, y_order_pages=())
    assert 19 in order_problems(extract_body(PS9_FIXTURE, plain), replace(doc, layout=plain), PS9_FIXTURE)
    assert _paras(ps9[1])["2.44"]["text"].startswith("We proposed limited exceptions to the requirement to prepare a new QCDD")


