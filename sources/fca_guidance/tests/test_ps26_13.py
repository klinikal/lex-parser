"""PS26/13 (Crypto Regime: Application of FCA Handbook for Regulated Cryptoasset Activities, June 2026): chapters 1-14."""

import collections
import re
import subprocess
import unicodedata
from dataclasses import replace

import pypdf

from sources.fca_guidance.tests.order_check import order_problems
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS13_FIXTURE = fixture_pdf("fca-ps26-13")


@pytest.fixture(scope="session")
def ps13():
    """(body, data, doc) for fca-ps26-13."""
    return built("fca-ps26-13")


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_response_boxes_that_are_not_labelled_exactly_our_response_are_headings_too(ps13):
    """Four boxes read "The Financial Ombudsman's response" (p65), "Our Response" (p82) and "Our response:" (p87,
    p88); the regex is declared, and each is its own unit, not the tail of the feedback above it."""
    _, data, doc = ps13
    titles = [a["title"] for a in data["articles"]]
    assert titles.count("Our response") == 44 and titles.count("Our Response") == 1
    assert titles.count("Our response:") == 2 and titles.count("The Financial Ombudsman’s response") == 1
    assert doc.layout.heading_colour_text == {"#ffffff": r"Our [Rr]esponse:?|The Financial Ombudsman’s response"}
    # without the wider regex the tree's four are missed and their text is glued onto the paragraph above
    from sources.fca_guidance.extract import extract_body

    narrow = extract_body(PS13_FIXTURE, replace(doc.layout, heading_colour_text={"#ffffff": r"Our response"}))
    assert len(narrow.heading_levels) == len(ps13[0].heading_levels) - 4


def test_a_two_line_chapter_title_is_one_title(ps13):
    _, data, _ = ps13
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert chapters["2"] == "Approach to International Cryptoasset Firms (AICF) – non‑Handbook Guidance"


def test_the_handbook_reference_table_is_read_row_by_row(ps13):
    _, data, _ = ps13
    text = _paras(data)["6.6"]["text"]
    assert "Handbook reference | Key Requirements SYSC 4 | General organisational requirements; persons who effectively direct" in text
    assert "SYSC 18 | Requirements to set up appropriate internal procedures to handle whistleblowing mechanism" in text


@pytest.mark.documents
def test_the_roadmap_is_left_out_of_the_text_and_described(ps13):
    """The p72 roadmap (a timeline of boxes) was once read cell by cell; its text is now left out, counted and described, and the
    page needs no declared reading order."""
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps13
    assert doc.layout.block_order_pages == () and 72 not in body.table_pages
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "Final questions published PS26/13 June 2026" not in text and "Regime go-live 25 October 2027" not in text
    assert "have therefore published an indicative timeline in this Policy Statement" in text
    assert body.exclusions["figure_lines"] == 41 and "Regime go-live" in body.figure_text[72]
    spliced = extract_body(PS13_FIXTURE, replace(doc.layout, figures=()))
    assert "Final questions | Post‑implementation refinement" in " ".join(spliced.lines)


def test_every_page_has_pypdfs_letters_and_the_served_words_equal_poppler_token_for_token(ps13):
    body, data, doc = ps13
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS13_FIXTURE))
    for page in range(4, 91):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        if page == 72:
            # p72's text layer holds a margin label "Relevant concepts in the application provisions" laid out
            # mostly off the page: poppler (and so the served text) sees only "Releva" and "appli"; pypdf sees the
            # rest, and a lone "1" before "2 Is the firm undertaking ...". Pinned exactly, nothing else differs.
            assert served - theirs == collections.Counter()
            assert theirs - served == (count("Relevant concepts in the application provisions") - count("Releva appli")
                                       + count("1"))
            continue
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 87 and all(body.furniture[p] == [str(p)] for p in range(4, 91) if p != 72)
    assert body.furniture[72] == ["72"] + body.figure_text[72]  # the page number, then the roadmap's left-out words
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "90", str(PS13_FIXTURE), "-"],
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
    served += [line for lines in body.figure_text.values() for line in lines]  # declared figure text, left out and counted
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    # the 14 "Chapter" labels the heading rule reads into the chapter number, and the p72 page number, which the
    # roadmap prints on the same line as a margin label
    assert dict(theirs - mine) == {"Chapter": 14, "72": 1}
    assert dict(mine - theirs) == {"|": 168}  # the cell joiners of the cell-read tables, and nothing else


def test_the_stray_text_in_the_pdfs_layer_is_served_as_printed(ps13):
    """p72's text layer holds '2 Is the firm undertaking activities that are excluded business?' and a clipped margin
    label 'Releva / appli': both are in poppler's reading of the page and are served, not guessed away."""
    _, data, _ = ps13
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "2 Is the firm undertaking activities that are excluded business?" in text and "Releva appli" in text


def test_the_question_box_text_is_in_the_paragraph_that_introduces_it(ps13):
    """p65: "12.22 The Financial Ombudsman asked:" is followed by a lone "Question 12:" box, label and text side by
    side. Poppler's block order puts the box's text after the first lines of 12.23, which the gate cannot see (the
    words are all served, under the wrong number)."""
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps13
    p = _paras(data)
    assert p["12.22"]["text"] == ("The Financial Ombudsman asked: Question 12: Do you agree that the Financial Ombudsman "
                                  "should not extend the voluntary jurisdiction to cover complaints about the proposed new "
                                  "cryptoasset activities?")
    assert "Do you agree that the Financial Ombudsman" not in p["12.23"]["text"]
    assert p["12.23"]["text"].startswith("Of the 19 respondents, most (75%) were supportive of the proposal.")
    assert doc.layout.y_order_pages == (65,)
    # undeclared, the same page reads the question under 12.23
    plain = extract_body(PS13_FIXTURE, replace(doc.layout, y_order_pages=()))
    assert "Respondents noted that this proposal: Do you agree that" in " ".join(plain.lines)


def test_table_1_reads_in_print_order_and_a_wrapped_cell_trails_its_row(ps13):
    _, data, _ = ps13
    text = _paras(data)["14.5"]["text"]
    i = text.index("Table 1:")
    # each row's cells in its own columns (label | description | benefit | cost), the empty ones kept as the separators between
    assert ("Table 1: Table summarising the costs and benefits on CP25/25 and CP26/4 | | Benefits | Costs Consumers | "
            "Reduced losses from scams | £130m | | | Increased trust from regulatory certainty |") in text[i:]
    # and on the next page a cell that wraps keeps its sentence, beside its figure
    assert "| Operational Resilience | | £39.1m" in text and "| Training and Competence | | £14.8m" in text


def test_no_page_reads_in_a_different_order_from_poppler_except_the_declared_one(ps13):
    """The gate and the multiset check cannot see a unit's words served under the wrong number. Every page that is
    not a row-read table page reads in poppler's order, and the p72 roadmap, once block-ordered, is left out of the text."""
    body, _, doc = ps13
    assert set(order_problems(body, doc, PS13_FIXTURE)) == set(doc.layout.block_order_pages) == set()
