"""The FCA's Regulatory Priorities: Payments report (March 2026): nothing lost, nothing misplaced."""

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf
from sources.fca_guidance.tests.letter_support import leftovers

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-rp-2026-payments"
FURNITURE = (r"Financial Conduct Authority", r"Regulatory Priorities: Payments")


@pytest.fixture(scope="module")
def report():
    return built(SLUG)


def test_every_word_the_pdf_prints_is_served_but_the_pull_quote_that_repeats_the_text(report):
    """The only words not served are the 21 of the pull quote at the foot of p5 (declared; the sentence is also in
    the text above it) and the two "wind-" / "down" wraps, served joined."""
    _, data, _ = report
    pdf_only, served_only = leftovers(data, fixture_pdf(SLUG), 3, 13, FURNITURE)
    assert len(pdf_only) == 26 and sorted(w for w in pdf_only if w in ("wind-", "down")) == ["down", "down", "wind-", "wind-"]
    assert served_only == ["wind-down", "wind-down"]


def test_sections_are_the_pdfs_own_outline_and_the_three_statistic_boxes_are_served_after_their_text(report):
    _, data, _ = report
    outline = [o["/Title"].strip() for o in pypdf.PdfReader(str(fixture_pdf(SLUG))).outline][1:]  # less "Contents" (p2)
    titles = [a["title"] for a in data["articles"]]
    assert [t for t in outline if t in titles] == outline
    boxes = [p["text"] for a in data["articles"] for p in a["paragraphs"]
             if p["text"].startswith(("Over 16 million", "Total customer complaints", "Electronic money institutions safeguarded"))]
    assert len(boxes) == 3


def test_a_signatory_s_title_is_one_unit_with_the_name_and_a_list_after_a_lead_in_is_one_unit(report):
    _, data, _ = report
    foreword = next(a for a in data["articles"] if a["title"] == "Foreword")
    assert [len(p["text"].split()) for p in foreword["paragraphs"][-2:]] == [9, 8] and "Director" in foreword["paragraphs"][-1]["text"]
    units = [p["text"] for a in data["articles"] for p in a["paragraphs"]]
    assert any("tools include: • feedback to firms" in u and u.count("• ") == 3 for u in units)
    assert sum(u.startswith("• ") for u in units) > 20  # lists straight after a heading: one unit per bullet
