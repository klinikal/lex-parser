"""The FCA's Regulatory Priorities: Payments report (March 2026)."""

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-rp-2026-payments"
FURNITURE = (r"Financial Conduct Authority", r"Regulatory Priorities: Payments")


@pytest.fixture(scope="module")
def report():
    return built(SLUG)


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
