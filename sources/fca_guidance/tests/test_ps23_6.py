"""PS23/6 (Financial promotion rules for cryptoassets, June 2023): chapters 1-6."""

import re
import subprocess

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

PDF = fixture_pdf("fca-ps23-6")


@pytest.fixture(scope="session")
def ps6():
    return built("fca-ps23-6")


def test_every_printed_paragraph_number_is_served_and_nothing_else(ps6):
    _, data, doc = ps6
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "65", str(PDF), "-"],
                            capture_output=True, text=True, check=True).stdout.split("\n")
    printed = [m.group(1) for ln in layout if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s{2,}\S", ln))]
    served = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert served == printed and len(served) == doc.numbered_paragraphs == 222


def test_chapters_equal_the_pdfs_own_outline_and_the_legal_instrument_is_left_out(ps6):
    _, data, doc = ps6
    reader = pypdf.PdfReader(str(PDF))
    top = [(o.title, reader.get_destination_page_number(o) + 1) for o in reader.outline if not isinstance(o, list)]
    chapters = [(a["title"]) for a in data["articles"] if a["type"] == "chapter"]
    assert chapters == [" ".join(t.split()) for t, p in top if 3 <= p <= 65]
    assert any(p == 70 for _, p in top) and any("Appendix 1" in x for x in doc.not_modelled)


def test_the_flow_chart_is_left_out_and_described_in_the_order_of_the_consumer_journey(ps6):
    """Figure 2 (p26) is a flow chart: its boxes are not served, and the description lists them in the order of the arrows."""
    _, data, _ = ps6
    para = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == "3.23")
    assert "Consumer requests to view" not in para["text"]
    # the caption stays, and so does the note printed under the chart (a sentence of its own)
    assert "Figure 2: Stylised example of how firms could apply the DOFP rules * the self-certified" in para["text"]
    description = para["figures"][0]["description"]
    steps = ["consumer requests to view", "begins on-boarding", "personalised risk warning", "consumer categorises themselves",
             "assesses the investment", "able to place their money"]
    at = [description.index(s) for s in steps]
    assert at == sorted(at)


def test_a_policy_statement_is_published_not_a_proposal(ps6):
    _, data, _ = ps6
    d = data["document"]
    assert (d["legal_weight"], d["lifecycle"]["status"], d["lifecycle"]["published"]) == (
        "policy_statement", "published", "2023-06-07")


def test_a_figure_cut_by_kerning_is_served_whole(ps6):
    # pp 61 and 63: poppler reads "40 0k+", "137,60 0" and "151,80 0"; the page prints them whole
    _, data, _ = ps6
    text = {p["number"]: p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert "| 400k+ |" in text["6.29"]
    assert not any(cut in t for t in text.values() for cut in ("40 0k", "137,60 0", "151,80 0"))
