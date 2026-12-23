"""PS19/22 (Guidance on Cryptoassets, July 2019): chapters 1-4 and the Perimeter Guidance and Q&A appendices."""

import re
import subprocess

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

PDF = fixture_pdf("fca-ps19-22")


@pytest.fixture(scope="session")
def ps22():
    return built("fca-ps19-22")


def _layout(first, last):
    return subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(PDF), "-"],
                          capture_output=True, text=True, check=True).stdout.split("\n")


def test_every_printed_paragraph_number_is_served_in_its_own_part(ps22):
    _, data, doc = ps22
    chapters = [m.group(1) for ln in _layout(3, 23) if (m := re.match(r"\s{0,3}(\d{1,2}\.\d{1,3})\s{2,}\S", ln))]
    appendix_1 = [m.group(1) for ln in _layout(29, 50) if (m := re.match(r"\s{0,3}(\d{1,3})\.\s{3,}\S", ln))]
    appendix_2 = [m.group(1) for ln in _layout(51, 54) if (m := re.match(r"\s{0,3}(\d{1,3})\.\s{3,}\S", ln))]
    served = [(p["id"].rsplit(".", 1)[0] if p["id"].startswith("appendix") else "", p["number"])
              for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert [n for k, n in served if k == ""] == chapters
    assert [n for k, n in served if k == "appendix-1"] == appendix_1
    assert [n for k, n in served if k == "appendix-2"] == appendix_2
    assert len(served) == doc.numbered_paragraphs == 189 and appendix_2 == [str(i) for i in range(1, 16)]


def test_the_perimeter_guidance_is_served_and_cited_through_its_appendix(ps22):
    _, data, _ = ps22
    p = next(p for a in data["articles"] for p in a["paragraphs"] if p["id"] == "appendix-1.p7")
    assert p["label"] == "Appendix 1, paragraph 7" and "Specified investments under the RAO" in p["text"]
    q = next(p for a in data["articles"] for p in a["paragraphs"] if p["id"] == "appendix-2.p14")
    assert q["text"].startswith("What other consumer protections may apply under UK law to unregulated")


def test_the_two_restart_headings_do_not_take_wrapped_text(ps22):
    # a body line "Appendix 2" inside a sentence of chapter 1 is not a heading: only the two printed ones are
    _, data, _ = ps22
    assert [a["id"] for a in data["articles"] if a["type"] in ("annex", "appendix")] == ["sappendix-1", "sappendix-2"]


def test_a_policy_statement_dated_by_its_month(ps22):
    _, data, _ = ps22
    d = data["document"]
    assert (d["legal_weight"], d["lifecycle"]["published"], d["lifecycle"]["published_precision"]) == (
        "policy_statement", "2019-07-01", "month")


def test_the_annexes_are_not_served_and_the_pages_are_declared_not_dropped(ps22):
    # Annex 1 (respondents) and Annex 2 (abbreviations) sit between chapter 4 and the appendices; their body lines are
    # declared decoration, counted exactly, so no respondent name or abbreviation is served
    body, data, doc = ps22
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "Alternative Investment Management Association" not in text and "Distributed Ledger Technology" not in text
    assert body.exclusions["decoration_lines"] == doc.layout.decoration_count == 147
    assert any("Annex 2" in x for x in doc.not_modelled)


def test_the_two_column_box_of_market_participants_is_read_box_by_box(ps22):
    # p49: read by printed row, the issuers' text and the advisers' were one sentence
    _, data, _ = ps22
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "including issuing tokens through ICOs. When issuing tokens that come within the regulatory perimeter" in text
    assert "Advisers: give advice to consumers on different tokens." in text and "\ufffd" not in text
