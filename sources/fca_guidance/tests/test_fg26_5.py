"""FG26/5 (Application of the Consumer Duty to Cryptoasset Firms, 30 June 2026): chapters 1-4, a 21-page Word export."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


FG5_FIXTURE = fixture_pdf("fca-fg26-5")


@pytest.fixture(scope="session")
def fg5():
    """(body, data, doc) for fca-fg26-5."""
    return built("fca-fg26-5")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_four_chapters_and_their_titles(fg5):
    _, data, _ = fg5
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert chapters == {"1": "Introduction", "2": "Scope of the Guidance", "3": "Cross Cutting Rules", "4": "Four Outcomes"}


def test_every_heading_is_the_pdfs_own_tag_tree(fg5):
    """The PDF has no outline and no contents page (so the sections check says NOT PROVED); its own heading tags
    are the independent source: 4 chapter titles (H1), and 9 / 10 / 24 headings at the three lower levels."""
    body, _, _ = fg5
    reader = pypdf.PdfReader(str(FG5_FIXTURE))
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
    assert tags["/H1"] == 4
    assert (levels[2], levels[3], levels[4]) == (tags["/H2"], tags["/H3"], tags["/H4"]) == (9, 10, 24)


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(fg5):
    body, data, doc = fg5
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(FG5_FIXTURE))
    for page in range(1, 22):
        # the furniture (footers, and the cover block declared as decoration) is counted with the served lines
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["decoration_lines"] == 5 and body.exclusions["page_number_lines"] == 21
    layout = subprocess.run(["pdftotext", "-layout", str(FG5_FIXTURE), "-"], capture_output=True, text=True,
                            check=True).stdout
    # poppler's whole reading without the declared furniture: the footer lines on every page and the cover block
    cover = {"Finalised Guidance", "Application of the Consumer Duty to", "Cryptoasset Firms", "FG26/5",
             "Published: 30 June 2026"}
    keep = []
    for ln in layout.split("\n"):
        ln = re.sub(r"Financial Conduct Authority|Page \d+ of 21", "", ln).strip()  # the footer, on one line
        if ln and ln not in cover:
            keep.append(ln)
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    only_theirs, only_mine = theirs - mine, mine - theirs
    # what is left is the words poppler leaves split at a line-end hyphen ("cross-" "cutting") joined here, and the
    # chapter numbers: the same letters either way
    assert all("-" in k for k in only_mine) and sum(only_mine.values()) == 3
    assert sorted(re.sub(r"[-\s]", "", "".join(only_theirs.elements()))) == sorted(
        re.sub(r"[-\s]", "", "".join(only_mine.elements())))


def test_the_spaced_hyphen_dashes_are_kept_not_joined_as_wrapped_words(fg5):
    _, data, doc = fg5
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "a staking service - such as fees" in text and "during staking - occurring after" in text
    assert "CRYPTO 6 - 8 for UK QCATPs" in text
    assert doc.scheme.keep_spaced_dashes == ("6 - 8", "service - such", "staking - occurring")


def test_the_example_boxes_after_a_list_are_their_own_units(fg5):
    """8 recorded closing blocks: the 'Example - good/poor practice' texts that follow a bullet list; the independent
    detector finds one more line, p6's wrapped bullet, which is not a block (pinned in test_closing_blocks)."""
    _, data, _ = fg5
    assert data["extraction"]["excluded"]["closing_blocks"] == 8
    units = {p["id"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert units["s-16.u1"].startswith("A firm’s governance should ensure decisions prioritise customer")


