"""PS21/3 (Building operational resilience: feedback to CP19/32 and final rules, March 2021): chapters 1-6, a 45-page body."""

import collections
import subprocess

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest

PS213_FIXTURE = fixture_pdf("fca-ps21-3")


@pytest.fixture(scope="session")
def ps213():
    """(body, data, doc) for fca-ps21-3."""
    return built("fca-ps21-3")


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_heading_is_the_pdfs_own_tag_tree(ps213):
    """Chapter titles (6) equal the PDF's tags. The tags do not equal ours below that, and the differences are pinned:
    the tree tags 18 level-2 headings (17 heading-styled lines exist), 30 at level 3 (9 sub-section titles plus only 21
    of the 28 white-on-box "Our response" labels), 23 at level 4 (22 italic sub-headings) and 7 at level 5 (8 italic
    black lead-ins). Every run set in a heading face and colour is a heading here (no heading-coloured run is left
    unclassified); the PDF's tagging is the less complete of the two, so counts are pinned, not equated."""
    body, _, _ = ps213
    reader = pypdf.PdfReader(str(PS213_FIXTURE))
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
    assert levels[1] == tags["/FCA_Heading_1_Chapte"] == 6
    assert (levels[2], levels[3], levels[4], levels[5]) == (17, 37, 22, 8)
    assert (tags["/FCA_Heading_2"], tags["/FCA_Heading_3"], tags["/FCA_Heading_4"], tags["/FCA_Heading_5"]) == (18, 30, 23, 7)


def test_every_page_has_exactly_the_words_poppler_prints(ps213):
    """Page by page, the served body lines carry the same words as poppler -layout, less the running head, the page
    number; bullets and dashes aside."""
    body, _, doc = ps213
    head = collections.Counter("Search PS21/3 Financial Conduct Authority Chapter Building operational resilience: Feedback to CP19/32 "
                               "and final rules".split())
    skip = {"•", "–", "-", "|"}  # "|" joins the cells of the row-read table pages
    for page in range(3, 48):
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(PS213_FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout.replace("\x07", " ")  # a tab comes out of poppler as U+0007
        theirs = collections.Counter(w for w in text.split() if w not in skip)
        served = collections.Counter(w for ln, pg in zip(body.lines, body.pages) if pg == page for w in ln.split()
                                     if w not in skip)
        # the words of a declared figure (the p8 timeline) are left out of the body and counted: poppler has them, the body has not
        left_out = collections.Counter(w for ln in body.figure_text.get(page, []) for w in ln.split() if w not in skip)
        assert not (left_out - theirs), (page, dict(left_out - theirs))
        left = (theirs - served) - head - left_out
        # the head's chapter number and the page number are the only other words poppler has and the body has not
        assert sum(left.values()) <= 3 and all(w.isdigit() for w in left), (page, dict(left))
        assert not (served - theirs), (page, dict(served - theirs))


def test_p5_bullets_stay_with_paragraph_1_15(ps213):
    """Without `y_order_pages=(5,)` the last three bullets of 1.15 are served under 1.16 (found by the landing check; the
    order check cannot see it). Declared in Y_ORDER_NOT_SEEN, so this is its proof."""
    from dataclasses import replace

    from sources.fca_guidance.export import build

    _, data, doc = ps213
    assert "Firms were keen to better understand" in _paras(data)["1.15"]["text"]
    assert _paras(data)["1.16"]["text"].startswith("We have addressed this feedback by: • clarifying how our rules fit")
    plain = replace(doc, layout=replace(doc.layout, y_order_pages=(38,)))
    bad, _ = build(PS213_FIXTURE, plain)
    assert "Firms were keen to better understand" in _paras(bad)["1.16"]["text"]
