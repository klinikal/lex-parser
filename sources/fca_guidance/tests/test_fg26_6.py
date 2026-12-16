"""FG26/6 (Guidance on Cryptoasset Operational Resilience, 30 June 2026): chapters 1-10, an 18-page Word export."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


FG6_FIXTURE = fixture_pdf("fca-fg26-6")


@pytest.fixture(scope="session")
def fg6():
    """(body, data, doc) for fca-fg26-6."""
    return built("fca-fg26-6")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_four_chapters_and_their_titles(fg6):
    _, data, _ = fg6
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert chapters == {"1": "Introduction", "2": "Cryptoasset-specific operational and technological risks",
                        "3": "Operational resilience framework guidance",
                        "4": "Outsourcing expectations for cryptoasset firms",
                        "5": "Identifying important business services", "6": "Setting impact tolerances",
                        "7": "Use of third-parties and multiple disruptions when setting impact tolerances",
                        "8": "Mapping exercises", "9": "Conducting scenario planning and testing",
                        "10": "Communications"}


def test_every_heading_is_the_pdfs_own_tag_tree(fg6):
    """The PDF has no outline and no contents page (so the sections check says NOT PROVED); its own heading tags
    are the independent source: 10 chapter titles (H1) and 8 sub-headings (H2)."""
    body, _, _ = fg6
    reader = pypdf.PdfReader(str(FG6_FIXTURE))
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
    assert tags["/H1"] == 10
    assert levels[2] == tags["/H2"] == 8 and not levels[3] and not levels[4]


def test_the_served_words_equal_poppler_token_for_token_and_every_page_has_pypdfs_letters(fg6):
    body, data, doc = fg6
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(FG6_FIXTURE))
    for page in range(1, 19):
        # the furniture (footers, and the cover block declared as decoration) is counted with the served lines
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["decoration_lines"] == 5 and body.exclusions["page_number_lines"] == 18
    layout = subprocess.run(["pdftotext", "-layout", str(FG6_FIXTURE), "-"], capture_output=True, text=True,
                            check=True).stdout
    # poppler's whole reading without the declared furniture: the footer lines on every page and the cover block
    cover = {"Finalised Guidance", "Guidance on Cryptoasset Operational", "Resilience", "FG26/6",
             "Published: 30 June 2026"}
    keep = []
    for ln in layout.split("\n"):
        ln = re.sub(r"Financial Conduct Authority|Page \d+ of 18", "", ln).strip()  # the footer, on one line
        if ln and ln not in cover:
            keep.append(ln)
    theirs = collections.Counter(t for t in " ".join(keep).split() if t not in ("•", "|"))
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    # the " | " joiners are the row-read tables'    cell separators, not words
    mine = collections.Counter(t for t in " ".join(served).split() if t not in ("•", "|"))
    only_theirs, only_mine = theirs - mine, mine - theirs
    # what is left is the words poppler leaves split at a line-end hyphen ("cross-" "cutting") joined here, and the
    # chapter numbers: the same letters either way
    assert all("-" in k for k in only_mine) and sum(only_mine.values()) == 7
    assert sorted(re.sub(r"[-\s]", "", "".join(only_theirs.elements()))) == sorted(
        re.sub(r"[-\s]", "", "".join(only_mine.elements())))


def test_no_dash_is_declared_and_the_one_closing_block_and_unnumbered_unit_are_served(fg6):
    _, data, doc = fg6
    assert doc.scheme.keep_spaced_dashes == ()
    assert data["extraction"]["excluded"]["closing_blocks"] == 1
    units = {p["id"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert len(units) == 57 and units["s-12.u1"].startswith("How our example firms might set impact tolerances")


