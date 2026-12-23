"""FG26/4 (Material Third Party Reporting, March 2026): chapters 1-7."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


FG4_FIXTURE = fixture_pdf("fca-fg26-4")


@pytest.fixture(scope="session")
def fg4():
    """(body, data, doc) for fca-fg26-4."""
    return built("fca-fg26-4")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def _poppler_numbers(first, last):
    layout = subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(FG4_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    return {m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s+[A-Z(‘]", ln))}


def test_the_template_field_ids_are_table_rows_not_paragraphs(fg4):
    """The tables open each row with its field id, in a two-digit form ("1.01"). None is served as a paragraph, and the
    three that read exactly as the next paragraph number (1.05, 2.08, 4.09) are declared by name."""
    body, data, doc = fg4
    assert doc.layout.row_ids_inert and len(doc.scheme.inert_marker_ok) == 3
    ids = {m.group(1) for ln in body.lines if (m := re.match(r"(\d\.\d\d)\s+\S+.*\|", ln))}
    padded = {i for i in ids if i.split(".")[1].startswith("0")}  # "3.10" and later read as real numbers, "3.01" cannot
    # all 53 field ids (1.01-1.07, 2.01-2.14, 3.01-3.15, 4.01-4.14, 5.01-5.03): the row read had lost one to a spliced cell
    assert len(ids) == 53 and len(padded) == 37 and not padded & set(_paras(data))
    assert not {n for n in _paras(data) if n.split(".")[0] in "12345" and "|" in _paras(data)[n]["text"].split(" ")[:3]}
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "1.01 | Reporting" in text and "4.14" in text  # inside the one unit (s-23.u1) that holds the tables


def test_a_heading_the_pdf_sets_in_two_runs_is_read_as_a_heading(fg4):
    """"Mechanisms for submitting the structured register of firms' material / third party arrangements" (p38) wraps
    over two lines and the first line's first word is two runs ("Mech" + "anisms"). A word carried by no single run made
    the line read as body text, served on the end of 7.3, and the heading as the words "third party arrangements"."""
    _, data, _ = fg4
    titles = [a["title"] for a in data["articles"]]
    assert titles[-1] == "Mechanisms for submitting the structured register of firms’ material third party arrangements"
    assert "Mechanisms" not in _paras(data)["7.3"]["text"]
    assert [p for p in _paras(data) if p.startswith("7.")] == ["7.1", "7.2", "7.3", "7.4", "7.5"]
    assert len(titles) == 28


def test_headings_match_the_pdfs_own_tag_tree(fg4):
    body, data, _ = fg4
    reader = pypdf.PdfReader(str(FG4_FIXTURE))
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
    chapters = [a for a in data["articles"] if a["type"] == "chapter"]
    # 7 chapters = the tagged H1s; 21 sub-headings read here = the 20 tagged H3 and the one H4 ("Required details if the
    # response chosen is “Other”", set a size smaller) that the PDF's tree files one level lower
    assert (len(chapters), levels[3]) == (7, 21) == (tags["/H1"], tags["/H3"] + tags["/H4"]) and len(reader.pages) == 39


def test_every_page_has_pypdfs_letters_and_each_footer_says_its_own_number(fg4):
    body, _, _ = fg4
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(FG4_FIXTURE))
    for page in range(3, 40):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 37
    # pp 16-35 are landscape (595pt high): the footer is found by the page's own height, not at the portrait band
    assert all(body.furniture[p] == ["Financial Conduct Authority", f"Page {p} of 39"] for p in range(3, 40))


def test_the_served_words_equal_poppler_as_a_multiset_and_only_hyphen_joins_and_cell_joiners_differ(fg4):
    """Every token of the body against pdftotext -layout. The template tables are re-read by row (poppler reads them by
    column), so order is checked page by page by order_check (below) and here as a multiset: the only differences are
    compounds wrapped at their hyphen and joined here, one stray ";" joined to its word, and the " | " cell joiners."""
    _, data, _ = fg4
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "39", str(FG4_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = [ln.strip() for ln in layout.replace("\f", "\n").split("\n")
            if ln.strip() and not re.fullmatch(r"Financial Conduct Authority\s+Page \d+ of 39", ln.strip())]
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served += [f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"]]
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served += [a["trailing_text"]]
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    only_theirs, only_mine = theirs - mine, mine - theirs
    assert only_mine["|"] == 385 and only_theirs["Chapter"] == 0
    rest_t = collections.Counter({k: v for k, v in only_theirs.items()})
    rest_m = collections.Counter({k: v for k, v in only_mine.items() if k != "|"})
    # the same letters on both sides: only where a hyphen or a space was joined differs
    assert sorted(re.sub(r"[-\s]", "", "".join(rest_t.elements()))) == sorted(re.sub(r"[-\s]", "", "".join(rest_m.elements())))
    # 6 of the 32 spaced dashes are kept as printed (keep_spaced_dashes), so they no longer differ; and two words a narrow cell
    # wraps with no hyphen ("product/servi ce", "Substitutabili ty") are joined by declared repairs
    assert sum(rest_t.values()) == 28 and sum(rest_m.values()) == 14


