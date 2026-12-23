"""PS19/3 (General standards and communication rules for the payment services and e-money sectors, February 2019)."""

import re
import subprocess

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

PDF = fixture_pdf("fca-ps19-3")


@pytest.fixture(scope="session")
def ps3():
    return built("fca-ps19-3")


def test_every_printed_paragraph_number_is_served_and_nothing_else(ps3):
    _, data, doc = ps3
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "26", str(PDF), "-"],
                            capture_output=True, text=True, check=True).stdout.split("\n")
    printed = [m.group(1) for ln in layout if (m := re.match(r"\s{0,3}(\d{1,2}\.\d{1,3})\s{2,}\S", ln))]
    served = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert served == printed and len(served) == doc.numbered_paragraphs == 112


def test_chapters_equal_the_pdfs_own_outline_and_the_annexes_and_made_rules_are_left_out(ps3):
    _, data, doc = ps3
    reader = pypdf.PdfReader(str(PDF))
    top = [(" ".join(o.title.split()), reader.get_destination_page_number(o) + 1) for o in reader.outline
           if not isinstance(o, list)]
    served = [f'{a["number"]} {a["title"]}' for a in data["articles"] if a["type"] == "chapter"]
    assert served == [t for t, p in top if 3 <= p <= 26]
    assert [a for a in data["articles"] if a["type"] == "annex"] == []
    assert top[-1] == ("Appendix 1 Made rules (legal instrument)", 30)
    assert sum("Annex" in x or "Appendix 1" in x for x in doc.not_modelled) == 3


def test_a_line_that_wraps_onto_a_number_is_prose_not_a_paragraph(ps3):
    # "Principle / 7 (‘clear, fair and not misleading’)" is inside 2.24, not a paragraph 7
    _, data, _ = ps3
    p = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == "2.24")
    assert "Principle 7 (‘clear, fair and not misleading’)" in p["text"]


def test_applies_from_the_date_the_summary_gives(ps3):
    _, data, _ = ps3
    d = data["document"]
    p = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == "1.4")
    assert "1 August 2019" in p["text"] and d["lifecycle"]["published"] == "2019-02-01"
