"""GC26/7 (Decentralised Finance guidance consultation, October 2026): the draft guidance and its Annex 2."""

import re
import subprocess

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

PDF = fixture_pdf("fca-gc26-7")


@pytest.fixture(scope="session")
def gc7():
    return built("fca-gc26-7")


def _layout(first, last):
    return subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(PDF), "-"],
                          capture_output=True, text=True, check=True).stdout.split("\n")


def test_every_printed_paragraph_number_is_served_and_nothing_else(gc7):
    _, data, doc = gc7
    printed = [m.group(1) for ln in _layout(4, 23) if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s{1,3}\S", ln))]
    served = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert served == printed and len(served) == doc.numbered_paragraphs == 90


def test_the_declared_headings_are_printed_lines_of_the_pdf(gc7):
    _, _, doc = gc7
    lines = {ln.strip() for ln in _layout(4, 23)}
    # a heading may wrap over two printed lines: compare the words in order
    flat = " ".join(" ".join(ln.split()) for ln in _layout(4, 23))
    for h in doc.declared_sections:
        assert re.sub(r"^\d (?=[A-Z])", "", h) in flat or h in lines, h


def test_annex_2_is_served_under_its_own_title_not_the_last_section(gc7):
    _, data, _ = gc7
    by_title = {a["title"] or a["label"]: a for a in data["articles"]}
    annex = " ".join(p["text"] for p in by_title["DeFi ecosystem"]["paragraphs"])
    assert "DeFi stack" in annex and "Aggregation layer" in annex
    assert "DeFi stack" not in " ".join(p["text"] for p in by_title["Travel rule"]["paragraphs"])


def test_a_closed_consultation_is_a_proposal_with_its_closing_date(gc7):
    _, data, _ = gc7
    d = data["document"]
    assert d["legal_weight"] == "proposal" and d["doc_type"] == "guidance_consultation"
    assert (d["lifecycle"]["status"], d["lifecycle"]["responses_close"], d["lifecycle"]["published"]) == (
        "consultation_closed", "2026-11-18", "2026-10-21")
