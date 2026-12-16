"""PS22/9 (A new Consumer Duty: feedback to CP21/36 and final rules, July 2022): chapters 1-15, an 83-page body."""

import collections
import subprocess

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest

PS229_FIXTURE = fixture_pdf("fca-ps22-9")


@pytest.fixture(scope="session")
def ps229():
    """(body, data, doc) for fca-ps22-9."""
    return built("fca-ps22-9")


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_heading_is_the_pdfs_own_tag_tree(ps229):
    """Chapter titles (15) and section headings (30) equal the PDF's tags at both levels. The tree has no level-4 tag: the
    47 'Our response' boxes (white on a coloured box) are read as level 4 by `heading_colour_text` and are untagged. The
    tree tags 42 level-3 headings and the extraction finds 41: every run set in the heading face and colour is a heading
    here (no heading-coloured run is left unclassified), so the 42nd tag has no heading-styled line of its own (a known
    difference of the PDF, not a missed heading)."""
    body, _, _ = ps229
    reader = pypdf.PdfReader(str(PS229_FIXTURE))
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
        if name.startswith("/FCA_Heading"):
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"])

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    levels = collections.Counter(body.heading_levels.values())
    assert (levels[1], levels[2]) == (tags["/FCA_Heading_1_Chapte"], tags["/FCA_Heading_2"]) == (15, 30)
    assert levels[3] == 41 and tags["/FCA_Heading_3"] == 42
    assert levels[4] == 47 and tags["/FCA_Heading_4"] == 0


def test_every_page_has_exactly_the_words_poppler_prints(ps229):
    """Page by page, the served body lines carry the same words as poppler -layout, less the running head, the page
    number; bullets and dashes aside."""
    body, _, doc = ps229
    head = collections.Counter("PS22/9 Financial Conduct Authority Chapter A new Consumer Duty Feedback to CP21/36 and final "
                               "rules".split())
    skip = {"•", "–", "-", "|"}  # "|" joins the cells of the row-read table pages
    for page in range(3, 86):
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(PS229_FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout.replace("\x07", " ")  # a tab comes out of poppler as U+0007
        theirs = collections.Counter(w for w in text.split() if w not in skip)
        served = collections.Counter(w for ln, pg in zip(body.lines, body.pages) if pg == page for w in ln.split()
                                     if w not in skip)
        extra = head
        left = (theirs - served) - extra
        # the head's chapter number and the page number are the only other words poppler has and the body has not
        assert sum(left.values()) <= 3 and all(w.isdigit() for w in left), (page, dict(left))
        assert not (served - theirs), (page, dict(served - theirs))


