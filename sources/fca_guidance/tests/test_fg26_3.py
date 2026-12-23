"""FG26/3 (Operational Incident Reporting, March 2026): chapters 1-7."""

import collections
import difflib
import re
import subprocess

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


FG3_FIXTURE = fixture_pdf("fca-fg26-3")


@pytest.fixture(scope="session")
def fg3():
    """(body, data, doc) for fca-fg26-3."""
    return built("fca-fg26-3")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_headings_match_the_pdfs_own_tag_tree(fg3):
    body, data, _ = fg3
    reader = pypdf.PdfReader(str(FG3_FIXTURE))
    tags = collections.Counter()

    def walk(node):
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid)
            return
        if not isinstance(node, pypdf.generic.DictionaryObject):
            return
        name = str(node.get("/S", ""))
        if name in ("/H1", "/H2", "/H3", "/H4"):
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"])

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    levels = collections.Counter(body.heading_levels.values())
    # H1: the 7 chapters and "Contents" (p2, not in the body region); H2: "Reporting" (p12); H3: 15 sub-headings read
    # here and one more that holds only a space (p11, an 18pt bold run of one space), which has no words to serve
    # (the chapters are read by the scheme's chapter rule from their "1 Introduction" lines, so they carry no typographic
    # level: 7 chapter articles, equal to the tagged H1s less "Contents")
    chapters = [a for a in data["articles"] if a["type"] == "chapter"]
    assert (len(chapters), levels[2], levels[3]) == (7, 1, 15)
    assert (tags["/H1"] - 1, tags["/H2"], tags["/H3"]) == (7, 1, 16)
    assert tags["/H4"] == 0 and len(reader.pages) == 27


def test_the_served_text_read_in_full_against_poppler_token_by_token(fg3):
    """Every token of the body, in order, against pdftotext -layout, which did not write the units. The only
    differences: two compounds wrapped at their hyphen ("pre-" / "existing", "post-" / "incident") and the " | "
    cell joiners of the row-read template tables (pp 12-14, 18-27), which are inserted, never replacing a word."""
    _, data, _ = fg3
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "27", str(FG3_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = [ln.strip() for ln in layout.replace("\f", "\n").split("\n")
            if ln.strip() and not re.fullmatch(r"Financial Conduct Authority\s+Page \d+ of 27", ln.strip())]
    theirs = [t for t in " ".join(keep).split() if t != "•"]
    served = []
    for a in data["articles"]:
        served += [f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"]]
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served += [a["trailing_text"]]
    mine = [t for t in " ".join(served).split() if t != "•"]
    # Pages 12-27 are read cell by cell, so the order of the tokens there is the cell's, not pdftotext's row by row: as a
    # multiset the body is the same (a row-by-row order is checked on every other page by order_check, and the cells by
    # tests/test_cell_order.py against the PDF's own table tags).
    import collections

    only_theirs, only_mine = collections.Counter(theirs) - collections.Counter(mine), collections.Counter(mine) - collections.Counter(theirs)
    assert only_mine.pop("|") > 0
    assert sorted(only_theirs.elements()) == sorted(["pre-", "existing", "post-", "incident", "(Auto-", "calculated)"])
    assert sorted(only_mine.elements()) == sorted(["pre-existing", "post-incident", "(Auto-calculated)"])
    assert len(theirs) == 8656


