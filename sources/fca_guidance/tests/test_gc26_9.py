"""GC26/9 (Cyber risk and resilience management, joint FCA/PRA guidance consultation): Annex 1, chapters 1-8."""

import re
import subprocess

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

PDF = fixture_pdf("fca-gc26-9")


@pytest.fixture(scope="session")
def gc9():
    return built("fca-gc26-9")


def test_every_printed_paragraph_number_is_served_and_nothing_else(gc9):
    _, data, doc = gc9
    layout = subprocess.run(["pdftotext", "-layout", "-f", "26", "-l", "54", str(PDF), "-"],
                            capture_output=True, text=True, check=True).stdout.split("\n")
    printed = [m.group(1) for ln in layout if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s{1,3}\S", ln))]
    served = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert served == printed and len(served) == doc.numbered_paragraphs == 142


def test_chapters_equal_the_pdfs_own_outline(gc9):
    _, data, _ = gc9
    reader = pypdf.PdfReader(str(PDF))
    outline = [o.title for o in reader.outline if not isinstance(o, list)]
    annex_1 = outline[outline.index("1 Introduction"):]  # the second "1 ...": Annex 1 starts at "1 Introduction"
    chapters = [f'{a["number"]} {a["title"]}' for a in data["articles"] if a["type"] == "chapter"]
    assert chapters == annex_1[:8]


def test_a_chapters_outcomes_box_is_served_in_that_chapter_before_its_first_paragraph(gc9):
    _, data, _ = gc9
    gov = next(a for a in data["articles"] if a["type"] == "chapter" and a["number"] == "3")
    assert gov["paragraphs"][0]["number"] == "" and gov["paragraphs"][0]["text"].startswith("Outcomes: The firm has clear")
    assert gov["paragraphs"][1]["number"] == "3.1"


def test_footnotes_are_the_pdfs_own_nine_to_thirty_nine_and_the_marker_before_a_stop_is_taken_out(gc9):
    body, data, doc = gc9
    assert sorted(data["footnotes"], key=int) == [str(n) for n in range(9, 40)]
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "CBEST and STAR-FS UK. While the regulator-led CBEST" in text  # footnote 38 sat between "UK" and its stop


def test_an_open_consultation_is_a_proposal_that_closes_in_2027(gc9):
    _, data, _ = gc9
    d = data["document"]
    assert d["legal_weight"] == "proposal"
    assert (d["lifecycle"]["status"], d["lifecycle"]["responses_close"], d["lifecycle"]["published"]) == (
        "consultation_open", "2027-02-26", "2026-11-19")


def _norm(t):
    return re.sub(r"\W+", " ", t.replace("\u2019", "'")).strip().lower()


def test_every_served_heading_is_in_the_pdfs_outline_and_the_caf_sentence_is_text(gc9):
    # the sentence in each chapter that maps it to the NCSC CAF has bold link text ("Objective A - Managing ...",
    # "Threat Hunting."): wrapped lines of a sentence, never headings
    _, data, _ = gc9
    reader = pypdf.PdfReader(str(PDF))
    outline = set()

    def walk(o):
        for x in o:
            walk(x) if isinstance(x, list) else outline.add(_norm(x.title))

    walk(reader.outline)
    headings = data["extraction"]["headings"]
    assert [h for h in headings if _norm(h) not in outline] == []
    assert not any(h.startswith(("and A4", "Threat Hunting", "Objective D", "processes, and procedures")) for h in headings)
    text = {p["number"]: p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert "A3: Asset Management and A4: Supply Chain." in text["4.1"]
