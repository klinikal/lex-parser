"""The adapter's text read back against the PDF by readers that did not write it.

The extractor is poppler (pdftotext + pdftohtml). What it is checked against:

  * pypdf, a different engine, on every page: the same letters and digits, in
    both directions (pypdf drops the spaces, so spaces cannot be compared; the
    multiset of letters and digits can, and a dropped or invented word shows)
  * pypdf's order, on every page the extractor did not re-read as a table
  * the PDF's own tag tree (heading, footnote and figure tags), which the
    extractor never reads
  * poppler's -layout rendering, which lists each printed paragraph number
    without going through the splitter

A clean run proves "no letter or digit lost or invented, headings and footnotes
counted as the PDF's tags count them". It does NOT prove cell order inside
tables (see extraction.table_pages), spacing, or that text which is a vector
drawing (Figure 1, p164) was read: neither engine can see it.
"""

import collections
import difflib
import re
import subprocess
import unicodedata

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import FIXTURE

HEAD_PAGES = range(3, 278)
FIGURE_PAGES = {31}  # the close-links diagram's labels are left out of the text (counted, see `figures`)


def _alnum(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def _count(text):
    return collections.Counter(_alnum(text))


@pytest.fixture(scope="module")
def reader():
    return pypdf.PdfReader(str(FIXTURE))


@pytest.fixture(scope="module")
def pages(parsed):
    body = parsed[0]
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)
    return by_page


def _expected_extras(body, page):
    """What pypdf reads on a page that the body deliberately does not hold:
    the running head, the page number, each footnote's text and its number
    twice (the marker in the body, the number at the foot)."""
    extra = " ".join(body.furniture[page])
    for n, pg in body.footnote_pages.items():
        if pg == page:
            extra += " " + body.footnotes[n] + f" {n} {n}"
    return extra


def test_every_page_has_exactly_the_letters_and_digits_pypdf_reads(parsed, reader, pages):
    body = parsed[0]
    bad = {}
    for page in HEAD_PAGES:
        served = _count(" ".join(pages[page]) + " " + _expected_extras(body, page))
        read = _count(reader.pages[page - 1].extract_text())
        diff = (served - read) + (read - served)
        if diff:
            bad[page] = dict(diff.most_common(6))
    assert bad == {}, f"{len(bad)} pages differ, first: {dict(list(bad.items())[:3])}"


def test_on_pages_without_tables_the_order_agrees_with_pypdf(parsed, reader, pages):
    body = parsed[0]
    worst = []
    for page in HEAD_PAGES:
        if page in body.table_pages or page in FIGURE_PAGES:
            continue  # a page whose diagram text is left out: pypdf reads the diagram's words in another order
        read = _alnum(reader.pages[page - 1].extract_text())
        for gone in body.furniture[page] + [body.footnotes[n] for n, pg in body.footnote_pages.items() if pg == page]:
            read = read.replace(_alnum(gone), "", 1)
        served = _alnum(" ".join(pages[page]))
        matched = sum(b.size for b in difflib.SequenceMatcher(None, served, read, autojunk=False).get_matching_blocks())
        worst.append((matched / max(1, max(len(served), len(read))), page))
    # footnote marker digits sit in pypdf's text and not in ours: a page loses at most ~1.5%
    assert min(worst)[0] >= 0.97, sorted(worst)[:5]


def test_the_pages_read_by_row_are_the_ones_with_tables(parsed):
    body = parsed[0]
    assert len(body.table_pages) == 29  # every tagged data table is read by cell, p102 (a table running on from p101, one column in use) included; p31's diagram text is left out (see `figures`)
    assert {21, 78, 116, 239}.issubset(body.table_pages)  # matrices and multi-column tables
    assert not {5, 6, 7, 70, 150}.intersection(body.table_pages)  # running prose
    assert parsed[1]["extraction"]["table_pages"] == body.table_pages


def test_headings_match_the_pdfs_own_tag_tree(parsed, reader):
    body = parsed[0]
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
        if name.startswith("/FCA_Heading") and 3 <= (page or 0) <= 277:
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"], page)

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    levels = collections.Counter(body.heading_levels.values())
    assert levels[3] == tags["/FCA_Heading_1"] == 161
    assert levels[2] == tags["/FCA_Heading_PART"] == 18
    assert levels[4] == tags["/FCA_Heading_2"] == 238
    # the tags carry one more heading-tagged element on the four figure pages
    # (164-167) than there are heading lines; the rest are exact
    assert levels[5] == 18 and tags["/FCA_Heading_3"] + tags["/FCA_Heading_4"] == 19
    assert levels[1] == 21  # Preface + 20 chapters


def test_footnotes_match_the_pdfs_own_tag_tree(parsed, reader):
    count = 0

    def walk(node):
        nonlocal count
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid)
        elif isinstance(node, pypdf.generic.DictionaryObject):
            count += str(node.get("/S", "")) == "/FCA_Footnote"
            if node.get("/K") is not None:
                walk(node["/K"])

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    assert count == 36 == len(parsed[0].footnotes)


def test_every_printed_paragraph_number_poppler_lists_is_served(parsed):
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "277", str(FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    printed = [m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,12}(\d{1,2}\.\d{1,3})\s+\S", ln))]
    served = [p["number"] for a in parsed[1]["articles"] for p in a["paragraphs"] if p["number"]]
    assert set(printed) == set(served) and len(served) == 1452


def test_figure_1_is_a_vector_drawing_with_no_text_and_the_gap_is_declared(parsed, reader):
    # p164 prints a title and a flow chart whose labels are outlined paths:
    # neither engine can read them. Only the title is served, and the region
    # block says so.
    body = parsed[0]
    assert [ln for ln, pg in zip(body.lines, body.pages) if pg == 164] == ["Figure 1 – Overview of ‘own funds’"]
    assert any("Figure 1" in x for x in parsed[1]["extraction"]["region"]["not_modelled"])
